# -*- coding: utf-8 -*-
"""Comprehensive tests for 'sogandnamu_nakal_mate' (સોગંદનામું – પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે)."""

import asyncio
import base64
import os
import re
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

        fs = sys.modules["google.cloud.firestore"]
        fs.FieldFilter = _MockFieldFilter
        fs.Increment = _MockIncrement
        fs.DELETE_FIELD = object()
        fs.Query = MagicMock()


_setup_mock_runtime()
os.environ.setdefault("JWT_SECRET", "test-secret-for-unit-tests-only-12345")

import server  # noqa: E402
from doc_generator import build_blocks, render_template, generate_pdf  # noqa: E402


class TestSogandnamuNakalMateTemplate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tpl = server._get_canonical_sogandnamu_nakal_mate_template()
        assert cls.tpl is not None, "sogandnamu_nakal_mate template must exist"

    def _base_values(self):
        return {
            "court_name": "principal_senior_civil_judge",
            "district": "gandhinagar",
            "taluka": "kalol",
            "case_type": "regular_civil_suit",
            "case_number": "142/2026",
            "party_1_role": "અરજદાર",
            "party_1_name": "રમેશભાઈ પટેલ",
            "party_2_role": "સામાવાળા",
            "party_2_name": "સુરેશભાઈ શાહ",
            "deponent_name": "મહેશભાઈ કેશવલાલ પટેલ",
            "age": "42",
            "address": "૧૨, સૂર્યોદય સોસાયટી, કલોલ, જિ. ગાંધીનગર",
            "copy_type": "certified",
            "copy_purpose": "study",
            "date": "2026-06-15",
            "mobile_number": "9876543210",
        }

    def test_01_registration_categories_and_field_sequence(self):
        self.assertIn("sogandnamu_nakal_mate", server.CANONICAL_TEMPLATE_IDS)
        self.assertIn("sogandnamu_nakal_mate", server._SETTING_DEFAULTS["template_display_order"])
        self.assertEqual(server.resolve_canonical_template_id("affidavit_copy_application"), "sogandnamu_nakal_mate")
        self.assertEqual(self.tpl["name_gu"], "સોગંદનામું – પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા માટે")
        self.assertEqual(self.tpl["name_en"], "Affidavit for Obtaining Certified / Uncertified Copy")
        self.assertEqual(set(self.tpl["categories"]), {"Civil", "Criminal", "General"})

        keys = [f["key"] for f in self.tpl["fields"]]
        self.assertEqual(
            keys,
            [
                "court_name",
                "district",
                "taluka",
                "case_type",
                "case_number",
                "party_1_role",
                "party_1_name",
                "party_2_role",
                "party_2_name",
                "deponent_name",
                "age",
                "address",
                "copy_type",
                "copy_purpose",
                "date",
                "place",
                "deponent_signature_name",
                "mobile_number",
            ],
        )

        p2_field = next(f for f in self.tpl["fields"] if f["key"] == "party_2_role")
        self.assertEqual([o["label_en"] for o in p2_field["options"]], ["Accused", "Respondent", "Defendant"])

        purpose_field = next(f for f in self.tpl["fields"] if f["key"] == "copy_purpose")
        self.assertEqual(len(purpose_field["options"]), 5)
        self.assertEqual([o["value"] for o in purpose_field["options"]], [
            "study", "judicial_proceedings", "appeal_submission", "study_and_appeal", "other"
        ])

    def test_02_taluka_district_order_and_mismatch_clear(self):
        user = {"name": "Adv. Test", "mobile": "9998887776"}
        vals = self._base_values()

        ctx_gu = asyncio.run(server.build_render_context(user, None, vals, "gu", "sogandnamu_nakal_mate"))
        self.assertEqual(ctx_gu["taluka_place"], "કલોલ, ગાંધીનગર")
        self.assertEqual(ctx_gu["place"], "કલોલ, ગાંધીનગર")

        ctx_en = asyncio.run(server.build_render_context(user, None, vals, "en", "sogandnamu_nakal_mate"))
        self.assertEqual(ctx_en["taluka_place"], "Kalol, Gandhinagar")
        self.assertEqual(ctx_en["place"], "Kalol, Gandhinagar")
        self.assertEqual(ctx_en["party_2_role"], "Respondent")

        # No taluka -> District only
        vals_no_tal = {**vals, "taluka": ""}
        ctx_no_tal = asyncio.run(server.build_render_context(user, None, vals_no_tal, "en", "sogandnamu_nakal_mate"))
        self.assertEqual(ctx_no_tal["place"], "Gandhinagar")

        # Mismatched taluka (Kalol under Ahmedabad) -> clears Taluka
        vals_mismatch = {**vals, "district": "ahmedabad", "taluka": "kalol"}
        ctx_mismatch = asyncio.run(server.build_render_context(user, None, vals_mismatch, "en", "sogandnamu_nakal_mate"))
        self.assertEqual(ctx_mismatch["taluka"], "")
        self.assertEqual(ctx_mismatch["place"], "Ahmedabad")

    def test_03_mobile_prefill_edit_and_optional_clear(self):
        user = {"name": "Adv. Test", "mobile": "9998887776"}
        vals_without_mobile = self._base_values()
        vals_without_mobile.pop("mobile_number")
        ctx_prefill = asyncio.run(server.build_render_context(user, None, vals_without_mobile, "en", "sogandnamu_nakal_mate"))
        self.assertEqual(ctx_prefill["mobile_number"], "9998887776")

        vals_edited = {**self._base_values(), "mobile_number": "9123456789"}
        ctx_edited = asyncio.run(server.build_render_context(user, None, vals_edited, "en", "sogandnamu_nakal_mate"))
        self.assertEqual(ctx_edited["mobile_number"], "9123456789")

        vals_cleared = {**self._base_values(), "mobile_number": ""}
        ctx_cleared = asyncio.run(server.build_render_context(user, None, vals_cleared, "en", "sogandnamu_nakal_mate"))
        server.validate_template_requirements(self.tpl, ctx_cleared, "en", vals_cleared)
        rendered = render_template(self.tpl["content_en"], ctx_cleared)
        self.assertNotIn("{{", rendered)
        self.assertNotIn("____", rendered)

    def test_04_copy_type_and_all_purposes_including_other(self):
        user = {"name": "Adv. Test", "mobile": "9876543210"}
        for copy_type, gu_label, en_label in [
            ("certified", "પ્રમાણિત", "Certified"),
            ("uncertified", "અપ્રમાણિત", "Uncertified"),
        ]:
            for purpose, gu_exp, en_exp in [
                ("study", "અભ્યાસ અર્થે", "for study purposes"),
                ("judicial_proceedings", "ન્યાયિક કાર્યવાહી અર્થે", "for judicial proceedings"),
                ("appeal_submission", "અપીલના કામે રજૂ કરવા સારું", "for submission in appeal proceedings"),
                ("study_and_appeal", "અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", "for study as well as filing an appeal"),
            ]:
                vals = {**self._base_values(), "copy_type": copy_type, "copy_purpose": purpose}
                ctx_gu = asyncio.run(server.build_render_context(user, None, vals, "gu", "sogandnamu_nakal_mate"))
                rendered_gu = render_template(self.tpl["content_gu"], ctx_gu)
                self.assertIn(f"સહી-સિક્કાવાળી {gu_label} નકલ {gu_exp} જોઈતી હોય", rendered_gu)
                self.assertIn(f"સદર કામની {gu_label} નકલ મેળવવા માટે", rendered_gu)
                self.assertIn(f"જે {gu_label} નકલ પૂરતું આ સોગંદનામું કરેલ છે.", rendered_gu)
                self.assertEqual(rendered_gu.count(vals["deponent_name"]), 2)
                self.assertNotIn("{{", rendered_gu)

                ctx_en = asyncio.run(server.build_render_context(user, None, vals, "en", "sogandnamu_nakal_mate"))
                rendered_en = render_template(self.tpl["content_en"], ctx_en)
                self.assertIn(f"duly signed and sealed {en_label} copy of the above-mentioned matter {en_exp}.", rendered_en)
                self.assertIn(f"obtaining the {en_label} copy of the said matter.", rendered_en)
                self.assertIn(f"This affidavit is made only for obtaining the {en_label} copy.", rendered_en)
                self.assertEqual(rendered_en.count(vals["deponent_name"]), 2)
                self.assertNotIn("{{", rendered_en)

        # Custom Other purpose
        vals_other = {
            **self._base_values(),
            "copy_type": "uncertified",
            "copy_purpose": "other",
            "copy_purpose_custom": "બેંક લોન વેરિફિકેશન અર્થે",
        }
        ctx_other_gu = asyncio.run(server.build_render_context(user, None, vals_other, "gu", "sogandnamu_nakal_mate"))
        server.validate_template_requirements(self.tpl, ctx_other_gu, "gu", vals_other)
        self.assertIn("બેંક લોન વેરિફિકેશન અર્થે", render_template(self.tpl["content_gu"], ctx_other_gu))

        vals_other_en = {
            **self._base_values(),
            "copy_type": "certified",
            "copy_purpose": "other",
            "copy_purpose_custom": "submission before Revenue Authority",
        }
        ctx_other_en = asyncio.run(server.build_render_context(user, None, vals_other_en, "en", "sogandnamu_nakal_mate"))
        server.validate_template_requirements(self.tpl, ctx_other_en, "en", vals_other_en)
        self.assertIn(
            "for the purpose of submission before Revenue Authority.",
            render_template(self.tpl["content_en"], ctx_other_en),
        )

    def test_05_validation_rejects_missing_required_and_empty_other(self):
        user = {"name": "Adv. Test", "mobile": "9876543210"}
        for missing_key in ("deponent_name", "age", "address", "copy_type", "copy_purpose", "date", "case_number"):
            vals = self._base_values()
            vals[missing_key] = ""
            ctx = asyncio.run(server.build_render_context(user, None, vals, "en", "sogandnamu_nakal_mate"))
            with self.assertRaises(HTTPException):
                server.validate_template_requirements(self.tpl, ctx, "en", vals)

        vals_empty_other = {**self._base_values(), "copy_purpose": "other", "copy_purpose_custom": "   "}
        ctx_empty_other = asyncio.run(server.build_render_context(user, None, vals_empty_other, "en", "sogandnamu_nakal_mate"))
        with self.assertRaises(HTTPException):
            server.validate_template_requirements(self.tpl, ctx_empty_other, "en", vals_empty_other)

    def test_06_pdf_generation_layout_alignment_and_margins(self):
        user = {"name": "Adv. Test", "mobile": "9876543210"}
        vals_gu = self._base_values()
        ctx_gu = asyncio.run(server.build_render_context(user, None, vals_gu, "gu", "sogandnamu_nakal_mate"))
        rendered_gu = render_template(self.tpl["content_gu"], ctx_gu)
        blocks_gu = build_blocks(
            rendered_gu,
            self.tpl["name_en"],
            self.tpl["name_gu"],
            align_rules=self.tpl["settings"].get("block_align"),
            language="gu",
        )
        title_gu = next(b for b in blocks_gu if b["text"] == "સોગંદનામું")
        self.assertTrue(
            any(
                "કરવાની ઉપસ્થિતિ થયેલ છે. ઉપરોક્ત જણાવેલ હકીકતો સાચી અને ખરી છે. ખોટું સોગંદનામું કરવું તે ગુનો બને છે, જે અમો જાણીએ છીએ."
                in b["text"]
                for b in blocks_gu
            ),
            "Sentence must be joined continuously to the preceding paragraph without a paragraph break",
        )
        self.assertEqual((title_gu["align"], title_gu["bold"], title_gu["underline"], title_gu["section"]), ("center", True, True, "title"))
        sig_blocks_gu = [b for b in blocks_gu if b["section"] == "advocate_signature"]
        self.assertEqual([b["text"] for b in sig_blocks_gu], ["સોગંદનામું કરનારની સહી", "મહેશભાઈ કેશવલાલ પટેલ", "9876543210"])
        self.assertTrue(all(b["align"] == "right" for b in sig_blocks_gu))

        pdf_gu_b64 = generate_pdf(
            blocks_gu,
            language="gu",
            settings=self.tpl["settings"],
            template_id="sogandnamu_nakal_mate",
            raw_content=rendered_gu,
            ctx=ctx_gu,
        )
        pdf_gu_bytes = base64.b64decode(pdf_gu_b64)
        self.assertGreater(len(pdf_gu_bytes), 3000)

        vals_en = {
            **self._base_values(),
            "party_1_name": "Rameshbhai Patel",
            "party_2_name": "Sureshbhai Shah",
            "deponent_name": "Maheshbhai Keshavlal Patel",
            "address": "12, Suryoday Society, Kalol, Dist. Gandhinagar",
            "copy_type": "uncertified",
            "copy_purpose": "judicial_proceedings",
        }
        ctx_en = asyncio.run(server.build_render_context(user, None, vals_en, "en", "sogandnamu_nakal_mate"))
        rendered_en = render_template(self.tpl["content_en"], ctx_en)
        blocks_en = build_blocks(
            rendered_en,
            self.tpl["name_en"],
            self.tpl["name_gu"],
            align_rules=self.tpl["settings"].get("block_align"),
            language="en",
        )
        court_en = next(b for b in blocks_en if b["section"] == "court_header")
        self.assertEqual(court_en["text"], court_en["text"].upper())
        top_place_en = next(b for b in blocks_en if b["text"].startswith("Place:") and b["align"] == "center")
        self.assertEqual(top_place_en["text"], "Place: Kalol, Gandhinagar")
        bottom_place_en = next(b for b in blocks_en if b["text"].startswith("Place:") and b["align"] == "left")
        self.assertEqual(bottom_place_en["text"], "Place: Kalol, Gandhinagar")
        title_en = next(b for b in blocks_en if b["text"] == "AFFIDAVIT")
        self.assertEqual((title_en["align"], title_en["bold"], title_en["underline"], title_en["section"]), ("center", True, True, "title"))
        sig_blocks_en = [b for b in blocks_en if b["section"] == "advocate_signature"]
        self.assertEqual([b["text"] for b in sig_blocks_en], ["Signature of the Deponent", "Maheshbhai Keshavlal Patel", "9876543210"])

        pdf_en_b64 = generate_pdf(
            blocks_en,
            language="en",
            settings=self.tpl["settings"],
            template_id="sogandnamu_nakal_mate",
            raw_content=rendered_en,
            ctx=ctx_en,
        )
        pdf_en_bytes = base64.b64decode(pdf_en_b64)
        self.assertGreater(len(pdf_en_bytes), 2000)

        out_dir = os.path.join(os.path.dirname(__file__), ".tmp_sogandnamu_pdfs")
        os.makedirs(out_dir, exist_ok=True)
        en_path = os.path.join(out_dir, "sogandnamu_en.pdf")
        gu_path = os.path.join(out_dir, "sogandnamu_gu.pdf")
        with open(en_path, "wb") as f:
            f.write(pdf_en_bytes)
        with open(gu_path, "wb") as f:
            f.write(pdf_gu_bytes)

        info_en = subprocess.check_output(["pdfinfo", en_path], text=True)
        self.assertIn("595.2", info_en)
        self.assertIn("841.8", info_en)
        txt_en = subprocess.check_output(["pdftotext", en_path, "-"], text=True)
        self.assertIn("AFFIDAVIT", txt_en)
        self.assertIn("Signature of the Deponent", txt_en)
        self.assertIn("Maheshbhai Keshavlal Patel", txt_en)
        self.assertNotIn("VAKALATNAMA", txt_en)

        txt_gu = subprocess.check_output(["pdftotext", gu_path, "-"], text=True)
        self.assertIn("9876543210", txt_gu)
        self.assertIn("142/2026", txt_gu)

        bbox_en = subprocess.check_output(["pdftotext", "-bbox-layout", en_path, "-"], text=True)
        xs = [float(x) for x in re.findall(r'xMin="([0-9.]+)"', bbox_en)]
        xmaxs = [float(x) for x in re.findall(r'xMax="([0-9.]+)"', bbox_en)]
        ys = [float(y) for y in re.findall(r'yMin="([0-9.]+)"', bbox_en)]
        ymaxs = [float(y) for y in re.findall(r'yMax="([0-9.]+)"', bbox_en)]
        # A4 = 595.276 x 841.89 pt; 4cm = 113.386pt, 2cm = 56.693pt
        self.assertGreaterEqual(min(xs), 112.0)
        self.assertLessEqual(max(xmaxs), 595.28 - 112.0)
        self.assertGreaterEqual(min(ys), 55.0)
        self.assertLessEqual(max(ymaxs), 841.89 - 55.0)


if __name__ == "__main__":
    unittest.main()
