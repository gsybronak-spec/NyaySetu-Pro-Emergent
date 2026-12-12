import os
import sys
import unittest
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


class _CountResult:
    def __init__(self, val):
        self.value = val


class _CountQuery:
    def __init__(self, val):
        self._val = val

    async def get(self):
        return [[_CountResult(self._val)]]


class _DocRef:
    def __init__(self, store, coll, doc_id):
        self.store = store
        self.coll = coll
        self.id = doc_id

    async def get(self):
        snap = _Snap(self.id, self.store.get(self.coll, {}).get(self.id))
        snap.reference = self
        return snap

    async def set(self, data, merge=False):
        bucket = self.store.setdefault(self.coll, {})
        if merge and self.id in bucket:
            bucket[self.id].update(data)
        else:
            bucket[self.id] = dict(data)

    async def delete(self):
        self.store.get(self.coll, {}).pop(self.id, None)


class _Query:
    def __init__(self, store, coll, filters=None, order_field=None, desc=False, offset_n=0, limit_n=None):
        self.store = store
        self.coll = coll
        self.filters = list(filters or [])
        self.order_field = order_field
        self.desc = desc
        self.offset_n = offset_n
        self.limit_n = limit_n

    def where(self, filter=None):
        field = getattr(filter, "field_path", None) or getattr(filter, "field", None)
        return _Query(
            self.store,
            self.coll,
            self.filters + [(field, getattr(filter, "op_string", "=="), getattr(filter, "value", None))],
            self.order_field,
            self.desc,
            self.offset_n,
            self.limit_n,
        )

    def order_by(self, field, direction=None):
        desc = str(direction).upper().endswith("DESCENDING") if direction is not None else False
        return _Query(self.store, self.coll, self.filters, field, desc, self.offset_n, self.limit_n)

    def offset(self, n):
        return _Query(self.store, self.coll, self.filters, self.order_field, self.desc, n, self.limit_n)

    def limit(self, n, *args, **kwargs):
        return _Query(self.store, self.coll, self.filters, self.order_field, self.desc, self.offset_n, n)

    def _matched(self):
        out = []
        for doc_id, data in list(self.store.get(self.coll, {}).items()):
            ok = True
            for field, op, val in self.filters:
                v = data.get(field)
                if op == "==" and v != val:
                    ok = False
                elif op == "!=" and v == val:
                    ok = False
                elif op == ">=" and (v is None or str(v) < str(val)):
                    ok = False
                elif op == "<=" and (v is None or str(v) > str(val)):
                    ok = False
                elif op == "in" and v not in (val or []):
                    ok = False
                if not ok:
                    break
            if ok:
                snap = _Snap(doc_id, data)
                snap.reference = _DocRef(self.store, self.coll, doc_id)
                out.append(snap)
        if self.order_field:
            out.sort(key=lambda s: str((s._data or {}).get(self.order_field) or ""), reverse=self.desc)
        if self.offset_n:
            out = out[self.offset_n:]
        if self.limit_n is not None:
            out = out[:self.limit_n]
        return out

    def count(self):
        return _CountQuery(len(self._matched()))

    async def get(self):
        return self._matched()

    async def stream(self):
        for s in self._matched():
            yield s


class _MemDB:
    def __init__(self, store=None):
        self.store = store if store is not None else {}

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


class TestFeedbackFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = {
            "users": {
                "u_alpha": {
                    "id": "u_alpha",
                    "name": "Adv. Alpha",
                    "mobile": "9876543210",
                    "email": "alpha@example.com",
                    "active": True,
                    "created_at": "2026-12-01T10:00:00+00:00",
                },
                "u_beta": {
                    "id": "u_beta",
                    "name": "Adv. Beta",
                    "mobile": "9876543211",
                    "email": "beta@example.com",
                    "active": True,
                    "created_at": "2026-12-02T10:00:00+00:00",
                },
            },
            "admins": {
                "adm_1": {
                    "id": "adm_1",
                    "name": "Super Admin",
                    "email": "admin@nyaysetu.in",
                    "role": "super_admin",
                    "active": True,
                }
            },
            "feedbacks": {},
            "notifications": {},
            "audit_logs": {},
        }
        self.db = _MemDB(self.store)
        server._rate_buckets.clear()

    def _user_a(self):
        return dict(self.store["users"]["u_alpha"])

    def _user_b(self):
        return dict(self.store["users"]["u_beta"])

    def _admin(self):
        return dict(self.store["admins"]["adm_1"])

    async def test_01_submit_feedback_success_stores_user_context(self):
        with patch.object(server, "db", self.db):
            res = await server.submit_feedback(
                server.FeedbackSubmitReq(
                    message="Please add Bail Cancellation template in Gujarati.",
                    category="template",
                    subject="New Template Suggestion",
                ),
                user=self._user_a(),
            )
        self.assertTrue(res["success"])
        fb = res["feedback"]
        self.assertEqual(fb["user_id"], "u_alpha")
        self.assertEqual(fb["category"], "template")
        self.assertEqual(fb["subject"], "New Template Suggestion")
        self.assertEqual(fb["status"], "open")
        self.assertIsNone(fb["admin_reply"])
        self.assertIn(fb["id"], self.store["feedbacks"])

    async def test_02_submit_feedback_validation_rejects_short_or_oversize(self):
        with patch.object(server, "db", self.db):
            with self.assertRaises(HTTPException) as ctx1:
                await server.submit_feedback(server.FeedbackSubmitReq(message="hi"), user=self._user_a())
            self.assertEqual(ctx1.exception.status_code, 400)

            with self.assertRaises(HTTPException) as ctx2:
                await server.submit_feedback(server.FeedbackSubmitReq(message="x" * 3001), user=self._user_a())
            self.assertEqual(ctx2.exception.status_code, 400)

    async def test_03_submit_feedback_unknown_category_defaults_to_other(self):
        with patch.object(server, "db", self.db):
            res = await server.submit_feedback(
                server.FeedbackSubmitReq(message="Feedback about UI colors", category="invalid_cat"),
                user=self._user_a(),
            )
        self.assertEqual(res["feedback"]["category"], "other")

    async def test_04_submit_feedback_rate_limited_after_burst(self):
        with patch.object(server, "db", self.db):
            for idx in range(10):
                await server.submit_feedback(
                    server.FeedbackSubmitReq(message=f"Valid message #{idx}"),
                    user=self._user_a(),
                )
            with self.assertRaises(HTTPException) as ctx:
                await server.submit_feedback(
                    server.FeedbackSubmitReq(message="One too many messages"),
                    user=self._user_a(),
                )
            self.assertEqual(ctx.exception.status_code, 429)

    async def test_05_feedback_me_isolates_strictly_per_user(self):
        with patch.object(server, "db", self.db):
            await server.submit_feedback(server.FeedbackSubmitReq(message="Alpha private note"), user=self._user_a())
            await server.submit_feedback(server.FeedbackSubmitReq(message="Beta secret note"), user=self._user_b())

            alpha_res = await server.list_my_feedback(user=self._user_a())
            beta_res = await server.list_my_feedback(user=self._user_b())

        self.assertEqual(len(alpha_res["feedbacks"]), 1)
        self.assertEqual(alpha_res["feedbacks"][0]["message"], "Alpha private note")
        self.assertEqual(len(beta_res["feedbacks"]), 1)
        self.assertEqual(beta_res["feedbacks"][0]["message"], "Beta secret note")

    async def test_06_admin_endpoints_reject_unauthenticated_and_non_admin_http(self):
        user_token = server.make_token("u_alpha")
        with patch.object(server, "db", self.db):
            with TestClient(server.app) as client:
                r1 = client.get("/api/admin/feedback")
                r2 = client.get("/api/admin/feedback", headers={"Authorization": f"Bearer {user_token}"})
                r3 = client.post(
                    "/api/admin/feedback/fb_123/reply",
                    json={"reply": "Attempted bypass"},
                    headers={"Authorization": f"Bearer {user_token}"},
                )
        self.assertIn(r1.status_code, (401, 403))
        self.assertIn(r2.status_code, (401, 403))
        self.assertIn(r3.status_code, (401, 403))

    async def test_07_admin_list_feedback_filters_status_month_and_search(self):
        self.store["feedbacks"]["fb_1"] = {
            "id": "fb_1", "user_id": "u_alpha", "user_name": "Adv. Alpha", "user_mobile": "9876543210",
            "category": "bug", "subject": "Print issue", "message": "Court alignment off",
            "status": "open", "admin_reply": None, "created_at": "2026-11-30T19:00:00+00:00",  # 2026-12-01 00:30 IST!
        }
        self.store["feedbacks"]["fb_2"] = {
            "id": "fb_2", "user_id": "u_beta", "user_name": "Adv. Beta", "user_mobile": "9876543211",
            "category": "feature", "subject": "Dark mode", "message": "Looks great",
            "status": "replied", "admin_reply": "Thanks!", "created_at": "2026-11-15T10:00:00+00:00",
        }
        with patch.object(server, "db", self.db):
            dec_open = await server.admin_list_feedback(status="open", month="2026-12", admin=self._admin())
            nov_all = await server.admin_list_feedback(status="all", month="2026-11", admin=self._admin())
            searched = await server.admin_list_feedback(q="alignment", admin=self._admin())

        self.assertEqual(dec_open["total"], 1)
        self.assertEqual(dec_open["items"][0]["id"], "fb_1")
        self.assertEqual(dec_open["open_count"], 1)
        self.assertEqual(dec_open["replied_count"], 0)
        self.assertEqual(nov_all["total"], 1)
        self.assertEqual(nov_all["items"][0]["id"], "fb_2")
        self.assertEqual(searched["total"], 1)
        self.assertEqual(searched["items"][0]["user"]["mobile"], "9876543210")

    async def test_08_admin_reply_updates_feedback_logs_audit_and_creates_notification(self):
        with patch.object(server, "db", self.db):
            submitted = await server.submit_feedback(
                server.FeedbackSubmitReq(message="Need faster PDF download", subject="Speed"),
                user=self._user_a(),
            )
            fb_id = submitted["feedback"]["id"]
            replied = await server.admin_reply_feedback(
                fb_id,
                server.FeedbackReplyReq(reply="We have optimized PDF export in v1.0.1!"),
                admin=self._admin(),
            )

        self.assertTrue(replied["success"])
        self.assertEqual(replied["feedback"]["status"], "replied")
        self.assertEqual(replied["feedback"]["admin_reply"], "We have optimized PDF export in v1.0.1!")
        self.assertEqual(len(self.store["notifications"]), 1)
        notif = next(iter(self.store["notifications"].values()))
        self.assertEqual(notif["user_id"], "u_alpha")
        self.assertEqual(notif["type"], "feedback_reply")
        self.assertEqual(notif["link"], "/feedback")
        self.assertEqual(notif["message"], "We have optimized PDF export in v1.0.1!")
        self.assertFalse(notif["read"])
        self.assertEqual(len(self.store["audit_logs"]), 1)
        self.assertEqual(next(iter(self.store["audit_logs"].values()))["action"], "feedback_replied")

    async def test_09_user_notifications_show_admin_reply_and_isolates_other_user(self):
        with patch.object(server, "db", self.db):
            sub = await server.submit_feedback(
                server.FeedbackSubmitReq(message="Export question", subject="Question"),
                user=self._user_a(),
            )
            await server.admin_reply_feedback(
                sub["feedback"]["id"],
                server.FeedbackReplyReq(reply="Here is your answer from support."),
                admin=self._admin(),
            )
            notes_a = await server.list_notifications(user=self._user_a())
            notes_b = await server.list_notifications(user=self._user_b())

        self.assertEqual(notes_a["unread_count"], 1)
        self.assertEqual(notes_a["notifications"][0]["type"], "feedback_reply")
        self.assertEqual(notes_a["notifications"][0]["message"], "Here is your answer from support.")
        # User B must NEVER receive User A's feedback reply notification (only default welcome)
        self.assertFalse(any(n.get("type") == "feedback_reply" for n in notes_b["notifications"]))

    async def test_10_admin_reply_rejects_empty_reply_and_missing_feedback(self):
        with patch.object(server, "db", self.db):
            sub = await server.submit_feedback(server.FeedbackSubmitReq(message="Valid text"), user=self._user_a())
            with self.assertRaises(HTTPException) as ctx_empty:
                await server.admin_reply_feedback(sub["feedback"]["id"], server.FeedbackReplyReq(reply="   "), admin=self._admin())
            self.assertEqual(ctx_empty.exception.status_code, 400)

            with self.assertRaises(HTTPException) as ctx_404:
                await server.admin_reply_feedback("fb_missing", server.FeedbackReplyReq(reply="Hello"), admin=self._admin())
            self.assertEqual(ctx_404.exception.status_code, 404)

    async def test_11_delete_account_cleans_up_user_feedbacks(self):
        with patch.object(server, "db", self.db):
            await server.submit_feedback(server.FeedbackSubmitReq(message="Alpha feedback to delete"), user=self._user_a())
            await server.submit_feedback(server.FeedbackSubmitReq(message="Beta feedback to keep"), user=self._user_b())
            res = await server.delete_my_account(response=None, user=self._user_a())

        self.assertTrue(res["success"])
        remaining_fbs = list(self.store["feedbacks"].values())
        self.assertEqual(len(remaining_fbs), 1)
        self.assertEqual(remaining_fbs[0]["user_id"], "u_beta")


if __name__ == "__main__":
    unittest.main()
