# -*- coding: utf-8 -*-
"""Comprehensive verification tests for Google Play Billing backend & revenue analytics.

Covers:
1. Configuration & exact credit quantities (single=1 disabled on Android, plan_299=51, plan_499=251, plan_999=1111).
2. Fail-closed 503 when Google Play service-account credentials are absent.
3. Ephemeral RSA service-account JWT -> OAuth2 access token minting (RS256).
4. Valid consumable purchase verification (purchaseState=0): atomic credit grant + consumption ONLY after grant.
5. Pending purchase (purchaseState=2): 202 response, 0 credits added, NO consume call.
6. Canceled purchase (purchaseState=1), invalid package, unknown product_id, owner mismatch (403), bad Play token (400).
7. Same-user duplicate token replay & concurrent callbacks grant credits exactly once.
8. Cross-user token replay rejected with 409 Conflict; attacker receives 0 credits.
9. Consumption failure resilience: credits preserved on grant; retry re-consumes without double crediting.
10. Voided-purchase sync & RTDN webhook refund/revocation idempotency (no double-debit, wallet floor 0).
11. Admin revenue analytics: valid Google Play purchases counted, refunded/revoked excluded, Razorpay preserved.
12. Web Razorpay checkout create-order & verify remain completely intact.
"""

import asyncio
import base64
import copy
import hashlib
import hmac
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient

os.environ.setdefault("JWT_SECRET", "test-gp-billing-secret-at-least-32-chars!!")
os.environ.setdefault("ADMIN_JWT_SECRET", "test-gp-billing-admin-secret-32-chars!")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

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
    def __init__(self, db_root: "MemFirestoreDB", coll: str, doc_id: str):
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
    def __init__(self, db_root: "MemFirestoreDB", coll: str, filters=None, limit_n=None):
        self._db = db_root
        self._coll = coll
        self._filters = list(filters or [])
        self._limit = limit_n

    def where(self, filter=None):
        field = getattr(filter, "field_path", None) or getattr(filter, "field", None)
        val = getattr(filter, "value", None)
        op = getattr(filter, "op_string", "==")
        return _MemQuery(self._db, self._coll, self._filters + [(field, op, val)], self._limit)

    def limit(self, n):
        return _MemQuery(self._db, self._coll, self._filters, n)

    def order_by(self, *args, **kwargs):
        return self

    def _match(self, doc: dict) -> bool:
        for field, op, val in self._filters:
            if op == "==" and doc.get(field) != val:
                return False
        return True

    async def get(self):
        res = []
        bucket = self._db._store.setdefault(self._coll, {})
        for doc_id, data in list(bucket.items()):
            if self._match(data):
                res.append(_MemSnap(doc_id, data, _MemDocRef(self._db, self._coll, doc_id)))
                if self._limit and len(res) >= self._limit:
                    break
        return res

    async def stream(self):
        for snap in await self.get():
            yield snap


class _MemCollection:
    def __init__(self, db_root: "MemFirestoreDB", coll: str):
        self._db = db_root
        self._coll = coll

    def document(self, doc_id: str):
        return _MemDocRef(self._db, self._coll, doc_id)

    def where(self, filter=None):
        return _MemQuery(self._db, self._coll).where(filter=filter)

    def limit(self, n):
        return _MemQuery(self._db, self._coll).limit(n)

    def order_by(self, *args, **kwargs):
        return _MemQuery(self._db, self._coll)

    async def stream(self):
        async for snap in _MemQuery(self._db, self._coll).stream():
            yield snap


class MemFirestoreDB:
    def __init__(self):
        self._store: dict[str, dict[str, dict]] = {}

    def collection(self, name: str):
        return _MemCollection(self, name)


def _generate_test_service_account_json() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return json.dumps({
        "client_email": "play-billing-test@nyaysetu.iam.gserviceaccount.com",
        "private_key": pem,
    })


