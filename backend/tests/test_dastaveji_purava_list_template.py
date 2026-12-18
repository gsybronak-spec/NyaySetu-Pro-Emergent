# -*- coding: utf-8 -*-
"""Comprehensive End-to-End Tests for 'dastaveji_purava_list' (દસ્તાવેજી પુરાવા લીસ્ટ / List of Documentary Evidence)."""

import base64
import io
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

import doc_generator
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


class TestDastavejiPuravaListEndToEnd(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = {
            "id": "u_dp_1",
            "name": "Adv. Ronak Solanki",
            "advocate_name_en": "Adv. Ronak Solanki",
            "advocate_name_gu": "એડવોકેટ રોનક સોલંકી",
            "email": "adv@example.com",
            "mobile": "9876543210",
            "bar_council_no": "G/1234/2020",
            "unlimited_access": False,
        }
        self.store = {
            "wallets": {
                "w1": {"id": "w1", "user_id": "u_dp_1", "balance": 5},
            },
            "cases": {
                "case_dp_1": {
                    "id": "case_dp_1",
                    "user_id": "u_dp_1",
                    "court_name": "chief_judicial_magistrate_0abfd0",
                    "district": "gandhinagar",
                    "taluka": "kalol",
                    "case_type": "criminal_case",
                    "case_number": "245/2025",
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
            "evidence_items": [
                {"description": "મૂળ કરારનામાની પ્રમાણિત નકલ", "date": "15/08/2025"},
                {"description": "બેંક ખાતાનું સ્ટેટમેન્ટ (માર્ચ ૨૦૨૫)", "date": "2025-03-31"},
            ],
            "date": "2025-10-12",
        }
        vals.update(overrides)
        return vals

    async def test_01_registration_and_civil_criminal_categories(self):
        tpl = server._get_canonical_dastaveji_purava_list_template()
        self.assertIsNotNone(tpl)
        self.assertEqual(tpl["name_gu"], "દસ્તાવેજી પુરાવા લીસ્ટ")
        self.assertEqual(tpl["name_en"], "List of Documentary Evidence")
        self.assertIn("Civil", tpl["categories"])
        self.assertIn("Criminal", tpl["categories"])
        self.assertIn(tpl["id"], [t["id"] for t in seed_data.TEMPLATES])

        server.invalidate_published_templates_cache()
        transport = ASGITransport(app=server.app)
        with patch.object(server, "db", self.mem_db):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                for label, cat in [("All", None), ("Civil", "Civil"), ("Criminal", "Criminal"), ("General", "General")]:
                    params = {"category": cat} if cat is not None else None
                    resp = await client.get("/api/templates", params=params)
                    self.assertEqual(resp.status_code, 200, f"GET /api/templates failed for {label}")
                    ids = [item.get("id") for item in resp.json()]
                    self.assertIn("dastaveji_purava_list", ids, f"Missing in category {label}")

    async def test_02_taluka_district_ordering_and_validation(self):
        with patch.object(server, "db", self.mem_db):
            # Case A: Taluka selected -> Taluka first, District second
            ctx_with_tal = await server.build_render_context(
                self.user, None, self._base_values(district="gandhinagar", taluka="kalol"),
                "gu", template_id="dastaveji_purava_list"
            )
            self.assertEqual(ctx_with_tal["taluka_place"], "કલોલ, ગાંધીનગર")
            self.assertEqual(ctx_with_tal["place"], "કલોલ, ગાંધીનગર")

            ctx_with_tal_en = await server.build_render_context(
                self.user, None, self._base_values(district="gandhinagar", taluka="kalol"),
                "en", template_id="dastaveji_purava_list"
            )
            self.assertEqual(ctx_with_tal_en["taluka_place"], "Kalol, Gandhinagar")
            self.assertEqual(ctx_with_tal_en["place"], "Kalol, Gandhinagar")

            # Case B: Optional Taluka omitted -> District only
            ctx_no_tal = await server.build_render_context(
                self.user, None, self._base_values(district="gandhinagar", taluka=""),
                "gu", template_id="dastaveji_purava_list"
            )
            self.assertEqual(ctx_no_tal["taluka_place"], "ગાંધીનગર")
            self.assertEqual(ctx_no_tal["place"], "ગાંધીનગર")

            # Case C: Mismatched Taluka belonging to another district must be cleared
            ctx_mismatch = await server.build_render_context(
                self.user, None, self._base_values(district="ahmedabad", taluka="kalol"),
                "en", template_id="dastaveji_purava_list"
            )
            self.assertEqual(ctx_mismatch["taluka_place"], "Ahmedabad")
            self.assertEqual(ctx_mismatch["place"], "Ahmedabad")

    async def test_03_all_six_advocate_side_signatures(self):
        cases = [
            ("complainant", "ફરિયાદી", "ફરિયાદીની સહી.", "Complainant", "Complainant's Signature."),
            ("applicant", "અરજદાર", "અરજદારની સહી.", "Applicant", "Applicant's Signature."),
            ("plaintiff", "વાદી", "વાદીની સહી.", "Plaintiff", "Plaintiff's Signature."),
            ("accused", "આરોપી", "આરોપીની સહી.", "Accused", "Accused's Signature."),
            ("opponent", "સામાવાળા", "સામાવાળાની સહી.", "Opponent", "Opponent's Signature."),
            ("defendant", "પ્રતિવાદી", "પ્રતિવાદીની સહી.", "Defendant", "Defendant's Signature."),
        ]
        with patch.object(server, "db", self.mem_db):
            for adv_for, gu_role, gu_sig, en_role, en_sig in cases:
                req_gu = server.GenerateReq(
                    template_id="dastaveji_purava_list",
                    language="gu",
                    values=self._base_values(advocate_for=adv_for),
                )
                prev_gu = await server.preview_application(req_gu, user=self.user)
                self.assertIn(f"સદર કામમાં અમો {gu_role} તરફે", prev_gu["content"])
                self.assertIn(gu_sig, prev_gu["content"])

                req_en = server.GenerateReq(
                    template_id="dastaveji_purava_list",
                    language="en",
                    values=self._base_values(
                        advocate_for=adv_for,
                        party_1_name="Rameshbhai Patel",
                        party_2_name="Maheshbhai Shah",
                        evidence_items=[{"description": "Original Sale Deed", "date": "12/01/2025"}],
                    ),
                )
                prev_en = await server.preview_application(req_en, user=self.user)
                self.assertIn(f"on behalf of the {en_role}", prev_en["content"])
                self.assertIn(en_sig, prev_en["content"])
                self.assertIn("CHIEF JUDICIAL MAGISTRATE", prev_en["blocks"][0]["text"])

    async def test_04_validation_rejections(self):
        tpl = server._get_canonical_dastaveji_purava_list_template()
        with patch.object(server, "db", self.mem_db):
            invalid_payloads = [
                ("0 rows", self._base_values(evidence_items=[])),
                ("missing desc", self._base_values(evidence_items=[{"description": "   ", "date": "10/10/2025"}])),
                ("missing row date", self._base_values(evidence_items=[{"description": "Valid Doc", "date": ""}])),
                ("missing advocate_for", self._base_values(advocate_for="")),
                ("missing app date", self._base_values(date="")),
            ]
            for label, vals in invalid_payloads:
                for lang in ("gu", "en"):
                    ctx = await server.build_render_context(self.user, None, vals, lang, template_id="dastaveji_purava_list")
                    with self.assertRaises(HTTPException, msg=f"Expected rejection for {label} ({lang})"):
                        server.validate_template_requirements(tpl, ctx, language=lang, raw_values=vals)

    async def test_05_dynamic_rows_pdf_generation_and_multipage_margins(self):
        # 16 rows with long descriptions to force natural multi-page table break & header repeat
        many_rows = [
            {
                "description": f"દસ્તાવેજ નં. {i} - કલમ ૧૩૮ મુજબ નોટિસ, પોસ્ટલ રસીદ તથા બેંક રિટર્ન મેમોની અસલ નકલ (પૃષ્ઠ {i})",
                "date": f"{(i % 28) + 1:02d}/06/2025",
            }
            for i in range(1, 17)
        ]
        # Verify deleting middle row (index 5) leaves 15 rows numbered ૧..૧૫ continuously
        reduced_rows = [r for idx, r in enumerate(many_rows) if idx != 5]
        self.assertEqual(len(reduced_rows), 15)

        with patch.object(server, "db", self.mem_db):
            # 1) Gujarati Multi-page PDF with 15 rows
            prev_gu = await server.preview_application(
                server.GenerateReq(
                    template_id="dastaveji_purava_list",
                    language="gu",
                    values=self._base_values(evidence_items=reduced_rows, advocate_for="applicant"),
                ),
                user=self.user,
            )
            pdf_gu = base64.b64decode(prev_gu["pdf_base64"])
            self.assertTrue(pdf_gu.startswith(b"%PDF"))

            # 2) English PDF with custom Case Type & District-only (no Taluka)
            prev_en = await server.preview_application(
                server.GenerateReq(
                    template_id="dastaveji_purava_list",
                    language="en",
                    values=self._base_values(
                        district="gandhinagar",
                        taluka="",
                        case_type="other",
                        case_type_id="other",
                        case_type_custom="Commercial Summary Suit",
                        party_1_role="plaintiff",
                        party_1_name="Rameshbhai Patel",
                        party_2_role="defendant",
                        party_2_name="Maheshbhai Shah",
                        advocate_for="defendant",
                        evidence_items=[
                            {"description": "Original Invoice & Delivery Challan", "date": "14/02/2025"},
                            {"description": "GST Return Copy GSTR-1", "date": "2025-03-10"},
                        ],
                        date="25/11/2025",
                    ),
                ),
                user=self.user,
            )
            pdf_en = base64.b64decode(prev_en["pdf_base64"])
            self.assertTrue(pdf_en.startswith(b"%PDF"))

            if not _HAS_POPPLER and _pypdfium2 is None:
                self.skipTest("Neither Poppler CLI nor pypdfium2 is installed for PDF page/text checks (%PDF verified).")

            self.assertGreaterEqual(_pdf_page_count(pdf_gu), 2, "15 detailed rows should flow cleanly across >= 2 pages")
            norm_gu = re.sub(r"\s+", " ", _extract_pdf_text(pdf_gu))
            self.assertIn("મુકામ :- કલોલ, ગાંધીનગર", norm_gu)
            self.assertIn("બાબત :- દસ્તાવેજી પુરાવા લીસ્ટ", norm_gu)
            self.assertIn("અરજદારની સહી.", norm_gu)
            self.assertIn("૧૫", norm_gu)
            # Check repeated table header across pages (appears at least twice)
            self.assertGreaterEqual(norm_gu.count("દસ્તાવેજની વિગત"), 2)

            self.assertGreaterEqual(_pdf_page_count(pdf_en), 1)
            norm_en = re.sub(r"\s+", " ", _extract_pdf_text(pdf_en))
            self.assertIn("IN THE COURT OF THE HON'BLE CHIEF JUDICIAL MAGISTRATE,", norm_en)
            self.assertIn("Place: Gandhinagar", norm_en)
            self.assertIn("Commercial Summary Suit No. : 101/2025", norm_en)
            self.assertIn("SUBJECT: LIST OF DOCUMENTARY EVIDENCE", norm_en)
            self.assertIn("on behalf of the Defendant", norm_en)
            self.assertIn("Defendant's Signature.", norm_en)
            self.assertIn("25/11/2025", norm_en)

    @unittest.skipUnless(_HAS_POPPLER, "Poppler CLI tools (pdfinfo/pdftotext) unavailable on PATH; %PDF and pypdfium2 page/text checks passed in test_05")
    async def test_05b_poppler_bbox_layout_margins(self):
        rows = [
            {
                "description": f"દસ્તાવેજ નં. {i} - કલમ ૧૩૮ મુજબ નોટિસ, પોસ્ટલ રસીદ તથા બેંક રિટર્ન મેમોની અસલ નકલ (પૃષ્ઠ {i})",
                "date": f"{(i % 28) + 1:02d}/06/2025",
            }
            for i in range(1, 16)
        ]
        with patch.object(server, "db", self.mem_db):
            prev_gu = await server.preview_application(
                server.GenerateReq(
                    template_id="dastaveji_purava_list",
                    language="gu",
                    values=self._base_values(evidence_items=rows, advocate_for="applicant"),
                ),
                user=self.user,
            )
            pdf_gu = base64.b64decode(prev_gu["pdf_base64"])
            self.assertTrue(pdf_gu.startswith(b"%PDF"))
            bbox_xml = _extract_pdf_bbox(pdf_gu)
            xs = [float(x) for x in re.findall(r'xMin="([0-9.]+)"', bbox_xml)]
            xmaxs = [float(x) for x in re.findall(r'xMax="([0-9.]+)"', bbox_xml)]
            ys = [float(y) for y in re.findall(r'yMin="([0-9.]+)"', bbox_xml)]
            ymaxs = [float(y) for y in re.findall(r'yMax="([0-9.]+)"', bbox_xml)]
            self.assertGreaterEqual(min(xs), 110.0, f"Left margin violated: xMin={min(xs)}")
            self.assertLessEqual(max(xmaxs), 595.28 - 110.0, f"Right margin violated: xMax={max(xmaxs)}")
            self.assertGreaterEqual(min(ys), 54.0, f"Top margin violated: yMin={min(ys)}")
            self.assertLessEqual(max(ymaxs), 841.89 - 54.0, f"Bottom margin violated: yMax={max(ymaxs)}")

    async def test_06_draft_case_linking_vault_reedit_and_credits(self):
        with patch.object(server, "db", self.mem_db):
            # 1) Save draft with 2 evidence items & non-today date
            draft_payload = server.DraftSave(
                template_id="dastaveji_purava_list",
                case_id="case_dp_1",
                language="gu",
                values=self._base_values(date="15/08/2025"),
            )
            await server.save_draft(draft_payload, user=self.user)
            drafts = await server.list_drafts(user=self.user)
            self.assertEqual(len(drafts), 1)
            self.assertEqual(drafts[0]["values"]["date"], "15/08/2025")
            self.assertEqual(len(drafts[0]["values"]["evidence_items"]), 2)

            # 2) Initial Download with Case Linking -> saves to Vault & deducts 1 credit (5 -> 4)
            dl_req = server.DownloadReq(
                template_id="dastaveji_purava_list",
                case_id="case_dp_1",
                language="gu",
                format="pdf",
                values=self._base_values(date="15/08/2025", advocate_for="accused"),
                form_values=self._base_values(date="15/08/2025", advocate_for="accused"),
                filename="Dastaveji Purava List",
            )
            dl_res = await server.download_application(dl_req, user=self.user)
            app_id = dl_res["application_id"]
            self.assertEqual(len(self.store["applications"]), 1)
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4)

            # 3) Reopen saved Vault application -> date and evidence rows intact
            fetched = await server.get_application(app_id, user=self.user)
            self.assertEqual(fetched["form_values"]["date"], "15/08/2025")
            self.assertEqual(len(fetched["form_values"]["evidence_items"]), 2)

            # 4) Update saved Vault app with a 3rd evidence row (no duplicate, no extra credit deduction)
            updated_vals = self._base_values(
                date="15/08/2025",
                advocate_for="accused",
                evidence_items=[
                    {"description": "મૂળ કરારનામાની પ્રમાણિત નકલ", "date": "15/08/2025"},
                    {"description": "બેંક ખાતાનું સ્ટેટમેન્ટ (માર્ચ ૨૦૨૫)", "date": "2025-03-31"},
                    {"description": "નવો ઉમેરેલ દસ્તાવેજ - મેડીકલ સર્ટીફીકેટ", "date": "01/09/2025"},
                ],
            )
            await server.update_application(
                app_id,
                server.ApplicationUpdateReq(
                    template_id="dastaveji_purava_list",
                    case_id="case_dp_1",
                    language="gu",
                    values=updated_vals,
                    form_values=updated_vals,
                    filename="Dastaveji Purava List Updated",
                ),
                user=self.user,
            )
            self.assertEqual(len(self.store["applications"]), 1, "Update must not duplicate Vault record")
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4, "Update must not deduct extra credit")
            self.assertEqual(len(self.store["applications"][app_id]["form_values"]["evidence_items"]), 3)


if __name__ == "__main__":
    unittest.main()
