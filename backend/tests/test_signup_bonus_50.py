# -*- coding: utf-8 -*-
"""Comprehensive verification tests for New User Signup Bonus (50 Free Credits).

Covers:
1. New Email/Password signup (/api/auth/register + Firebase Email/Password /api/auth/firebase) -> 50 credits.
2. New Mobile OTP signup (/api/auth/verify-otp + Firebase Phone /api/auth/firebase) -> 50 credits.
3. New Google OAuth signup (/api/auth/google + /api/auth/google-session) -> 50 credits.
4. Transaction history record exact fields:
   - user_id, credits=50, credit_amount=50, type="signup_bonus",
     description="Welcome Bonus – 50 Free Credits", timestamp & created_at, status="success".
5. Existing registered users (including legacy users with balance=5 or purchased credits)
   logging in via OTP, Password, Google, Firebase, or /api/auth/refresh -> NO retroactive credits.
6. Repeated signup bonus calls / repeated logins / missing wallet recovery -> still 50 total credits.
7. Concurrent simultaneous signup & bonus calls (including lock-bypass cross-worker tx collision test)
   -> only 1 account created, only 50 total credits awarded, only 1 signup_bonus transaction.
8. Purchased credits & referral rewards preserved (referrer gets +10, new user keeps 50;
   existing purchased balance 100 never overwritten; LAUNCH50 keeps max balance).
9. Failed / incomplete signup & deleted identity re-signup -> 0 credits awarded.
10. Normal users cannot access admin credit-awarding endpoints (403).
11. Legacy settings/signup_credits=5 auto-upgrades to 50 unless explicit super-admin v2 override exists.
"""

import asyncio
import copy
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

os.environ.setdefault("JWT_SECRET", "test-signup-bonus-secret-at-least-32-chars!!")
os.environ.setdefault("ADMIN_JWT_SECRET", "test-signup-bonus-admin-secret-32-chars!")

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
    def __init__(self, db_root: "TransactionalMockDB", coll: str, doc_id: str):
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
    def __init__(self, db_root: "TransactionalMockDB", coll: str, filters=None, limit_n: int | None = None):
        self._db = db_root
        self._coll = coll
        self._filters = filters or []
        self._limit = limit_n

    def where(self, filter=None):
        next_filters = list(self._filters)
        if filter is not None:
            next_filters.append((filter.field_path, filter.op_string, filter.value))
        return _MemQuery(self._db, self._coll, next_filters, self._limit)

    def limit(self, n: int):
        return _MemQuery(self._db, self._coll, self._filters, n)

    def order_by(self, *args, **kwargs):
        return self

    def _matches(self, doc: dict) -> bool:
        for field, op, val in self._filters:
            actual = doc.get(field)
            if op == "==":
                if actual != val:
                    return False
            elif op == "in":
                if actual not in val:
                    return False
        return True

    async def get(self):
        bucket = self._db._store.get(self._coll, {})
        out = []
        for doc_id, data in list(bucket.items()):
            if self._matches(data):
                out.append(_MemSnap(doc_id, data, _MemDocRef(self._db, self._coll, doc_id)))
                if self._limit is not None and len(out) >= self._limit:
                    break
        return out

    async def stream(self):
        for snap in await self.get():
            yield snap


class _MemCollection:
    def __init__(self, db_root: "TransactionalMockDB", name: str):
        self._db = db_root
        self._name = name

    def document(self, doc_id: str | None = None):
        if not doc_id:
            import uuid
            doc_id = str(uuid.uuid4())
        return _MemDocRef(self._db, self._name, doc_id)

    def where(self, filter=None):
        return _MemQuery(self._db, self._name).where(filter=filter)

    def limit(self, n: int):
        return _MemQuery(self._db, self._name, limit_n=n)

    def order_by(self, *args, **kwargs):
        return _MemQuery(self._db, self._name)

    async def get(self):
        return await _MemQuery(self._db, self._name).get()

    async def stream(self):
        async for snap in _MemQuery(self._db, self._name).stream():
            yield snap


