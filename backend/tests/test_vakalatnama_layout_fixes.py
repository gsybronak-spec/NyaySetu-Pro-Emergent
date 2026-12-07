# -*- coding: utf-8 -*-
"""Comprehensive Regression Tests for Vakalatnama Layout Correction (Civil & Criminal).

Covers:
1. Right-aligned Advocate Details (Name, Qualification, Bar Council No., Office Address,
   Email, Mobile) sharing identical right edge within strict 4cm/2cm A4 margins.
2. Long Advocate Name, long Office Address, and long unbroken Email Address wrapping
   inside the right column without overlapping the Justice Symbol logo.
3. Missing optional Advocate Details (omitted cleanly without index-shift duplication).
4. Balanced vertical spacing around VAKALATNAMA / વકીલાતનામું heading.
5. Signature section spacing, alignment, and automatic pagination protection when
   court heading + advocate block + body push content near bottom margin.
6. Gujarati Vakalatnama layout, Party Signing auto-fill (9cf37a0), English Court Heading
   UPPERCASE (511fa5c), and Custom Court / Case Type preservation.
"""

import asyncio
import base64
import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for mod in [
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

import doc_generator
import test_seed_data


def _bbox_pages(pdf_bytes: bytes):
    bbox = subprocess.check_output(["pdftotext", "-bbox-layout", "-", "-"], input=pdf_bytes).decode("utf-8", errors="ignore")
    root = ET.fromstring(bbox)
    out = []
    for pg in root.iter():
        if not pg.tag.endswith("page"):
            continue
        lines = []
        for ln in pg.iter():
            if ln.tag.endswith("line"):
                a = ln.attrib
                txt = " ".join((w.text or "") for w in ln if w.tag.endswith("word"))
                lines.append({
                    "x0": float(a["xMin"]),
                    "x1": float(a["xMax"]),
                    "y0": float(a["yMin"]),
                    "y1": float(a["yMax"]),
                    "text": txt,
                })
        out.append({
            "width": float(pg.attrib["width"]),
            "height": float(pg.attrib["height"]),
            "lines": lines,
        })
    return out


class VakalatnamaLayoutCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.t_civ = next(t for t in test_seed_data.TEMPLATES if t["id"] == "vakilatnama_civil")
        self.t_crm = next(t for t in test_seed_data.TEMPLATES if t["id"] == "vakilatnama_criminal")
        self.margin_l = 4.0 * 28.3465
        self.margin_t = 2.0 * 28.3465
        self.a4_w = 595.2756
        self.a4_h = 841.8898
        self.right_edge = self.a4_w - self.margin_l  # 481.89 pt
        self.logo_right_bound = self.margin_l + 104.0  # 217.39 pt

    def _render_pdf(self, tpl, lang, variant, ctx):
        txt = tpl["content_gu"] if lang == "gu" else tpl["content_en"]
        rendered = doc_generator.render_template(txt, ctx)
        b64, meta = doc_generator._generate_pdf_vakalatnama_inner(
            rendered,
            language=lang,
            settings={"template_id": tpl["id"], "variant": variant},
            ctx=ctx,
        )
        return base64.b64decode(b64), meta

    def _base_ctx(self, lang="en", **overrides):
        ctx = {
            "advocate_name": "Adv. Rajeshkumar K. Patel",
            "advocate_qualification": "B.Com., LL.B.",
            "advocate_enrollment_number": "G/1234/2018",
            "advocate_address": "104, Justice Chamber, Opp. District Court, Anand - 388001",
            "advocate_email": "adv.rajesh.patel@gmail.com",
            "advocate_mobile": "9876543210",
            "court_name": "Principal Senior Civil Judge",
            "place": "Anand",
            "case_type": "Regular Civil Suit",
            "case_number": "123 / 2026",
            "party_1_role": "Plaintiff",
            "party_1_name": "Rameshbhai Patel",
            "party_2_role": "Defendant",
            "party_2_name": "Sureshbhai Shah",
            "represented_party_side": "party_1",
            "advocate_for": "Plaintiff",
            "date": "07-12-2026",
        }
        if lang == "gu":
            ctx.update({
                "advocate_name": "એડવોકેટ રાજેશકુમાર કે. પટેલ",
                "advocate_address": "૧૦૪, જસ્ટિસ ચેમ્બર, ડિસ્ટ્રિક્ટ કોર્ટ સામે, આણંદ - ૩૮૮૦૦૧",
                "court_name": "મુખ્ય વરિષ્ઠ સિવિલ જજ",
                "place": "આણંદ",
                "case_type": "રેગ્યુલર સિવિલ સૂટ",
                "case_number": "૧૨૩ / ૨૦૨૬",
                "party_1_role": "વાદી",
                "party_1_name": "રમેશભાઈ પટેલ",
                "party_2_role": "પ્રતિવાદી",
                "party_2_name": "સુરેશભાઈ શાહ",
                "advocate_for": "વાદી",
                "date": "૦૭-૧૨-૨૦૨૬",
            })
        ctx.update(overrides)
        return ctx

    def test_01_civil_and_criminal_en_advocate_right_alignment_and_spacing(self):
        for label, tpl, variant in [
            ("civil", self.t_civ, "civil"),
            ("criminal", self.t_crm, "criminal"),
        ]:
            ctx = self._base_ctx("en", party_1_role="Complainant" if variant == "criminal" else "Plaintiff")
            pdf_bytes, _ = self._render_pdf(tpl, "en", variant, ctx)
            pages = _bbox_pages(pdf_bytes)
            self.assertEqual(len(pages), 1, f"{label} standard Vakalatnama should fit cleanly on 1 A4 page")
            lines = pages[0]["lines"]

            # All lines strictly within 4cm L/R and 2cm T/B margins
            for ln in lines:
                self.assertGreaterEqual(ln["x0"], self.margin_l - 0.5, ln)
                self.assertLessEqual(ln["x1"], self.right_edge + 0.5, ln)
                self.assertGreaterEqual(ln["y0"], self.margin_t - 2.0, ln)
                self.assertLessEqual(ln["y1"], self.a4_h - self.margin_t + 0.5, ln)

            # Advocate block lines: everything above VAKALATNAMA
            vak_ln = next(ln for ln in lines if ln["text"] == "VAKALATNAMA")
            adv_lines = [ln for ln in lines if ln["y1"] < vak_ln["y0"]]
            self.assertGreaterEqual(len(adv_lines), 6, f"Expected all advocate detail lines in {label}")
            for aln in adv_lines:
                self.assertAlmostEqual(
                    aln["x1"], self.right_edge, delta=0.5,
                    msg=f"{label} advocate line misaligned from right edge: {aln}"
                )
                self.assertGreater(
                    aln["x0"], self.logo_right_bound + 8.0,
                    msg=f"{label} advocate line overlapped Justice logo: {aln}"
                )

            # VAKALATNAMA centered and compact balanced spacing to court heading
            court_ln = next(ln for ln in lines if "IN THE COURT OF" in ln["text"])
            self.assertGreater(court_ln["y0"] - vak_ln["y1"], 6.0)
            self.assertLess(court_ln["y0"] - vak_ln["y1"], 24.0)
            # English court heading uppercase rule preserved
            self.assertEqual(court_ln["text"], court_ln["text"].upper())

            # Bottom Signature Section: both signature labels aligned on exact same row, names below with >=30pt space
            p_sig = next(ln for ln in lines if ln["text"].startswith("Party's signature"))
            a_sig = next(ln for ln in lines if ln["text"].startswith("Advocate's signature"))
            p_name = next(ln for ln in lines if ln["text"].startswith("Party's name"))
            a_name = next(ln for ln in lines if ln["text"].startswith("Advocate's name"))
            self.assertAlmostEqual(p_sig["y0"], a_sig["y0"], delta=0.5)
            self.assertAlmostEqual(p_name["y0"], a_name["y0"], delta=0.5)
            self.assertGreater(p_name["y0"] - p_sig["y1"], 28.0)

    def test_02_long_name_address_email_and_pagination_protection(self):
        long_ctx = self._base_ctx(
            "en",
            advocate_name="Adv. Rajeshkumar Kantilalbhai Patel-Chaudhary",
            advocate_qualification="B.Com., LL.B. (Special), LL.M.",
            advocate_address="104, Justice Chamber Complex, Opp. District & Sessions Court, Anand - 388001",
            advocate_email="advocate.rajeshkumar.kantilal.patel@gmail.com",
            advocate_mobile="+91 9876543210",
            court_name="Additional Chief Judicial Magistrate and Juvenile Justice Board Special Judge, District and Sessions Court, Anand Rural",
            party_2_name="Sureshbhai Maganbhai Shah",
            represented_party_side="party_2",
            advocate_for="Accused",
        )
        for label, tpl, variant in [("civil", self.t_civ, "civil"), ("criminal", self.t_crm, "criminal")]:
            pdf_bytes, _ = self._render_pdf(tpl, "en", variant, long_ctx)
            pages = _bbox_pages(pdf_bytes)
            self.assertEqual(len(pages), 2, f"{label} extreme stress test should paginate cleanly")

            # Page 1 advocate header never touches logo and shares right edge
            p1_lines = pages[0]["lines"]
            vak_ln = next(ln for ln in p1_lines if ln["text"] == "VAKALATNAMA")
            adv_lines = [ln for ln in p1_lines if ln["y1"] < vak_ln["y0"]]
            self.assertTrue(any("@" in ln["text"] for ln in adv_lines))
            self.assertTrue(any("gmail.com" in ln["text"] for ln in adv_lines))
            for aln in adv_lines:
                self.assertAlmostEqual(aln["x1"], self.right_edge, delta=0.5, msg=aln)
                self.assertGreater(aln["x0"], self.logo_right_bound + 8.0, msg=aln)

            # Page 2 keeps Date + Place + Signatures + Names intact and inside margins
            p2_lines = pages[1]["lines"]
            p2_texts = " | ".join(ln["text"] for ln in p2_lines)
            self.assertIn("Party's signature", p2_texts)
            self.assertIn("Advocate's signature", p2_texts)
            self.assertIn("Sureshbhai Maganbhai Shah", p2_texts)
            self.assertIn("Adv. Rajeshkumar Kantilalbhai", p2_texts)
            for ln in p2_lines:
                self.assertGreaterEqual(ln["y0"], self.margin_t - 2.0, ln)
                self.assertLessEqual(ln["y1"], self.a4_h - self.margin_t + 0.5, ln)

    def test_03_missing_optional_advocate_details_no_duplication(self):
        ctx = self._base_ctx(
            "en",
            advocate_qualification="",
            advocate_enrollment_number="",
            advocate_address="Chamber 22, Court Road, Anand",
            advocate_email="",
            advocate_mobile="",
        )
        pdf_bytes, _ = self._render_pdf(self.t_crm, "en", "criminal", ctx)
        text = subprocess.check_output(["pdftotext", "-", "-"], input=pdf_bytes).decode("utf-8")
        self.assertEqual(text.count("Chamber 22, Court Road, Anand"), 1)
        self.assertNotIn("gmail", text.lower())

    def test_04_gujarati_vakalatnama_layout_and_party_signing_preserved(self):
        for label, tpl, variant in [("civil", self.t_civ, "civil"), ("criminal", self.t_crm, "criminal")]:
            ctx = self._base_ctx(
                "gu",
                represented_party_side="party_2",
                advocate_for="પ્રતિવાદી" if variant == "civil" else "આરોપી",
            )
            pdf_bytes, _ = self._render_pdf(tpl, "gu", variant, ctx)
            pages = _bbox_pages(pdf_bytes)
            self.assertEqual(len(pages), 1)
            lines = pages[0]["lines"]
            vak_ln = next(ln for ln in lines if "વકીલાતનામું" in ln["text"])
            adv_lines = [ln for ln in lines if ln["y1"] < vak_ln["y0"]]
            for aln in adv_lines:
                self.assertAlmostEqual(aln["x1"], self.right_edge, delta=1.0, msg=aln)
                self.assertGreater(aln["x0"], self.logo_right_bound + 4.0, msg=aln)
            full_text = " ".join(ln["text"] for ln in lines)
            self.assertIn("પક્ષકારની સહી", full_text)
            self.assertIn("એડવોકેટની સહી", full_text)
            self.assertIn("સુરેશભાઈ શાહ", full_text)


if __name__ == "__main__":
    unittest.main()
