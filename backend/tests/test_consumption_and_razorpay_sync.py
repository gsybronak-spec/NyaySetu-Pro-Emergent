# -*- coding: utf-8 -*-
"""Regression suite for Android consumption-only & Website Razorpay architecture.

Covers:
1. Website Razorpay order creation & HMAC signature verification across active
   plans (`single`, `plan_299`, `plan_499`) and rejection of removed `plan_999`.
2. Atomic duplicate-callback / concurrent verify + webhook idempotency and
   cross-user replay protection (403/409).
3. Shared-account credit sync: website Razorpay purchase immediately appears in
   Android `/api/auth/login`, `/api/wallet`, `/api/profile/me`, and `/api/transactions`.
4. Existing user historical credits & transaction history preservation.
5. Credit consumption on `POST /api/applications/download`: deducts 1 credit,
   logs `document` txn, returns 402 at 0 balance, refunds on generation error.
6. OTP login, password login, and password-reset token_version revocation checks.
"""

import asyncio
import copy
import hashlib
import hmac
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

os.environ.setdefault("JWT_SECRET", "test-consumption-sync-secret-at-least-32-chars")
os.environ.setdefault("ADMIN_JWT_SECRET", "test-consumption-sync-admin-32-chars!")

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import server  # noqa: E402


class _AlreadyExistsError(RuntimeError):
    pass


class _MemSnap:
    def __init__(self, doc_id: str, data: dict | None, ref):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = data is not None
        self.reference = ref

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class _MemDocRef:
    def __init__(self, db_root: "_MemFirestoreDB", coll: str, doc_id: str):
        self._db = db_root
        self._coll = coll
        self.id = doc_id

    async def get(self, transaction=None):
        bucket = self._db._store.setdefault(self._coll, {})
        return _MemSnap(self.id, bucket.get(self.id), self)

    async def create(self, data: dict):
        bucket = self._db._store.setdefault(self._coll, {})
        if self.id in bucket:
            raise _AlreadyExistsError(f"{self._coll}/{self.id} already exists")
        bucket[self.id] = copy.deepcopy(data)

    async def set(self, data: dict, merge: bool = False):
        bucket = self._db._store.setdefault(self._coll, {})
        if merge and self.id in bucket and isinstance(bucket[self.id], dict):
            bucket[self.id].update(copy.deepcopy(data))
        else:
            bucket[self.id] = copy.deepcopy(data)

    async def update(self, data: dict):
        bucket = self._db._store.setdefault(self._coll, {})
        if self.id not in bucket:
            raise RuntimeError(f"Missing doc {self._coll}/{self.id}")
        for k, v in data.items():
            if type(v).__name__ == "Increment":
                bucket[self.id][k] = int(bucket[self.id].get(k, 0)) + int(v.value)
            else:
                bucket[self.id][k] = copy.deepcopy(v)

    async def delete(self):
        self._db._store.setdefault(self._coll, {}).pop(self.id, None)


class _MemQuery:
    def __init__(self, db_root: "_MemFirestoreDB", coll: str, filters=None, sort_spec=None, limit_n=None):
        self._db = db_root
        self._coll = coll
        self._filters = list(filters or [])
        self._sort = sort_spec
        self._limit = limit_n

    def where(self, field=None, op=None, val=None, filter=None):
        f = list(self._filters)
        if filter is not None:
            f.append((filter.field_path, filter.op_string, filter.value))
        elif field is not None:
            f.append((field, op, val))
        return _MemQuery(self._db, self._coll, f, self._sort, self._limit)

    def order_by(self, field, direction=None):
        desc = str(direction or "").upper().endswith("DESCENDING") or direction == "DESCENDING"
        return _MemQuery(self._db, self._coll, self._filters, (field, desc), self._limit)

    def limit(self, n: int):
        return _MemQuery(self._db, self._coll, self._filters, self._sort, n)

    def _matching_snaps(self):
        bucket = self._db._store.get(self._coll, {})
        rows = []
        for doc_id, data in list(bucket.items()):
            ok = True
            for fp, op, val in self._filters:
                dv = data.get(fp)
                if op == "==" and dv != val:
                    ok = False
                    break
                if op == "in" and dv not in val:
                    ok = False
                    break
            if ok:
                rows.append((doc_id, data))
        if self._sort:
            sf, desc = self._sort
            rows.sort(key=lambda item: item[1].get(sf, "") or "", reverse=desc)
        if self._limit is not None:
            rows = rows[: self._limit]
        return [_MemSnap(did, d, _MemDocRef(self._db, self._coll, did)) for did, d in rows]

    async def get(self):
        return self._matching_snaps()

    async def stream(self):
        for snap in self._matching_snaps():
            yield snap


