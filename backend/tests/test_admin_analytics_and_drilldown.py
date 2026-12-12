import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server


class _Snap:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None
        self.reference = None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _DocRef:
    def __init__(self, store, coll, doc_id):
        self.store = store
        self.coll = coll
        self.id = doc_id

    async def get(self):
        snap = _Snap(self.id, self.store.get(self.coll, {}).get(self.id))
        snap.reference = self
        return snap


class _Query:
    def __init__(self, store, coll, filters=None, limit_n=None):
        self.store = store
        self.coll = coll
        self.filters = list(filters or [])
        self.limit_n = limit_n

    def where(self, filter=None):
        field = getattr(filter, "field_path", None) or getattr(filter, "field", None)
        return _Query(
            self.store,
            self.coll,
            self.filters + [(field, getattr(filter, "op_string", "=="), getattr(filter, "value", None))],
            self.limit_n,
        )

    def limit(self, n, *args, **kwargs):
        return _Query(self.store, self.coll, self.filters, n)

    async def stream(self):
        count = 0
        for doc_id, data in list(self.store.get(self.coll, {}).items()):
            ok = True
            for field, op, val in self.filters:
                v = data.get(field)
                if op == "==" and v != val:
                    ok = False
                elif op == "in" and v not in (val or []):
                    ok = False
                if not ok:
                    break
            if ok:
                yield _Snap(doc_id, data)
                count += 1
                if self.limit_n is not None and count >= self.limit_n:
                    break


class _MemDB:
    def __init__(self, store):
        self.store = store

    def close(self):
        pass

    def collection(self, name):
        store = self.store

        class _Coll(_Query):
            def __init__(self):
                super().__init__(store, name)

            def document(self, doc_id):
                return _DocRef(store, name, doc_id)

        return _Coll()


