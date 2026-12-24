# -*- coding: utf-8 -*-
"""Essential End-to-End Tests for 'withdraw_purshis' (વિડ્રો પુરસીસ / Withdrawal Purshis)."""

import base64
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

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
            self.status_code = status_code
            self.detail = detail
            super().__init__(f"{status_code}: {detail}")


def _setup_mock_runtime():
    if isinstance(sys.modules.get("fastapi"), MagicMock):
        class _MockRouter:
            def __init__(self, *args, **kwargs): pass
            def get(self, *args, **kwargs): return lambda f: f
            def post(self, *args, **kwargs): return lambda f: f
            def put(self, *args, **kwargs): return lambda f: f
            def delete(self, *args, **kwargs): return lambda f: f
            def patch(self, *args, **kwargs): return lambda f: f
            def include_router(self, *args, **kwargs): pass

        class _MockFastAPI(_MockRouter):
            def __init__(self, *args, **kwargs): pass
            def add_middleware(self, *args, **kwargs): pass
            def exception_handler(self, *args, **kwargs): return lambda f: f
            def on_event(self, *args, **kwargs): return lambda f: f

        fa = sys.modules["fastapi"]
        fa.FastAPI = _MockFastAPI
        fa.APIRouter = _MockRouter
        fa.HTTPException = HTTPException
        fa.Depends = lambda x: x
        fa.Header = lambda *args, **kwargs: None
        fa.Request = MagicMock
        fa.Response = MagicMock
        fa.Cookie = lambda *args, **kwargs: None

    if isinstance(sys.modules.get("pydantic"), MagicMock):
        class _PydanticBaseModel:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)
            def model_dump(self, *args, **kwargs):
                return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
            def dict(self, *args, **kwargs):
                return self.model_dump(*args, **kwargs)

        sys.modules["pydantic"].BaseModel = _PydanticBaseModel
        sys.modules["pydantic"].Field = lambda *args, **kwargs: None

    if isinstance(sys.modules.get("google.cloud.firestore"), MagicMock):
        class _MockFieldFilter:
            def __init__(self, field_path, op_string, value):
                self.field_path = field_path
                self.op_string = op_string
                self.value = value

        class _MockIncrement:
            def __init__(self, value):
                self.value = value

        fs_mod = sys.modules["google.cloud.firestore"]
        fs_mod.FieldFilter = _MockFieldFilter
        fs_mod.Increment = _MockIncrement
        if "google.cloud" in sys.modules:
            sys.modules["google.cloud"].firestore = fs_mod


_setup_mock_runtime()

from httpx import ASGITransport, AsyncClient

import seed_data
import server

_HAS_POPPLER = bool(shutil.which("pdfinfo") and shutil.which("pdftotext"))
try:
    import pypdfium2 as _pypdfium2
except ImportError:
    _pypdfium2 = None


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    if shutil.which("pdftotext"):
        return subprocess.check_output(["pdftotext", "-", "-"], input=pdf_bytes).decode("utf-8", errors="ignore")
    if _pypdfium2 is not None:
        pdf_doc = _pypdfium2.PdfDocument(pdf_bytes)
        try:
            return "\n".join(page.get_textpage().get_text_range() for page in pdf_doc)
        finally:
            pdf_doc.close()
    raise FileNotFoundError("Neither pdftotext (Poppler) nor pypdfium2 is available")


def _extract_pdf_bbox(pdf_bytes: bytes) -> str:
    return subprocess.check_output(["pdftotext", "-bbox-layout", "-", "-"], input=pdf_bytes).decode("utf-8", errors="ignore")


def _pdf_page_count(pdf_bytes: bytes) -> int:
    if shutil.which("pdfinfo"):
        out = subprocess.check_output(["pdfinfo", "-"], input=pdf_bytes).decode("utf-8", errors="ignore")
        m = re.search(r"Pages:\s+(\d+)", out)
        return int(m.group(1)) if m else 1
    if _pypdfium2 is not None:
        pdf_doc = _pypdfium2.PdfDocument(pdf_bytes)
        try:
            return len(pdf_doc)
        finally:
            pdf_doc.close()
    raise FileNotFoundError("Neither pdfinfo (Poppler) nor pypdfium2 is available")


