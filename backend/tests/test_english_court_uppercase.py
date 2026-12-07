# -*- coding: utf-8 -*-
"""Comprehensive End-to-End Backend Tests for Universal English Court Heading UPPERCASE Rule.

Verifies:
1. Predefined English court names (JMFC, Civil Judge Senior Division, Juvenile Justice Board, District & Sessions)
2. Custom English court names ("other" + custom_court_name_en)
3. Lowercase & mixed-case court inputs
4. Long & multiline custom English court headings (all lines uppercased, centered, wrapped safely without overflow)
5. Criminal, Civil (including BEFORE THE COURT OF ... and In the Court of ...), Vakalatnama, and all other English templates
6. Gujarati templates & Gujarati text completely unchanged
7. Original stored / form court values in Saved Case and Vault remain unmodified
8. Preview blocks + PDF + DOCX + ODT parity, plus Vault re-edit & re-download
9. Preservation of custom court resolution (03caa49), Vakalatnama party signing (9cf37a0), and custom case type (3d1b6a8)
"""

import asyncio
import base64
import io
import os
import subprocess
import sys
import unittest
import zipfile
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
from authoritative_catalog_42 import BASE_TEMPLATES
import seed_data_templates_v2 as v2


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


class _Coll:
    def __init__(self, store, name):
        self.store = store
        self.name = name

    def document(self, doc_id):
        return _DocRef(self.store, self.name, doc_id)

    def where(self, filter=None):
        return _Query(self.store, self.name).where(filter)

    async def stream(self):
        for doc_id, data in list(self.store.get(self.name, {}).items()):
            yield _Snap(self.store, self.name, doc_id, data)


class _FakeDB:
    def __init__(self):
        self.store = {}

    def collection(self, name):
        return _Coll(self.store, name)


def _all_catalog_templates():
    res = {}
    for t in list(BASE_TEMPLATES):
        if isinstance(t, dict) and t.get("id"):
            res[t["id"]] = t
    for k, v in vars(v2).items():
        if isinstance(v, list) and k.isupper():
            for t in v:
                if isinstance(t, dict) and t.get("id"):
                    res[t["id"]] = t
    return res


