import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server


class _Snap:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _Query:
    def __init__(self, store, coll, filters=None, order_field=None, desc=False, limit_n=None, raise_multi_where=False):
        self.store = store
        self.coll = coll
        self.filters = list(filters or [])
        self.order_field = order_field
        self.desc = desc
        self.limit_n = limit_n
        self.raise_multi_where = raise_multi_where

    def where(self, filter=None):
        field = getattr(filter, "field_path", None) or getattr(filter, "field", None)
        return _Query(
            self.store,
            self.coll,
            self.filters + [(field, getattr(filter, "op_string", "=="), getattr(filter, "value", None))],
            self.order_field,
            self.desc,
            self.limit_n,
            self.raise_multi_where,
        )

    def order_by(self, field, direction=None):
        desc = str(direction).upper().endswith("DESCENDING") if direction is not None else False
        return _Query(self.store, self.coll, self.filters, field, desc, self.limit_n, self.raise_multi_where)

    def limit(self, n, *args, **kwargs):
        return _Query(self.store, self.coll, self.filters, self.order_field, self.desc, n, self.raise_multi_where)

    async def stream(self):
        if self.raise_multi_where and len(self.filters) > 1:
            raise RuntimeError("FAILED_PRECONDITION: composite index missing")
        out = []
        for doc_id, data in list(self.store.get(self.coll, {}).items()):
            ok = True
            for field, op, val in self.filters:
                if op == "==" and data.get(field) != val:
                    ok = False
                    break
            if ok:
                out.append(_Snap(doc_id, data))
        if self.order_field:
            out.sort(key=lambda s: str((s._data or {}).get(self.order_field) or ""), reverse=self.desc)
        if self.limit_n is not None:
            out = out[:self.limit_n]
        for s in out:
            yield s


class _MemDB:
    def __init__(self, store, raise_multi_where=False):
        self.store = store
        self.raise_multi_where = raise_multi_where

    def collection(self, name):
        return _Query(self.store, name, raise_multi_where=self.raise_multi_where)


class TestCaseHistoryAndDrafts(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = {"applications": {}, "drafts": {}}
        self.user_a = {"id": "u_a", "name": "Advocate A"}
        self.user_b = {"id": "u_b", "name": "Advocate B"}

    async def test_01_application_history_without_case_id_returns_all_user_apps(self):
        self.store["applications"] = {
            "a1": {"id": "a1", "user_id": "u_a", "case_id": "c1", "created_at": "2026-12-01T10:00:00"},
            "a2": {"id": "a2", "user_id": "u_a", "case_id": "c2", "created_at": "2026-12-02T10:00:00"},
            "b1": {"id": "b1", "user_id": "u_b", "case_id": "c1", "created_at": "2026-12-03T10:00:00"},
        }
        with patch.object(server, "db", _MemDB(self.store)):
            res = await server.application_history(user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["a2", "a1"])

    async def test_02_application_history_with_case_id_scopes_strictly(self):
        self.store["applications"] = {
            "a1": {"id": "a1", "user_id": "u_a", "case_id": "c1", "created_at": "2026-12-01T10:00:00"},
            "a2": {"id": "a2", "user_id": "u_a", "case_id": "c2", "created_at": "2026-12-02T10:00:00"},
            "b1": {"id": "b1", "user_id": "u_b", "case_id": "c1", "created_at": "2026-12-03T10:00:00"},
        }
        with patch.object(server, "db", _MemDB(self.store)):
            res = await server.application_history(case_id="c1", user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["a1"])

    async def test_03_application_history_with_case_id_bypasses_global_200_limit(self):
        for i in range(215):
            self.store["applications"][f"other_{i}"] = {
                "id": f"other_{i}", "user_id": "u_a", "case_id": "c_other", "created_at": f"2026-12-10T00:{i // 60:02d}:{i % 60:02d}"
            }
        self.store["applications"]["target_old"] = {
            "id": "target_old", "user_id": "u_a", "case_id": "c_target", "created_at": "2025-01-01T00:00:00"
        }
        with patch.object(server, "db", _MemDB(self.store)):
            res = await server.application_history(case_id="c_target", user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["target_old"])

    async def test_04_application_history_case_id_fallback_when_composite_index_missing(self):
        self.store["applications"] = {
            "a1": {"id": "a1", "user_id": "u_a", "case_id": "c1", "created_at": "2026-12-01T10:00:00"},
            "a2": {"id": "a2", "user_id": "u_a", "case_id": "c2", "created_at": "2026-12-02T10:00:00"},
        }
        with patch.object(server, "db", _MemDB(self.store, raise_multi_where=True)):
            res = await server.application_history(case_id="c1", user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["a1"])

    async def test_05_list_drafts_without_case_id_preserves_behavior(self):
        self.store["drafts"] = {
            "d1": {"id": "d1", "user_id": "u_a", "case_id": "c1", "updated_at": "2026-12-01T10:00:00"},
            "d2": {"id": "d2", "user_id": "u_a", "case_id": "c2", "updated_at": "2026-12-02T10:00:00"},
            "d_b": {"id": "d_b", "user_id": "u_b", "case_id": "c1", "updated_at": "2026-12-03T10:00:00"},
        }
        with patch.object(server, "db", _MemDB(self.store)):
            res = await server.list_drafts(user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["d2", "d1"])

    async def test_06_list_drafts_with_case_id_bypasses_global_50_limit(self):
        for i in range(60):
            self.store["drafts"][f"d_{i}"] = {
                "id": f"d_{i}", "user_id": "u_a", "case_id": "c_other", "updated_at": f"2026-12-10T00:{i // 60:02d}:{i % 60:02d}"
            }
        self.store["drafts"]["target_draft"] = {
            "id": "target_draft", "user_id": "u_a", "case_id": "c_target", "updated_at": "2025-05-01T00:00:00"
        }
        with patch.object(server, "db", _MemDB(self.store)):
            res = await server.list_drafts(case_id="c_target", user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["target_draft"])

    async def test_07_list_drafts_case_id_fallback_when_composite_index_missing(self):
        self.store["drafts"] = {
            "d1": {"id": "d1", "user_id": "u_a", "case_id": "c1", "updated_at": "2026-12-01T10:00:00"},
            "d2": {"id": "d2", "user_id": "u_a", "case_id": "c2", "updated_at": "2026-12-02T10:00:00"},
        }
        with patch.object(server, "db", _MemDB(self.store, raise_multi_where=True)):
            res = await server.list_drafts(case_id="c1", user=self.user_a)
        self.assertEqual([x["id"] for x in res], ["d1"])

    async def test_08_cross_user_case_query_returns_empty(self):
        self.store["applications"]["b1"] = {"id": "b1", "user_id": "u_b", "case_id": "secret_case", "created_at": "2026-12-01T10:00:00"}
        self.store["drafts"]["db1"] = {"id": "db1", "user_id": "u_b", "case_id": "secret_case", "updated_at": "2026-12-01T10:00:00"}
        with patch.object(server, "db", _MemDB(self.store)):
            apps = await server.application_history(case_id="secret_case", user=self.user_a)
            drafts = await server.list_drafts(case_id="secret_case", user=self.user_a)
        self.assertEqual(apps, [])
        self.assertEqual(drafts, [])


if __name__ == "__main__":
    unittest.main()