class _Snap:
    def __init__(self, store, coll, doc_id, data):
        self.store = store
        self.coll = coll
        self.id = doc_id
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    @property
    def reference(self):
        return _DocRef(self.store, self.coll, self.id)

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _DocRef:
    def __init__(self, store, coll, doc_id):
        self.store = store
        self.coll = coll
        self.id = doc_id

    @property
    def reference(self):
        return self

    async def get(self):
        return _Snap(self.store, self.coll, self.id, self.store.setdefault(self.coll, {}).get(self.id))

    async def set(self, data, merge=False):
        bucket = self.store.setdefault(self.coll, {})
        existing = dict(bucket.get(self.id) or {}) if merge else {}
        for k, v in data.items():
            if hasattr(v, "value"):
                existing[k] = (existing.get(k) or 0) + v.value
            else:
                existing[k] = v
        bucket[self.id] = existing

    async def update(self, data):
        await self.set(data, merge=True)

    async def delete(self):
        self.store.setdefault(self.coll, {}).pop(self.id, None)


class _Query:
    def __init__(self, store, coll, filters=None, limit_val=None):
        self.store = store
        self.coll = coll
        self.filters = filters or []
        self.limit_val = limit_val

    def where(self, filter=None):
        new_filters = list(self.filters)
        if filter is not None:
            field = getattr(filter, "field_path", getattr(filter, "_field_path", None))
            op = getattr(filter, "op_string", getattr(filter, "_op_string", "=="))
            val = getattr(filter, "value", getattr(filter, "_value", None))
            new_filters.append((field, op, val))
        return _Query(self.store, self.coll, new_filters, self.limit_val)

    def order_by(self, *args, **kwargs):
        return self

    def limit(self, n):
        return _Query(self.store, self.coll, self.filters, n)

    async def stream(self):
        count = 0
        for doc_id, data in list(self.store.get(self.coll, {}).items()):
            ok = True
            for field, op, val in self.filters:
                if op == "==" and data.get(field) != val:
                    ok = False
                    break
            if ok:
                yield _Snap(self.store, self.coll, doc_id, data)
                count += 1
                if self.limit_val and count >= self.limit_val:
                    break

    async def get(self):
        return [s async for s in self.stream()]


class _MemDB:
    def __init__(self, store):
        self.store = store

    def collection(self, name):
        store = self.store

        class _Coll:
            def document(self, doc_id):
                return _DocRef(store, name, doc_id)

            def where(self, filter=None):
                return _Query(store, name).where(filter=filter)

            def limit(self, n):
                return _Query(store, name).limit(n)

            async def stream(self):
                async for s in _Query(store, name).stream():
                    yield s

        return _Coll()


