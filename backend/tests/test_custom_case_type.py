# -*- coding: utf-8 -*-
"""End-to-End Backend Regression Tests for Custom Case Type ('Other / અન્ય') Support.

Covers:
- Direct Template mode with Other + custom value (EN & GU, trimmed, never literal 'Other'/'અન્ય')
- Predefined Case Type retains existing localized behavior and ignores stale custom values
- Saved Case mode with case_type_id='other' and case_type_custom
- Validation rejection of empty / whitespace-only custom Case Type (EN & GU)
- Document preview content & block classification (case_details alignment)
- English & Gujarati actual PDF generation containing custom Case Type text
- Vault save, fetch, re-edit/update, and re-download preserving custom value without duplicates or extra credit deductions
"""

import base64
import io
import os
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Provide lightweight fallback mocks for server-only packages if absent locally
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

import doc_generator
import server


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    try:
        from pdfminer.high_level import extract_text
        return extract_text(io.BytesIO(pdf_bytes))
    except Exception:
        return subprocess.check_output(["pdftotext", "-", "-"], input=pdf_bytes).decode("utf-8", errors="ignore")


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


class TestCustomCaseTypeEndToEnd(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user = {
            "id": "u_ct_1",
            "name": "Adv. Ronak Solanki",
            "advocate_name_en": "Adv. Ronak Solanki",
            "advocate_name_gu": "એડવોકેટ રોનક સોલંકી",
            "mobile": "9898000001",
        }
        self.template_doc = {
            "id": "custom_ct_test_tpl",
            "template_id": "custom_ct_test_tpl",
            "name_en": "EXEMPTION APPLICATION",
            "name_gu": "હાજરી માફી અરજી",
            "version": 1,
            "is_published": True,
            "fields": [
                {"key": "court_name", "label_en": "Court", "label_gu": "કોર્ટ", "type": "text", "required": True},
                {"key": "case_type", "label_en": "Case Type", "label_gu": "કેસનો પ્રકાર", "type": "select", "required": True},
                {"key": "case_number", "label_en": "Case Number", "label_gu": "કેસ નંબર", "type": "text", "required": True},
                {"key": "reason", "label_en": "Reason", "label_gu": "કારણ", "type": "text", "required": False},
            ],
            "content_en": (
                "IN THE COURT OF THE {{court_name}}\n\n"
                "{{case_type}} No. : {{case_number}}\n\n"
                "{{party_1_name}} ... {{party_1_role}}\n"
                "VERSUS\n"
                "{{party_2_name}} ... {{party_2_role}}\n\n"
                "EXEMPTION APPLICATION\n\n"
                "It is submitted that the applicant could not remain present today.\n\n"
                "Date: {{date}}\nPlace: {{place}}\n\n"
                "{{advocate_name}}"
            ),
            "content_gu": (
                "મહેરબાન {{court_name}} સાહેબશ્રીની કોર્ટમાં,\n\n"
                "{{case_type}} નં. : {{case_number}}\n\n"
                "{{party_1_name}} ... {{party_1_role}}\n"
                "વિરુદ્ધ\n"
                "{{party_2_name}} ... {{party_2_role}}\n\n"
                "હાજરી માફી અરજી\n\n"
                "સદરહુ કામે અરજદાર આજરોજ કોર્ટમાં હાજર રહી શકેલ નથી.\n\n"
                "તારીખ : {{date}}\nસ્થળ : {{place}}\n\n"
                "{{advocate_name}}"
            ),
            "settings": {"page_size": "A4"},
        }
        self.store = {
            "templates": {"custom_ct_test_tpl": self.template_doc},
            "cases": {
                "case_other_1": {
                    "id": "case_other_1",
                    "user_id": "u_ct_1",
                    "case_type_id": "other",
                    "case_type_custom": "Motor Accident Claim Petition",
                    "case_number": "MACP/202/2026",
                    "party_name": "Rameshbhai Patel",
                    "opposite_party": "National Insurance Co.",
                    "court": "MACT Tribunal, Ahmedabad",
                    "district_id": "ahmedabad",
                    "application_count": 0,
                }
            },
            "wallets": {"w1": {"id": "w1", "user_id": "u_ct_1", "balance": 5, "total_used": 0}},
            "applications": {},
            "transactions": {},
            "drafts": {},
            "settings": {},
        }
        self.mem_db = _MemDB(self.store)

    async def test_01_build_render_context_direct_other_en_and_gu(self):
        ctx_en = await server.build_render_context(
            self.user,
            None,
            {"case_type": "other", "case_type_custom": "  Consumer Complaint  "},
            "en",
        )
        self.assertEqual(ctx_en["case_type"], "Consumer Complaint")
        self.assertNotEqual(ctx_en["case_type"], "Other")

        ctx_gu = await server.build_render_context(
            self.user,
            None,
            {"case_type": "અન્ય", "case_type_custom": "  કન્ઝ્યુમર ફરિયાદ  "},
            "gu",
        )
        self.assertEqual(ctx_gu["case_type"], "કન્ઝ્યુમર ફરિયાદ")
        self.assertNotEqual(ctx_gu["case_type"], "અન્ય")

    async def test_02_build_render_context_predefined_ignores_stale_custom(self):
        ctx_en = await server.build_render_context(
            self.user,
            None,
            {"case_type": "civil_suit", "case_type_custom": "Stale Custom Type"},
            "en",
        )
        self.assertEqual(ctx_en["case_type"], "Civil Suit")
        self.assertNotIn("case_type_custom", ctx_en)

        ctx_gu = await server.build_render_context(
            self.user,
            None,
            {"case_type": "civil_suit", "case_type_custom": "Stale Custom Type"},
            "gu",
        )
        self.assertEqual(ctx_gu["case_type"], "સિવિલ સૂટ")
        self.assertNotIn("case_type_custom", ctx_gu)

    async def test_03_build_render_context_saved_case_other(self):
        saved_case = self.store["cases"]["case_other_1"]
        ctx = await server.build_render_context(self.user, saved_case, {}, "en")
        self.assertEqual(ctx["case_type"], "Motor Accident Claim Petition")
        self.assertNotEqual(ctx["case_type"], "Other")

        ctx2 = await server.build_render_context(
            self.user, saved_case, {"case_type": "other"}, "gu"
        )
        self.assertEqual(ctx2["case_type"], "Motor Accident Claim Petition")
        self.assertNotIn(ctx2["case_type"], ("Other", "અન્ય"))

    async def test_04_validation_rejects_empty_and_whitespace_custom_case_type(self):
        with patch.object(server, "db", self.mem_db):
            for lang, expected_word in (("en", "custom case type"), ("gu", "કેસનો પ્રકાર")):
                for bad_custom in ("", "   \t  "):
                    req = server.GenerateReq(
                        template_id="custom_ct_test_tpl",
                        language=lang,
                        values={
                            "court_name": "City Civil Judge, Ahmedabad",
                            "case_type": "other",
                            "case_type_custom": bad_custom,
                            "case_number": "101/2026",
                        },
                    )
                    with self.assertRaises(HTTPException) as cm:
                        await server.preview_application(req, user=self.user)
                    self.assertEqual(cm.exception.status_code, 400)
                    self.assertIn(expected_word, cm.exception.detail)

            optional_tpl = dict(self.template_doc)
            optional_tpl["id"] = "optional_ct_tpl"
            optional_tpl["fields"] = [
                {"key": "case_type", "label_en": "Case Type", "label_gu": "કેસનો પ્રકાર", "type": "select", "required": False},
            ]
            self.store["templates"]["optional_ct_tpl"] = optional_tpl
            with self.assertRaises(HTTPException) as cm_opt:
                await server.preview_application(
                    server.GenerateReq(
                        template_id="optional_ct_tpl",
                        language="en",
                        values={"case_type": "other", "case_type_custom": "   "},
                    ),
                    user=self.user,
                )
            self.assertEqual(cm_opt.exception.status_code, 400)

    async def test_05_preview_and_pdf_render_custom_case_type_en_and_gu(self):
        with patch.object(server, "db", self.mem_db):
            # English preview + PDF
            prev_en = await server.preview_application(
                server.GenerateReq(
                    template_id="custom_ct_test_tpl",
                    language="en",
                    values={
                        "court_name": "Senior Civil Judge, Ahmedabad",
                        "district": "Ahmedabad",
                        "case_type": "Consumer Complaint",
                        "case_type_id": "other",
                        "case_type_custom": "Consumer Complaint",
                        "case_number": "455/2026",
                        "party_1_name": "Ramesh Patel",
                        "party_1_role": "Complainant",
                        "party_2_name": "ABC Electronics",
                        "party_2_role": "Opponent",
                        "date": "07-12-2026",
                    },
                ),
                user=self.user,
            )
            self.assertIn("Consumer Complaint No. : 455/2026", prev_en["content"])
            self.assertNotIn("Other No.", prev_en["content"])
            case_blocks = [b for b in prev_en["blocks"] if b.get("section") == "case_details"]
            self.assertTrue(case_blocks, "Custom case type line must classify as right-aligned case_details block")
            self.assertEqual(case_blocks[0]["align"], "right")

            en_pdf_bytes = base64.b64decode(prev_en["pdf_base64"])
            self.assertTrue(en_pdf_bytes.startswith(b"%PDF"))
            en_text = _extract_pdf_text(en_pdf_bytes)
            self.assertIn("Consumer Complaint No. : 455/2026", en_text)
            self.assertNotIn("Other No.", en_text)

            # Gujarati preview + PDF
            prev_gu = await server.preview_application(
                server.GenerateReq(
                    template_id="custom_ct_test_tpl",
                    language="gu",
                    values={
                        "court_name": "સિનિયર સિવિલ જજ, અમદાવાદ",
                        "district": "અમદાવાદ",
                        "case_type": "other",
                        "case_type_custom": "ગ્રાહક તકરાર ફરિયાદ",
                        "case_number": "૪૫૫/૨૦૨૬",
                        "party_1_name": "રમેશભાઈ પટેલ",
                        "party_1_role": "ફરિયાદી",
                        "party_2_name": "એબીસી ઇલેક્ટ્રોનિક્સ",
                        "party_2_role": "સામાવાળા",
                        "date": "07-12-2026",
                    },
                ),
                user=self.user,
            )
            self.assertIn("ગ્રાહક તકરાર ફરિયાદ નં. : ૪૫૫/૨૦૨૬", prev_gu["content"])
            self.assertNotIn("અન્ય નં.", prev_gu["content"])
            gu_case_blocks = [b for b in prev_gu["blocks"] if b.get("section") == "case_details"]
            self.assertTrue(gu_case_blocks)
            gu_pdf_bytes = base64.b64decode(prev_gu["pdf_base64"])
            self.assertTrue(gu_pdf_bytes.startswith(b"%PDF"))
            self.assertGreater(len(gu_pdf_bytes), 1000)

    async def test_06_vault_save_restore_update_and_redownload(self):
        with patch.object(server, "db", self.mem_db):
            # 1. Download initial PDF with custom Case Type -> consumes 1 credit
            dl1 = await server.download_application(
                server.DownloadReq(
                    template_id="custom_ct_test_tpl",
                    language="en",
                    format="pdf",
                    filename="Custom_Case_Type_1.pdf",
                    values={
                        "court_name": "Principal District Judge, Surat",
                        "district": "Surat",
                        "case_type": "Arbitration Petition",
                        "case_type_id": "other",
                        "case_type_custom": "Arbitration Petition",
                        "case_number": "12/2026",
                        "party_1_name": "Alpha Infra",
                        "party_1_role": "Applicant",
                        "party_2_name": "Beta Builders",
                        "party_2_role": "Respondent",
                        "date": "07-12-2026",
                    },
                    form_values={
                        "court_name": "surat_district",
                        "district": "surat",
                        "case_type": "other",
                        "case_type_id": "other",
                        "case_type_custom": "Arbitration Petition",
                        "case_number": "12/2026",
                        "party_1_name": "Alpha Infra",
                        "party_2_name": "Beta Builders",
                        "date": "2026-12-07",
                    },
                ),
                user=self.user,
            )
            app_id = dl1["application_id"]
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4)
            self.assertEqual(len(self.store["applications"]), 1)

            # 2. Fetch saved Vault document -> restores form_values with 'other' and custom value
            fetched = await server.get_application(app_id, user=self.user)
            self.assertEqual(fetched["form_values"]["case_type"], "other")
            self.assertEqual(fetched["form_values"]["case_type_custom"], "Arbitration Petition")

            # 3. Update existing Vault document (no duplicate, no credit consumed)
            upd = await server.update_application(
                app_id,
                server.ApplicationUpdateReq(
                    template_id="custom_ct_test_tpl",
                    language="en",
                    filename="Custom_Case_Type_1",
                    values={
                        "court_name": "Principal District Judge, Surat",
                        "district": "Surat",
                        "case_type": "Motor Accident Claim Petition",
                        "case_type_id": "other",
                        "case_type_custom": "Motor Accident Claim Petition",
                        "case_number": "12/2026",
                        "party_1_name": "Alpha Infra",
                        "party_1_role": "Applicant",
                        "party_2_name": "Beta Builders",
                        "party_2_role": "Respondent",
                        "date": "07-12-2026",
                    },
                    form_values={
                        "court_name": "surat_district",
                        "district": "surat",
                        "case_type": "other",
                        "case_type_id": "other",
                        "case_type_custom": "Motor Accident Claim Petition",
                        "case_number": "12/2026",
                        "party_1_name": "Alpha Infra",
                        "party_2_name": "Beta Builders",
                        "date": "2026-12-07",
                    },
                ),
                user=self.user,
            )
            self.assertTrue(upd["success"])
            self.assertEqual(len(self.store["applications"]), 1)
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4)

            # 4. Re-download same Vault document -> PDF reflects updated custom value, balance stays 4
            dl2 = await server.download_application(
                server.DownloadReq(
                    application_id=app_id,
                    template_id="custom_ct_test_tpl",
                    language="en",
                    format="pdf",
                    filename="Custom_Case_Type_1.pdf",
                    values={
                        "court_name": "Principal District Judge, Surat",
                        "district": "Surat",
                        "case_type": "Motor Accident Claim Petition",
                        "case_type_id": "other",
                        "case_type_custom": "Motor Accident Claim Petition",
                        "case_number": "12/2026",
                        "party_1_name": "Alpha Infra",
                        "party_1_role": "Applicant",
                        "party_2_name": "Beta Builders",
                        "party_2_role": "Respondent",
                        "date": "07-12-2026",
                    },
                    form_values={
                        "case_type": "other",
                        "case_type_id": "other",
                        "case_type_custom": "Motor Accident Claim Petition",
                        "case_number": "12/2026",
                    },
                ),
                user=self.user,
            )
            self.assertEqual(dl2["application_id"], app_id)
            self.assertEqual(len(self.store["applications"]), 1)
            self.assertEqual(self.store["wallets"]["w1"]["balance"], 4)
            pdf2_text = _extract_pdf_text(base64.b64decode(dl2["base64"]))
            self.assertIn("Motor Accident Claim Petition No. : 12/2026", pdf2_text)
            self.assertNotIn("Arbitration Petition", pdf2_text)
            self.assertNotIn("Other No.", pdf2_text)


if __name__ == "__main__":
    unittest.main()