class TestAdminAnalyticsAndDrilldown(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        now_utc = datetime.now(timezone.utc)
        d_recent = (now_utc - timedelta(days=5)).isoformat()
        d_recent_2 = (now_utc - timedelta(days=2)).isoformat()
        self.recent_month_ist = server._iso_month_ist(d_recent)

        self.store = {
            "admins": {
                "adm_1": {"id": "adm_1", "email": "admin@nyaysetu.in", "role": "super_admin", "active": True}
            },
            "users": {
                "u1": {"id": "u1", "name": "Adv. One", "mobile": "9000000001", "email": "one@test.in", "provider": "mobile", "password_hash": "secret_hash_1", "created_at": "2026-10-12T10:00:00+00:00"},
                "u2": {"id": "u2", "name": "Adv. Two", "mobile": "9000000002", "email": "two@test.in", "provider": "google", "password_hash": "secret_hash_2", "created_at": "2026-11-18T10:00:00+00:00"},
                "u3": {"id": "u3", "name": "Adv. Three", "mobile": "9000000003", "email": "three@test.in", "provider": "mobile", "password_hash": "secret_hash_3", "created_at": "2026-11-30T19:00:00+00:00"},  # 2026-12-01 00:30 IST
                "u4": {"id": "u4", "name": "Adv. Four", "mobile": "9000000004", "email": "four@test.in", "provider": "mobile", "created_at": d_recent},
            },
            "cases": {
                "c1": {"id": "c1", "user_id": "u1", "case_number": "101/2026", "party_name": "Ramesh", "status": "active", "created_at": "2026-10-14T10:00:00+00:00"},
                "c2": {"id": "c2", "user_id": "u2", "case_number": "202/2026", "party_name": "Suresh", "status": "active", "created_at": "2026-11-20T10:00:00+00:00"},
                "c3": {"id": "c3", "user_id": "u4", "case_number": "303/2026", "party_name": "Mahesh", "status": "active", "created_at": d_recent_2},
            },
            "applications": {
                "app1": {"id": "app1", "user_id": "u1", "case_id": "c1", "template_name": "Bail", "language": "gu", "format": "pdf", "created_at": "2026-10-15T10:00:00+00:00"},
                "app2": {"id": "app2", "user_id": "u2", "case_id": "c2", "template_name": "Exemption", "language": "en", "format": "pdf", "created_at": "2026-11-21T10:00:00+00:00"},
                "app3": {"id": "app3", "user_id": "u3", "case_id": "c2", "template_name": "Mudat", "language": "gu", "format": "pdf", "created_at": "2026-12-05T10:00:00+00:00"},
                "app4": {"id": "app4", "user_id": "u4", "case_id": "c3", "template_name": "Purshish", "language": "gu", "format": "docx", "created_at": d_recent_2},
            },
            "wallets": {
                "w1": {"id": "w1", "user_id": "u1", "balance": 10, "total_used": 1},
                "w2": {"id": "w2", "user_id": "u2", "balance": 20, "total_used": 2},
                "w3": {"id": "w3", "user_id": "u3", "balance": 50, "total_used": 1},
            },
            "transactions": {
                # Genuine paid orders
                "tx_paid_nov": {"id": "tx_paid_nov", "user_id": "u2", "plan_id": "pro_299", "plan_name": "Pro Pack", "amount": 299, "credits": 50, "status": "success", "provider": "razorpay", "razorpay_payment_id": "pay_nov1", "created_at": "2026-11-20T12:00:00+00:00"},
                "tx_paid_dec": {"id": "tx_paid_dec", "user_id": "u3", "plan_id": "pro_499", "plan_name": "Chamber Pack", "amount": 499, "credits": 100, "status": "success", "provider": "razorpay", "razorpay_payment_id": "pay_dec1", "created_at": "2026-12-02T12:00:00+00:00"},
                # Non-revenue rows that MUST NOT inflate INR total
                "tx_coupon": {"id": "tx_coupon", "user_id": "u1", "type": "launch_promo_grant", "amount": 100, "status": "completed", "created_at": "2026-11-22T12:00:00+00:00"},
                "tx_signup": {"id": "tx_signup", "user_id": "u3", "type": "signup_bonus", "credits": 50, "amount": 0, "status": "success", "created_at": "2026-12-01T10:00:00+00:00"},
                "tx_mock": {"id": "tx_mock", "user_id": "u1", "plan_id": "pro_499", "amount": 499, "credits": 100, "status": "success", "mock": True, "created_at": "2026-12-03T10:00:00+00:00"},
                "tx_doc1": {"id": "tx_doc1", "user_id": "u2", "type": "document", "credits": -1, "amount": 0, "status": "success", "created_at": "2026-11-21T10:00:00+00:00"},
                "tx_doc2": {"id": "tx_doc2", "user_id": "u3", "type": "document", "credits": -1, "amount": 0, "status": "success", "created_at": "2026-12-05T10:00:00+00:00"},
            },
            "feedbacks": {
                "fb1": {"id": "fb1", "user_id": "u2", "user_name": "Adv. Two", "subject": "UI", "message": "Great", "status": "open", "created_at": "2026-11-25T10:00:00+00:00"},
                "fb2": {"id": "fb2", "user_id": "u3", "user_name": "Adv. Three", "subject": "Draft", "message": "Fast", "status": "replied", "admin_reply": "Thank you", "created_at": "2026-12-04T10:00:00+00:00"},
            },
        }
        self.db = _MemDB(self.store)
        self.admin = {"id": "adm_1", "email": "admin@nyaysetu.in", "role": "super_admin", "active": True}

    def test_01_paid_transaction_classifier_filters_correctly(self):
        self.assertTrue(server._is_paid_transaction(self.store["transactions"]["tx_paid_nov"]))
        self.assertTrue(server._is_paid_transaction(self.store["transactions"]["tx_paid_dec"]))
        self.assertFalse(server._is_paid_transaction(self.store["transactions"]["tx_coupon"]))
        self.assertFalse(server._is_paid_transaction(self.store["transactions"]["tx_signup"]))
        self.assertFalse(server._is_paid_transaction(self.store["transactions"]["tx_mock"]))
        self.assertFalse(server._is_paid_transaction(self.store["transactions"]["tx_doc1"]))

    async def test_02_dashboard_stats_all_time_backwards_compatible(self):
        with patch.object(server, "db", self.db):
            res = await server.admin_dashboard_stats(admin=self.admin)
        self.assertEqual(res["total_users"], 4)
        self.assertEqual(res["total_cases"], 3)
        self.assertEqual(res["total_documents_generated"], 4)
        self.assertEqual(res["total_credits_consumed"], 4)
        self.assertEqual(res["total_transactions"], 7)
        self.assertEqual(res["total_revenue_inr"], 798.0)  # 299 + 499 ONLY
        self.assertEqual(res["paid_payments_count"], 2)
        self.assertEqual(res["total_feedbacks"], 2)
        self.assertEqual(res["open_feedbacks"], 1)
        self.assertEqual(res["replied_feedbacks"], 1)
        self.assertIn("monthly_summary", res)
        self.assertIn("recent_payments", res)
        for u in res["recent_users"]:
            self.assertNotIn("password_hash", u)

    async def test_03_dashboard_stats_month_wise_summary_and_ist_boundary(self):
        with patch.object(server, "db", self.db):
            res = await server.admin_dashboard_stats(admin=self.admin)
        by_month = {m["month"]: m for m in res["monthly_summary"]}
        # u3 joined at 2026-11-30T19:00Z = 2026-12-01 00:30 IST -> must belong to 2026-12, NOT 2026-11
        self.assertEqual(by_month["2026-11"]["new_users"], 1)
        self.assertEqual(by_month["2026-11"]["payments_count"], 1)
        self.assertEqual(by_month["2026-11"]["revenue_inr"], 299.0)
        self.assertEqual(by_month["2026-11"]["credits_consumed"], 1)
        self.assertGreaterEqual(by_month["2026-12"]["new_users"], 1)
        self.assertEqual(by_month["2026-12"]["payments_count"], 1)
        self.assertEqual(by_month["2026-12"]["revenue_inr"], 499.0)

    async def test_04_dashboard_stats_month_filter_scopes_filtered_and_recent_lists(self):
        with patch.object(server, "db", self.db):
            res = await server.admin_dashboard_stats(month="2026-11", admin=self.admin)
        self.assertEqual(res["selected_month"], "2026-11")
        f = res["filtered"]
        self.assertEqual(f["label"], "Nov 2026")
        self.assertEqual(f["users_count"], 1)
        self.assertEqual(f["cases_count"], 1)
        self.assertEqual(f["documents_count"], 1)
        self.assertEqual(f["payments_count"], 1)
        self.assertEqual(f["revenue_inr"], 299.0)
        self.assertEqual([u["id"] for u in res["recent_users"]], ["u2"])
        self.assertEqual([p["id"] for p in res["recent_payments"]], ["tx_paid_nov"])

    async def test_05_dashboard_stats_30d_filter(self):
        with patch.object(server, "db", self.db):
            res = await server.admin_dashboard_stats(month="30d", admin=self.admin)
        self.assertEqual(res["selected_month"], "30d")
        # u2 (2026-11-18), u3 (2026-11-30T19:00Z) and u4 (5d ago) fall within 30d of Dec 12, 2026; u1 (Oct 12) does not
        self.assertEqual(res["filtered"]["users_count"], res["recent_users_30d"])
        self.assertLess(res["filtered"]["users_count"], res["total_users"])
        self.assertTrue(all(u["id"] != "u1" for u in res["recent_users"]))

    async def test_06_dashboard_stats_invalid_month_raises_400(self):
        with patch.object(server, "db", self.db):
            with self.assertRaises(HTTPException) as ctx:
                await server.admin_dashboard_stats(month="2026-13", admin=self.admin)
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_07_drilldown_users_and_recent_30d_strip_secrets(self):
        with patch.object(server, "db", self.db):
            stats = await server.admin_dashboard_stats(admin=self.admin)
            all_u = await server.admin_dashboard_details(metric="users", admin=self.admin)
            recent_u = await server.admin_dashboard_details(metric="recent_users_30d", admin=self.admin)
        self.assertEqual(all_u["total"], 4)
        self.assertTrue(all("password_hash" not in u for u in all_u["items"]))
        self.assertEqual(recent_u["total"], stats["recent_users_30d"])
        self.assertNotIn("u1", [u["id"] for u in recent_u["items"]])
        self.assertIn("u4", [u["id"] for u in recent_u["items"]])

    async def test_08_drilldown_payments_and_payments_endpoint(self):
        with patch.object(server, "db", self.db):
            all_p = await server.admin_list_payments(admin=self.admin)
            nov_p = await server.admin_list_payments(month="2026-11", admin=self.admin)
        self.assertEqual(all_p["total"], 2)
        self.assertEqual(all_p["total_revenue_inr"], 798.0)
        self.assertEqual(nov_p["total"], 1)
        self.assertEqual(nov_p["total_revenue_inr"], 299.0)
        self.assertEqual(nov_p["items"][0]["user_name"], "Adv. Two")

    async def test_09_drilldown_cases_documents_credits_feedbacks(self):
        with patch.object(server, "db", self.db):
            cases_nov = await server.admin_dashboard_details(metric="cases", month="2026-11", admin=self.admin)
            docs_dec = await server.admin_dashboard_details(metric="documents", month="2026-12", admin=self.admin)
            cred_all = await server.admin_dashboard_details(metric="credits", admin=self.admin)
            fb_all = await server.admin_dashboard_details(metric="feedbacks", admin=self.admin)
        self.assertEqual(cases_nov["total"], 1)
        self.assertGreaterEqual(docs_dec["total"], 1)
        self.assertEqual(cred_all["total_credits_consumed"], 2)
        self.assertEqual(fb_all["total"], 2)

    async def test_10_drilldown_search_and_pagination(self):
        with patch.object(server, "db", self.db):
            found = await server.admin_dashboard_details(metric="payments", q="Chamber", admin=self.admin)
            paged = await server.admin_dashboard_details(metric="users", limit=2, offset=2, admin=self.admin)
        self.assertEqual(found["total"], 1)
        self.assertEqual(found["items"][0]["id"], "tx_paid_dec")
        self.assertEqual(len(paged["items"]), 2)
        self.assertEqual(paged["total_pages"], 2)

    async def test_11_drilldown_invalid_metric_raises_400(self):
        with patch.object(server, "db", self.db):
            with self.assertRaises(HTTPException) as ctx:
                await server.admin_dashboard_details(metric="unknown_metric", admin=self.admin)
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_12_admin_users_and_cases_support_month_filter(self):
        with patch.object(server, "db", self.db):
            u_oct = await server.admin_list_users(month="2026-10", admin=self.admin)
            c_nov = await server.admin_list_cases(month="2026-11", admin=self.admin)
        self.assertEqual([u["id"] for u in u_oct["items"]], ["u1"])
        self.assertEqual([c["id"] for c in c_nov["items"]], ["c2"])

    async def test_13_http_auth_rejects_non_admin_and_anon(self):
        lawyer_jwt = server.make_token("u1")
        with patch.object(server, "db", self.db):
            with TestClient(server.app) as client:
                for url in ("/api/admin/dashboard/stats", "/api/admin/dashboard/details?metric=users", "/api/admin/payments"):
                    r_anon = client.get(url)
                    r_user = client.get(url, headers={"Authorization": f"Bearer {lawyer_jwt}"})
                    self.assertIn(r_anon.status_code, (401, 403))
                    self.assertIn(r_user.status_code, (401, 403))

    def test_14_month_label_and_ist_formatting(self):
        self.assertEqual(server._month_label_ist("2026-12"), "Dec 2026")
        self.assertEqual(server._iso_month_ist("2026-11-30T18:30:00Z"), "2026-12")
        self.assertEqual(server._iso_month_ist("2026-11-30T18:29:00Z"), "2026-11")


if __name__ == "__main__":
    unittest.main()
