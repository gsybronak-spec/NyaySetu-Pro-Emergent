import asyncio
import base64
import re
import sys
import unittest
import zlib
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))

for mod in [
    "google", "google.cloud", "google.cloud.firestore",
    "razorpay", "jwt", "bcrypt", "httpx", "dotenv",
]:
    if mod not in sys.modules:
        sys.modules[mod] = MagicMock()

import server


def _decompress_pdf_streams(pdf_bytes: bytes) -> bytes:
    parts = [pdf_bytes]
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_bytes)
        try:
            for i in range(len(pdf)):
                tp = pdf[i].get_textpage()
                parts.append(tp.get_text_range().encode("utf-8"))
        finally:
            pdf.close()
    except Exception:
        pass
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.DOTALL):
        chunk = m.group(1).strip()
        try:
            raw = base64.a85decode(chunk[:-2], adobe=False) if chunk.endswith(b"~>") else chunk
            parts.append(zlib.decompress(raw))
        except Exception:
            try:
                parts.append(zlib.decompress(chunk))
            except Exception:
                pass
    return re.sub(rb"\s+", b" ", b"\n".join(parts))


class TestCustomCourtPreviewDownloadParity(unittest.TestCase):
    def _dummy_user(self):
        return {
            "id": "u_test_custom_court",
            "name": "Adv. Test",
            "advocate_name_en": "Adv. Test",
            "advocate_name_gu": "એડવોકેટ ટેસ્ટ",
            "unlimited_access": True,
            "is_owner": True,
        }

    def test_closing_purshish_en_custom_court_preview_matches_download(self):
        async def _run():
            user = self._dummy_user()
            req_vals = {
                "district": "gandhinagar",
                "court": "XxxxxxxxxX",
                "court_name": "XxxxxxxxxX",
                "court_id": None,
                "court_source": "custom",
                "custom_court_name_en": "XxxxxxxxxX",
                "custom_court_name_gu": "",
                "case_type": "Jcc",
                "case_type_id": "other",
                "case_type_custom": "Jcc",
                "case_number": "11",
                "party_1_role": "complainant",
                "party_1_name": "Sss",
                "party_name": "Sss",
                "party_2_role": "accused",
                "party_2_name": "K",
                "opposite_party": "K",
                "advocate_for": "complainant",
                "date": "2026-12-07",
            }
            tpl = next(t for t in server.TEMPLATES if t.get("id") == "closing_purshish")
            with patch.object(server, "db", None), \
                 patch.object(server, "_get_template_by_id", return_value=tpl), \
                 patch.object(server, "_get_setting", return_value="A4"):
                prev_req = server.GenerateReq(
                    template_id="closing_purshish",
                    language="en",
                    values=dict(req_vals),
                )
                dl_req = server.DownloadReq(
                    template_id="closing_purshish",
                    language="en",
                    values=dict(req_vals),
                    format="pdf",
                )
                prev = await server.preview_application(prev_req, user=user)
                dl = await server.download_application(dl_req, user=user)
                return prev, dl

        prev, dl = asyncio.run(_run())
        self.assertIn("IN THE COURT OF THE HON'BLE XXXXXXXXXX,", prev["blocks"][0]["text"])
        self.assertIn("XxxxxxxxxX,", prev["content"])
        self.assertNotIn("HON'BLE ,", prev["content"])
        self.assertTrue(prev.get("pdf_base64"))
        self.assertTrue(dl.get("base64"))
        prev_bytes = base64.b64decode(prev["pdf_base64"])
        dl_bytes = base64.b64decode(dl["base64"])
        self.assertTrue(prev_bytes.startswith(b"%PDF"))
        self.assertTrue(dl_bytes.startswith(b"%PDF"))
        # Both PDFs render the exact custom court heading inside their content stream
        self.assertIn(b"XXXXXXXXXX", _decompress_pdf_streams(prev_bytes))
        self.assertIn(b"XXXXXXXXXX", _decompress_pdf_streams(dl_bytes))
        self.assertEqual(prev_bytes[:200], dl_bytes[:200])
        self.assertEqual(prev["content"], dl.get("content", prev["content"]))

    def test_raw_other_marker_with_custom_court_name_resolves_in_preview_and_download(self):
        async def _run():
            user = self._dummy_user()
            for lang, custom_en, custom_gu, expected in [
                ("en", "  Special Fast Track Court  ", "", "SPECIAL FAST TRACK COURT"),
                ("gu", "", "  મહેરબાન સ્પેશિયલ ફાસ્ટ ટ્રેક કોર્ટ  ", "મહેરબાન સ્પેશિયલ ફાસ્ટ ટ્રેક કોર્ટ"),
            ]:
                vals = {
                    "district": "gandhinagar",
                    "court": "other",
                    "court_name": "other",
                    "court_source": "custom",
                    "custom_court_name_en": custom_en,
                    "custom_court_name_gu": custom_gu,
                    "case_type": "other",
                    "case_type_id": "other",
                    "case_type_custom": "Jcc",
                    "case_number": "11",
                    "party_1_role": "plaintiff" if lang == "en" else "વાદી",
                    "party_1_name": "Sss",
                    "party_2_role": "defendant" if lang == "en" else "પ્રતિવાદી",
                    "party_2_name": "K",
                    "advocate_for": "plaintiff" if lang == "en" else "વાદી",
                    "adjournment_reason": "Illness" if lang == "en" else "માંદગીના",
                    "next_date": "2026-12-20",
                    "document_index_from": "1",
                    "document_index_to": "5",
                }
                for tid in ("closing_purshish", "document_exhibit_application", "mudat_arji"):
                    tpl = next(t for t in server.TEMPLATES if t.get("id") == tid)
                    with patch.object(server, "db", None), \
                         patch.object(server, "_get_template_by_id", return_value=tpl), \
                         patch.object(server, "_get_setting", return_value="A4"):
                        prev = await server.preview_application(
                            server.GenerateReq(template_id=tid, language=lang, values=dict(vals)),
                            user=user,
                        )
                        dl = await server.download_application(
                            server.DownloadReq(template_id=tid, language=lang, values=dict(vals), format="pdf"),
                            user=user,
                        )
                        first_block = prev["blocks"][0]["text"]
                        self.assertIn(expected, first_block, f"{tid} ({lang}) missing custom court in preview")
                        self.assertNotIn("other", first_block.lower())
                        self.assertEqual(
                            base64.b64decode(prev["pdf_base64"])[:12],
                            base64.b64decode(dl["base64"])[:12],
                        )
                        if lang == "en":
                            self.assertIn(
                                expected.encode("latin-1"),
                                _decompress_pdf_streams(base64.b64decode(prev["pdf_base64"])),
                            )
                            self.assertIn(
                                expected.encode("latin-1"),
                                _decompress_pdf_streams(base64.b64decode(dl["base64"])),
                            )

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