class _MemCollection(_MemQuery):
    def document(self, doc_id: str | None = None):
        if not doc_id:
            doc_id = f"auto_{len(self._db._store.setdefault(self._coll, {})) + 1}"
        return _MemDocRef(self._db, self._coll, doc_id)


class _MemFirestoreDB:
    def __init__(self):
        self._store: dict[str, dict[str, dict]] = {}

    def collection(self, name: str):
        return _MemCollection(self, name)


class TestConsumptionAndRazorpaySync(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mem_db = _MemFirestoreDB()
        self.db_patch = patch.object(server, "db", self.mem_db)
        self.db_patch.start()
        server.invalidate_plans_cache()
        server._USER_SESSION_CACHE.clear()
        server._RAZORPAY_LOCKS.clear()
        server._GOOGLE_PLAY_LOCKS.clear()
        server._rate_buckets.clear()

        self.pwd = "StrongPass#123"
        self.user_a = {
            "id": "usr_web_android_a",
            "name": "Advocate Aarav",
            "mobile": "9825011111",
            "email": "aarav@nyaysetu.test",
            "password_hash": server.hash_password(self.pwd),
            "token_version": 0,
            "role": "user",
            "active": True,
            "wallet_balance": 10,
            "created_at": "2026-12-01T09:00:00+00:00",
        }
        self.user_b = {
            "id": "usr_other_b",
            "name": "Advocate Bhavna",
            "mobile": "9825022222",
            "email": "bhavna@nyaysetu.test",
            "password_hash": server.hash_password(self.pwd),
            "token_version": 0,
            "role": "user",
            "active": True,
            "wallet_balance": 5,
            "created_at": "2026-12-01T09:00:00+00:00",
        }
        self.mem_db._store["users"] = {
            self.user_a["id"]: dict(self.user_a),
            self.user_b["id"]: dict(self.user_b),
        }
        self.mem_db._store["wallets"] = {
            self.user_a["id"]: {
                "id": self.user_a["id"],
                "user_id": self.user_a["id"],
                "balance": 10,
                "total_used": 2,
                "updated_at": "2026-12-01T09:00:00+00:00",
            },
            self.user_b["id"]: {
                "id": self.user_b["id"],
                "user_id": self.user_b["id"],
                "balance": 5,
                "total_used": 0,
                "updated_at": "2026-12-01T09:00:00+00:00",
            },
        }
        self.mem_db._store["transactions"] = {
            "hist_txn_1": {
                "id": "hist_txn_1",
                "user_id": self.user_a["id"],
                "type": "purchase",
                "plan_name": "Historical Pack",
                "credits": 10,
                "amount": 99,
                "status": "success",
                "created_at": "2026-11-15T10:00:00+00:00",
            }
        }
        self.mem_db._store["templates"] = {
            "tpl_sync_test_en": {
                "id": "tpl_sync_test_en",
                "template_id": "tpl_sync_test_en",
                "name_en": "Simple Adjourn Application",
                "name_gu": "મુદત અરજી",
                "content_en": "Application on behalf of {{applicant_name}}",
                "content_gu": "અરજદાર {{applicant_name}} તરફથી અરજી",
                "fields": [],
                "settings": {"page_size": "A4"},
                "version": 1,
                "active": True,
            }
        }
        self.token_a = server.make_token(self.user_a["id"])
        self.token_b = server.make_token(self.user_b["id"])

    def tearDown(self):
        self.db_patch.stop()
        server._USER_SESSION_CACHE.clear()
        server._RAZORPAY_LOCKS.clear()
        server._GOOGLE_PLAY_LOCKS.clear()
        server._rate_buckets.clear()

    def _auth(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def _sign_checkout(self, order_id: str, payment_id: str, secret: str = "rzp_test_sec_123") -> str:
        payload = f"{order_id}|{payment_id}".encode()
        return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

    def _sign_webhook(self, raw: bytes, secret: str = "rzp_wh_sec_123") -> str:
        return hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()

    async def test_web_razorpay_purchase_syncs_immediately_to_android_consumption(self):
        """Website Razorpay purchase credits same user; Android login/wallet/download uses them."""
        created_orders = []

        async def fake_rzp_create(amount_paise: int, receipt: str, currency: str = "INR", notes=None):
            oid = f"order_web_{len(created_orders) + 1}"
            created_orders.append((oid, amount_paise, receipt, notes))
            return {"id": oid, "amount": amount_paise, "currency": currency}

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
             patch.object(server, "_razorpay_create_order", side_effect=fake_rzp_create), \
             patch.object(server, "generate_pdf_detailed", return_value=("JVBERi0xLjQK", {"engine": "test"})):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Website plan_999 remains rejected
                r_999 = await client.post(
                    "/api/payments/razorpay/create-order",
                    headers=self._auth(self.token_a),
                    json={"plan_id": "plan_999"},
                )
                self.assertIn(r_999.status_code, (400, 404))

                # 2. Website creates & verifies `single` (+1), `plan_299` (+51), `plan_499` (+251)
                expected_balance = 10
                for plan_id, expected_credits in [("single", 1), ("plan_299", 51), ("plan_499", 251)]:
                    co = await client.post(
                        "/api/payments/razorpay/create-order",
                        headers=self._auth(self.token_a),
                        json={"plan_id": plan_id},
                    )
                    self.assertEqual(co.status_code, 200, co.text)
                    order_id = co.json()["order_id"]
                    payment_id = f"pay_{plan_id}_ok"
                    sig = self._sign_checkout(order_id, payment_id)

                    ver = await client.post(
                        "/api/payments/razorpay/verify",
                        headers=self._auth(self.token_a),
                        json={
                            "plan_id": plan_id,
                            "order_id": order_id,
                            "payment_id": payment_id,
                            "signature": sig,
                        },
                    )
                    self.assertEqual(ver.status_code, 200, ver.text)
                    expected_balance += expected_credits
                    vbody = ver.json()
                    self.assertTrue(vbody["success"])
                    self.assertFalse(vbody["already_processed"])
                    self.assertEqual(vbody["balance"], expected_balance)

                self.assertEqual(expected_balance, 313)

                # 3. Same user logs in on Android via mobile + password
                android_login = await client.post(
                    "/api/auth/login",
                    json={"identifier": self.user_a["mobile"], "password": self.pwd},
                )
                self.assertEqual(android_login.status_code, 200, android_login.text)
                android_token = android_login.json()["token"]
                self.assertEqual(android_login.json()["user"]["wallet_balance"], 313)

                # 4. Android refresh (/wallet, /profile/me, /transactions) shows updated balance & historical txn
                w_res = await client.get("/api/wallet", headers=self._auth(android_token))
                self.assertEqual(w_res.status_code, 200)
                self.assertEqual(w_res.json()["balance"], 313)
                self.assertEqual(w_res.json()["total_used"], 2)

                me_res = await client.get("/api/profile/me", headers=self._auth(android_token))
                self.assertEqual(me_res.status_code, 200)
                self.assertEqual(me_res.json()["wallet_balance"], 313)

                tx_res = await client.get("/api/transactions", headers=self._auth(android_token))
                self.assertEqual(tx_res.status_code, 200)
                tx_ids = {t["id"] for t in tx_res.json()}
                self.assertIn("hist_txn_1", tx_ids)
                self.assertIn("rp_pay_single_ok", tx_ids)
                self.assertIn("rp_pay_plan_299_ok", tx_ids)
                self.assertIn("rp_pay_plan_499_ok", tx_ids)

                # 5. Android user consumes 1 credit generating a PDF
                dl_res = await client.post(
                    "/api/applications/download",
                    headers=self._auth(android_token),
                    json={
                        "template_id": "tpl_sync_test_en",
                        "language": "en",
                        "format": "pdf",
                        "values": {"applicant_name": "Aarav Patel"},
                    },
                )
                self.assertEqual(dl_res.status_code, 200, dl_res.text)
                app_id = dl_res.json()["application_id"]
                self.assertTrue(app_id)

                # Balance decremented atomically & total_used incremented
                w_after = await client.get("/api/wallet", headers=self._auth(android_token))
                self.assertEqual(w_after.json()["balance"], 312)
                self.assertEqual(w_after.json()["total_used"], 3)

                # Re-downloading the same application_id does not charge an extra credit
                dl_re = await client.post(
                    "/api/applications/download",
                    headers=self._auth(android_token),
                    json={
                        "template_id": "tpl_sync_test_en",
                        "application_id": app_id,
                        "language": "en",
                        "format": "pdf",
                        "values": {"applicant_name": "Aarav Patel"},
                    },
                )
                self.assertEqual(dl_re.status_code, 200)
                w_re = await client.get("/api/wallet", headers=self._auth(android_token))
                self.assertEqual(w_re.json()["balance"], 312)

    async def test_razorpay_security_concurrent_verify_webhook_and_cross_user_rejection(self):
        """Concurrent verify + webhook grants once; invalid signatures and foreign claims add 0."""
        self.mem_db._store["payment_orders"] = {
            "order_conc_1": {
                "id": "order_conc_1",
                "user_id": self.user_a["id"],
                "plan_id": "plan_299",
                "amount": 29900,
                "currency": "INR",
                "status": "created",
            }
        }
        payment_id = "pay_conc_123"
        sig = self._sign_checkout("order_conc_1", payment_id)
        wh_body = json.dumps(
            {
                "event": "payment.captured",
                "payload": {"payment": {"id": payment_id, "order_id": "order_conc_1"}},
            }
        ).encode()
        wh_sig = self._sign_webhook(wh_body)

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
             patch.object(server, "RAZORPAY_WEBHOOK_SECRET", "rzp_wh_sec_123"):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # Bad signature fails safely with 0 credit addition
                bad_sig = await client.post(
                    "/api/payments/razorpay/verify",
                    headers=self._auth(self.token_a),
                    json={
                        "plan_id": "plan_299",
                        "order_id": "order_conc_1",
                        "payment_id": payment_id,
                        "signature": "0" * 64,
                    },
                )
                self.assertEqual(bad_sig.status_code, 400)
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 10)

                # Invalid webhook event grants nothing
                fail_wh = json.dumps(
                    {
                        "event": "payment.failed",
                        "payload": {"payment": {"id": payment_id, "order_id": "order_conc_1"}},
                    }
                ).encode()
                r_fail_wh = await client.post(
                    "/api/payments/razorpay/webhook",
                    headers={"X-Razorpay-Signature": self._sign_webhook(fail_wh)},
                    content=fail_wh,
                )
                self.assertEqual(r_fail_wh.status_code, 200)
                self.assertFalse(r_fail_wh.json()["handled"])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 10)

                # Simultaneous /verify, /verify-payment, and /webhook grant +51 EXACTLY ONCE
                r_v1, r_v2, r_wh = await asyncio.gather(
                    client.post(
                        "/api/payments/razorpay/verify",
                        headers=self._auth(self.token_a),
                        json={
                            "plan_id": "plan_299",
                            "order_id": "order_conc_1",
                            "payment_id": payment_id,
                            "signature": sig,
                        },
                    ),
                    client.post(
                        "/api/verify-payment",
                        headers=self._auth(self.token_a),
                        json={
                            "razorpay_order_id": "order_conc_1",
                            "razorpay_payment_id": payment_id,
                            "razorpay_signature": sig,
                        },
                    ),
                    client.post(
                        "/api/payments/razorpay/webhook",
                        headers={"X-Razorpay-Signature": wh_sig},
                        content=wh_body,
                    ),
                )
                self.assertEqual(r_v1.status_code, 200)
                self.assertEqual(r_v2.status_code, 200)
                self.assertEqual(r_wh.status_code, 200)
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 61)
                self.assertEqual(self.mem_db._store["payment_orders"]["order_conc_1"]["status"], "paid")

                # Missing or invalid webhook signature rejected cleanly (400), unknown order is a safe no-op (200 handled=False)
                r_no_wh_sig = await client.post("/api/payments/razorpay/webhook", content=wh_body)
                self.assertEqual(r_no_wh_sig.status_code, 400)
                unk_wh = json.dumps(
                    {"event": "payment.captured", "payload": {"payment": {"id": "pay_unk_1", "order_id": "order_missing_999"}}}
                ).encode()
                r_unk_wh = await client.post(
                    "/api/payments/razorpay/webhook",
                    headers={"X-Razorpay-Signature": self._sign_webhook(unk_wh)},
                    content=unk_wh,
                )
                self.assertEqual(r_unk_wh.status_code, 200)
                self.assertFalse(r_unk_wh.json()["handled"])

                # Foreign user attempting to replay user A's order gets 403 and 0 credits
                r_foreign = await client.post(
                    "/api/payments/razorpay/verify",
                    headers=self._auth(self.token_b),
                    json={
                        "plan_id": "plan_299",
                        "order_id": "order_conc_1",
                        "payment_id": payment_id,
                        "signature": sig,
                    },
                )
                self.assertEqual(r_foreign.status_code, 403)
                self.assertEqual(self.mem_db._store["wallets"][self.user_b["id"]]["balance"], 5)

    async def test_zero_balance_rejection_and_generation_failure_refund(self):
        """Downloading at balance 0 fails with 402; failed PDF generation refunds deducted credit."""
        self.mem_db._store["wallets"][self.user_b["id"]]["balance"] = 1
        transport = ASGITransport(app=server.app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. PDF generation failure refunds credit safely
            with patch.object(server, "generate_pdf_detailed", side_effect=RuntimeError("boom")):
                r_err = await client.post(
                    "/api/applications/download",
                    headers=self._auth(self.token_b),
                    json={
                        "template_id": "tpl_sync_test_en",
                        "language": "en",
                        "format": "pdf",
                        "values": {"applicant_name": "Bhavna"},
                    },
                )
            self.assertEqual(r_err.status_code, 500)
            self.assertEqual(self.mem_db._store["wallets"][self.user_b["id"]]["balance"], 1)

            # 2. Successful generation consumes last credit -> balance hits 0
            with patch.object(server, "generate_pdf_detailed", return_value=("JVBERi0xLjQK", {"engine": "test"})):
                r_ok = await client.post(
                    "/api/applications/download",
                    headers=self._auth(self.token_b),
                    json={
                        "template_id": "tpl_sync_test_en",
                        "language": "en",
                        "format": "pdf",
                        "values": {"applicant_name": "Bhavna"},
                    },
                )
                self.assertEqual(r_ok.status_code, 200)
                self.assertEqual(self.mem_db._store["wallets"][self.user_b["id"]]["balance"], 0)

                # 3. Next generation fails with 402
                r_empty = await client.post(
                    "/api/applications/download",
                    headers=self._auth(self.token_b),
                    json={
                        "template_id": "tpl_sync_test_en",
                        "language": "en",
                        "format": "pdf",
                        "values": {"applicant_name": "Bhavna"},
                    },
                )
                self.assertEqual(r_empty.status_code, 402)

    async def test_otp_password_auth_and_reset_regression(self):
        """OTP login, password login, and reset-password session revocation keep working cleanly."""
        mobile = "9825099887"
        transport = ASGITransport(app=server.app)
        with patch.object(server, "_DEV_OTP_ALLOWED", True):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                s = await client.post("/api/auth/send-otp", json={"mobile": mobile})
                self.assertEqual(s.status_code, 200, s.text)

                v = await client.post("/api/auth/verify-otp", json={"mobile": mobile, "otp": "123456"})
                self.assertEqual(v.status_code, 200, v.text)
                first_token = v.json()["token"]
                self.assertEqual(v.json()["user"]["wallet_balance"], 50)

                fp = await client.post("/api/auth/forgot-password", json={"mobile": mobile})
                self.assertEqual(fp.status_code, 200)

                new_pwd = "UpdatedPass#456"
                rp = await client.post(
                    "/api/auth/reset-password",
                    json={"mobile": mobile, "otp": "123456", "new_password": new_pwd},
                )
                self.assertEqual(rp.status_code, 200, rp.text)

                old_me = await client.get("/api/profile/me", headers=self._auth(first_token))
                self.assertEqual(old_me.status_code, 401)

                login_new = await client.post(
                    "/api/auth/login",
                    json={"identifier": mobile, "password": new_pwd},
                )
                self.assertEqual(login_new.status_code, 200, login_new.text)
                tok_new = login_new.json()["token"]
                uid_new = login_new.json()["user"]["id"]
                self.assertEqual(login_new.json()["user"]["wallet_balance"], 50)

                # Simulate auto-UUID wallet document (distinct from user_id) & buy + consume across web/Android
                async def fake_rzp_create2(amount_paise: int, receipt: str, currency: str = "INR", notes=None):
                    return {"id": "order_new_user_299", "amount": amount_paise, "currency": currency}

                with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
                     patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
                     patch.object(server, "_razorpay_create_order", side_effect=fake_rzp_create2), \
                     patch.object(server, "generate_pdf_detailed", return_value=("JVBERi0xLjQK", {"engine": "test"})):
                    co = await client.post(
                        "/api/payments/razorpay/create-order",
                        headers=self._auth(tok_new),
                        json={"plan_id": "plan_299"},
                    )
                    self.assertEqual(co.status_code, 200)
                    sig2 = self._sign_checkout("order_new_user_299", "pay_new_user_299")
                    ver = await client.post(
                        "/api/payments/razorpay/verify",
                        headers=self._auth(tok_new),
                        json={"plan_id": "plan_299", "order_id": "order_new_user_299", "payment_id": "pay_new_user_299", "signature": sig2},
                    )
                    self.assertEqual(ver.status_code, 200)
                    self.assertEqual(ver.json()["balance"], 101)
                    dl = await client.post(
                        "/api/applications/download",
                        headers=self._auth(tok_new),
                        json={"template_id": "tpl_sync_test_en", "language": "en", "format": "pdf", "values": {"applicant_name": "New User"}},
                    )
                    self.assertEqual(dl.status_code, 200)
                    w_final = await client.get("/api/wallet", headers=self._auth(tok_new))
                    self.assertEqual(w_final.json()["balance"], 100)
                    self.assertEqual(self.mem_db._store["users"][uid_new]["wallet_balance"], 101)

    async def test_crash_after_grant_reconciles_payment_order_idempotently(self):
        """If wallet+txn commit succeeds and server crashes before marking order paid, retry reconciles order with 0 extra credits."""
        order_id = "order_crash_rec_1"
        other_order_id = "order_unrelated_2"
        payment_id = "pay_crash_rec_1"
        sig = self._sign_checkout(order_id, payment_id)
        self.mem_db._store["payment_orders"] = {
            order_id: {
                "id": order_id,
                "user_id": self.user_a["id"],
                "plan_id": "plan_299",
                "amount": 29900,
                "currency": "INR",
                "status": "created",
            },
            other_order_id: {
                "id": other_order_id,
                "user_id": self.user_a["id"],
                "plan_id": "plan_299",
                "amount": 29900,
                "currency": "INR",
                "status": "created",
            },
        }

        # 1. Simulate crash right on payment_orders update AFTER wallets + transactions committed
        orig_collection = self.mem_db.collection
        crash_armed = True

        class _CrashingOrderCollection:
            def __init__(self, real_col):
                self._real = real_col

            def document(self, doc_id=None):
                real_doc = self._real.document(doc_id)

                class _CrashOnOrderWrite:
                    def __getattr__(self, item):
                        return getattr(real_doc, item)

                    async def set(self, data, merge=False):
                        nonlocal crash_armed
                        if crash_armed and doc_id == order_id and data.get("status") == "paid":
                            crash_armed = False
                            raise RuntimeError("Simulated mid-flight crash before payment_orders update")
                        return await real_doc.set(data, merge=merge)

                return _CrashOnOrderWrite()

            def __getattr__(self, item):
                return getattr(self._real, item)

        def failing_collection(name: str):
            col = orig_collection(name)
            return _CrashingOrderCollection(col) if name == "payment_orders" else col

        wh_body = json.dumps(
            {
                "event": "payment.captured",
                "payload": {"payment": {"id": payment_id, "order_id": order_id}},
            }
        ).encode()
        wh_sig = self._sign_webhook(wh_body)

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
             patch.object(server, "RAZORPAY_WEBHOOK_SECRET", "rzp_wh_sec_123"):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                with patch.object(self.mem_db, "collection", side_effect=failing_collection):
                    with self.assertRaises(RuntimeError):
                        await client.post(
                            "/api/payments/razorpay/verify",
                            headers=self._auth(self.token_a),
                            json={"plan_id": "plan_299", "order_id": order_id, "payment_id": payment_id, "signature": sig},
                        )

                # Post-crash state: wallet & txn committed (10 + 51 = 61), but order still "created"
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 61)
                self.assertIn(f"rp_{payment_id}", self.mem_db._store["transactions"])
                self.assertEqual(self.mem_db._store["payment_orders"][order_id]["status"], "created")

                # Simulate stale users.wallet_balance as well (crash before users mirror sync)
                self.mem_db._store["users"][self.user_a["id"]]["wallet_balance"] = 10

                # 2. Concurrent recovery across /verify, /verify-payment, and /webhook reconciles order once with 0 extra credits
                r_v1, r_v2, r_wh = await asyncio.gather(
                    client.post(
                        "/api/payments/razorpay/verify",
                        headers=self._auth(self.token_a),
                        json={"plan_id": "plan_299", "order_id": order_id, "payment_id": payment_id, "signature": sig},
                    ),
                    client.post(
                        "/api/verify-payment",
                        headers=self._auth(self.token_a),
                        json={"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": sig},
                    ),
                    client.post(
                        "/api/payments/razorpay/webhook",
                        headers={"X-Razorpay-Signature": wh_sig},
                        content=wh_body,
                    ),
                )
                self.assertEqual(r_v1.status_code, 200)
                self.assertEqual(r_v2.status_code, 200)
                self.assertEqual(r_wh.status_code, 200)
                self.assertTrue(r_v1.json()["already_processed"])
                self.assertEqual(r_v1.json()["balance"], 61)
                self.assertTrue(r_v2.json()["already_processed"])
                self.assertEqual(r_v2.json()["balance"], 61)
                self.assertTrue(r_wh.json()["already_processed"])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 61)
                self.assertEqual(self.mem_db._store["users"][self.user_a["id"]]["wallet_balance"], 61)
                self.assertEqual(self.mem_db._store["payment_orders"][order_id]["status"], "paid")
                self.assertEqual(self.mem_db._store["payment_orders"][order_id]["razorpay_payment_id"], payment_id)

                # 3. Attempting to use the same payment_id against a different order_id must NOT mark the unrelated order paid
                cross_sig = self._sign_checkout(other_order_id, payment_id)
                r_cross = await client.post(
                    "/api/payments/razorpay/verify",
                    headers=self._auth(self.token_a),
                    json={"plan_id": "plan_299", "order_id": other_order_id, "payment_id": payment_id, "signature": cross_sig},
                )
                self.assertEqual(r_cross.status_code, 200)
                self.assertTrue(r_cross.json()["already_processed"])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 61)
                self.assertEqual(self.mem_db._store["payment_orders"][other_order_id]["status"], "created")

    async def test_create_order_requires_auth_valid_plan_and_exact_amount(self):
        """POST /api/create-order & /create-order block unauth, removed plans, and ₹1 amount tampering."""
        created_calls = []

        async def fake_rzp_create(amount_paise: int, receipt: str, currency: str = "INR", notes=None):
            created_calls.append({"amount": amount_paise, "currency": currency, "receipt": receipt})
            return {"id": f"order_std_{len(created_calls)}", "amount": amount_paise, "currency": currency}

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
             patch.object(server, "_razorpay_create_order", side_effect=fake_rzp_create):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Unauthenticated order creation blocked on both routes
                for route in ("/api/create-order", "/create-order"):
                    r_unauth = await client.post(
                        route,
                        json={"amount": 29900, "currency": "INR", "plan_id": "plan_299"},
                    )
                    self.assertEqual(r_unauth.status_code, 401)

                # 2. Missing plan_id -> 400
                r_no_plan = await client.post(
                    "/api/create-order",
                    headers=self._auth(self.token_a),
                    json={"amount": 29900, "currency": "INR"},
                )
                self.assertEqual(r_no_plan.status_code, 400)

                # 3. Removed plan_999 -> 404
                r_removed = await client.post(
                    "/api/create-order",
                    headers=self._auth(self.token_a),
                    json={"amount": 99900, "currency": "INR", "plan_id": "plan_999"},
                )
                self.assertEqual(r_removed.status_code, 404)

                # 4. ₹1 (100 paise) tampering for plan_499 -> 400
                r_tamper = await client.post(
                    "/api/create-order",
                    headers=self._auth(self.token_a),
                    json={"amount": 100, "currency": "INR", "plan_id": "plan_499"},
                )
                self.assertEqual(r_tamper.status_code, 400)

                # 5. Non-INR currency -> 400
                r_usd = await client.post(
                    "/api/create-order",
                    headers=self._auth(self.token_a),
                    json={"amount": 29900, "currency": "USD", "plan_id": "plan_299"},
                )
                self.assertEqual(r_usd.status_code, 400)
                self.assertEqual(len(created_calls), 0)

                # 6. Valid authenticated create-order stores authoritative amount & user_id
                r_ok = await client.post(
                    "/api/create-order",
                    headers=self._auth(self.token_a),
                    json={"amount": 29900, "currency": "INR", "plan_id": "plan_299"},
                )
                self.assertEqual(r_ok.status_code, 200)
                oid = r_ok.json()["order_id"]
                stored = self.mem_db._store["payment_orders"][oid]
                self.assertEqual(stored["user_id"], self.user_a["id"])
                self.assertEqual(stored["amount_paise"], 29900)
                self.assertEqual(stored["plan_id"], "plan_299")

    async def test_tampered_order_amount_and_orphan_order_rejected(self):
        """Underpaid orders, orphaned userless orders, and underpaid webhooks grant 0 credits."""
        self.mem_db._store["payment_orders"] = {
            "order_underpaid_499": {
                "id": "order_underpaid_499",
                "user_id": self.user_a["id"],
                "plan_id": "plan_499",
                "amount": 100,
                "amount_paise": 100,
                "currency": "INR",
                "status": "created",
            },
            "order_orphan": {
                "id": "order_orphan",
                "user_id": None,
                "plan_id": "plan_299",
                "amount": 29900,
                "currency": "INR",
                "status": "created",
            },
        }
        sig_under = self._sign_checkout("order_underpaid_499", "pay_under_1")
        sig_orphan = self._sign_checkout("order_orphan", "pay_orphan_1")
        wh_under = json.dumps(
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_under_1",
                            "order_id": "order_underpaid_499",
                            "amount": 100,
                            "currency": "INR",
                            "status": "captured",
                        }
                    }
                },
            }
        ).encode()

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
             patch.object(server, "RAZORPAY_WEBHOOK_SECRET", "rzp_wh_sec_123"):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                r1 = await client.post(
                    "/api/payments/razorpay/verify",
                    headers=self._auth(self.token_a),
                    json={"plan_id": "plan_499", "order_id": "order_underpaid_499", "payment_id": "pay_under_1", "signature": sig_under},
                )
                r2 = await client.post(
                    "/api/verify-payment",
                    headers=self._auth(self.token_a),
                    json={"razorpay_order_id": "order_underpaid_499", "razorpay_payment_id": "pay_under_1", "razorpay_signature": sig_under},
                )
                r_orph = await client.post(
                    "/api/verify-payment",
                    headers=self._auth(self.token_a),
                    json={"razorpay_order_id": "order_orphan", "razorpay_payment_id": "pay_orphan_1", "razorpay_signature": sig_orphan},
                )
                r_wh = await client.post(
                    "/api/payments/razorpay/webhook",
                    headers={"X-Razorpay-Signature": self._sign_webhook(wh_under)},
                    content=wh_under,
                )
                self.assertEqual(r1.status_code, 400)
                self.assertEqual(r2.status_code, 400)
                self.assertEqual(r_orph.status_code, 403)
                self.assertEqual(r_wh.status_code, 200)
                self.assertFalse(r_wh.json()["handled"])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 10)

    async def test_nested_webhook_payload_and_second_payment_on_same_order_blocked(self):
        """Supports live payload.payment.entity webhooks and blocks a second payment_id on the same order."""
        self.mem_db._store["payment_orders"] = {
            "order_nested_1": {
                "id": "order_nested_1",
                "user_id": self.user_a["id"],
                "plan_id": "single",
                "amount": 900,
                "amount_paise": 900,
                "currency": "INR",
                "status": "created",
            },
            "order_race_299": {
                "id": "order_race_299",
                "user_id": self.user_a["id"],
                "plan_id": "plan_299",
                "amount": 29900,
                "amount_paise": 29900,
                "currency": "INR",
                "status": "created",
            },
        }
        nested_wh = json.dumps(
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_nested_1",
                            "order_id": "order_nested_1",
                            "amount": 900,
                            "currency": "INR",
                            "status": "captured",
                        }
                    }
                },
            }
        ).encode()
        second_wh = json.dumps(
            {
                "event": "payment.captured",
                "payload": {
                    "payment": {
                        "entity": {
                            "id": "pay_nested_2",
                            "order_id": "order_nested_1",
                            "amount": 900,
                            "currency": "INR",
                            "status": "captured",
                        }
                    }
                },
            }
        ).encode()
        sig_second = self._sign_checkout("order_nested_1", "pay_nested_2")
        sig_race_a = self._sign_checkout("order_race_299", "pay_race_a")
        sig_race_b = self._sign_checkout("order_race_299", "pay_race_b")

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_key_123"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_sec_123"), \
             patch.object(server, "RAZORPAY_WEBHOOK_SECRET", "rzp_wh_sec_123"):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Nested Razorpay webhook settles single pack (+1 credit -> 11)
                r_wh1 = await client.post(
                    "/api/payments/razorpay/webhook",
                    headers={"X-Razorpay-Signature": self._sign_webhook(nested_wh)},
                    content=nested_wh,
                )
                self.assertEqual(r_wh1.status_code, 200)
                self.assertTrue(r_wh1.json()["handled"])
                self.assertEqual(r_wh1.json()["balance"], 11)

                # 2. Second distinct payment_id on the already-settled order is rejected everywhere
                r_v_dup = await client.post(
                    "/api/payments/razorpay/verify",
                    headers=self._auth(self.token_a),
                    json={"plan_id": "single", "order_id": "order_nested_1", "payment_id": "pay_nested_2", "signature": sig_second},
                )
                r_vp_dup = await client.post(
                    "/api/verify-payment",
                    headers=self._auth(self.token_a),
                    json={"razorpay_order_id": "order_nested_1", "razorpay_payment_id": "pay_nested_2", "razorpay_signature": sig_second},
                )
                r_wh2 = await client.post(
                    "/api/payments/razorpay/webhook",
                    headers={"X-Razorpay-Signature": self._sign_webhook(second_wh)},
                    content=second_wh,
                )
                self.assertEqual(r_v_dup.status_code, 409)
                self.assertEqual(r_vp_dup.status_code, 409)
                self.assertEqual(r_wh2.status_code, 200)
                self.assertFalse(r_wh2.json()["handled"])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 11)

                # 3. Concurrent two distinct payment_ids racing on the same order credit AT MOST ONCE (+51 -> 62)
                ra, rb = await asyncio.gather(
                    client.post(
                        "/api/payments/razorpay/verify",
                        headers=self._auth(self.token_a),
                        json={"plan_id": "plan_299", "order_id": "order_race_299", "payment_id": "pay_race_a", "signature": sig_race_a},
                    ),
                    client.post(
                        "/api/verify-payment",
                        headers=self._auth(self.token_a),
                        json={"razorpay_order_id": "order_race_299", "razorpay_payment_id": "pay_race_b", "razorpay_signature": sig_race_b},
                    ),
                )
                statuses = sorted([ra.status_code, rb.status_code])
                self.assertEqual(statuses, [200, 409])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 62)


if __name__ == "__main__":
    unittest.main()
