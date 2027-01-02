# -*- coding: utf-8 -*-
"""Targeted end-to-end tests for 'certified_uncertified_copy_application'."""

import asyncio
import base64
import os
import re
import subprocess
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


_setup_mock_runtime()

import seed_data
import server
from doc_generator import build_blocks, generate_pdf, render_template

TEMPLATE_ID = "certified_uncertified_copy_application"


class TestCertifiedUncertifiedCopyTemplate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tpl = server._get_canonical_certified_uncertified_copy_template()
        assert cls.tpl is not None, "certified_uncertified_copy_application must exist"

    def _base_values(self, **overrides):
        vals = {
            "court": "chief_judicial_magistrate_0abfd0",
            "court_name": "chief_judicial_magistrate_0abfd0",
            "district": "gandhinagar",
            "taluka": "kalol",
            "court_designation_details": "7th Additional Civil Judge & JMFC Court",
            "case_type": "criminal_case",
            "case_number": "101/2024",
            "date_type": "muddat_date",
            "selected_date": "2026-12-30",
            "party_1_role": "ફરીયાદી",
            "party_1_name": "રમેશભાઈ પટેલ",
            "party_2_role": "આરોપી",
            "party_2_name": "મહેશભાઈ શાહ",
            "copy_type": "certified",
            "advocate_for": "complainant",
            "copy_reason": "study",
            "document_details": "આંક - ૧,૫,૭, તથા પાસપોર્ટની અરજી તથા તે લગત થયેલ હુકમ",
            "number_of_copies": "2",
            "date": "2026-12-30",
        }
        vals.update(overrides)
        return vals

    def test_01_registration_titles_and_empty_number_of_copies(self):
        self.assertEqual(self.tpl["id"], TEMPLATE_ID)
        self.assertEqual(self.tpl["name_gu"], "પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા બાબત")
        self.assertEqual(self.tpl["name_en"], "Application for Obtaining Certified / Uncertified Copy")
        self.assertIn(TEMPLATE_ID, server.CANONICAL_TEMPLATE_IDS)
        self.assertIn(TEMPLATE_ID, [t["id"] for t in seed_data.TEMPLATES])
        self.assertIn(TEMPLATE_ID, server._SETTING_DEFAULTS["template_display_order"])

        # MUST start empty — NO default value 2 or any other number!
        copies_field = next(f for f in self.tpl["fields"] if f["key"] == "number_of_copies")
        self.assertIsNone(copies_field.get("default"))
        self.assertTrue(copies_field.get("required"))

        # Existing certified_copy_application remains completely separate & unchanged
        old_cc = server._get_canonical_certified_copy_template()
        self.assertIsNotNone(old_cc)
        self.assertEqual(old_cc["id"], "certified_copy_application")
        self.assertEqual(old_cc["name_gu"], "પ્રમાણિત નકલ મેળવવા બાબત")

    def test_02_taluka_district_rule_and_underscores(self):
        user = {"name": "Adv. Test", "mobile": "9876543210"}
        ctx_gu = asyncio.run(server.build_render_context(user, None, self._base_values(), "gu", TEMPLATE_ID))
        self.assertEqual(ctx_gu["taluka_place"], "કલોલ, ગાંધીનગર")
        self.assertEqual(ctx_gu["place"], "ગાંધીનગર")
        self.assertEqual(ctx_gu["recipient_display"], "__________")
        self.assertEqual(len(ctx_gu["recipient_display"]), 10)
        self.assertEqual(ctx_gu["deposit_display"], "_____")
        self.assertEqual(len(ctx_gu["deposit_display"]), 5)
        self.assertEqual(ctx_gu["mobile_number"], "9876543210")
        self.assertEqual(ctx_gu["advocate_signature_text"], "ફરિયાદી ના એડવોકેટ")

        ctx_no_tal = asyncio.run(
            server.build_render_context(user, None, self._base_values(taluka="", recipient_name="અજયભાઈ", deposit_amount="રૂ. 500"), "gu", TEMPLATE_ID)
        )
        self.assertEqual(ctx_no_tal["taluka_place"], "ગાંધીનગર")
        self.assertEqual(ctx_no_tal["place"], "ગાંધીનગર")
        self.assertEqual(ctx_no_tal["recipient_display"], "અજયભાઈ")
        self.assertEqual(ctx_no_tal["deposit_display"], "500")

    def test_03_copy_type_reason_other_and_positive_copies_validation(self):
        user = {"name": "Adv. Test", "mobile": "9876543210"}

        # Empty, zero, negative, non-numeric number_of_copies must be rejected
        for bad in ("", "0", "-1", "abc"):
            vals = self._base_values(number_of_copies=bad)
            ctx = asyncio.run(server.build_render_context(user, None, vals, "gu", TEMPLATE_ID))
            with self.assertRaises(HTTPException, msg=f"Should reject number_of_copies={bad!r}"):
                server.validate_template_requirements(self.tpl, ctx, "gu", vals)

        # Gujarati positive digit accepted
        vals_gu_num = self._base_values(number_of_copies="૨", copy_type="uncertified", copy_reason="other", copy_reason_custom="ખાસ અભ્યાસ")
        ctx_ok = asyncio.run(server.build_render_context(user, None, vals_gu_num, "gu", TEMPLATE_ID))
        server.validate_template_requirements(self.tpl, ctx_ok, "gu", vals_gu_num)
        self.assertEqual(ctx_ok["copy_type_label"], "અપ્રમાણિત")
        self.assertEqual(ctx_ok["copy_reason_text"], "ખાસ અભ્યાસ")

        # Empty custom reason when 'other' selected must be rejected
        vals_bad_other = self._base_values(copy_reason="other", copy_reason_custom="   ")
        ctx_bad = asyncio.run(server.build_render_context(user, None, vals_bad_other, "gu", TEMPLATE_ID))
        with self.assertRaises(HTTPException):
            server.validate_template_requirements(self.tpl, ctx_bad, "gu", vals_bad_other)

        # Mobile editable / clearable
        vals_edited_mob = self._base_values(mobile_number="9999988888")
        ctx_mob = asyncio.run(server.build_render_context(user, None, vals_edited_mob, "gu", TEMPLATE_ID))
        self.assertEqual(ctx_mob["mobile_number"], "9999988888")

    def test_04_gujarati_and_english_pdf_generation(self):
        user = {"name": "Adv. Test", "mobile": "9876543210"}
        vals_gu = self._base_values(copy_type="uncertified", date_type="judgment_date", advocate_for="accused")
        ctx_gu = asyncio.run(server.build_render_context(user, None, vals_gu, "gu", TEMPLATE_ID))
        rendered_gu = render_template(self.tpl["content_gu"], ctx_gu)
        self.assertNotIn("{{", rendered_gu)
        self.assertIn("અપ્રમાણિત નકલ મેળવવા બાબત", rendered_gu)
        self.assertIn("[RIGHT]કયા સાહેબશ્રીની કોર્ટનો કેસ છે |", rendered_gu)
        self.assertIn("ફેંસલ તારીખ", rendered_gu)
        self.assertIn("__________", rendered_gu)
        self.assertIn("_____", rendered_gu)
        self.assertIn("આરોપી ના એડવોકેટ", rendered_gu)

        blocks_gu = build_blocks(rendered_gu, self.tpl["name_en"], self.tpl["name_gu"], align_rules=self.tpl["settings"].get("block_align"), language="gu")
        pdf_gu = base64.b64decode(generate_pdf(blocks_gu, language="gu", settings=self.tpl["settings"], template_id=TEMPLATE_ID, raw_content=rendered_gu, ctx=ctx_gu))
        self.assertTrue(pdf_gu.startswith(b"%PDF"))

        vals_en = self._base_values(party_1_name="Ramesh Patel", party_2_name="Mahesh Shah", document_details="Exhibit 1, 5, 7", copy_type="certified", copy_reason="appeal_submission")
        ctx_en = asyncio.run(server.build_render_context(user, None, vals_en, "en", TEMPLATE_ID))
        rendered_en = render_template(self.tpl["content_en"], ctx_en)
        self.assertNotIn("{{", rendered_en)
        blocks_en = build_blocks(rendered_en, self.tpl["name_en"], self.tpl["name_gu"], align_rules=self.tpl["settings"].get("block_align"), language="en")
        pdf_en = base64.b64decode(generate_pdf(blocks_en, language="en", settings=self.tpl["settings"], template_id=TEMPLATE_ID, raw_content=rendered_en, ctx=ctx_en))
        self.assertTrue(pdf_en.startswith(b"%PDF"))

        out_dir = os.path.join(os.path.dirname(__file__), ".tmp_cuc_pdfs")
        os.makedirs(out_dir, exist_ok=True)
        try:
            gu_path = os.path.join(out_dir, "cuc_gu.pdf")
            en_path = os.path.join(out_dir, "cuc_en.pdf")
            with open(gu_path, "wb") as f:
                f.write(pdf_gu)
            with open(en_path, "wb") as f:
                f.write(pdf_en)
            txt_en = subprocess.check_output(["pdftotext", en_path, "-"], text=True)
            self.assertIn("CERTIFIED", txt_en.upper())
            self.assertIn("Exhibit 1, 5, 7", txt_en)
            self.assertIn("__________", txt_en)
            self.assertIn("_____", txt_en)
            txt_gu = subprocess.check_output(["pdftotext", gu_path, "-"], text=True)
            self.assertIn("9876543210", txt_gu)
            self.assertIn("__________", txt_gu)
            self.assertIn("_____", txt_gu)
        finally:
            for fn in ("cuc_gu.pdf", "cuc_en.pdf"):
                p = os.path.join(out_dir, fn)
                if os.path.exists(p):
                    os.remove(p)
            if os.path.isdir(out_dir):
                os.rmdir(out_dir)


if __name__ == "__main__":
    unittest.main()
