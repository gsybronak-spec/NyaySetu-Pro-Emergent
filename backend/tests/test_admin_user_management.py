# -*- coding: utf-8 -*-
"""Security & tenant-isolation tests for Admin User Management (Phase 1 + Phase 2)."""

import asyncio
import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for mod in [
    "docx", "docx.shared", "docx.enum.text", "docx.oxml", "docx.oxml.ns",
    "google", "google.cloud", "google.cloud.firestore",
    "fastapi", "fastapi.exceptions", "fastapi.responses",
    "fastapi.middleware.cors", "fastapi.middleware.gzip",
    "pydantic", "httpx", "dotenv", "jwt", "bcrypt", "razorpay",
    "cryptography", "cryptography.hazmat", "cryptography.hazmat.primitives",
    "cryptography.hazmat.primitives.serialization", "cryptography.x509",
]:
    if mod not in sys.modules:
        try:
            __import__(mod)
        except ImportError:
            sys.modules[mod] = MagicMock()

try:
    from fastapi import HTTPException as _RealHTTPException
    if not isinstance(_RealHTTPException, type):
        raise ImportError("mocked")
    HTTPException = _RealHTTPException
except Exception:
    class HTTPException(Exception):
        def __init__(self, status_code, detail=""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail
    sys.modules["fastapi"].HTTPException = HTTPException

try:
    from pydantic import BaseModel as _RealBM
    if not isinstance(_RealBM, type):
        raise ImportError("mocked")
except Exception:
    class _BaseModel:
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
    sys.modules["pydantic"].BaseModel = _BaseModel
    sys.modules["pydantic"].Field = lambda default=None, **kw: default

# Ensure mocked APIRouter decorators preserve the original async endpoint functions
if isinstance(sys.modules.get("fastapi"), MagicMock):
    class _PassRouter:
        def __init__(self, *a, **kw): pass
        def _dec(self, *a, **kw):
            return lambda fn: fn
        def _noop(self, *a, **kw):
            return None
        get = post = put = patch = delete = middleware = exception_handler = on_event = _dec
        include_router = add_middleware = mount = _noop
    sys.modules["fastapi"].APIRouter = _PassRouter
    sys.modules["fastapi"].FastAPI = _PassRouter
    sys.modules["fastapi"].Depends = lambda x=None: x
    sys.modules["fastapi"].Header = lambda default=None, **kw: default

import server  # noqa: E402


class _FakeSnap:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _FakeQuery:
    def __init__(self, docs):
        self._docs = list(docs)

    def where(self, filter=None, *args, **kwargs):
        # Match FieldFilter mock/real attrs if present
        if filter is not None and hasattr(filter, "field_path"):
            fp = filter.field_path
            op = getattr(filter, "op_string", "==")
            val = getattr(filter, "value", None)
            if op == "==":
                return _FakeQuery([(i, d) for i, d in self._docs if d.get(fp) == val])
        return _FakeQuery(self._docs)

    def order_by(self, *args, **kwargs):
        return self

    def limit(self, n):
        return _FakeQuery(self._docs[:n])

    def offset(self, n):
        return _FakeQuery(self._docs[n:])

    async def stream(self):
        for i, d in self._docs:
            yield _FakeSnap(i, d)


class _FakeCollection(_FakeQuery):
    def __init__(self, store):
        self._store = store
        super().__init__(list(store.items()))

    def document(self, doc_id):
        store = self._store
        class _DocRef:
            async def get(self):
                return _FakeSnap(doc_id, store.get(doc_id))
            async def set(self, data, merge=False):
                if merge and doc_id in store:
                    store[doc_id] = {**store[doc_id], **data}
                else:
                    store[doc_id] = dict(data)
        return _DocRef()


class _FakeDB:
    def __init__(self, collections):
        self._collections = collections

    def collection(self, name):
        return _FakeCollection(self._collections.setdefault(name, {}))


class TestAdminUserManagementSecurity(unittest.TestCase):
    def setUp(self):
        self.orig_db = server.db
        self.orig_filter = getattr(server.firestore, "FieldFilter", None)
        class _FF:
            def __init__(self, field_path, op_string, value):
                self.field_path = field_path
                self.op_string = op_string
                self.value = value
        server.firestore.FieldFilter = _FF

        self.db_data = {
            "users": {
                "u1": {
                    "id": "u1", "name": "Adv One", "mobile": "9999999991", "active": True,
                    "password_hash": "SECRET_HASH", "otp_code": "123456",
                    "firebase_token": "FB_TOK", "jwt_secret": "JWT_SEC",
                },
                "u2": {
                    "id": "u2", "name": "Adv Two", "mobile": "9999999992", "active": True,
                    "password_hash": "OTHER_HASH",
                },
            },
            "transactions": {
                "t1": {"id": "t1", "user_id": "u1", "type": "purchase", "amount": 99, "credits": 10, "status": "success", "created_at": "2026-12-01T10:00:00", "razorpay_payment_id": "pay_1", "razorpay_signature": "SIG_SECRET"},
                "t2": {"id": "t2", "user_id": "u2", "type": "purchase", "amount": 199, "credits": 25, "status": "success", "created_at": "2026-12-02T10:00:00", "razorpay_payment_id": "pay_2"},
                "t3": {"id": "t3", "user_id": "u1", "type": "deduction", "amount": 0, "credits": -1, "status": "success", "created_at": "2026-12-03T10:00:00"},
            },
            "applications": {
                "a1": {"id": "a1", "user_id": "u1", "template_id": "mudat_arji", "template_name": "Mudat", "format": "pdf", "language": "gu", "created_at": "2026-12-01T11:00:00"},
                "a2": {"id": "a2", "user_id": "u2", "template_id": "exemption_arji", "template_name": "Exemption", "format": "pdf", "language": "en", "created_at": "2026-12-02T11:00:00"},
            },
            "drafts": {
                "d1": {"id": "d1", "user_id": "u1", "template_id": "mudat_arji", "template_name": "Mudat", "updated_at": "2026-12-04T11:00:00"},
            },
            "payment_orders": {
                "o1": {"id": "o1", "user_id": "u1", "order_id": "order_1", "amount": 99, "status": "paid", "created_at": "2026-12-01T09:59:00", "razorpay_signature": "TOP_SECRET"},
                "o2": {"id": "o2", "user_id": "u2", "order_id": "order_2", "amount": 199, "status": "paid", "created_at": "2026-12-02T09:59:00"},
            },
            "cases": {
                "c1": {"id": "c1", "user_id": "u1", "case_number": "10/2026", "status": "active", "created_at": "2026-12-01T09:00:00"},
            },
            "feedbacks": {
                "f1": {"id": "f1", "user_id": "u1", "subject": "Help", "message": "Hi", "status": "open", "created_at": "2026-12-05T09:00:00"},
                "f2": {"id": "f2", "user_id": "u2", "subject": "Other", "message": "Bye", "status": "open", "created_at": "2026-12-05T10:00:00"},
            },
            "audit_logs": {
                "al1": {"id": "al1", "action": "wallet_adjust", "entity_id": "u1", "admin_email": "super@test.com", "reason": "Promo fix", "timestamp": "2026-12-06T09:00:00"},
                "al2": {"id": "al2", "action": "user_suspend", "entity_id": "u2", "admin_email": "super@test.com", "reason": "Abuse", "timestamp": "2026-12-07T09:00:00"},
            },
        }
        server.db = _FakeDB(self.db_data)
        self.admin = {"id": "adm1", "email": "super@test.com", "role": "super_admin", "name": "Super"}

    def tearDown(self):
        server.db = self.orig_db
        if self.orig_filter is not None:
            server.firestore.FieldFilter = self.orig_filter

    def test_sanitize_strips_all_sensitive_fields(self):
        safe = server._sanitize_public_user(self.db_data["users"]["u1"])
        self.assertEqual(safe["id"], "u1")
        for bad in ("password_hash", "otp_code", "firebase_token", "jwt_secret"):
            self.assertNotIn(bad, safe)

    def test_wallet_transactions_strictly_scoped_to_user(self):
        res = asyncio.run(server.admin_get_user_wallet_transactions("u1", admin=self.admin))
        self.assertEqual(res["total"], 2)
        self.assertTrue(all(t["user_id"] == "u1" for t in res["items"]))
        self.assertTrue(all("razorpay_signature" not in t for t in res["items"]))

        deb = asyncio.run(server.admin_get_user_wallet_transactions("u1", credit_debit="debit", admin=self.admin))
        self.assertEqual(deb["total"], 1)
        self.assertEqual(deb["items"][0]["id"], "t3")

    def test_applications_strictly_scoped_to_user(self):
        res = asyncio.run(server.admin_list_applications(user_id="u1", admin=self.admin))
        self.assertEqual(res["total"], 1)
        self.assertEqual(res["items"][0]["id"], "a1")
        self.assertNotIn("password_hash", res["items"][0]["user"])

    def test_payments_templates_feedback_activity_scoped_to_user(self):
        pay = asyncio.run(server.admin_get_user_payments("u1", admin=self.admin))
        self.assertEqual(pay["total_orders"], 1)
        self.assertEqual(pay["total_transactions"], 1)
        self.assertNotIn("razorpay_signature", pay["orders"][0])
        self.assertNotIn("razorpay_signature", pay["transactions"][0])

        tpls = asyncio.run(server.admin_get_user_templates("u1", admin=self.admin))
        self.assertEqual(tpls["total"], 1)
        self.assertEqual(tpls["items"][0]["generated_count"], 1)
        self.assertEqual(tpls["items"][0]["draft_count"], 1)

        fb = asyncio.run(server.admin_get_user_feedback("u1", admin=self.admin))
        self.assertEqual(fb["total"], 1)
        self.assertEqual(fb["items"][0]["id"], "f1")

        act = asyncio.run(server.admin_get_user_activity("u1", admin=self.admin))
        self.assertTrue(act["total"] >= 5)
        self.assertTrue(all(ev["id"] not in ("case:c2", "doc:a2", "txn:t2", "fb:f2", "audit:al2") for ev in act["items"]))

    def test_audit_log_search_and_date_filters(self):
        res = asyncio.run(server.admin_audit_logs(q="Promo", start_date="2026-12-06", end_date="2026-12-06", admin=self.admin))
        self.assertEqual(res["total"], 1)
        self.assertEqual(res["items"][0]["id"], "al1")


if __name__ == "__main__":
    unittest.main()