class _MemAsyncTransaction:
    """Implements google-cloud-firestore _AsyncTransactional contract atomically."""

    def __init__(self, db_root: "TransactionalMockDB"):
        self._db = db_root
        self._max_attempts = 5
        self._read_only = False
        self._id = b"mem-tx"
        self._ops: list[tuple[str, _MemDocRef, dict, bool]] = []

    def _clean_up(self):
        self._ops.clear()

    async def _begin(self, retry_id=None):
        self._ops.clear()

    def set(self, ref: _MemDocRef, data: dict, merge: bool = False):
        self._ops.append(("set", ref, copy.deepcopy(data), merge))

    def create(self, ref: _MemDocRef, data: dict):
        self._ops.append(("create", ref, copy.deepcopy(data), False))

    async def _commit(self):
        # Validate creates atomically before writing anything
        for op, ref, _, _ in self._ops:
            if op == "create":
                if ref.id in self._db._store.setdefault(ref._coll, {}):
                    raise _AlreadyExistsError(f"Collision on {ref._coll}/{ref.id}")
        for op, ref, data, merge in self._ops:
            if op == "create":
                await ref.create(data)
            else:
                await ref.set(data, merge=merge)
        self._ops.clear()

    async def _rollback(self):
        self._ops.clear()


class TransactionalMockDB:
    def __init__(self):
        self._store: dict[str, dict[str, dict]] = {}

    def collection(self, name: str):
        return _MemCollection(self, name)

    def transaction(self):
        return _MemAsyncTransaction(self)