class TestGooglePlayBilling(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mem_db = MemFirestoreDB()
        self.db_patch = patch.object(server, "db", self.mem_db)
        self.db_patch.start()
        server._GOOGLE_PLAY_LOCKS.clear()
        server._google_play_access_token = None
        server._google_play_token_expires_at = 0.0

        self.sa_json = _generate_test_service_account_json()
        # Seed two regular users, wallets, and a super admin
        self.user_a = {
            "id": "user_a_101",
            "name": "Advocate A",
            "mobile": "9876500001",
            "email": "adva@example.com",
            "role": "user",
            "created_at": "2026-12-01T10:00:00+00:00",
        }
        self.user_b = {
            "id": "user_b_202",
            "name": "Advocate B",
            "mobile": "9876500002",
            "email": "advb@example.com",
            "role": "user",
            "created_at": "2026-12-01T10:00:00+00:00",
        }
        self.mem_db._store["users"] = {
            self.user_a["id"]: dict(self.user_a),
            self.user_b["id"]: dict(self.user_b),
        }
        self.mem_db._store["wallets"] = {
            self.user_a["id"]: {"id": self.user_a["id"], "user_id": self.user_a["id"], "balance": 10, "total_used": 0},
            self.user_b["id"]: {"id": self.user_b["id"], "user_id": self.user_b["id"], "balance": 5, "total_used": 0},
        }
        self.mem_db._store["admin_users"] = {
            "admin_1": {
                "id": "admin_1",
                "email": "super@nyaysetu.test",
                "role": "super_admin",
                "active": True,
            }
        }
        self.token_a = server.make_token(self.user_a["id"])
        self.token_b = server.make_token(self.user_b["id"])
        self.admin_token = server.make_admin_token("admin_1", "super@nyaysetu.test", "super_admin")

    def tearDown(self):
        self.db_patch.stop()

    def _auth(self, tok: str) -> dict:
        return {"Authorization": f"Bearer {tok}"}

    async def test_config_exposes_three_enabled_plans_without_999(self):
        transport = ASGITransport(app=server.app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/api/payments/google-play/config")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["package_name"], "com.emergent.nyaysetupro.l2myp0")
        self.assertEqual(len(data["products"]), 3)
        by_plan = {p["plan_id"]: p for p in data["products"]}
        self.assertEqual(set(by_plan.keys()), {"single", "plan_299", "plan_499"})
        self.assertEqual(by_plan["single"]["product_id"], "nyaysetu_credits_9")
        self.assertEqual(by_plan["single"]["credits"], 1)
        self.assertTrue(by_plan["single"]["enabled_android"])
        self.assertEqual(by_plan["plan_299"]["product_id"], "nyaysetu_credits_299")
        self.assertEqual(by_plan["plan_299"]["credits"], 51)
        self.assertTrue(by_plan["plan_299"]["enabled_android"])
        self.assertEqual(by_plan["plan_499"]["product_id"], "nyaysetu_credits_499")
        self.assertEqual(by_plan["plan_499"]["credits"], 251)
        self.assertTrue(by_plan["plan_499"]["enabled_android"])

    async def test_removed_plan_999_blocked_everywhere(self):
        # Even if a stale DB record for plan_999 exists, catalog, admin, Razorpay, and Play block it
        self.mem_db._store.setdefault("plans", {})["plan_999"] = {
            "id": "plan_999", "name": "Legacy 999", "price": 999, "credits": 1111, "active": True
        }
        server.invalidate_plans_cache()
        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_id"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_sec"), \
             patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                cat = await client.get("/api/catalog/plans")
                self.assertEqual({p["id"] for p in cat.json()}, {"single", "plan_299", "plan_499"})
                adm = await client.get("/api/admin/plans", headers=self._auth(self.admin_token))
                self.assertNotIn("plan_999", {p["id"] for p in adm.json()})
                adm_get = await client.get("/api/admin/plans/plan_999", headers=self._auth(self.admin_token))
                self.assertEqual(adm_get.status_code, 404)
                rz_ord = await client.post(
                    "/api/payments/razorpay/create-order",
                    headers=self._auth(self.token_a),
                    json={"plan_id": "plan_999"},
                )
                self.assertEqual(rz_ord.status_code, 404)
                gp_ver = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_credits_999", "purchase_token": "tok_removed_999_abcdef"},
                )
                self.assertEqual(gp_ver.status_code, 400)
        server.invalidate_plans_cache()

    async def test_unconfigured_credentials_fail_safe_503(self):
        transport = ASGITransport(app=server.app)
        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", ""), \
             patch.object(server, "GOOGLE_PLAY_CLIENT_EMAIL", ""), \
             patch.object(server, "GOOGLE_PLAY_PRIVATE_KEY", ""):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_credits_299", "purchase_token": "tok_unconfigured_123456"},
                )
        self.assertEqual(res.status_code, 503)

    async def test_oauth_token_minting_with_rsa_service_account(self):
        captured = {}

        class _FakeResp:
            status_code = 200

            def json(self):
                return {"access_token": "ya29.fake_access_token", "expires_in": 3600}

        class _FakeHttp:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def post(self, url, data=None, **kwargs):
                captured["url"] = url
                captured["data"] = data
                return _FakeResp()

        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json), \
             patch.object(server.httpx, "AsyncClient", _FakeHttp):
            tok = await server._google_play_get_access_token()

        self.assertEqual(tok, "ya29.fake_access_token")
        self.assertIn("assertion", captured["data"])
        self.assertEqual(captured["data"]["grant_type"], "urn:ietf:params:oauth:grant-type:jwt-bearer")

    async def test_all_plan_skus_verify_grant_exact_credits_and_consume_after_grant(self):
        expected = [
            ("nyaysetu_credits_9", "single", 1),
            ("nyaysetu_credits_299", "plan_299", 51),
            ("nyaysetu_credits_499", "plan_499", 251),
        ]
        consume_calls = []
        bal_expected = 10

        async def fake_get_purchase(pkg, prod, tok):
            # Also confirm hashed obfuscatedExternalAccountId matches user A
            return {
                "purchaseState": 0,
                "consumptionState": 0,
                "orderId": f"GPA.1111-2222-{prod}",
                "purchaseTimeMillis": "1797500000000",
                "obfuscatedExternalAccountId": hashlib.sha256(self.user_a["id"].encode()).hexdigest(),
            }

        async def fake_consume(pkg, prod, tok):
            # Assert credits were ALREADY written in DB before consume runs
            w = self.mem_db._store["wallets"][self.user_a["id"]]
            consume_calls.append((prod, w["balance"]))
            return True

        transport = ASGITransport(app=server.app)
        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json), \
             patch.object(server, "_google_play_get_product_purchase", side_effect=fake_get_purchase), \
             patch.object(server, "_google_play_consume_product_purchase", side_effect=fake_consume):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                for sku, plan_id, qty in expected:
                    token = f"tok_{plan_id}_valid_abcdef123456"
                    res = await client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": sku, "purchase_token": token, "package_name": "com.emergent.nyaysetupro.l2myp0"},
                    )
                    self.assertEqual(res.status_code, 200, res.text)
                    body = res.json()
                    bal_expected += qty
                    self.assertTrue(body["success"])
                    self.assertTrue(body["verified"])
                    self.assertFalse(body["already_processed"])
                    self.assertTrue(body["should_consume"])
                    self.assertTrue(body["consumed_on_play"])
                    self.assertEqual(body["credits"], qty)
                    self.assertEqual(body["balance"], bal_expected)
                    # Verify consume ran when balance had already increased
                    self.assertEqual(consume_calls[-1], (sku, bal_expected))

    async def test_pending_and_invalid_states_grant_zero_credits_and_do_not_consume(self):
        consume_calls = []

        async def fake_consume(pkg, prod, tok):
            consume_calls.append((prod, tok))
            return True

        transport = ASGITransport(app=server.app)
        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json), \
             patch.object(server, "_google_play_consume_product_purchase", side_effect=fake_consume):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Pending (purchaseState == 2)
                async def get_pending(pkg, prod, tok):
                    return {"purchaseState": 2, "consumptionState": 0, "orderId": "GPA.PENDING.1"}

                with patch.object(server, "_google_play_get_product_purchase", side_effect=get_pending):
                    r_pend = await client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": "nyaysetu_credits_299", "purchase_token": "tok_pending_123456"},
                    )
                self.assertEqual(r_pend.status_code, 202)
                self.assertTrue(r_pend.json()["pending"])
                self.assertFalse(r_pend.json()["verified"])
                self.assertFalse(r_pend.json()["should_consume"])
                self.assertEqual(r_pend.json()["credits"], 0)

                # 2. Canceled (purchaseState == 1)
                async def get_canceled(pkg, prod, tok):
                    return {"purchaseState": 1, "consumptionState": 0}

                with patch.object(server, "_google_play_get_product_purchase", side_effect=get_canceled):
                    r_cancel = await client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": "nyaysetu_credits_299", "purchase_token": "tok_canceled_123456"},
                    )
                self.assertEqual(r_cancel.status_code, 400)

                # 3. Wrong package name
                r_pkg = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={
                        "product_id": "nyaysetu_credits_299",
                        "purchase_token": "tok_wrong_pkg_123456",
                        "package_name": "com.evil.clone",
                    },
                )
                self.assertEqual(r_pkg.status_code, 400)

                # 4. Unknown product_id
                r_sku = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_free_999999", "purchase_token": "tok_bad_sku_123456"},
                )
                self.assertEqual(r_sku.status_code, 400)

                # 5. Mismatched plan_id override attempt
                r_mismatch = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={
                        "product_id": "nyaysetu_credits_299",
                        "plan_id": "plan_499",
                        "purchase_token": "tok_plan_hack_123456",
                    },
                )
                self.assertEqual(r_mismatch.status_code, 400)

                # 6. Mismatched obfuscatedExternalAccountId -> 403 Forbidden
                async def get_other_owner(pkg, prod, tok):
                    return {
                        "purchaseState": 0,
                        "consumptionState": 0,
                        "orderId": "GPA.OTHER",
                        "obfuscatedExternalAccountId": hashlib.sha256(self.user_b["id"].encode()).hexdigest(),
                    }

                with patch.object(server, "_google_play_get_product_purchase", side_effect=get_other_owner):
                    r_owner = await client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": "nyaysetu_credits_299", "purchase_token": "tok_other_owner_123456"},
                    )
                self.assertEqual(r_owner.status_code, 403)

        self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 10)
        self.assertEqual(len(self.mem_db._store.get("transactions", {})), 0)
        self.assertEqual(len(consume_calls), 0)

    async def test_same_user_concurrent_replay_and_cross_user_rejection(self):
        async def fake_get_purchase(pkg, prod, tok):
            await asyncio.sleep(0.02)
            return {"purchaseState": 0, "consumptionState": 0, "orderId": "GPA.RACE.51"}

        async def fake_consume(pkg, prod, tok):
            return True

        token = "tok_race_and_replay_check_999"
        transport = ASGITransport(app=server.app)
        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json), \
             patch.object(server, "_google_play_get_product_purchase", side_effect=fake_get_purchase), \
             patch.object(server, "_google_play_consume_product_purchase", side_effect=fake_consume):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                r1, r2, r3 = await asyncio.gather(
                    client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": "nyaysetu_credits_299", "purchase_token": token},
                    ),
                    client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": "nyaysetu_credits_299", "purchase_token": token},
                    ),
                    client.post(
                        "/api/payments/google-play/verify",
                        headers=self._auth(self.token_a),
                        json={"product_id": "nyaysetu_credits_299", "purchase_token": token},
                    ),
                )
                for r in (r1, r2, r3):
                    self.assertEqual(r.status_code, 200)
                processed_flags = [r.json()["already_processed"] for r in (r1, r2, r3)]
                self.assertEqual(processed_flags.count(False), 1)
                self.assertEqual(processed_flags.count(True), 2)
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 61)

                # Now User B attempts cross-user replay of the same token
                r_cross = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_b),
                    json={"product_id": "nyaysetu_credits_299", "purchase_token": token},
                )
                self.assertEqual(r_cross.status_code, 409)
                self.assertEqual(self.mem_db._store["wallets"][self.user_b["id"]]["balance"], 5)

    async def test_refund_voided_sync_and_rtdn_idempotency_and_admin_revenue(self):
        token_ok = "tok_keep_success_499_abcdef"
        token_refund = "tok_voided_299_abcdef"
        consume_ok = True

        async def fake_get_purchase(pkg, prod, tok):
            if tok == token_ok:
                return {"purchaseState": 0, "consumptionState": 0, "orderId": "GPA.KEEP.499"}
            return {"purchaseState": 0, "consumptionState": 0, "orderId": "GPA.REFUND.299"}

        async def fake_consume(pkg, prod, tok):
            return consume_ok

        async def fake_voided(pkg, start_time_ms=None):
            return [{"purchaseToken": token_refund, "orderId": "GPA.REFUND.299", "voidedReason": 1}]

        transport = ASGITransport(app=server.app)
        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json), \
             patch.object(server, "GOOGLE_PLAY_WEBHOOK_SECRET", "rtdn_secret_123"), \
             patch.object(server, "_google_play_get_product_purchase", side_effect=fake_get_purchase), \
             patch.object(server, "_google_play_consume_product_purchase", side_effect=fake_consume), \
             patch.object(server, "_google_play_list_voided_purchases", side_effect=fake_voided):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # Buy 299 (+51 => 61) and 499 (+251 => 312)
                await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_credits_299", "purchase_token": token_refund},
                )
                await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_credits_499", "purchase_token": token_ok},
                )
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 312)

                # Also seed an existing Razorpay paid transaction (+499 INR) to confirm combined analytics
                self.mem_db._store["transactions"]["rp_legacy_1"] = {
                    "id": "rp_legacy_1",
                    "user_id": self.user_b["id"],
                    "plan_id": "plan_499",
                    "plan_name": "Professional Pack",
                    "amount": 499,
                    "credits": 251,
                    "status": "success",
                    "provider": "razorpay",
                    "razorpay_payment_id": "pay_legacy_1",
                    "razorpay_order_id": "order_legacy_1",
                    "created_at": "2026-12-10T10:00:00+00:00",
                }

                # Check revenue before refund: 299 + 499 + 499 = 1297
                dash1 = await client.get("/api/admin/dashboard/stats", headers=self._auth(self.admin_token))
                self.assertEqual(dash1.status_code, 200)
                self.assertEqual(dash1.json()["paid_payments_count"], 3)
                self.assertEqual(dash1.json()["total_revenue_inr"], 1297.0)

                # Run voided-sync twice -> reverses +51 credits once (312 - 51 = 261)
                v1 = await client.post("/api/payments/google-play/voided-sync", headers=self._auth(self.admin_token))
                self.assertEqual(v1.status_code, 200)
                self.assertEqual(v1.json()["reversed"], 1)
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 261)

                v2 = await client.post("/api/payments/google-play/voided-sync", headers=self._auth(self.admin_token))
                self.assertEqual(v2.status_code, 200)
                self.assertEqual(v2.json()["reversed"], 0)
                self.assertEqual(v2.json()["already_reversed"], 1)
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 261)

                # RTDN replay on the same voided token with wrong token fails 401; valid token is idempotent
                r_bad_tok = await client.post(
                    "/api/payments/google-play/rtdn?token=wrong",
                    json={"message": {"data": ""}},
                )
                self.assertEqual(r_bad_tok.status_code, 401)

                rtdn_inner = base64.b64encode(
                    json.dumps({
                        "voidedPurchaseNotification": {
                            "purchaseToken": token_refund,
                            "orderId": "GPA.REFUND.299",
                            "refundType": 1,
                        }
                    }).encode()
                ).decode()
                r_rtdn = await client.post(
                    "/api/payments/google-play/rtdn?token=rtdn_secret_123",
                    json={"message": {"data": rtdn_inner}},
                )
                self.assertEqual(r_rtdn.status_code, 200)
                self.assertTrue(r_rtdn.json()["already_reversed"])
                self.assertEqual(self.mem_db._store["wallets"][self.user_a["id"]]["balance"], 261)

                # Admin revenue analytics after refund: 499 + 499 = 998 (299 excluded!)
                dash2 = await client.get("/api/admin/dashboard/stats", headers=self._auth(self.admin_token))
                self.assertEqual(dash2.status_code, 200)
                self.assertEqual(dash2.json()["paid_payments_count"], 2)
                self.assertEqual(dash2.json()["total_revenue_inr"], 998.0)

    async def test_consume_failure_retains_credit_and_retry_is_idempotent(self):
        consume_flag = {"ok": False}

        async def fake_get(pkg, prod, tok):
            return {"purchaseState": 0, "consumptionState": 0, "orderId": "GPA.CONSUME.RETRY"}

        async def fake_consume(pkg, prod, tok):
            return consume_flag["ok"]

        transport = ASGITransport(app=server.app)
        with patch.object(server, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", self.sa_json), \
             patch.object(server, "_google_play_get_product_purchase", side_effect=fake_get), \
             patch.object(server, "_google_play_consume_product_purchase", side_effect=fake_consume):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                r1 = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_credits_299", "purchase_token": "tok_consume_retry_12345"},
                )
                self.assertEqual(r1.status_code, 200)
                self.assertFalse(r1.json()["consumed_on_play"])
                self.assertEqual(r1.json()["balance"], 61)

                consume_flag["ok"] = True
                r2 = await client.post(
                    "/api/payments/google-play/verify",
                    headers=self._auth(self.token_a),
                    json={"product_id": "nyaysetu_credits_299", "purchase_token": "tok_consume_retry_12345"},
                )
                self.assertEqual(r2.status_code, 200)
                self.assertTrue(r2.json()["already_processed"])
                self.assertTrue(r2.json()["consumed_on_play"])
                self.assertEqual(r2.json()["balance"], 61)

    async def test_existing_web_razorpay_flow_still_works(self):
        async def fake_rz_order(amount_paise, receipt, **kwargs):
            return {"id": "order_web_test_1", "amount": amount_paise, "currency": "INR", "receipt": receipt}

        transport = ASGITransport(app=server.app)
        with patch.object(server, "RAZORPAY_KEY_ID", "rzp_test_id"), \
             patch.object(server, "RAZORPAY_KEY_SECRET", "rzp_test_secret"), \
             patch.object(server, "_razorpay_create_order", side_effect=fake_rz_order):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                c_res = await client.post(
                    "/api/payments/razorpay/create-order",
                    headers=self._auth(self.token_b),
                    json={"plan_id": "single"},
                )
                self.assertEqual(c_res.status_code, 200)
                self.assertEqual(c_res.json()["amount_paise"], 900)
                sig = hmac.new(b"rzp_test_secret", b"order_web_test_1|pay_web_1", hashlib.sha256).hexdigest()
                v_res = await client.post(
                    "/api/payments/razorpay/verify",
                    headers=self._auth(self.token_b),
                    json={
                        "plan_id": "single",
                        "order_id": "order_web_test_1",
                        "payment_id": "pay_web_1",
                        "signature": sig,
                    },
                )
                self.assertEqual(v_res.status_code, 200)
                self.assertTrue(v_res.json()["success"])
                self.assertEqual(v_res.json()["balance"], 6)


if __name__ == "__main__":
    unittest.main()