class TestWithdrawPurshisEndToEnd(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = {
            "id": "u_wp_1",
            "name": "Some Unrelated User Profile Name",
            "advocate_name_en": "Some Unrelated Profile Advocate",
            "advocate_name_gu": "કોઈ અલગ નામ",
            "unlimited_access": False,
        }
        self.store = {
            "wallets": {"w1": {"id": "w1", "user_id": "u_wp_1", "balance": 5}},
            "cases": {
                "case_wp_1": {
                    "id": "case_wp_1",
                    "user_id": "u_wp_1",
                    "court_name": "chief_judicial_magistrate_0abfd0",
                    "district": "gandhinagar",
                    "taluka": "kalol",
                    "case_type": "regular_civil_suit",
                    "case_number": "101/2025",
                    "party_name": "રમેશભાઈ પટેલ",
                    "opposite_party": "મહેશભાઈ શાહ",
                    "party_1_role": "complainant",
                    "party_2_role": "accused",
                }
            },
            "applications": {},
            "drafts": {},
            "transactions": {},
            "templates": {},
            "settings": {},
        }
        self.mem_db = _MemDB(self.store)

    def _base_values(self, **overrides):
        vals = {
            "court": "chief_judicial_magistrate_0abfd0",
            "court_name": "chief_judicial_magistrate_0abfd0",
            "district": "gandhinagar",
            "taluka": "kalol",
            "case_type": "regular_civil_suit",
            "case_number": "101/2025",
            "party_1_role": "complainant",
            "party_1_name": "રમેશભાઈ પટેલ",
            "party_2_role": "accused",
            "party_2_name": "મહેશભાઈ શાહ",
            "advocate_for": "complainant",
            "date": "2025-11-20",
        }
        vals.update(overrides)
        return vals

    async def test_01_registration_and_civil_criminal_categories(self):
        tpl = server._get_canonical_withdraw_purshis_template()
        self.assertIsNotNone(tpl)
        self.assertEqual(tpl["name_gu"], "વિડ્રો પુરસીસ")
        self.assertEqual(tpl["name_en"], "Withdrawal Purshis")
        self.assertIn("Civil", tpl["categories"])
        self.assertIn("Criminal", tpl["categories"])
        self.assertIn(tpl["id"], [t["id"] for t in seed_data.TEMPLATES])

        server.invalidate_published_templates_cache()
        transport = ASGITransport(app=server.app)
        with patch.object(server, "db", self.mem_db):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                for cat in (None, "Civil", "Criminal", "General"):
                    params = {"category": cat} if cat is not None else None
                    resp = await client.get("/api/templates", params=params)
                    self.assertEqual(resp.status_code, 200, f"GET /api/templates failed for {cat}")
                    self.assertIn("withdraw_purshis", [x.get("id") for x in resp.json()], f"Missing in category {cat}")

    async def test_02_taluka_district_ordering_and_optional_taluka(self):
        with patch.object(server, "db", self.mem_db):
            ctx_gu = await server.build_render_context(
                self.user, None, self._base_values(district="gandhinagar", taluka="kalol"),
                "gu", template_id="withdraw_purshis"
            )
            self.assertEqual(ctx_gu["taluka_place"], "કલોલ, ગાંધીનગર")
            self.assertEqual(ctx_gu["place"], "કલોલ, ગાંધીનગર")

            ctx_en = await server.build_render_context(
                self.user, None, self._base_values(district="gandhinagar", taluka="kalol"),
                "en", template_id="withdraw_purshis"
            )
            self.assertEqual(ctx_en["taluka_place"], "Kalol, Gandhinagar")
            self.assertEqual(ctx_en["place"], "Kalol, Gandhinagar")

            ctx_opt = await server.build_render_context(
                self.user, None, self._base_values(district="gandhinagar", taluka=""),
                "en", template_id="withdraw_purshis"
            )
            self.assertEqual(ctx_opt["taluka_place"], "Gandhinagar")
            self.assertEqual(ctx_opt["place"], "Gandhinagar")

    async def test_03_all_six_advocate_roles_and_signatures(self):
        cases = [
            ("complainant", "ફરિયાદી", "ફરિયાદી ના એડવોકેટ.", "Complainant", "Advocate for the Complainant."),
            ("applicant", "અરજદાર", "અરજદાર ના એડવોકેટ.", "Applicant", "Advocate for the Applicant."),
            ("plaintiff", "વાદી", "વાદી ના એડવોકેટ.", "Plaintiff", "Advocate for the Plaintiff."),
            ("accused", "આરોપી", "આરોપી ના એડવોકેટ.", "Accused", "Advocate for the Accused."),
            ("opponent", "સામાવાળા", "સામાવાળા ના એડવોકેટ.", "Opponent", "Advocate for the Opponent."),
            ("defendant", "પ્રતિવાદી", "પ્રતિવાદી ના એડવોકેટ.", "Defendant", "Advocate for the Defendant."),
        ]
        with patch.object(server, "db", self.mem_db):
            for adv_for, gu_role, gu_sig, en_role, en_sig in cases:
                prev_gu = await server.preview_application(
                    server.GenerateReq(template_id="withdraw_purshis", language="gu", values=self._base_values(advocate_for=adv_for)),
                    user=self.user,
                )
                self.assertIn(f"સદર કામમા અમો {gu_role}ના એડવોકેટ આપ નામદાર કોર્ટમાં પુરસીસ આપીએ છીએ કે...", prev_gu["content"])
                self.assertIn("ઘરમેળે રાજીખુશીથી સમાધાન કરેલ હોઈ", prev_gu["content"])
                self.assertNotIn("લાલચ વગર", prev_gu["content"])
                self.assertIn(gu_sig, prev_gu["content"])
                self.assertNotIn("Some Unrelated", prev_gu["content"])
                self.assertNotIn("{{", prev_gu["content"])

                prev_en = await server.preview_application(
                    server.GenerateReq(
                        template_id="withdraw_purshis",
                        language="en",
                        values=self._base_values(advocate_for=adv_for, party_1_name="Ramesh Patel", party_2_name="Mahesh Shah"),
                    ),
                    user=self.user,
                )
                self.assertIn(f"through the Advocate for the {en_role}", prev_en["content"])
                self.assertIn(en_sig, prev_en["content"])
                self.assertNotIn("{{", prev_en["content"])

    async def test_04_validation_rejects_cleared_or_empty_required_fields(self):
        tpl = server._get_canonical_withdraw_purshis_template()
        with patch.object(server, "db", self.mem_db):
            for key in ("court_name", "district", "case_type", "case_number", "party_1_name", "party_2_name", "advocate_for", "date"):
                vals = self._base_values()
                if key == "court_name":
                    vals["court"] = ""
                    vals["court_name"] = ""
                else:
                    vals[key] = ""
                for lang in ("gu", "en"):
                    ctx = await server.build_render_context(self.user, None, vals, lang, template_id="withdraw_purshis")
                    with self.assertRaises(HTTPException, msg=f"Expected 400 when {key} is empty ({lang})"):
                        server.validate_template_requirements(tpl, ctx, language=lang, raw_values=vals)

    async def test_05_gujarati_and_english_pdf_generation_and_margins(self):
        with patch.object(server, "db", self.mem_db):
            res_gu = await server.preview_application(
                server.GenerateReq(
                    template_id="withdraw_purshis",
                    language="gu",
                    values=self._base_values(case_type="criminal_case", case_number="555/2025", advocate_for="applicant"),
                ),
                user=self.user,
            )
            pdf_gu = base64.b64decode(res_gu["pdf_base64"])
            self.assertTrue(pdf_gu.startswith(b"%PDF"))

            res_en = await server.preview_application(
                server.GenerateReq(
                    template_id="withdraw_purshis",
                    language="en",
                    values=self._base_values(
                        district="gandhinagar",
                        taluka="",
                        case_type="regular_civil_suit",
                        case_number="777/2025",
                        party_1_role="plaintiff",
                        party_1_name="Rameshbhai Patel",
                        party_2_role="defendant",
                        party_2_name="Maheshbhai Shah",
                        advocate_for="plaintiff",
                        date="15/08/2025",
                    ),
                ),
                user=self.user,
            )
            pdf_en = base64.b64decode(res_en["pdf_base64"])
            self.assertTrue(pdf_en.startswith(b"%PDF"))

            if not _HAS_POPPLER and _pypdfium2 is None:
                self.skipTest("Neither Poppler CLI nor pypdfium2 is installed for PDF page/text checks (%PDF verified).")

            self.assertGreaterEqual(_pdf_page_count(pdf_gu), 1)
            txt_gu = re.sub(r"\s+", " ", _extract_pdf_text(pdf_gu))
            self.assertIn("મુકામ :- કલોલ, ગાંધીનગર", txt_gu)
            self.assertIn("ક્રિમિનલ કેસ નં. : 555/2025", txt_gu)
            self.assertIn("વિડ્રો પુરસીસ", txt_gu)
            self.assertIn("સદર કામમા અમો અરજદારના એડવોકેટ આપ નામદાર કોર્ટમાં પુરસીસ આપીએ છીએ કે...", txt_gu)
            self.assertIn("ઘરમેળે રાજીખુશીથી સમાધાન કરેલ હોઈ, વધુમાં અમોએ અમારી સ્વતંત્ર ઇચ્છાથી તથા કોઈપણ જાતના દબાણ કે ધાક-ધમકી વગર સમાધાન કરેલ છે જેથી અમો સદર કેસ આગળ ચલાવવા માંગતા નથી જે અનુસંધાને સદર કેસ પરત ખેંચીએ છીએ. જે આ વિડ્રો પુરસીસથી જાહેર કરીએ છીએ.", txt_gu)
            self.assertIn("અરજદાર ના એડવોકેટ.", txt_gu)

            self.assertGreaterEqual(_pdf_page_count(pdf_en), 1)
            txt_en = re.sub(r"\s+", " ", _extract_pdf_text(pdf_en))
            self.assertIn("IN THE COURT OF THE HON'BLE CHIEF JUDICIAL MAGISTRATE,", txt_en)
            self.assertIn("Place: Gandhinagar", txt_en)
            self.assertIn("Regular Civil Suit No. : 777/2025", txt_en)
            self.assertIn("WITHDRAWAL PURSHIS", txt_en)
            self.assertIn("present case bearing Regular Civil Suit No. 777/2025", txt_en)
            self.assertIn("Date : 15/08/2025", txt_en)
            self.assertIn("Advocate for the Plaintiff.", txt_en)

    @unittest.skipUnless(_HAS_POPPLER, "Poppler CLI tools (pdfinfo/pdftotext) unavailable on PATH; %PDF and pypdfium2 page/text checks passed in test_05")
    async def test_05b_poppler_bbox_layout_margins(self):
        with patch.object(server, "db", self.mem_db):
            res_gu = await server.preview_application(
                server.GenerateReq(
                    template_id="withdraw_purshis",
                    language="gu",
                    values=self._base_values(case_type="criminal_case", case_number="555/2025", advocate_for="applicant"),
                ),
                user=self.user,
            )
            pdf_gu = base64.b64decode(res_gu["pdf_base64"])
            self.assertTrue(pdf_gu.startswith(b"%PDF"))
            bbox_gu = _extract_pdf_bbox(pdf_gu)
            xs = [float(x) for x in re.findall(r'xMin="([0-9.]+)"', bbox_gu)]
            xmaxs = [float(x) for x in re.findall(r'xMax="([0-9.]+)"', bbox_gu)]
            ys = [float(y) for y in re.findall(r'yMin="([0-9.]+)"', bbox_gu)]
            ymaxs = [float(y) for y in re.findall(r'yMax="([0-9.]+)"', bbox_gu)]
            self.assertGreaterEqual(min(xs), 110.0)
            self.assertLessEqual(max(xmaxs), 595.28 - 110.0)
            self.assertGreaterEqual(min(ys), 54.0)
            self.assertLessEqual(max(ymaxs), 841.89 - 54.0)

    async def test_06_draft_save_reopen_edit_vault_no_duplicate_no_extra_credit(self):
        with patch.object(server, "db", self.mem_db):
            # 1) Save draft with custom date & optional cleared taluka
            await server.save_draft(
                server.DraftSave(
                    template_id="withdraw_purshis",
                    case_id="case_wp_1",
                    language="gu",
                    values=self._base_values(date="15/08/2025", taluka=""),
                ),
                user=self.user,
            )
            drafts = await server.list_drafts(user=self.user)
            self.assertEqual(len(drafts), 1)
            self.assertEqual(drafts[0]["values"]["date"], "15/08/2025")
            self.assertEqual(drafts[0]["values"]["taluka"], "")

            # 2) Download creates Vault record and consumes 1 credit (5 -> 4)
            dl = await server.download_application(
                server.DownloadReq(
                    template_id="withdraw_purshis",
                    case_id="case_wp_1",
                    language="gu",
                    format="pdf",
                    values=self._base_values(date="15/08/2025", advocate_for="plaintiff"),
                    form_values=self._base_values(date="15/08/2025", advocate_for="plaintiff"),
                    filename="Withdrawal Purshis",
                ),
                user=self.user,
            )
            app_id = dl["application_id"]
            self.assertEqual(len(self.store["applications"]), 1)
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4)

            # 3) Reopen & edit Vault app -> no duplicate Vault item & no extra credit charge
            fetched = await server.get_application(app_id, user=self.user)
            self.assertEqual(fetched["form_values"]["date"], "15/08/2025")
            await server.update_application(
                app_id,
                server.ApplicationUpdateReq(
                    template_id="withdraw_purshis",
                    case_id="case_wp_1",
                    language="en",
                    values=self._base_values(date="15/08/2025", advocate_for="accused"),
                    form_values=self._base_values(date="15/08/2025", advocate_for="accused"),
                    filename="Withdrawal Purshis Edited",
                ),
                user=self.user,
            )
            self.assertEqual(len(self.store["applications"]), 1)
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4)
            self.assertEqual(self.store["applications"][app_id]["form_values"]["advocate_for"], "accused")


if __name__ == "__main__":
    unittest.main()