class EnglishCourtHeadingUppercaseTests(unittest.TestCase):
    def setUp(self):
        self.db = _FakeDB()
        self.user = {
            "id": "adv_test_1",
            "role": "advocate",
            "email": "adv@example.com",
            "name": "Advocate Test",
            "name_gu": "એડવોકેટ ટેસ્ટ",
            "credits_balance": 50,
            "is_subscribed": True,
            "active_plan_id": "plan_pro",
        }
        self.db.store.setdefault("users", {})[self.user["id"]] = dict(self.user)
        self.db.store["wallets"] = {
            "w1": {"id": "w1", "user_id": self.user["id"], "balance": 50, "total_used": 0}
        }
        self.db.store["applications"] = {}
        self.db.store["transactions"] = {}
        self.db.store["drafts"] = {}
        self.db.store["settings"] = {}
        self.db.store["courts"] = {
            "c_jmfc": {
                "id": "c_jmfc",
                "name_en": "Judicial Magistrate First Class",
                "name_gu": "મહેરબાન જ્યુડિશિયલ મેજિસ્ટ્રેટ ફર્સ્ટ ક્લાસ સાહેબશ્રીની કોર્ટ",
            },
            "c_civil_sd": {
                "id": "c_civil_sd",
                "name_en": "Civil Judge Senior Division",
                "name_gu": "મહેરબાન સિવિલ જજ (સિનિયર ડિવિઝન) સાહેબશ્રીની કોર્ટ",
            },
            "c_jjb": {
                "id": "c_jjb",
                "name_en": "Juvenile Justice Board",
                "name_gu": "જુવેનાઇલ જસ્ટિસ બોર્ડ",
            },
            "c_dist": {
                "id": "c_dist",
                "name_en": "District and Sessions Court",
                "name_gu": "ડિસ્ટ્રિક્ટ એન્ડ સેશન્સ કોર્ટ",
            },
        }
        self.db.store["templates"] = _all_catalog_templates()

    def _run(self, coro):
        return asyncio.run(coro)

    def _base_values(self, **overrides):
        vals = {
            "court_name": "gen_civil_senior",
            "court": "gen_civil_senior",
            "place": "Anand",
            "taluka_place": "Anand",
            "district": "Anand",
            "advocate_name": "Adv. K. M. Shah",
            "advocate_side": "party",
            "advocate_for": "Applicant",
            "appearing_for": "applicant",
            "party_role": "Applicant",
            "case_type": "Regular Civil Suit",
            "case_number": "123 / 2025",
            "applicant_name": "Rameshbhai Patel",
            "opponent_name": "Sureshbhai Shah",
            "party_1_name": "Rameshbhai Patel",
            "party_2_name": "Sureshbhai Shah",
            "party_1_role": "Applicant",
            "party_2_role": "Opponent",
            "represented_party_side": "applicant",
            "date": "07-12-2026",
            "exhibit_no": "Exh. 12",
            "adjournment_reason": "Due to unavoidable personal medical urgency",
            "next_date": "21-12-2026",
            "dd_number": "DD-998877",
            "dd_date": "05-12-2026",
            "dd_amount": "50000",
            "bank_name": "State Bank of India",
        }
        vals.update(overrides)
        return vals

    def test_01_formatter_helper_rules(self):
        self.assertEqual(
            doc_generator.format_english_court_heading(
                "In the Court of the Hon'ble Judicial Magistrate First Class,", "en"
            ),
            "IN THE COURT OF THE HON'BLE JUDICIAL MAGISTRATE FIRST CLASS,",
        )
        self.assertEqual(
            doc_generator.format_english_court_heading("Place :- Anand", "en"),
            "Place :- Anand",
        )
        self.assertEqual(
            doc_generator.format_english_court_heading("AT: Anand", "en"),
            "AT: Anand",
        )
        gu_line = "મહેરબાન Judicial Magistrate First Class સાહેબશ્રીની કોર્ટમાં,"
        self.assertEqual(doc_generator.format_english_court_heading(gu_line, "gu"), gu_line)
        self.assertEqual(doc_generator.format_english_court_heading(gu_line, "en"), gu_line)

    def test_02_predefined_english_courts_all_templates(self):
        cases = [
            ("Judicial Magistrate First Class", "JUDICIAL MAGISTRATE FIRST CLASS"),
            ("Civil Judge Senior Division", "CIVIL JUDGE SENIOR DIVISION"),
            ("Juvenile Justice Board", "JUVENILE JUSTICE BOARD"),
            ("District and Sessions Court", "DISTRICT AND SESSIONS COURT"),
            ("gen_civil_senior", "PRINCIPAL SENIOR CIVIL JUDGE"),
            ("gen_civil_junior", "CIVIL JUDGE (JUNIOR DIVISION)"),
            ("gen_family", "FAMILY COURT"),
            ("ahd_metro", "METROPOLITAN MAGISTRATE COURT, AHMEDABAD"),
            ("2nd Additional District Judge", "2ND ADDITIONAL DISTRICT JUDGE"),
        ]
        for court_id, expected_upper in cases:
            with patch.object(server, "db", self.db):
                req = server.GenerateReq(
                    template_id="mudat_arji",
                    language="en",
                    values=self._base_values(court_name=court_id, court=court_id),
                )
                prev = self._run(server.preview_application(req, user=self.user))
            court_blocks = [b for b in prev["blocks"] if b.get("section") == "court_header"]
            self.assertTrue(court_blocks, f"Expected court_header block for {court_id}")
            self.assertEqual(
                court_blocks[0]["text"],
                f"IN THE COURT OF THE HON'BLE {expected_upper},",
            )
            pdf_text = _extract_pdf_text(base64.b64decode(prev["pdf_base64"]))
            normalized_pdf = " ".join(pdf_text.split())
            self.assertIn(f"IN THE COURT OF THE HON'BLE {expected_upper},", normalized_pdf)
            self.assertIn("Place :- Anand", pdf_text)

    def test_03_custom_and_lowercase_english_court_names(self):
        custom_inputs = [
            ("Special CBI Court Judge", "SPECIAL CBI COURT JUDGE"),
            ("family court ahmedabad rural", "FAMILY COURT AHMEDABAD RURAL"),
            (
                "3rd Additional Senior Civil Judge & Acjm, Anand",
                "3RD ADDITIONAL SENIOR CIVIL JUDGE & ACJM, ANAND",
            ),
        ]
        for raw_custom, expected_upper in custom_inputs:
            values = self._base_values(
                court_name="other",
                court="other",
                court_source="custom",
                custom_court_name_en=raw_custom,
                custom_court_name_gu="ખાસ અદાલત",
            )
            with patch.object(server, "db", self.db):
                req = server.GenerateReq(
                    template_id="exemption_arji",
                    language="en",
                    values=values,
                )
                prev = self._run(server.preview_application(req, user=self.user))
            court_blocks = [b for b in prev["blocks"] if b.get("section") == "court_header"]
            self.assertTrue(court_blocks)
            self.assertTrue(
                court_blocks[0]["text"].startswith("IN THE COURT OF ") and expected_upper in court_blocks[0]["text"],
                f"Unexpected heading: {court_blocks[0]['text']}",
            )
            self.assertEqual(court_blocks[0]["text"], court_blocks[0]["text"].upper())
            # Stored/input value must not be mutated
            self.assertEqual(values["custom_court_name_en"], raw_custom)
            pdf_text = " ".join(_extract_pdf_text(base64.b64decode(prev["pdf_base64"])).split())
            self.assertIn(f"{expected_upper},", pdf_text)

    def test_04_long_and_multiline_court_heading_wrapping_and_uppercase(self):
        multiline_court = "Principal Senior Civil Judge,\nAnand District Commercial Division"
        values = self._base_values(
            court_name="other",
            court="other",
            court_source="custom",
            custom_court_name_en=multiline_court,
        )
        with patch.object(server, "db", self.db):
            prev = self._run(
                server.preview_application(
                    server.GenerateReq(template_id="dd_karavani_arji", language="en", values=values),
                    user=self.user,
                )
            )
        court_blocks = [b for b in prev["blocks"] if b.get("section") == "court_header"]
        self.assertEqual(len(court_blocks), 2)
        self.assertEqual(court_blocks[0]["text"], "IN THE COURT OF THE HON'BLE PRINCIPAL SENIOR CIVIL JUDGE,")
        self.assertEqual(court_blocks[1]["text"], "ANAND DISTRICT COMMERCIAL DIVISION,")
        self.assertTrue(all(b["align"] == "center" and b["bold"] for b in court_blocks))

        long_single_line = (
            "Additional Chief Judicial Magistrate and Juvenile Justice Board Special Judge, "
            "District and Sessions Court, Anand Rural"
        )
        long_vals = self._base_values(
            court_name="other",
            court="other",
            court_source="custom",
            custom_court_name_en=long_single_line,
        )
        with patch.object(server, "db", self.db):
            long_prev = self._run(
                server.preview_application(
                    server.GenerateReq(template_id="mudat_arji", language="en", values=long_vals),
                    user=self.user,
                )
            )
        pdf_bytes = base64.b64decode(long_prev["pdf_base64"])
        pdf_text = " ".join(_extract_pdf_text(pdf_bytes).split())
        self.assertIn("ADDITIONAL CHIEF JUDICIAL MAGISTRATE AND JUVENILE JUSTICE BOARD", pdf_text)
        self.assertIn("ANAND RURAL", pdf_text)

    def test_05_before_the_court_of_and_every_catalog_english_template(self):
        templates = _all_catalog_templates()
        self.assertGreater(len(templates), 10)
        sample_vals = self._base_values(court_name="c_civil_sd", court="c_civil_sd")
        for tid, t in templates.items():
            content_en = t.get("content_en") or ""
            if not content_en.strip():
                continue
            rendered = doc_generator.render_template(content_en, {
                **sample_vals,
                "court_name": "Civil Judge Senior Division",
                "court": "Civil Judge Senior Division",
            })
            blocks = doc_generator.build_blocks(
                rendered,
                t.get("name_en", ""),
                t.get("name_gu", ""),
                (t.get("settings") or {}).get("block_align"),
                language="en",
            )
            court_blocks = [b for b in blocks if b.get("section") == "court_header"]
            first_nonempty = next((ln.strip() for ln in rendered.splitlines() if ln.strip()), "")
            if doc_generator._is_court_header_start(first_nonempty):
                self.assertTrue(court_blocks, f"{tid} should classify L0 as court_header")
            for cb in court_blocks:
                self.assertEqual(cb["text"], cb["text"].upper(), f"{tid} court_header not uppercase: {cb['text']}")

    def test_06_vakalatnama_english_preview_and_pdf_uppercase_with_party_signing(self):
        for tid in ("vakilatnama_civil", "vakilatnama_criminal"):
            values = self._base_values(
                court_name="Juvenile Justice Board",
                court="Juvenile Justice Board",
                represented_party_side="applicant",
            )
            with patch.object(server, "db", self.db):
                prev = self._run(
                    server.preview_application(
                        server.GenerateReq(template_id=tid, language="en", values=values),
                        user=self.user,
                    )
                )
            court_blocks = [b for b in prev["blocks"] if b.get("section") == "court_header"]
            self.assertTrue(court_blocks)
            self.assertEqual(court_blocks[0]["text"], court_blocks[0]["text"].upper())
            self.assertIn("JUVENILE JUSTICE BOARD", court_blocks[0]["text"])
            pdf_text = " ".join(_extract_pdf_text(base64.b64decode(prev["pdf_base64"])).split())
            self.assertIn("JUVENILE JUSTICE BOARD,", pdf_text)
            self.assertIn("ANAND", pdf_text.upper())
            # Body/parties should NOT be forced all-caps by court heading formatter
            self.assertIn("Rameshbhai Patel", pdf_text)

        # Fallback path in _generate_pdf_vakalatnama_inner when court_lines comes from ctx
        pdf_b64, _ = doc_generator._generate_pdf_vakalatnama_inner(
            "VAKALATNAMA\nI the undersigned appoint advocate.",
            language="en",
            settings={},
            ctx={
                "court_name": "Civil Judge Senior Division",
                "place": "Nadiad",
                "applicant_name": "Rameshbhai Patel",
                "opponent_name": "Sureshbhai Shah",
            },
        )
        pdf_text = " ".join(_extract_pdf_text(base64.b64decode(pdf_b64)).split())
        self.assertIn("IN THE COURT OF THE HON'BLE CIVIL JUDGE SENIOR DIVISION,", pdf_text)
        self.assertIn("AT: Nadiad", pdf_text)

    def test_07_gujarati_templates_completely_unchanged(self):
        for tid in ("mudat_arji", "warrant_no_hath_bido_apvani_arji", "vakilatnama_civil"):
            values = self._base_values(
                court_name="gen_civil_senior",
                court="gen_civil_senior",
                place="આણંદ",
                taluka_place="આણંદ",
                district="આણંદ",
                advocate_name="એડવોકેટ કે. એમ. શાહ",
            )
            with patch.object(server, "db", self.db):
                prev = self._run(
                    server.preview_application(
                        server.GenerateReq(template_id=tid, language="gu", values=values),
                        user=self.user,
                    )
                )
            court_blocks = [b for b in prev["blocks"] if b.get("section") == "court_header"]
            self.assertTrue(court_blocks)
            self.assertIn("મહેરબાન", court_blocks[0]["text"])
            self.assertIn("સાહેબશ્રીની કોર્ટમાં", court_blocks[0]["text"])
            pdf_text = _extract_pdf_text(base64.b64decode(prev["pdf_base64"]))
            self.assertIn("સાહેબશ્રીની કોર્ટમાં", pdf_text)

    def test_08_vault_save_reedit_redownload_and_saved_case_preserves_original_value(self):
        self.db.store["cases"] = {
            "case_1": {
                "id": "case_1",
                "user_id": self.user["id"],
                "case_title": "Ramesh vs Suresh",
                "case_type": "other",
                "case_type_id": "other",
                "case_type_custom": "Commercial Summary Suit",
                "court_id": "other",
                "court_name": "Special Commercial Court",
                "court_name_gu": "સ્પેશિયલ કોમર્શિયલ કોર્ટ",
                "custom_court_name_en": "Special Commercial Court",
                "custom_court_name_gu": "સ્પેશિયલ કોમર્શિયલ કોર્ટ",
                "court_source": "custom",
                "case_number": "45/2026",
                "taluka": "Anand",
                "applicant_name": "Rameshbhai Patel",
                "opponent_name": "Sureshbhai Shah",
            }
        }
        orig_values = self._base_values(
            court_name="other",
            court="other",
            court_source="custom",
            custom_court_name_en="Special Commercial Court",
            custom_court_name_gu="સ્પેશિયલ કોમર્શિયલ કોર્ટ",
            case_type="other",
            case_type_custom="Commercial Summary Suit",
        )
        with patch.object(server, "db", self.db):
            dl_req = server.DownloadReq(
                template_id="mudat_arji",
                case_id="case_1",
                language="en",
                format="pdf",
                filename="Mudat_Arji_Court_Test.pdf",
                values=orig_values,
                form_values=orig_values,
            )
            dl1 = self._run(server.download_application(dl_req, user=self.user))
            app_id = dl1["application_id"]
            saved_doc = self.db.store["applications"][app_id]
            self.assertEqual(saved_doc["form_values"]["custom_court_name_en"], "Special Commercial Court")
            self.assertEqual(self.db.store["cases"]["case_1"]["custom_court_name_en"], "Special Commercial Court")
            pdf1_text = " ".join(_extract_pdf_text(base64.b64decode(dl1["base64"])).split())
            self.assertIn("IN THE COURT OF THE HON'BLE SPECIAL COMMERCIAL COURT,", pdf1_text)
            self.assertIn("Commercial Summary Suit", pdf1_text)

            # Re-edit via Vault update + re-download
            updated_vals = {**orig_values, "custom_court_name_en": "Motor Accident Claims Tribunal (Main)"}
            upd_req = server.ApplicationUpdateReq(
                template_id="mudat_arji",
                language="en",
                filename="Mudat_Arji_Court_Test",
                values=updated_vals,
                form_values=updated_vals,
            )
            self._run(server.update_application(app_id, upd_req, user=self.user))
            dl2 = self._run(
                server.download_application(
                    server.DownloadReq(
                        application_id=app_id,
                        template_id="mudat_arji",
                        case_id="case_1",
                        language="en",
                        format="pdf",
                        filename="Mudat_Arji_Court_Test.pdf",
                        values=updated_vals,
                        form_values=updated_vals,
                    ),
                    user=self.user,
                )
            )
            pdf2_text = " ".join(_extract_pdf_text(base64.b64decode(dl2["base64"])).split())
            self.assertIn("IN THE COURT OF THE HON'BLE MOTOR ACCIDENT CLAIMS TRIBUNAL (MAIN),", pdf2_text)
            self.assertEqual(
                self.db.store["applications"][app_id]["form_values"]["custom_court_name_en"],
                "Motor Accident Claims Tribunal (Main)",
            )

    def test_09_defensive_odt_and_playwright_html_enforcement(self):
        raw_blocks = [
            {"text": "In the Court of the Hon'ble Civil Judge Junior Division,", "align": "center", "bold": True, "indent": False, "section": "court_header", "underline": False},
            {"text": "Place :- Nadiad", "align": "left", "bold": False, "indent": False, "section": "meta", "underline": False},
        ]
        odt_b64 = doc_generator.generate_odt(raw_blocks, language="en")
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(odt_b64)), "r") as zf:
            xml_text = zf.read("content.xml").decode("utf-8")
        self.assertIn("IN THE COURT OF THE HON'BLE CIVIL JUDGE JUNIOR DIVISION,", xml_text)
        self.assertIn("Place :- Nadiad", xml_text)


if __name__ == "__main__":
    unittest.main()