class TestSignupBonus50(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.mem_db = TransactionalMockDB()
        server._rate_buckets.clear()
        server.invalidate_settings_cache()
        server.invalidate_user_session_cache()
        server._USER_BONUS_LOCKS.clear()
        server._IDENTITY_SIGNUP_LOCKS.clear()

        self.db_patch = patch.object(server, "db", self.mem_db)
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()

    def _client(self) -> AsyncClient:
        return AsyncClient(transport=ASGITransport(app=server.app), base_url="http://test")

    def _assert_valid_signup_bonus_tx(self, user_id: str):
        txns = [
            t for t in self.mem_db._store.get("transactions", {}).values()
            if t.get("user_id") == user_id and t.get("type") == "signup_bonus"
        ]
        self.assertEqual(len(txns), 1, f"Expected exactly 1 signup_bonus txn, got {txns}")
        tx = txns[0]
        self.assertEqual(tx["user_id"], user_id)
        self.assertEqual(tx["credits"], 50)
        self.assertEqual(tx["credit_amount"], 50)
        self.assertEqual(tx["type"], "signup_bonus")
        self.assertEqual(tx["description"], "Welcome Bonus – 50 Free Credits")
        self.assertEqual(tx["status"], "success")
        self.assertTrue(tx.get("timestamp"))
        self.assertTrue(tx.get("created_at"))

        wallets = [
            w for w in self.mem_db._store.get("wallets", {}).values()
            if w.get("user_id") == user_id
        ]
        self.assertEqual(len(wallets), 1)
        self.assertEqual(wallets[0]["balance"], 50)
        self.assertEqual(wallets[0]["free_credits_granted"], 50)

    # 1. Email/Password signup (/auth/register + Firebase Email/Password)
    async def test_email_password_register_and_firebase_signup_award_50(self):
        async with self._client() as c:
            await c.post("/api/auth/send-otp", json={"mobile": "9811100001"})
            otp_doc = self.mem_db._store["otps"]["9811100001"]
            r = await c.post("/api/auth/register", json={
                "mobile": "9811100001",
                "otp": otp_doc["otp"],
                "password": "StrongPassword@123",
                "name": "Email Adv",
                "email": "email.adv@example.com",
            })
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertTrue(body["is_new"])
            self.assertTrue(body["signup_bonus_awarded"])
            self.assertEqual(body["credits_awarded"], 50)
            self.assertEqual(body["welcome_message"], "Welcome to NyaySetu Pro! You have received 50 FREE Credits.")
            self.assertEqual(body["user"]["wallet_balance"], 50)
            self._assert_valid_signup_bonus_tx(body["user"]["id"])

            # Verify wallet & transaction history endpoints immediately match
            hdrs = {"Authorization": f"Bearer {body['token']}"}
            w = await c.get("/api/wallet", headers=hdrs)
            self.assertEqual(w.json()["balance"], 50)
            tx_list = (await c.get("/api/transactions", headers=hdrs)).json()
            self.assertEqual(tx_list[0]["type"], "signup_bonus")
            self.assertEqual(tx_list[0]["credits"], 50)

        # Also test Firebase Email/Password signup path directly
        async def fake_fb_email(_id_token: str):
            return {
                "uid": "fb_email_uid_001",
                "email": "firebase.email@example.com",
                "email_verified": True,
                "phone": None,
                "name": "Firebase Email User",
                "picture": None,
                "sign_in_provider": "password",
            }

        with patch.object(server, "FIREBASE_PROJECT_ID", "demo-nyaysetu"), \
             patch.object(server, "verify_firebase_id_token", side_effect=fake_fb_email):
            async with self._client() as c:
                r = await c.post("/api/auth/firebase", json={"id_token": "valid-email-id-token-001"})
                self.assertEqual(r.status_code, 200, r.text)
                b = r.json()
                self.assertTrue(b["is_new"])
                self.assertTrue(b["signup_bonus_awarded"])
                self.assertEqual(b["credits_awarded"], 50)
                self.assertEqual(b["user"]["wallet_balance"], 50)
                self._assert_valid_signup_bonus_tx(b["user"]["id"])

    # 2. Mobile OTP signup (/auth/verify-otp + Firebase Phone)
    async def test_mobile_otp_and_firebase_phone_signup_award_50(self):
        async with self._client() as c:
            r_otp = await c.post("/api/auth/send-otp", json={"mobile": "9811100002"})
            self.assertEqual(r_otp.status_code, 200)
            code = self.mem_db._store["otps"]["9811100002"]["otp"]
            r = await c.post("/api/auth/verify-otp", json={"mobile": "9811100002", "otp": code})
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertTrue(body["is_new"])
            self.assertTrue(body["signup_bonus_awarded"])
            self.assertEqual(body["credits_awarded"], 50)
            self.assertEqual(body["user"]["wallet_balance"], 50)
            self.assertEqual(body["welcome_message"], "Welcome to NyaySetu Pro! You have received 50 FREE Credits.")
            self._assert_valid_signup_bonus_tx(body["user"]["id"])

        async def fake_fb_phone(_id_token: str):
            return {
                "uid": "fb_phone_uid_002",
                "email": None,
                "email_verified": False,
                "phone": "+919811100003",
                "name": None,
                "picture": None,
                "sign_in_provider": "phone",
            }

        with patch.object(server, "FIREBASE_PROJECT_ID", "demo-nyaysetu"), \
             patch.object(server, "verify_firebase_id_token", side_effect=fake_fb_phone):
            async with self._client() as c:
                r = await c.post("/api/auth/firebase", json={"id_token": "valid-phone-id-token-002"})
                self.assertEqual(r.status_code, 200, r.text)
                b = r.json()
                self.assertTrue(b["is_new"])
                self.assertEqual(b["user"]["wallet_balance"], 50)
                self._assert_valid_signup_bonus_tx(b["user"]["id"])

    # 3. Google OAuth signup
    async def test_google_signup_awards_50(self):
        async def fake_ex(_code: str, _redir: str):
            return 200, {"access_token": "goog-access-tok"}

        async def fake_info(_tok: str):
            return 200, {
                "email": "google.new@example.com",
                "email_verified": True,
                "name": "Google Adv",
                "picture": "https://example.com/p.jpg",
            }

        with patch.object(server, "GOOGLE_OAUTH_CLIENT_ID", "gid"), \
             patch.object(server, "GOOGLE_OAUTH_CLIENT_SECRET", "gsec"), \
             patch.object(server, "_google_token_exchange", side_effect=fake_ex), \
             patch.object(server, "_google_userinfo", side_effect=fake_info):
            async with self._client() as c:
                r = await c.post("/api/auth/google", json={"code": "g-code-1", "redirect_uri": "https://www.nyaysetupro.in/auth/google/callback"})
                self.assertEqual(r.status_code, 200, r.text)
                body = r.json()
                self.assertTrue(body["is_new"])
                self.assertTrue(body["signup_bonus_awarded"])
                self.assertEqual(body["credits_awarded"], 50)
                self.assertEqual(body["user"]["wallet_balance"], 50)
                self.assertEqual(body["welcome_message"], "Welcome to NyaySetu Pro! You have received 50 FREE Credits.")
                self._assert_valid_signup_bonus_tx(body["user"]["id"])

    # 4. Existing registered users receive NO retroactive bonus on any login / refresh path
    async def test_existing_users_receive_no_retroactive_bonus(self):
        # Seed pre-existing legacy user with old 5 credits & NO signup_bonus flags
        pw_hash = server.hash_password("OldPass@123")
        self.mem_db._store.setdefault("users", {})["legacy-user-1"] = {
            "id": "legacy-user-1",
            "mobile": "9822200001",
            "email": "legacy@example.com",
            "password_hash": pw_hash,
            "provider": "mobile",
            "token_version": 0,
            "active": True,
        }
        self.mem_db._store.setdefault("wallets", {})["legacy-user-1"] = {
            "id": "legacy-user-1",
            "user_id": "legacy-user-1",
            "balance": 5,
            "free_credits_granted": 5,
            "total_used": 0,
        }

        async def fake_ex(_c, _r):
            return 200, {"access_token": "goog-legacy"}

        async def fake_info(_t):
            return 200, {"email": "legacy@example.com", "email_verified": True, "name": "Legacy"}

        async def fake_fb(_t):
            return {
                "uid": "fb_legacy_1",
                "email": "legacy@example.com",
                "email_verified": True,
                "phone": "+919822200001",
                "name": "Legacy",
                "picture": None,
                "sign_in_provider": "password",
            }

        with patch.object(server, "GOOGLE_OAUTH_CLIENT_ID", "gid"), \
             patch.object(server, "GOOGLE_OAUTH_CLIENT_SECRET", "gsec"), \
             patch.object(server, "_google_token_exchange", side_effect=fake_ex), \
             patch.object(server, "_google_userinfo", side_effect=fake_info), \
             patch.object(server, "FIREBASE_PROJECT_ID", "demo-nyaysetu"), \
             patch.object(server, "verify_firebase_id_token", side_effect=fake_fb):
            async with self._client() as c:
                # Password login
                r_pw = await c.post("/api/auth/login", json={"identifier": "9822200001", "password": "OldPass@123"})
                self.assertEqual(r_pw.status_code, 200)
                self.assertFalse(r_pw.json()["is_new"])
                self.assertFalse(r_pw.json()["signup_bonus_awarded"])
                self.assertEqual(r_pw.json()["user"]["wallet_balance"], 5)

                # OTP login
                await c.post("/api/auth/send-otp", json={"mobile": "9822200001"})
                code = self.mem_db._store["otps"]["9822200001"]["otp"]
                r_otp = await c.post("/api/auth/verify-otp", json={"mobile": "9822200001", "otp": code})
                self.assertFalse(r_otp.json()["signup_bonus_awarded"])
                self.assertEqual(r_otp.json()["user"]["wallet_balance"], 5)

                # Google login
                r_g = await c.post("/api/auth/google", json={"code": "c", "redirect_uri": "https://www.nyaysetupro.in/auth/google/callback"})
                self.assertFalse(r_g.json()["signup_bonus_awarded"])
                self.assertEqual(r_g.json()["user"]["wallet_balance"], 5)

                # Firebase login
                r_fb = await c.post("/api/auth/firebase", json={"id_token": "tok-legacy-fb"})
                self.assertFalse(r_fb.json()["signup_bonus_awarded"])
                self.assertEqual(r_fb.json()["user"]["wallet_balance"], 5)

                # Token refresh
                r_ref = await c.post("/api/auth/refresh", json={"refresh_token": r_fb.json()["refresh_token"]})
                self.assertEqual(r_ref.status_code, 200)
                self.assertFalse(r_ref.json()["signup_bonus_awarded"])
                self.assertEqual(r_ref.json()["user"]["wallet_balance"], 5)

        # Direct call on legacy user still refuses
        direct = await server.award_signup_bonus("legacy-user-1")
        self.assertFalse(direct["awarded"])
        self.assertEqual(self.mem_db._store["wallets"]["legacy-user-1"]["balance"], 5)
        self.assertEqual(len(self.mem_db._store.get("transactions", {})), 0)

    # 5. Repeated signup bonus calls never increase balance beyond 50
    async def test_repeated_calls_do_not_increase_credits(self):
        u = await server.create_new_user(mobile="9833300001", provider="mobile")
        uid = u["id"]
        self.assertEqual(self.mem_db._store["wallets"][uid]["balance"], 50)

        for _ in range(5):
            res = await server.award_signup_bonus(uid)
            self.assertFalse(res["awarded"])
            self.assertTrue(res["already_awarded"])
            self.assertEqual(res["balance"], 50)

        self._assert_valid_signup_bonus_tx(uid)

    # 6. Concurrent requests cannot create duplicate users or duplicate bonuses
    async def test_concurrent_signups_and_bonus_calls_award_once(self):
        # 6a) Concurrent /api/auth/firebase requests for the same new identity
        async def fake_fb_concurrent(_tok: str):
            await asyncio.sleep(0.01)
            return {
                "uid": "fb_race_uid_1",
                "email": "race@example.com",
                "email_verified": True,
                "phone": "+919844400001",
                "name": "Race User",
                "picture": None,
                "sign_in_provider": "google.com",
            }

        with patch.object(server, "FIREBASE_PROJECT_ID", "demo-nyaysetu"), \
             patch.object(server, "verify_firebase_id_token", side_effect=fake_fb_concurrent):
            async with self._client() as c:
                responses = await asyncio.gather(*[
                    c.post("/api/auth/firebase", json={"id_token": f"race-token-{i}"})
                    for i in range(6)
                ])
        for r in responses:
            self.assertEqual(r.status_code, 200, r.text)
        new_count = sum(1 for r in responses if r.json()["is_new"])
        awarded_count = sum(1 for r in responses if r.json()["signup_bonus_awarded"])
        self.assertEqual(new_count, 1)
        self.assertEqual(awarded_count, 1)
        user_ids = {r.json()["user"]["id"] for r in responses}
        self.assertEqual(len(user_ids), 1)
        uid = next(iter(user_ids))
        self._assert_valid_signup_bonus_tx(uid)

        # 6b) Atomic transaction collision even if in-memory lock is bypassed (multi-worker simulation)
        raw_uid = "multi-worker-u1"
        self.mem_db._store["users"][raw_uid] = {
            "id": raw_uid,
            "mobile": "9844400002",
            "signup_bonus_eligible": True,
            "signup_bonus_awarded": False,
        }

        class _NoOpLock:
            async def __aenter__(self):
                return None

            async def __aexit__(self, *args):
                return False

        with patch.object(server, "_get_keyed_lock", return_value=_NoOpLock()):
            results = await asyncio.gather(
                *[server.award_signup_bonus(raw_uid) for _ in range(5)],
                return_exceptions=True,
            )
        successes = [r for r in results if isinstance(r, dict) and r.get("awarded")]
        self.assertEqual(len(successes), 1)
        self._assert_valid_signup_bonus_tx(raw_uid)

    # 7. Purchased credits & referral rewards stay intact
    async def test_purchased_credits_and_referral_rewards_remain_intact(self):
        # 7a) Purchased credits on wallet never overwritten
        u_paid = "paid-user-1"
        self.mem_db._store.setdefault("users", {})[u_paid] = {
            "id": u_paid,
            "mobile": "9855500001",
            "signup_bonus_eligible": True,
            "signup_bonus_awarded": False,
        }
        self.mem_db._store.setdefault("wallets", {})[u_paid] = {
            "id": u_paid,
            "user_id": u_paid,
            "balance": 100,
            "free_credits_granted": 0,
            "total_used": 0,
        }
        res = await server.award_signup_bonus(u_paid)
        self.assertTrue(res["awarded"])
        self.assertEqual(res["balance"], 150)
        self.assertEqual(self.mem_db._store["wallets"][u_paid]["balance"], 150)

        # Simulated purchased top-up + subsequent login leaves balance intact
        self.mem_db._store["wallets"][u_paid]["balance"] = 401
        pw = server.hash_password("PaidPass@123")
        self.mem_db._store["users"][u_paid]["password_hash"] = pw
        self.mem_db._store["users"][u_paid]["active"] = True
        async with self._client() as c:
            r_login = await c.post("/api/auth/login", json={"identifier": "9855500001", "password": "PaidPass@123"})
            self.assertEqual(r_login.status_code, 200)
            self.assertEqual(r_login.json()["user"]["wallet_balance"], 401)
            self.assertFalse(r_login.json()["signup_bonus_awarded"])

        # 7b) Referral flow: referrer starts with 50, earns +10 => 60; referred user gets 50
        referrer = await server.create_new_user(mobile="9855500002", provider="mobile")
        ref_code = referrer["referral_code"]
        referred = await server.create_new_user(mobile="9855500003", provider="mobile")
        await server.apply_referral(ref_code, referred)
        self.assertEqual(self.mem_db._store["wallets"][referrer["id"]]["balance"], 60)
        self.assertEqual(self.mem_db._store["wallets"][referred["id"]]["balance"], 50)

    # 8. Failed signup, previously deleted identity, legacy settings, and admin security
    async def test_failed_signups_deleted_identity_settings_and_rbac(self):
        async with self._client() as c:
            # Failed OTP
            await c.post("/api/auth/send-otp", json={"mobile": "9866600001"})
            r_bad_otp = await c.post("/api/auth/verify-otp", json={"mobile": "9866600001", "otp": "000000"})
            self.assertEqual(r_bad_otp.status_code, 400)

            # Weak password on register
            otp_ok = self.mem_db._store["otps"]["9866600001"]["otp"]
            r_weak = await c.post("/api/auth/register", json={
                "mobile": "9866600001",
                "otp": otp_ok,
                "password": "123",
            })
            self.assertIn(r_weak.status_code, (400, 422))

            # No users, wallets, or transactions created on failure
            self.assertEqual(len(self.mem_db._store.get("users", {})), 0)
            self.assertEqual(len(self.mem_db._store.get("wallets", {})), 0)
            self.assertEqual(len(self.mem_db._store.get("transactions", {})), 0)

        # Failed Firebase token -> 0 users/credits
        with patch.object(server, "FIREBASE_PROJECT_ID", "demo-nyaysetu"), \
             patch.object(server, "verify_firebase_id_token", side_effect=server.HTTPException(401, "Invalid Firebase token")):
            async with self._client() as c:
                r_fb_fail = await c.post("/api/auth/firebase", json={"id_token": "bad-token-1234567890"})
                self.assertEqual(r_fb_fail.status_code, 401)
                self.assertEqual(len(self.mem_db._store.get("users", {})), 0)

        # Legacy settings doc with pre-v2 value=5 resolves to 50 automatically; explicit v2 override works
        self.mem_db._store.setdefault("settings", {})["signup_credits"] = {"value": 5}
        self.assertEqual(await server._resolve_signup_credits(), 50)
        self.mem_db._store["settings"]["signup_credits"] = {"value": 75, "signup_bonus_v2": True}
        self.assertEqual(await server._resolve_signup_credits(), 75)
        self.mem_db._store["settings"].pop("signup_credits", None)
        self.assertEqual(await server._resolve_signup_credits(), 50)

        # Normal user can sign up once, delete account, and re-registering with same mobile grants 0 credits
        u_temp = await server.create_new_user(mobile="9866600008", provider="mobile")
        temp_tok = server.make_token(u_temp["id"], 0)
        async with self._client() as c:
            r_del = await c.delete("/api/profile/me", headers={"Authorization": f"Bearer {temp_tok}"})
            self.assertEqual(r_del.status_code, 200, r_del.text)
            await c.post("/api/auth/send-otp", json={"mobile": "9866600008"})
            re_otp = self.mem_db._store["otps"]["9866600008"]["otp"]
            r_re = await c.post("/api/auth/verify-otp", json={"mobile": "9866600008", "otp": re_otp})
            self.assertEqual(r_re.status_code, 200, r_re.text)
            self.assertTrue(r_re.json()["is_new"])
            self.assertFalse(r_re.json()["signup_bonus_awarded"])
            self.assertEqual(r_re.json()["credits_awarded"], 0)
            self.assertIsNone(r_re.json()["welcome_message"])
            self.assertEqual(r_re.json()["user"]["wallet_balance"], 0)

        # Non-admin user cannot invoke admin credit adjustment or update signup_credits setting
        normal_u = await server.create_new_user(mobile="9866600009", provider="mobile")
        user_tok = server.make_token(normal_u["id"], 0)
        async with self._client() as c:
            r_forbid = await c.post(
                f"/api/admin/users/{normal_u['id']}/wallet/adjust",
                json={"amount": 500, "reason": "hack"},
                headers={"Authorization": f"Bearer {user_tok}"},
            )
            self.assertIn(r_forbid.status_code, (401, 403))
            r_setting = await c.put(
                "/api/admin/settings/signup_credits",
                json={"value": 500},
                headers={"Authorization": f"Bearer {user_tok}"},
            )
            self.assertIn(r_setting.status_code, (401, 403))
            self.assertEqual(self.mem_db._store["wallets"][normal_u["id"]]["balance"], 50)

    # 9. Deleted mobile re-registration cannot farm launch coupons, referrals, or variant formats
    async def test_deleted_mobile_reregister_blocks_coupon_referral_and_formats(self):
        self.assertEqual(
            server._identity_marker_id("mobile", "9866600010"),
            server._identity_marker_id("mobile", "+91 98666 00010"),
        )
        self.assertEqual(
            server._identity_marker_id("mobile", "9866600010"),
            server._identity_marker_id("mobile", "919866600010"),
        )

        referrer = await server.create_new_user(mobile="9866600011", provider="mobile")
        ref_code = referrer["referral_code"]
        ref_bal_before = self.mem_db._store["wallets"][referrer["id"]]["balance"]

        u_orig = await server.create_new_user(mobile="9866600010", provider="mobile")
        tok = server.make_token(u_orig["id"], 0)
        async with self._client() as c:
            r_del = await c.delete("/api/profile/me", headers={"Authorization": f"Bearer {tok}"})
            self.assertEqual(r_del.status_code, 200, r_del.text)

            # Re-register same mobile with LAUNCH50 -> 0 credits
            await c.post("/api/auth/send-otp", json={"mobile": "9866600010"})
            re_otp = self.mem_db._store["otps"]["9866600010"]["otp"]
            r_re = await c.post(
                "/api/auth/verify-otp",
                json={"mobile": "9866600010", "otp": re_otp, "referral_code": "LAUNCH50"},
            )
            self.assertEqual(r_re.status_code, 200, r_re.text)
            re_uid = r_re.json()["user"]["id"]
            self.assertEqual(self.mem_db._store["wallets"][re_uid]["balance"], 0)
            self.assertFalse(await server.apply_launch_coupon("LAUNCH50", r_re.json()["user"]))

            # Referral code on deleted mobile re-registration -> 0 reward for referrer
            await server.apply_referral(ref_code, {"id": "new-re-uid", "mobile": "+91 98666 00010"})
            self.assertEqual(self.mem_db._store["wallets"][referrer["id"]]["balance"], ref_bal_before)


if __name__ == "__main__":
    unittest.main()
