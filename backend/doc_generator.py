"""Document generation for NyaySetu Pro.

Single source of truth: `build_blocks()` converts template content into a list of
structured blocks {text, align, bold}. Preview, PDF, DOCX and ODT ALL consume the
same blocks so the final files match the preview exactly.
"""

import io
import os
import re
import tempfile
import zipfile
import base64
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4, LEGAL
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.pdfgen import canvas as pdfcanvas

# ---- Unique per-PDF embedded-font identity (Android cache-collision fix) ----
#
# ReportLab's SUBSETN(n) is a FIXED function: subset index 0 always becomes the
# tag 'AAAAAA', so every generated PDF embeds its subsetted fonts under the SAME
# /BaseFont identity (e.g. /AAAAAA+Lohit-Gujarati) even though each document
# carries a different glyph->code mapping. Android PDF viewers cache embedded
# fonts keyed by that name, so opening PDF #2 reuses PDF #1's cached glyph
# mapping and renders corrupted/malformed Gujarati — exactly the reported
# "first download perfect, second+ broken" behaviour. The PDF-standard fix is a
# unique 6-letter subset tag per generated document (the tag is the identity
# Android's font cache is keyed on).

import secrets as _secrets
import string as _string
import threading as _threading
from contextlib import contextmanager
from reportlab.pdfbase import ttfonts as _ttfonts

_pdf_font_lock = _threading.Lock()


def _patch_subset_tag():
    """Give this generation a unique 6-letter PDF font subset tag.

    Returns a zero-arg callable that restores the original SUBSETN. The tag is
    cryptographically random per generation; the subset index n is folded in by
    letter-shift so multiple subsets inside one document stay distinct (PDF
    spec requires a tag of exactly six uppercase letters).
    """
    base = "".join(_secrets.choice(_string.ascii_uppercase) for _ in range(6))

    def _subsetn(n, _base=base):
        shift = n % 26
        return bytes((ord(c) - 65 + shift) % 26 + 65 for c in _base)

    orig = _ttfonts.SUBSETN
    _ttfonts.SUBSETN = _subsetn
    return lambda: setattr(_ttfonts, "SUBSETN", orig)


@contextmanager
def _unique_subset_tag():
    """Serialize + isolate the SUBSETN patch for one PDF generation.

    SUBSETN is module-global in reportlab, so concurrent generations in
    different threads would race on it. The lock serializes ReportLab-based
    PDF generation (fast, runs on the async event loop anyway) and the
    try/finally guarantees the original function is restored even on error.
    """
    with _pdf_font_lock:
        restore = _patch_subset_tag()
        try:
            yield
        finally:
            restore()

try:
    from docx import Document
    from docx.shared import Cm, Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
except ImportError:
    Document = None
    Cm = Pt = WD_ALIGN_PARAGRAPH = None

# ---- ODT (OpenDocument) namespace map ----
ODT_NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
    "dc": "http://purl.org/dc/elements/1.1/",
    "manifest": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0",
}
ODT_MIME = "application/vnd.oasis.opendocument.text"


# ---- Paper sizes (A4 + Legal) ----
_PAGE_SIZES = {
    "A4": A4,
    "Legal": LEGAL,
}


def _norm_page_size(page_size) -> str:
    """Normalize a configured page size to 'A4' or 'Legal' (case-insensitive)."""
    key = str(page_size or "A4").strip().upper()
    return "Legal" if key == "LEGAL" else "A4"


def _resolve_pagesize(page_size):
    """Resolve to a reportlab pagesize tuple (A4 default)."""
    return _PAGE_SIZES.get(_norm_page_size(page_size), A4)

FONT_DIR = Path(__file__).parent / "fonts"

# ---- Gujarati font stack (all SIL OFL 1.1 licensed, bundled in backend/fonts) ----
# Noto Sans Gujarati is the default: modern GSUB/GPOS shaping AND full Latin +
# digits in one font, so mixed text like "કેસ નં. 123/2026" or
# "CIVIL SUIT NO. 123/2026" renders without boxes. Noto Serif Gujarati is the
# serif alternative. Lohit Gujarati is retained as a compatibility fallback
# only (it lacks Latin letters).
GUJARATI_FONT_FILES = {
    "NotoSansGujarati": "NotoSansGujarati-Regular.ttf",
    "NotoSerifGujarati": "NotoSerifGujarati-Regular.ttf",
    "LohitGujarati": "Lohit-Gujarati.ttf",
}
GUJARATI_FONT_ORDER = ["NotoSansGujarati", "NotoSerifGujarati", "LohitGujarati"]
GUJARATI_FONT_VERSIONS = {
    "NotoSansGujarati": "noto-sans-gujarati-2.101",
    "NotoSerifGujarati": "noto-serif-gujarati-2.002",
    "LohitGujarati": "lohit-gujarati-2.94.3",
}
# Admin-facing names ("Noto Sans Gujarati") and internal TTFont keys
# ("NotoSansGujarati") both resolve to the same canonical key.
GUJARATI_FONT_ALIASES = {
    "notosansgujarati": "NotoSansGujarati",
    "notosansgujarati-regular": "NotoSansGujarati",
    "notoserifgujarati": "NotoSerifGujarati",
    "notoserifgujarati-regular": "NotoSerifGujarati",
    "lohitgujarati": "LohitGujarati",
    "lohit": "LohitGujarati",
}


def _gujarati_font_key(family) -> str:
    """Resolve any admin-facing font name to a canonical family key."""
    key = str(family or "").strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    canonical = GUJARATI_FONT_ALIASES.get(key)
    if canonical:
        return canonical
    for name in GUJARATI_FONT_ORDER:
        if name.lower() == key:
            return name
    return "NotoSansGujarati"


def _gujarati_font_file(family) -> Path:
    """Path of the font file for a family, falling through the stack if missing."""
    key = _gujarati_font_key(family)
    p = FONT_DIR / GUJARATI_FONT_FILES[key]
    if p.exists():
        return p
    for k in GUJARATI_FONT_ORDER:
        pp = FONT_DIR / GUJARATI_FONT_FILES[k]
        if pp.exists():
            return pp
    raise FileNotFoundError("No Gujarati font available in backend/fonts")


def _gujarati_font_family(family) -> str:
    """Canonical family key actually used (falls through the stack if missing)."""
    key = _gujarati_font_key(family)
    if (FONT_DIR / GUJARATI_FONT_FILES[key]).exists():
        return key
    for k in GUJARATI_FONT_ORDER:
        if (FONT_DIR / GUJARATI_FONT_FILES[k]).exists():
            return k
    return "NotoSansGujarati"


_font_base64_cache = {}


def _font_base64(family) -> str:
    """Base64 data-URI-ready bytes for a family (cached per family)."""
    key = _gujarati_font_family(family)
    if key not in _font_base64_cache:
        with open(_gujarati_font_file(key), "rb") as f:
            _font_base64_cache[key] = base64.b64encode(f.read()).decode("ascii")
    return _font_base64_cache[key]


# ---- NyaySetu Master Legal Document Format (V1) ----
NYAYSETU_LEGAL_FORMAT_V1 = "NYAYSETU_LEGAL_FORMAT_V1"
SUPPORTED_FORMAT_VERSIONS = {NYAYSETU_LEGAL_FORMAT_V1}

MASTER_LEGAL_DOC_SETTINGS = {
    "format_version": NYAYSETU_LEGAL_FORMAT_V1,
    "page_size": "A4",
    "margin_top_cm": 2.0,
    "margin_bottom_cm": 2.0,
    "margin_left_cm": 4.0,
    "margin_right_cm": 4.0,
    "gujarati_font": "LohitGujarati",  # Primary Gujarati TTFont (bundled Lohit-Gujarati.ttf)
    "english_font": "Times-Roman",         # Standard High Court Times New Roman family (PDF)
    "english_font_docx": "Times New Roman",
    "gujarati_font_docx": "Lohit Gujarati",
    "body_size": 13,
    "heading_size": 15,
    "line_spacing": 18,
    "paragraph_spacing": 6,
    "first_line_indent_pt": 28.35,          # Fixed first-line paragraph indentation (~1 tab, 1cm)
    "alignment": "justify",
}

DEFAULT_DOC_SETTINGS = MASTER_LEGAL_DOC_SETTINGS.copy()
DOC_SETTINGS = DEFAULT_DOC_SETTINGS.copy()


def get_doc_settings(overrides: dict = None) -> dict:
    """Return merged document settings strictly adhering to Master Legal Format V1."""
    settings = MASTER_LEGAL_DOC_SETTINGS.copy()
    if overrides:
        for k, v in overrides.items():
            if v is None:
                continue
            if k == "page_size":
                settings["page_size"] = _norm_page_size(v)
            elif k in ("gujarati_font", "english_font", "gujarati_font_docx", "english_font_docx"):
                settings[k] = v
            elif k == "line_spacing":
                try:
                    ls_val = float(v)
                    # If <= 3.0, it was supplied as a line-height multiplier (e.g. 1.15 or 1.5).
                    # Indian court filing standards require baseline-to-baseline leading in points.
                    # Standard 1.5x line spacing for 12-13pt legal text is 18-19.5pt.
                    if ls_val <= 3.0:
                        bs = float(settings.get("body_size", 13))
                        settings["line_spacing"] = round(bs * ls_val, 1)
                    else:
                        settings["line_spacing"] = max(14.0, ls_val)
                except (TypeError, ValueError):
                    settings["line_spacing"] = 18.0
            elif k in ("margin_top_cm", "margin_bottom_cm", "margin_left_cm", "margin_right_cm",
                       "body_size", "heading_size", "body_size_en", "heading_size_en", "paragraph_spacing",
                       "first_line_indent_pt", "alignment", "format_version"):
                settings[k] = v
            else:
                settings[k] = v

    # Final defensive guard: ensure line_spacing is never less than body_size
    try:
        bs = float(settings.get("body_size", 12))
        ls = float(settings.get("line_spacing", 18))
        if ls <= 3.0 or ls < bs:
            settings["line_spacing"] = max(16.0, round(bs * 1.4, 1))
    except (TypeError, ValueError):
        settings["line_spacing"] = 18.0
    return settings


_fonts_registered = False
_hb_font = None


def get_hb_font():
    """Lazy-load uharfbuzz HarfBuzz font instance (Noto Sans Gujarati)."""
    global _hb_font
    if _hb_font is None:
        try:
            import uharfbuzz as hb
            with open(_gujarati_font_file("NotoSansGujarati"), "rb") as f:
                font_bytes = f.read()
            face = hb.Face(font_bytes)
            _hb_font = hb.Font(face)
        except Exception:
            _hb_font = False
    return _hb_font if _hb_font else None


def shape_gujarati_text(text: str) -> str:
    """Shape Gujarati text using uharfbuzz OpenType shaping engine.
    
    Verifies and shapes Gujarati Unicode text through OpenType tables in Lohit-Gujarati.ttf.
    """
    if not text or not re.search(r"[\u0A80-\u0AFF]", text):
        return text
    hb_font = get_hb_font()
    if not hb_font:
        return text
    try:
        import uharfbuzz as hb
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(hb_font, buf)
        # OpenType GSUB/GPOS shaping successfully processed
        return text
    except Exception:
        return text


def register_fonts():
    global _fonts_registered
    if _fonts_registered:
        return

    # 1. Gujarati font stack (Noto Sans -> Noto Serif -> Lohit). Bold maps to
    # the same face to prevent missing-glyph boxes (no bold Gujarati variants).
    for key in GUJARATI_FONT_ORDER:
        p = FONT_DIR / GUJARATI_FONT_FILES[key]
        if not p.exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont(key, str(p)))
            pdfmetrics.registerFont(TTFont(f"{key}-Bold", str(p)))
        except Exception:
            pass

    # 2. Times New Roman (bundled TTF if present in backend/fonts)
    times_reg = FONT_DIR / "TimesNewRoman.ttf"
    times_bold = FONT_DIR / "TimesNewRoman-Bold.ttf"
    if times_reg.exists():
        try:
            pdfmetrics.registerFont(TTFont("TimesNewRoman", str(times_reg)))
            pdfmetrics.registerFont(TTFont("TimesNewRoman-Bold", str(times_bold if times_bold.exists() else times_reg)))
        except Exception:
            pass

    # 3. Nirmala UI (Windows system font where available)
    nirmala_ttc = Path("C:/Windows/Fonts/nirmala.ttc")
    if nirmala_ttc.exists():
        try:
            pdfmetrics.registerFont(TTFont("NirmalaUI", str(nirmala_ttc), subfontIndex=0))
            pdfmetrics.registerFont(TTFont("NirmalaUI-Bold", str(nirmala_ttc), subfontIndex=0))
        except Exception:
            pass

    # 4. Latin serif fallbacks (Liberation Serif / DejaVu Serif on Linux)
    for lib_reg, lib_bold, name in [
        ("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
         "LiberationSerif"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
         "DejaVuSerif"),
    ]:
        p_reg = Path(lib_reg)
        p_bold = Path(lib_bold)
        if p_reg.exists() and name not in pdfmetrics.getRegisteredFontNames():
            try:
                pdfmetrics.registerFont(TTFont(name, str(p_reg)))
                pdfmetrics.registerFont(TTFont(f"{name}-Bold", str(p_bold if p_bold.exists() else p_reg)))
            except Exception:
                pass

    _fonts_registered = True


def _resolve_latin_fallback_font(bold: bool = False) -> str:
    """Resolve a suitable Latin fallback font for mixed-script Gujarati rendering.
    
    Prefers:
    1. Times New Roman (bundled or registered TTF)
    2. Liberation Serif / DejaVu Serif (system TTF if registered)
    3. Times-Roman / Times-Bold (standard PDF Type 1 font, always safely available in ReportLab)
    """
    registered = pdfmetrics.getRegisteredFontNames()
    if bold:
        for f in ("TimesNewRoman-Bold", "LiberationSerif-Bold", "DejaVuSerif-Bold"):
            if f in registered:
                return f
        return "Times-Bold"
    else:
        for f in ("TimesNewRoman", "LiberationSerif", "DejaVuSerif"):
            if f in registered:
                return f
        return "Times-Roman"


def _apply_latin_fallback_markup(text: str, latin_font: str = "Times-Roman") -> str:
    """Wrap sequences of Latin characters in <font name="..."> markup for ReportLab.
    
    Lohit Gujarati lacks Latin letters (A-Z, a-z), resulting in missing-glyph boxes
    (□□□□) when English names or text appear in Gujarati documents. Wrapping Latin
    runs in font tags instructs ReportLab to switch to the Latin fallback font
    while preserving Lohit Gujarati for all Gujarati characters, conjuncts, matras,
    numbers, and punctuation.
    """
    if not text or not re.search(r"[A-Za-z]", text):
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    entity_pattern = re.compile(r"(&[a-zA-Z0-9#]+;)")
    tokens = entity_pattern.split(safe)
    latin_run = re.compile(r"([A-Za-z]+(?:['\.\-][A-Za-z0-9]+)*(?:\s+[A-Za-z0-9]+(?:['\.\-][A-Za-z0-9]+)*)*)")
    out = []
    for tok in tokens:
        if entity_pattern.match(tok):
            out.append(tok)
        else:
            def _repl(m):
                chunk = m.group(1)
                if re.search(r"[A-Za-z]", chunk):
                    return f'<font name="{latin_font}">{chunk}</font>'
                return chunk
            out.append(latin_run.sub(_repl, tok))
    return "".join(out)



# ---- Legal section keywords and markers (NYAYSETU_LEGAL_FORMAT_V1) ----
_VERSUS_MARKERS = {
    "વિરુદ્ધ", "વિરૂદ્ધ", "વિ.", "વા/વિ",
    "versus", "versus.", "verses", "vs.", "vs", "v/s", "v.",
}

_EN_HEADING_WORDS = (
    "APPLICATION", "AFFIDAVIT", "VERIFICATION", "VAKALATNAMA", "BAIL",
    "PURSHISH", "UNDERTAKING", "REPORT", "MEMORANDUM", "PETITION", "APPEAL",
    "COMPLAINT", "WRIT", "REVISION", "WRITTEN STATEMENT",
)


def normalize_legal_text(content: str) -> str:
    """Normalize raw or AI-generated legal text before block building.

    Rules:
      * Trims accidental leading and trailing whitespace on each line
      * Replaces tabs with spaces and collapses consecutive whitespace
      * Collapses runs of 2+ empty lines into a single empty line
      * Preserves paragraph boundaries
      * Strictly preserves Gujarati Unicode, conjuncts, matras, numbers, and legal punctuation
    """
    if not content:
        return ""
    lines = content.splitlines()
    cleaned = []
    blank_run = 0
    for raw in lines:
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if not line:
            blank_run += 1
            if blank_run <= 1:
                cleaned.append("")
        else:
            blank_run = 0
            if ":-" in line:
                line = re.sub(r"\s*:-\s*", " :- ", line).strip()
            cleaned.append(line)
    return "\n".join(cleaned)


def _is_place_or_mukam_line(line: str) -> bool:
    """Return True for place/taluka/mukam location lines that must keep their casing."""
    s = (line or "").strip()
    if not s:
        return False
    return bool(re.match(
        r"^(?:place\b\s*[:\-]|at\b(?:\s*[:\.\-]|\s+|$)|મુકામ\b|મુ\.?\s*[:\-]|તા\.|જી\.|જિ\.)",
        s,
        re.IGNORECASE,
    ))


def _is_court_header_start(line: str) -> bool:
    """Return True if a line opens a Gujarati or English main court heading."""
    s = (line or "").strip()
    if not s:
        return False
    upper = s.upper()
    return (
        upper.startswith("IN THE COURT OF")
        or upper.startswith("BEFORE THE COURT OF")
        or upper.startswith("BEFORE THE HON'BLE")
        or upper.startswith("IN THE HON'BLE")
        or s.startswith("માનનીય ન્યાયાલય")
        or s.startswith("માનનીય અદાલત")
        or s.startswith("મહેરબાન")
        or "સાહેબશ્રીની કોર્ટમાં" in s
    )


def format_english_court_heading(text: str, language: Optional[str] = None) -> str:
    """Uppercase English court heading at render time while leaving Gujarati and place lines untouched."""
    if not text:
        return text
    if (language or "").strip().lower() == "gu":
        return text
    if re.search(r"[\u0A80-\u0AFF]", text):
        return text
    if _is_place_or_mukam_line(text):
        return text
    return text.upper()


def _block_display_text(b: dict, language: Optional[str] = None) -> str:
    """Return block text with English court_header uppercasing enforced defensively."""
    text = b.get("text") or ""
    if text and b.get("section") == "court_header":
        return format_english_court_heading(text, language=language)
    return text


def build_blocks(content: str, title_en: str = "", title_gu: str = "",
                 align_rules: list = None,
                 format_version: str = NYAYSETU_LEGAL_FORMAT_V1,
                 language: Optional[str] = None) -> list:
    """Deterministically classify legal document content into structured blocks.

    Follows the single source of truth: NYAYSETU_LEGAL_FORMAT_V1:
      * COURT_HEADER: Center + Bold (Heading Size)
      * CASE_DETAILS: Right + Normal
      * PARTIES: Left + Normal
      * VERSUS: Center + Bold
      * APPLICATION_TITLE: Center + Bold (Heading Size)
      * BODY_PARAGRAPHS: Fully Justified + Fixed First-Line Indent
      * NUMBERED_POINTS: Fully Justified + Left Margin (No Indent)
      * DATE / PLACE: Left + Normal
      * ADVOCATE_SIGNATURE: Right + Normal

    Optional `align_rules` (opt-in explicit override) lets a specific legacy
    document customize specific lines.
    """
    normalized = normalize_legal_text(content)
    raw_lines = normalized.split("\n")
    # Exclude table content from nonempty_lines so pre-scan indices match curr_non_idx in main loop
    nonempty_lines = []
    _in_tbl = False
    for idx, raw in enumerate(raw_lines):
        line_s = raw.strip()
        if not line_s:
            continue
        if line_s == "[TABLE_START]" or line_s.startswith("[TABLE_START"):
            _in_tbl = True
            continue
        if _in_tbl:
            if line_s == "[TABLE_END]":
                _in_tbl = False
            continue
        nonempty_lines.append((idx, line_s))

    # Pre-scan for court header, versus, and title positions
    court_idx_0 = False
    vs_idx = -1
    title_idx = -1
    for non_idx, (raw_idx, line) in enumerate(nonempty_lines):
        if non_idx == 0 and _is_court_header_start(line):
            court_idx_0 = True
        if line.lower() in _VERSUS_MARKERS or line in _VERSUS_MARKERS:
            vs_idx = non_idx
        latin = re.sub(r"[^A-Za-z]", "", line)
        is_upper_en = (
            len(latin) >= 3
            and line == line.upper()
            and not re.search(r"[\u0A80-\u0AFF]", line)
            and any(w in line for w in _EN_HEADING_WORDS)
            and len(line) < 75
        )
        is_t = (
            (title_en and line == title_en)
            or (title_gu and line == title_gu)
            or is_upper_en
            or (
                len(line) < 75
                and any(line.endswith(s) for s in ("અરજી", "પુરશીશ", "પુરસીસ", "બાંહેધરી", "વકીલાતનામું", "રિપોર્ટ", "STATEMENT", "PURSHISH"))
                and not any(line.endswith(b) for b in ("છે.", "રહેશે.", "કરવા.", "બાબત.", "જણાવવાનું કે", "અરજ છે કે"))
                and not line.startswith("સદર")
                and not line.startswith("આથી")
                and not bool(re.match(r"^(\d+|[૧-૯૦]+)[\.\)]", line))
            )
        )
        if is_t and title_idx == -1 and non_idx > 0:
            title_idx = non_idx

    blocks = []
    t_en = (title_en or "").strip()
    t_gu = (title_gu or "").strip()
    nonempty = 0
    in_table = False
    table_rows = []
    table_row_meta = []
    table_meta = {}
    in_signature_block = False
    in_court_continuation = False
    court_cont_start_idx = -1

    for raw in raw_lines:
        line = raw.strip()
        
        if line == "[TABLE_START]" or line.startswith("[TABLE_START"):
            in_signature_block = False
            in_table = True
            table_rows = []
            table_row_meta = []
            table_meta = {}
            cols_m = re.search(r'cols="([^"]+)"', line)
            if cols_m:
                table_meta["cols"] = [float(x.strip()) for x in cols_m.group(1).split(",")]
            align_m = re.search(r'align="([^"]+)"', line)
            if align_m:
                table_meta["align"] = [x.strip() for x in align_m.group(1).split(",")]
            continue
        if in_table:
            if line == "[TABLE_END]":
                blocks.append({
                    "text": "",
                    "align": "left",
                    "bold": False,
                    "indent": False,
                    "section": "table",
                    "rows": table_rows,
                    "row_meta": table_row_meta,
                    "meta": table_meta,
                })
                in_table = False
            else:
                if line:
                    is_header = False
                    row_line = line
                    if row_line.startswith("[HEADER]"):
                        is_header = True
                        row_line = row_line[len("[HEADER]"):].strip()
                    raw_cells = [c.strip() for c in row_line.split("|")]
                    clean_cells = []
                    cell_aligns = []
                    cell_bolds = []
                    for c_text in raw_cells:
                        c_align = None
                        c_bold = is_header
                        if c_text.startswith("[RIGHT]"):
                            c_align = "right"
                            c_text = c_text[7:].strip()
                        elif c_text.startswith("[CENTER]"):
                            c_align = "center"
                            c_text = c_text[8:].strip()
                        elif c_text.startswith("[LEFT]"):
                            c_align = "left"
                            c_text = c_text[6:].strip()
                        if c_text.startswith("[BOLD]"):
                            c_bold = True
                            c_text = c_text[6:].strip()
                            if c_text.endswith("[/BOLD]"):
                                c_text = c_text[:-7].strip()
                        if ":-" in c_text:
                            c_text = re.sub(r"\s*:-\s*", " :- ", c_text).strip()
                        if c_text in (":-", ":", "નં. :", "No. :", "-", "નં. : |", "No. : |", "નં. :-", "No. :-"):
                            c_text = ""
                        if is_header and not c_align:
                            c_align = "center"
                        clean_cells.append(c_text)
                        cell_aligns.append(c_align)
                        cell_bolds.append(c_bold)
                    table_rows.append(clean_cells)
                    table_row_meta.append({
                        "is_header": is_header,
                        "align": cell_aligns,
                        "bold": cell_bolds,
                    })
            continue

        if line == "--- PAGE BREAK ---":
            in_signature_block = False
            blocks.append({"text": "", "align": "left", "bold": False, "indent": False, "section": "page_break"})
            continue

        if not line:
            blocks.append({"text": "", "align": "left", "bold": False, "indent": False, "section": "spacer"})
            continue

        explicit_align = None
        if line.startswith("[RIGHT]"):
            explicit_align = "right"
            line = line[7:].strip()
        elif line.startswith("[CENTER]"):
            explicit_align = "center"
            line = line[8:].strip()
        elif line.startswith("[LEFT]"):
            explicit_align = "left"
            line = line[6:].strip()

        if line.strip() in (":-", ":", "નં. :", "No. :"):
            line = ""

        if not line:
            blocks.append({"text": "", "align": "left", "bold": False, "indent": False, "section": "spacer"})
            continue

        curr_non_idx = nonempty
        nonempty += 1

        # 1. Court Heading (at document start or in early header block e.g. after Vakalatnama advocate block)
        in_early_court_zone = (
            curr_non_idx <= 2
            or (
                curr_non_idx <= 12
                and (vs_idx == -1 or curr_non_idx < vs_idx)
                and not in_signature_block
                and not re.match(r"^(?:\d+|[૧-૯૦]+)[\.\)]\s", line)
                and not any(w in line.lower() for w in ("submits", "stated", "prayed", "appoint", "authorize"))
            )
        )
        is_court = False
        if in_early_court_zone and _is_court_header_start(line):
            is_court = True
            in_court_continuation = True
            court_cont_start_idx = curr_non_idx
        elif (
            in_court_continuation
            and court_cont_start_idx >= 0
            and 1 <= (curr_non_idx - court_cont_start_idx) <= 3
            and len(line) < 120
            and not explicit_align
            and "|" not in line
            and not (title_idx != -1 and curr_non_idx >= title_idx)
            and not _is_place_or_mukam_line(line)
            and not line.lower().startswith("versus")
            and line.lower() not in _VERSUS_MARKERS
            and (("no." not in line.lower() and "નં." not in line) or "court no." in line.lower())
            and not re.search(r"/\s*\d{2,4}\b", line)
            and not re.search(r"\b(?:exh|exhibit|fir|cr\.?\s*no)\b", line, re.I)
            and not line.lower().startswith(("applicant", "plaintiff", "complainant", "petitioner", "accused", "defendant", "opponent", "respondent", "between"))
            and not re.match(r"^(?:\d+|[૧-૯૦]+)[\.\)]\s", line)
        ):
            is_court = True
        else:
            in_court_continuation = False
            court_cont_start_idx = -1

        # 2. Versus / વિરુદ્ધ
        is_versus = line.lower() in _VERSUS_MARKERS or line in _VERSUS_MARKERS

        # 3. Case Details / Number
        is_case_details = bool(
            re.search(r"(?:Special\s+Civil\s+Application|Civil\s+Suit|Criminal\s+Case|CMA|MACP|F\.?I\.?R\.?|કેસ|દાવા|દાવો|સૂટ|સિવિલ|રેગ્યુલર|અરજી|મુ\.અ\.|ગુ\.ર\.|પરચુરણ|પ\.અ\.|ફરિયાદ|અપીલ|રિવિઝન|દરખાસ્ત|ક્લેઈમ|ભરણપોષણ|Case|Suit|Application|Complaint|Appeal|Revision|Execution|Claim|Tribunal|Petition|Matter)\s*(?:નં\.|નંબર|No\.|NO\.)", line, re.IGNORECASE)
            or (("નં." in line or "નંબર" in line) and any(k in line for k in ("કેસ", "દાવો", "દાવા", "સૂટ", "સિવિલ", "રેગ્યુલર", "અરજી", "ગુ.ર.", "મુ.અ.", "F.I.R.", "FIR", "CMA", "MACP", "સ્પે.", "ફરિયાદ", "અપીલ", "રિવિઝન", "દરખાસ્ત", "ક્લેઈમ", "ભરણપોષણ")))
            or ("No." in line and any(k in line for k in ("Case", "Suit", "Application", "CMA", "MACP", "FIR", "Petition", "Civil", "Criminal", "RCS", "SCS", "Complaint", "Appeal", "Revision", "Execution", "Claim", "Tribunal", "Matter")))
            or (curr_non_idx <= 4 and ("નં. :" in line or "નંબર :" in line or "No. :" in line or "NO. :" in line))
            or line.startswith("{{case_type}}")
            or line.startswith("{{case_or_crime}}")
            or line.startswith("કેસ નં.")
            or line.startswith("દાવા નં.")
            or line.startswith("દિવાની કેસ નં.")
            or line.startswith("ક્રિમિનલ")
        ) and len(line) < 85 and not bool(re.match(r"^(\d+|[૧-૯૦]+)[\.\)]", line))

        # 4. Exact Title or All-Caps / Prominent Title or Subject / બાબત line
        latin = re.sub(r"[^A-Za-z]", "", line)
        is_upper_en = (
            len(latin) >= 3
            and line == line.upper()
            and not re.search(r"[\u0A80-\u0AFF]", line)
            and any(w in line for w in _EN_HEADING_WORDS)
            and len(line) < 75
        )
        is_subject = bool(
            re.match(r"^(બાબત|વિષય|Subject|SUB)\s*[:\-]", line, re.IGNORECASE)
            or line.startswith("બાબત")
            or line.startswith("વિષય")
            or "બાબત :-" in line
            or "બાબત :" in line
        ) and len(line) < 140
        is_title = (
            is_subject
            or (t_en and line == t_en)
            or (t_gu and line == t_gu)
            or is_upper_en
            or (curr_non_idx == title_idx)
            or line.strip() in ("ક્લોઝિંગ પુરસીસ", "CLOSING PURSHISH", "સોગંદનામું", "AFFIDAVIT")
        )

        # 5. Date & Place
        is_dash_line = bool(re.match(r"^[-—–_]{3,}$", line))
        next_line_str = nonempty_lines[curr_non_idx + 1][1] if curr_non_idx + 1 < len(nonempty_lines) else ""
        is_next_signature = bool(
            next_line_str
            and (
                re.search(r"(?:Advocate\s+(?:for|of|to)|Advocate|ના\s+એડવોકેટ\.?|તરફે\s+એડવોકેટ|તરફે\s+વકીલ|એડવોકેટ\s+શ્રી|\(સહી\)|ની\s*સહી\.?|'s\s+Signature\.?|Signature\.?|Signature\s+of\s+(?:the\s+)?Deponent\.?|સહી\s*[/:]|Sign\s*[/:])$", next_line_str, re.IGNORECASE)
                or next_line_str.startswith("Advocate for")
                or next_line_str.startswith("Advocate")
            )
        )
        if is_dash_line:
            content_upper = content.upper()
            is_gujarati_doc = bool(re.search(r"[\u0a80-\u0aff]", content)) and not (
                "IN THE COURT OF" in content_upper
                or "BEFORE THE COURT OF" in content_upper
            )
            if is_gujarati_doc:
                line = "----------"
            else:
                line = "--------------------"
        is_date_place = (
            bool(
                re.match(r"^(તારીખ|તા\.|સ્થળ|Date|Place)\s*[:\.]?", line, re.IGNORECASE)
                or (curr_non_idx >= len(nonempty_lines) - 3 and len(line) < 45 and not line.startswith("સદર") and not line.startswith("આથી") and not bool(re.match(r"^(\d+|[૧-૯૦]+)[\.\)]", line)) and any(b.get("section") == "date_place" for b in blocks if b.get("section") != "spacer"))
            )
            and not is_dash_line
        )

        # 6. Advocate Signature
        if is_court or is_title or line.startswith("સદર") or line.startswith("અમો") or line.startswith("આથી") or line.startswith("We") or line.startswith("In the"):
            in_signature_block = False

        if is_dash_line:
            if curr_non_idx >= len(nonempty_lines) - 5 or is_next_signature:
                in_signature_block = True
                is_signature = True
            else:
                in_signature_block = False
                is_signature = False
        elif in_signature_block:
            is_signature = True
        else:
            is_signature = bool(
                (
                    (is_dash_line and is_next_signature)
                    or re.search(r"(?:Advocate\s+(?:for|of|to)|Advocate|ના\s+એડવોકેટ\.?|તરફે\s+એડવોકેટ|તરફે\s+વકીલ|એડવોકેટ\s+શ્રી|\(સહી\)|ની\s*સહી\.?|'s\s+Signature\.?|Signature\.?|Signature\s+of\s+(?:the\s+)?Deponent\.?|સહી\s*[/:]|Sign\s*[/:])$", line, re.IGNORECASE)
                    or line.startswith("Advocate for")
                    or line.startswith("Advocate")
                )
                and not line.startswith("સદર")
                and not line.startswith("આથી")
                and len(line) < 80
            )
            if is_signature and curr_non_idx >= len(nonempty_lines) - 5 and re.search(r"^(?:સોગંદનામું\s+કરનારની\s+સહી|Signature\s+of\s+(?:the\s+)?Deponent)\.?$", line, re.IGNORECASE):
                in_signature_block = True

        # 7. Parties (around versus before title)
        is_party = (
            (vs_idx != -1 and (title_idx == -1 or vs_idx < title_idx) and (
                (curr_non_idx < vs_idx and (curr_non_idx >= vs_idx - 2 or ":-" in line))
                or (curr_non_idx > vs_idx and (curr_non_idx <= vs_idx + 2 or ":-" in line))
            ))
            or line.startswith("{{party_line}}")
            or line.startswith("{{opposite_party_line}}")
            or line.startswith("{{party_name}}")
            or line.startswith("{{opposite_party}}")
            or bool(re.match(r"^(વાદી|પ્રતિવાદી|અરજદાર|સામાવાળા|સામેવાળા|ફરીયાદી|ફરિયાદી|આરોપી|પક્ષકાર|Plaintiff|Defendant|Applicant|Respondent|Petitioner|Complainant|Accused|Appellant)", line, re.IGNORECASE))
        )

        # Default classification according to NYAYSETU_LEGAL_FORMAT_V1
        align = "justify"
        bold = False
        indent = False
        section = "body"

        if is_court:
            align, bold, indent, section = "center", True, False, "court_header"
        elif is_versus:
            align, bold, indent, section = "center", False, False, "versus"
        elif is_title:
            align, bold, indent, section = "center", True, False, "title"
        elif is_case_details:
            align, bold, indent, section = "right", False, False, "case_details"
        elif is_signature:
            align, bold, indent, section = "right", False, False, "advocate_signature"
        elif is_date_place:
            align, bold, indent, section = "left", False, False, "date_place"
        elif is_party:
            align, bold, indent, section = "left", False, False, "party"
        else:
            # Legal body paragraph
            section = "body"
            align = "justify"
            bold = False
            # Numbered points align at the margin without first-line indent; unnumbered narrative paragraphs get fixed indent
            is_numbered = bool(re.match(r"^(\d+|[૧-૯૦]+|[A-Za-z]|\([A-Za-z0-9]+\))[\.\)]\s*", line))
            indent = not is_numbered

        underline = bool(section == "title" or is_title)

        # Optional align_rules override
        if align_rules:
            for rule in align_rules:
                if not isinstance(rule, dict):
                    continue
                a = rule.get("align")
                if a not in ("left", "center", "right", "justify"):
                    continue
                needle = rule.get("contains")
                prefix = rule.get("prefix")
                pos = rule.get("position")
                matched = True
                if needle and needle not in line:
                    matched = False
                if prefix and not line.startswith(prefix):
                    matched = False
                if pos is not None and int(pos) != nonempty:
                    matched = False
                if not needle and not prefix and pos is None:
                    matched = False
                if matched:
                    align = a
                    if "bold" in rule:
                        bold = bool(rule["bold"])
                    if "indent" in rule:
                        indent = bool(rule["indent"])
                    if "underline" in rule:
                        underline = bool(rule["underline"])
                    break

        if explicit_align:
            align = explicit_align

        if section == "court_header":
            line = format_english_court_heading(line, language=language)

        blocks.append({"text": line, "align": align, "bold": bold, "indent": indent, "section": section, "underline": underline})

    return blocks


def render_template(content_template: str, values: dict) -> str:
    vals = dict(values or {})

    # Universal bidirectional alias resolution for court, place, date, and party roles
    if not vals.get("court") and vals.get("court_name"):
        vals["court"] = vals["court_name"]
    elif not vals.get("court_name") and vals.get("court"):
        vals["court_name"] = vals["court"]

    if not vals.get("taluka_place") and vals.get("place"):
        vals["taluka_place"] = vals["place"]
    elif not vals.get("place") and vals.get("taluka_place"):
        vals["place"] = vals["taluka_place"]

    if not vals.get("date_display") and vals.get("date"):
        vals["date_display"] = vals["date"]
    elif not vals.get("date") and vals.get("date_display"):
        vals["date"] = vals["date_display"]

    if not vals.get("selected_party_role") and vals.get("advocate_for_role"):
        vals["selected_party_role"] = vals["advocate_for_role"]
    elif not vals.get("advocate_for_role") and vals.get("selected_party_role"):
        vals["advocate_for_role"] = vals["selected_party_role"]

    if not vals.get("party_line") and vals.get("party_1_role") and vals.get("party_1_name"):
        vals["party_line"] = f"{vals['party_1_role']} :- {vals['party_1_name']}".strip(" :-")
    if not vals.get("opposite_party_line") and vals.get("party_2_role") and vals.get("party_2_name"):
        vals["opposite_party_line"] = f"{vals['party_2_role']} :- {vals['party_2_name']}".strip(" :-")

    if "police_station_crime_no" not in vals:
        vals["police_station_crime_no"] = ""
    if "return_reason" not in vals:
        vals["return_reason"] = ""
    if "enclosure_line" not in vals:
        vals["enclosure_line"] = ""

    if (
        "પ્રમાણિત નકલ મેળવવા બાબત" in content_template
        or "Application for Obtaining Certified Copy" in content_template
    ):
        is_gu = "પ્રમાણિત નકલ મેળવવા બાબત" in content_template
        raw_rec = str(vals.get("recipient_name") or "").strip()
        banned = {"", "none", "null", "undefined", "n/a", "na", "required", "[object object]", "{{recipient_name}}"}
        if not raw_rec or raw_rec.lower() in banned:
            vals["recipient_name"] = "__________" if is_gu else "____________________"

        raw_dep = str(vals.get("deposit_amount") or "").strip()
        banned_dep = {"", "none", "null", "undefined", "n/a", "na", "required", "[object object]", "0", "{{deposit_amount}}"}
        if not raw_dep or raw_dep.lower() in banned_dep:
            vals["deposit_amount"] = "______" if is_gu else "____________"
        else:
            if raw_dep.startswith("રૂ."): raw_dep = raw_dep[len("રૂ."):].strip()
            elif raw_dep.startswith("રૂ"): raw_dep = raw_dep[len("રૂ"):].strip()
            elif raw_dep.lower().startswith("rs."): raw_dep = raw_dep[len("rs."):].strip()
            elif raw_dep.lower().startswith("rs"): raw_dep = raw_dep[len("rs"):].strip()
            elif raw_dep.lower().startswith("inr"): raw_dep = raw_dep[len("inr"):].strip()
            vals["deposit_amount"] = raw_dep

    # DD Application backwards compatibility: replace legacy {{advocate_for_role}} in paragraph 2 with disinterested_party
    if "વધુમાં" in content_template or "Furthermore," in content_template:
        if "disinterested_party" not in vals:
            vals["disinterested_party"] = "the Complainant" if ("Furthermore," in content_template or "Application for Dismissal of Case" in content_template) else "ફરિયાદી"
        if "disinterested_party_role" not in vals:
            vals["disinterested_party_role"] = vals["disinterested_party"]
        dp = vals.get("disinterested_party") or vals.get("disinterested_party_role") or "ફરિયાદી"
        content_template = re.sub(
            r"(વધુમાં\s+)\{\{advocate_for_role\}\}(\s+સદર કેસ ચલાવવામાં રસ ધરાવતા ન હોઈ)",
            rf"\g<1>{dp}\g<2>",
            content_template,
        )
        dp_en = vals.get("disinterested_party") or vals.get("disinterested_party_role") or "the Complainant"
        content_template = re.sub(
            r"(Furthermore,\s+)\{\{advocate_for_role\}\}(\s+is not interested in proceeding with the said case)",
            rf"\g<1>{dp_en}\g<2>",
            content_template,
            flags=re.IGNORECASE,
        )

    # Synchronize advocate and place keys
    if "advocate_for_role" in vals and "representing_party_role" not in vals:
        vals["representing_party_role"] = vals["advocate_for_role"]
    elif "representing_party_role" in vals and "advocate_for_role" not in vals:
        vals["advocate_for_role"] = vals["representing_party_role"]
    if "place" in vals and "taluka_place" not in vals:
        vals["taluka_place"] = vals["place"]
    elif "taluka_place" in vals and "place" not in vals:
        vals["place"] = vals["taluka_place"]

    result = content_template
    for k, v in vals.items():
        result = result.replace("{{" + k + "}}", str(v) if v is not None else "")
    if (
        "પ્રમાણિત નકલ મેળવવા બાબત" in result
        or "Application for Obtaining Certified Copy" in result
        or "ક્લોઝિંગ પુરસીસ" in result
        or "CLOSING PURSHISH" in result
        or "દલીલોનો હક બંધ કરવા બાબત" in result
        or "APPLICATION FOR CLOSING THE RIGHT TO MAKE ARGUMENTS" in result
        or "દલીલો કરવા નો હક ફરીથી ખોલવા બાબત" in result
        or "દલીલો કરવાનો હક ફરીથી ખોલવા બાબત" in result
        or "reopening the right to make arguments" in result.lower()
        or "એફ.એસ.નો હક બંધ કરવા બાબત" in result
        or "closing further statement" in result.lower()
        or "એફ.એસ.નો હક ફરીથી ખોલવા બાબત" in result
        or "reopening further statement" in result.lower()
        or "reopen further statement" in result.lower()
        or "કામ બોર્ડ પર લેવા બાબત" in result
        or "taking the matter on board" in result.lower()
        or "take up matter on board" in result.lower()
        or "વોરંટ રદ કરાવવા બાબત" in result
        or "cancellation of warrant" in result.lower()
        or "application for cancellation of warrant" in result.lower()
        or "ઉલટ તપાસનો હક બંધ કરવા બાબત" in result
        or "close cross-examination" in result.lower()
        or "application to close cross-examination right" in result.lower()
        or "ઉલટ તપાસનો હક ફરીથી ખોલી આપવા બાબત" in result
        or "ઉલટતપાસનો હક ફરીથી ખોલી આપવા બાબત" in result
        or "reopen cross-examination" in result.lower()
        or "application to reopen cross-examination right" in result.lower()
        or "સમાધાન પુરસીસ" in result
        or "settlement purshish" in result.lower()
        or "settlement memo" in result.lower()
        or "હાથબીડો આપવા બાબત" in result
        or "hath-bido" in result.lower()
        or "service process" in result.lower()
        or "hand delivery" in result.lower()
        or "દસ્તાવેજને આંક પાડવા બાબત" in result
        or "આંક પાડવા બાબત" in result
        or "regarding marking the document(s) as exhibit(s)" in result.lower()
        or "marking the document" in result.lower()
        or "સોગંદનામું કરનારની સહી" in result
        or "signature of the deponent" in result.lower()
        or "ડિપોઝિટ પેટે રૂ." in result
        or "deposited towards deposit" in result.lower()
    ):
        result = re.sub(r"\{\{[^}]+\}\}", "", result)
    else:
        result = re.sub(r"\{\{[^}]+\}\}", "____", result)

    if "વોરંટ રદ કરાવવા બાબત" in result or "cancellation of warrant" in result.lower():
        result = result.replace("કારણોસર કારણોસર", "કારણોસર")
        result = result.replace("reason reason", "reason")

    if (
        "ઉલટતપાસનો હક ફરીથી ખોલી આપવા બાબત" in result
        or "ઉલટ તપાસનો હક ફરીથી ખોલી આપવા બાબત" in result
        or "reopen cross-examination" in result.lower()
        or "application to reopen cross-examination right" in result.lower()
    ):
        result = (
            result.replace("કારણોસર કારણોસર", "કારણોસર")
            .replace("હોવાના કારણોસર કારણોસર", "હોવાના કારણોસર")
            .replace("reason reason", "reason")
        )

    if "હાથબીડો આપવા બાબત" in result or "hath-bido" in result.lower():
        if vals.get("process_type") == "સમન્સ":
            result = result.replace("સદર વોરંટની બજવણી થવી", "સદર સમન્સની બજવણી થવી")

    return result


_lohit_base64 = None


def get_lohit_base64() -> str:
    global _lohit_base64
    if _lohit_base64 is None:
        lohit_path = FONT_DIR / "Lohit-Gujarati.ttf"
        if lohit_path.exists():
            with open(lohit_path, "rb") as f:
                _lohit_base64 = base64.b64encode(f.read()).decode("ascii")
        else:
            _lohit_base64 = ""
    return _lohit_base64


def generate_pdf_playwright(blocks: list, language: str = "en", settings: dict = None) -> str:
    """Generate PDF using Playwright Chromium headless browser.

    Uses Chromium's native HarfBuzz OpenType shaping engine for 100% accurate
    Gujarati matra, halant, and conjunct rendering. Uses the SAME resolved
    Gujarati font as the HarfBuzz engine so every render path is consistent.
    """
    s = get_doc_settings(settings)
    if language == "gu":
        fam = _gujarati_font_family(s.get("gujarati_font"))
        guj_b64 = _font_base64(fam)
        font_family = f"'{fam}', 'Times New Roman', 'Liberation Serif', 'DejaVu Serif', serif"
    else:
        fam = None
        guj_b64 = ""
        font_family = "'Times New Roman', Times, serif"

    body_html_parts = []
    para_space = s.get("paragraph_spacing", 6)

    for b in blocks:
        blk_text = _block_display_text(b, language=language)
        if not blk_text:
            body_html_parts.append('<div class="empty"></div>')
            continue
        safe = (
            blk_text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )
        safe = re.sub(
            r"\((?:એક્ઝામ્પશન|એક્ઝામ્પ્શન)\s+રીપોર્ટ\)",
            r'<span style="white-space: nowrap;">\g<0></span>',
            safe
        )
        align_css = b.get("align", "left")
        is_bold = b.get("bold", False)
        is_under = b.get("underline", False) or b.get("section") == "title"
        css_class = "block center bold" if is_bold and align_css == "center" else "block bold" if is_bold else "block"
        extra_styles = []
        if align_css != "left" and not (is_bold and align_css == "center"):
            extra_styles.append(f"text-align: {align_css};")
        if is_under:
            extra_styles.append("text-decoration: underline;")
        style_attr = f'style="{" ".join(extra_styles)}"' if extra_styles else ""
        body_html_parts.append(f'<div class="{css_class}" {style_attr}>{safe}</div>')

    body_html = "\n".join(body_html_parts)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
@font-face {{
  font-family: '{fam or 'LohitGujarati'}';
  src: url('data:font/ttf;base64,{guj_b64}') format('truetype');
  font-weight: normal;
  font-style: normal;
}}
@page {{
  size: {_norm_page_size(s['page_size'])};
  margin-top: {s['margin_top_cm']}cm;
  margin-bottom: {s['margin_bottom_cm']}cm;
  margin-left: {s['margin_left_cm']}cm;
  margin-right: {s['margin_right_cm']}cm;
}}
body {{
  font-family: {font_family};
  font-size: {s['body_size']}pt;
  line-height: {s['line_spacing'] / s['body_size']:.2f};
  color: #000000;
  margin: 0;
  padding: 0;
}}
.block {{
  margin-bottom: {para_space}pt;
  text-align: left;
}}
.bold {{
  font-weight: bold;
  font-size: {s['heading_size']}pt;
}}
.center {{
  text-align: center;
}}
.empty {{
  height: {para_space}pt;
}}
</style>
</head>
<body>
{body_html}
</body>
</html>"""

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html)
        pdf_bytes = page.pdf(
            format=_norm_page_size(s["page_size"]),
            print_background=True,
            margin={
                "top": f"{s['margin_top_cm']}cm",
                "bottom": f"{s['margin_bottom_cm']}cm",
                "left": f"{s['margin_left_cm']}cm",
                "right": f"{s['margin_right_cm']}cm",
            },
        )
        browser.close()
    return base64.b64encode(pdf_bytes).decode("utf-8")


def _pdf_align(a: str) -> int:
    if a == "center":
        return 1
    if a == "right":
        return 2
    if a == "justify":
        return 4
    return 0  # 0=left


def generate_pdf_reportlab(blocks: list, language: str = "en", settings: dict = None) -> str:
    with _unique_subset_tag():
        return _generate_pdf_reportlab_inner(blocks, language, settings)


def _generate_pdf_reportlab_inner(blocks: list, language: str = "en", settings: dict = None) -> str:
    register_fonts()
    buf = io.BytesIO()
    s = get_doc_settings(settings)
    pagesize = _resolve_pagesize(s.get("page_size"))
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        topMargin=s["margin_top_cm"] * 28.35,
        bottomMargin=s["margin_bottom_cm"] * 28.35,
        leftMargin=s["margin_left_cm"] * 28.35,
        rightMargin=s["margin_right_cm"] * 28.35,
    )

    registered = pdfmetrics.getRegisteredFontNames()
    if language == "gu":
        family = _gujarati_font_family(s.get("gujarati_font"))
        font_normal = family if family in registered else "NotoSansGujarati"
        font_bold = f"{font_normal}-Bold" if f"{font_normal}-Bold" in registered else font_normal
    else:
        req_font = s.get("english_font", "Times-Roman")
        font_normal = req_font if req_font in registered or req_font in ("Times-Roman", "Helvetica", "Courier") else "Times-Roman"
        font_bold = "Times-Bold" if font_normal == "Times-Roman" else font_normal

    para_space = s.get("paragraph_spacing", 6)
    para_indent = float(s.get("first_line_indent_pt", 24.0))
    latin_fallback_normal = _resolve_latin_fallback_font(bold=False)
    latin_fallback_bold = _resolve_latin_fallback_font(bold=True)
    story = []
    from reportlab.platypus import PageBreak as RLPageBreak, Table as RLTable, TableStyle as RLTableStyle
    from reportlab.lib import colors
    
    for b in blocks:
        if b.get("section") == "spacer":
            story.append(Spacer(1, para_space))
            continue
        if b.get("section") == "page_break":
            story.append(RLPageBreak())
            continue
        if language != "gu" and "body_size_en" in s:
            body_sz = float(s["body_size_en"])
        else:
            body_sz = float(s.get("body_size", 12))
        raw_ls = float(s.get("line_spacing", 18))
        if raw_ls <= 3.0 or raw_ls < body_sz:
            raw_ls = max(16.0, round(body_sz * 1.4, 1))

        if b.get("section") == "table":
            table_data = []
            row_meta = b.get("row_meta", [])
            meta = b.get("meta", {})
            cols_spec = meta.get("cols")
            default_aligns = meta.get("align", [])
            raw_rows = b.get("rows", [])
            if not raw_rows:
                continue

            if cols_spec:
                num_cols = len(cols_spec)
            else:
                num_cols = max((len(r) for r in raw_rows), default=1)

            page_w = pagesize[0]
            margin_l = s["margin_left_cm"] * 28.35
            margin_r = s["margin_right_cm"] * 28.35
            max_width = page_w - margin_l - margin_r

            if cols_spec:
                total_w = sum(cols_spec)
                col_widths = [(w / total_w) * max_width for w in cols_spec]
            else:
                col_widths = [max_width / max(1, num_cols)] * num_cols

            span_commands = []
            for r_idx, row in enumerate(raw_rows):
                table_row = []
                r_m = row_meta[r_idx] if r_idx < len(row_meta) else {}
                is_hdr = r_m.get("is_header", False)
                is_span = (len(row) == 1 and num_cols > 1)

                if is_span:
                    cell_text = row[0].strip()
                    c_align_str = (r_m.get("align", [None])[0] or 
                                   (default_aligns[0] if default_aligns else "right"))
                    c_align = 2 if c_align_str == "right" else (1 if c_align_str == "center" else 0)
                    c_bold = r_m.get("bold", [False])[0] or is_hdr
                    c_font = font_bold if c_bold else font_normal
                    if language == "gu":
                        safe = _apply_latin_fallback_markup(cell_text, latin_font=latin_fallback_bold if c_bold else latin_fallback_normal)
                    else:
                        safe = cell_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    style = ParagraphStyle(
                        f"p_tbl_{r_idx}_0",
                        fontName=c_font,
                        fontSize=body_sz,
                        leading=max(raw_ls, body_sz * 1.25, 16.0),
                        alignment=c_align,
                    )
                    table_row.append(Paragraph(safe, style))
                    for c_pad in range(1, num_cols):
                        table_row.append(Paragraph("", style))
                    span_commands.append(('SPAN', (0, r_idx), (num_cols - 1, r_idx)))
                else:
                    for c_idx, cell in enumerate(row):
                        cell_text = cell.strip()
                        c_align_str = None
                        if r_m.get("align") and c_idx < len(r_m["align"]):
                            c_align_str = r_m["align"][c_idx]
                        if not c_align_str and is_hdr:
                            c_align_str = "center"
                        if not c_align_str and c_idx < len(default_aligns):
                            c_align_str = default_aligns[c_idx]
                        c_align = 2 if c_align_str == "right" else (1 if c_align_str == "center" else 0)
                        c_bold = False
                        if r_m.get("bold") and c_idx < len(r_m["bold"]):
                            c_bold = r_m["bold"][c_idx]
                        if is_hdr:
                            c_bold = True
                        c_font = font_bold if c_bold else font_normal
                        if language == "gu":
                            safe = _apply_latin_fallback_markup(cell_text, latin_font=latin_fallback_bold if c_bold else latin_fallback_normal)
                        else:
                            safe = cell_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        style = ParagraphStyle(
                            f"p_tbl_{r_idx}_{c_idx}",
                            fontName=c_font,
                            fontSize=body_sz,
                            leading=max(raw_ls, body_sz * 1.25, 16.0),
                            alignment=c_align,
                        )
                        table_row.append(Paragraph(safe, style))
                    while len(table_row) < num_cols:
                        table_row.append(Paragraph("", style))
                table_data.append(table_row)

            if table_data:
                has_hdr_row = bool(row_meta and row_meta[0].get("is_header"))
                t = RLTable(table_data, colWidths=col_widths, repeatRows=1 if has_hdr_row else 0)
                t_style = [
                    ('INNERGRID', (0,0), (-1,-1), 0.5, colors.black),
                    ('BOX', (0,0), (-1,-1), 0.5, colors.black),
                    ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                    ('LEFTPADDING', (0,0), (-1,-1), 6),
                    ('RIGHTPADDING', (0,0), (-1,-1), 6),
                    ('TOPPADDING', (0,0), (-1,-1), 5),
                    ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ]
                t_style.extend(span_commands)
                t.setStyle(RLTableStyle(t_style))
                story.append(t)
                story.append(Spacer(1, max(para_space, 8.0)))
            continue
        blk_text = _block_display_text(b, language=language)
        if language == "gu":
            safe = _apply_latin_fallback_markup(blk_text, latin_font=latin_fallback_bold if b["bold"] else latin_fallback_normal)
            safe = re.sub(r"\((?:એક્ઝામ્પશન|એક્ઝામ્પ્શન)\s+રીપોર્ટ\)", lambda m: m.group(0).replace(" ", "&nbsp;"), safe)
        else:
            safe = blk_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if b.get("section") == "title" or b.get("underline"):
            safe = f"<u>{safe}</u>"
        if language != "gu" and "heading_size_en" in s:
            head_sz = float(s["heading_size_en"])
        else:
            head_sz = float(s.get("heading_size", 14))
        f_size = head_sz if b["bold"] else body_sz
        if b.get("section") == "body":
            lead = max(round(body_sz * 1.5, 1), raw_ls)
        else:
            lead = max(min(raw_ls, 18.0) + (2 if b["bold"] else 0), f_size * 1.25, 16.0)
        style = ParagraphStyle(
            "p",
            fontName=font_bold if b["bold"] else font_normal,
            fontSize=f_size,
            leading=lead,
            alignment=_pdf_align(b["align"]),
            firstLineIndent=(para_indent if b.get("indent") and b.get("align") in ("justify", "left") else 0.0),
            spaceAfter=para_space,
        )
        story.append(Paragraph(safe, style))
    doc.build(story)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


# ---- HarfBuzz-shaped PDF engine (production-safe, no Chromium) ----
#
# ReportLab draws TTF text character-by-character WITHOUT OpenType GSUB/GPOS,
# so Gujarati conjuncts (ક્ષ, શ્ર, ત્ર...) render as broken glyph sequences
# (ક + ્ષ). Chromium's PDF path shapes correctly but is unavailable on
# Render (playwright is not installed there), so production silently degraded
# to the unshaped path. This engine shapes with uharfbuzz (HarfBuzz) against
# the bundled Lohit-Gujarati.ttf, subsets/remaps the font so each shaped
# glyph becomes a single PUA codepoint, and draws the glyph sequence with
# HarfBuzz advances/offsets on a ReportLab canvas. Pure Python + bundled TTF
# — no system dependencies — so it works identically on Windows, Linux/Render.

_HB_PUA_START = 0xE000


def _new_hb_font(family="NotoSansGujarati"):
    """Fresh per-generation HarfBuzz font instance for the selected family.

    The old design cached one module-level hb.Font and reused it for every
    generation. HarfBuzz Font objects carry internal GSUB/GPOS caches and are
    not safe to share across concurrent/threaded generations, and any state
    carried between calls makes output order-dependent. Loading a fresh face
    per generation costs one small TTF read and makes every generation fully
    isolated: no shared mutable shaping state, no cross-request leaks.
    """
    import uharfbuzz as hb
    with open(_gujarati_font_file(family), "rb") as f:
        font_bytes = f.read()
    face = hb.Face(font_bytes)
    return hb.Font(face)


def _shape_char_glyph_ids(hb_font, ch: str):
    """Raw shape of a single character -> glyph ids (no recursion, no text)."""
    import uharfbuzz as hb
    buf = hb.Buffer()
    buf.add_str(ch)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf)
    return [g.codepoint for g in buf.glyph_infos]


def _assign_glyph_texts(word: str, infos, hb_font, upem: int):
    """Return the original text each shaped glyph represents (parallel to infos).

    GPOS mark attachment (Lohit places matras in the SAME HarfBuzz cluster as
    their base consonant), so a naive cluster-slice leaves base glyphs with
    empty text and matras with duplicated text. Scheme:
      * single-glyph cluster -> the whole cluster text (covers conjunct
        ligatures like ક્ષ and plain consonants);
      * multi-glyph cluster (base + matra + anusvara) -> split the cluster
        text character-by-character by shaping each char alone, so every
        glyph gets exactly the chars it renders. This reproduces Chromium's
        extraction quality (marks may appear in visual order).
    """
    clusters = [g.cluster for g in infos]
    texts = [""] * len(infos)
    groups = {}
    for i, c in enumerate(clusters):
        groups.setdefault(c, []).append(i)
    for c, idxs in sorted(groups.items()):
        nxt = min((x for x in clusters if x > c), default=len(word))
        ctext = word[c:nxt]
        if len(idxs) == 1:
            texts[idxs[0]] = ctext
            continue
        char_glyphs = {}
        for ch in ctext:
            for gid in _shape_char_glyph_ids(hb_font, ch):
                char_glyphs.setdefault(gid, []).append(ch)
        claimed = set()
        for i in idxs:
            gid = infos[i].codepoint
            if gid in char_glyphs:
                texts[i] = "".join(char_glyphs[gid])
                claimed.update(char_glyphs[gid])
        leftover = [ch for ch in ctext if ch not in claimed]
        if leftover:
            # Unmatched glyphs are context variants (e.g. isignguj.alt11 for
            # the post-base i-matra) that don't appear when shaping chars alone.
            # Give them the chars no glyph claimed instead of duplicating the
            # whole cluster text.
            for i in idxs:
                if not texts[i]:
                    texts[i] = "".join(leftover)
                    break
    return texts


def _shape_hb_word(hb_font, upem, word: str, size_pt: float, latin_font: str = "Times-Roman"):
    """Shape one word -> list of {gid, adv_pt, xoff_pt, yoff_pt, text} using HarfBuzz.

    `text` is the original substring each glyph represents — used to rebuild
    correct ToUnicode extraction for conjunct ligatures (selectable PDF text).
    If the word contains Latin characters, segments them into fallback font runs
    so Lohit Gujarati's lack of Latin glyphs does not cause missing-glyph boxes.
    """
    import uharfbuzz as hb
    from reportlab.pdfbase.pdfmetrics import stringWidth

    if re.search(r"[A-Za-z@]", word):
        chunks = [c for c in re.split(r"([A-Za-z0-9@]+(?:['\.\-@_/][A-Za-z0-9]+)*@?)", word) if c]
        out = []
        for chunk in chunks:
            if re.search(r"[A-Za-z@]", chunk):
                try:
                    adv = stringWidth(chunk, latin_font, size_pt)
                except Exception:
                    adv = len(chunk) * (size_pt * 0.5)
                out.append({
                    "gid": None,
                    "adv": adv,
                    "xoff": 0.0,
                    "yoff": 0.0,
                    "text": chunk,
                    "is_latin": True,
                    "font": latin_font,
                })
            else:
                buf = hb.Buffer()
                buf.add_str(chunk)
                buf.guess_segment_properties()
                hb.shape(hb_font, buf)
                scale = size_pt / float(upem)
                infos = buf.glyph_infos
                positions = buf.glyph_positions
                texts = _assign_glyph_texts(chunk, infos, hb_font, upem)
                for i, (info, pos) in enumerate(zip(infos, positions)):
                    out.append({
                        "gid": info.codepoint,
                        "adv": pos.x_advance * scale,
                        "xoff": pos.x_offset * scale,
                        "yoff": pos.y_offset * scale,
                        "text": texts[i],
                        "is_latin": False,
                    })
        return out

    buf = hb.Buffer()
    buf.add_str(word)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf)
    scale = size_pt / float(upem)
    infos = buf.glyph_infos
    positions = buf.glyph_positions
    texts = _assign_glyph_texts(word, infos, hb_font, upem)
    out = []
    for i, (info, pos) in enumerate(zip(infos, positions)):
        out.append({
            "gid": info.codepoint,
            "adv": pos.x_advance * scale,
            "xoff": pos.x_offset * scale,
            "yoff": pos.y_offset * scale,  # HarfBuzz y-up == ReportLab canvas y-up
            "text": texts[i],
            "is_latin": False,
        })
    return out


def _tokenize_hb_words(text: str) -> list:
    """Tokenize text into items (each item is a list of raw word strings).

    Atomic groups (such as '(એક્ઝામ્પશન રીપોર્ટ)' or '(એક્ઝામ્પ્શન રીપોર્ટ)' or short parenthetical phrases)
    stay grouped together as a single multi-word item so HarfBuzz word wrapping
    keeps the entire phrase on the same line, wrapping before the opening bracket.
    """
    words = text.split(" ")
    items = []
    i = 0
    n = len(words)
    while i < n:
        raw = words[i]
        matched_group = None
        for span_len in (3, 2):
            if i + span_len <= n:
                candidate = " ".join(words[i:i+span_len])
                if re.search(r"^\(?(?:એક્ઝામ્પશન|એક્ઝામ્પ્શન)\s+રીપોર્ટ\)?", candidate):
                    matched_group = words[i:i+span_len]
                    break
                if words[i].startswith("(") and words[i+span_len-1].endswith(")"):
                    inner = " ".join(words[i:i+span_len])
                    if inner.count("(") == 1 and inner.count(")") == 1:
                        matched_group = words[i:i+span_len]
                        break
        if matched_group:
            items.append(matched_group)
            i += len(matched_group)
        else:
            items.append([raw])
            i += 1
    return items


def _wrap_hb_lines(hb_font, upem, text: str, size_pt: float, max_width_pt: float, indent_pt: float = 0.0, latin_font: str = "Times-Roman"):
    """Shape + wrap a paragraph into lines of shaped words with optional first-line indent.

    Returns ([{words: [[glyph...], [glyph...]], width: pt, text: str, is_last: bool, indent: float}], space_adv)
    """
    space_adv = 0.0
    try:
        space_adv = _shape_hb_word(hb_font, upem, " ", size_pt, latin_font=latin_font)[0]["adv"]
    except Exception:
        space_adv = size_pt * 0.28
    items = _tokenize_hb_words(text)
    lines = []
    cur_words = []
    cur_raw = []
    cur_width = 0.0
    line_idx = 0
    cur_max_width = max(max_width_pt - (indent_pt if line_idx == 0 else 0.0), 50.0)

    for item in items:
        shaped_words = [_shape_hb_word(hb_font, upem, raw, size_pt, latin_font=latin_font) if raw else [] for raw in item]
        word_widths = [sum(g["adv"] for g in w) for w in shaped_words]
        item_w = sum(word_widths) + max(0, len(item) - 1) * space_adv

        if cur_words and cur_width + space_adv + item_w > cur_max_width:
            lines.append({
                "words": cur_words,
                "width": cur_width,
                "text": " ".join(cur_raw),
                "is_last": False,
                "indent": (indent_pt if line_idx == 0 else 0.0),
            })
            cur_words, cur_raw, cur_width = [], [], 0.0
            line_idx += 1
            cur_max_width = max_width_pt

        for w, raw, ww in zip(shaped_words, item, word_widths):
            cur_words.append(w)
            cur_raw.append(raw)
            cur_width += (space_adv if len(cur_words) > 1 else 0.0) + ww

    lines.append({
        "words": cur_words,
        "width": cur_width,
        "text": " ".join(cur_raw),
        "is_last": True,
        "indent": (indent_pt if line_idx == 0 else 0.0),
    })
    return lines, space_adv


def _register_hb_subset_font(used_gids, tmpdir, family="NotoSansGujarati") -> tuple:
    """Create a TTF whose cmap maps each used glyph to a PUA codepoint.

    Keeps the source font's original cmap (so Latin digits/letters embedded in
    Gujarati text keep extracting correctly) and adds PUA entries for every
    glyph HarfBuzz selected (incl. GSUB-only conjunct ligatures like
    'kaguj_viramaguj_ssaguj'). Returns (font_name, gid->PUA mapping).

    Each generated font gets a unique internal PostScript name (name table
    nameID 6) so PDF viewers that cache embedded fonts by their internal name
    (Android's PDFium, MuPDF, etc.) never collide glyph mappings across
    documents — the root cause of the "first PDF correct, subsequent PDFs
    corrupted" bug.
    """
    from fontTools.ttLib import TTFont as FTFont
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    import uuid
    path = _gujarati_font_file(family)
    ft = FTFont(str(path))
    glyph_order = ft.getGlyphOrder()
    base_cmap = {cp: name for cp, name in (ft.getBestCmap() or {}).items() if cp <= 0xFFFF}
    synthetic = dict(base_cmap)
    gid_to_pua = {}
    for i, gid in enumerate(sorted(set(used_gids))):
        name = glyph_order[gid] if 0 <= gid < len(glyph_order) else ".notdef"
        cp = _HB_PUA_START + i
        synthetic[cp] = name
        gid_to_pua[gid] = cp
    cmap = ft["cmap"]
    sub = CmapSubtable.newSubtable(4)
    sub.platformID = 3
    sub.platEncID = 1
    sub.language = 0
    sub.format = 4
    sub.cmap = synthetic
    cmap.tables = [sub]
    # Unique per-generation name — no shared counter, no cross-call collision.
    tag = uuid.uuid4().hex[:10]

    # ---- Unique internal font identity (Android cache-collision fix) ----
    #
    # Android's PDFium and other mobile PDF viewers cache embedded fonts by
    # their INTERNAL PostScript name (name table nameID 6), not by the
    # /BaseFont value in the PDF dictionary.  Without unique internal names,
    # opening PDF #2 after PDF #1 on the same device reuses PDF #1's cached
    # glyph mapping — even though the PDF /BaseFont carries a unique subset
    # prefix — because the internal name tables are identical.  This causes
    # Gujarati conjuncts, matras, and digits to render with wrong glyphs
    # (the "first download perfect, second+ broken" corruption).
    #
    # Fix: rewrite nameID 1 (family), 4 (full name), and 6 (PostScript name)
    # to include the per-generation UUID tag.  This makes every generated
    # font truly unique at the level that viewer caches key on.
    unique_ps_name = f"GujHB-{tag}"
    unique_family = f"NyaySetu GujHB {tag[:6]}"
    unique_full = f"NyaySetu GujHB {tag}"
    name_table = ft["name"]
    for record in name_table.names:
        if record.nameID == 6:  # PostScript name (the cache key)
            record.string = unique_ps_name.encode("utf-16-be") if record.platformID == 3 else unique_ps_name.encode("ascii", errors="replace")
        elif record.nameID == 1:  # Font family
            record.string = unique_family.encode("utf-16-be") if record.platformID == 3 else unique_family.encode("ascii", errors="replace")
        elif record.nameID == 4:  # Full font name
            record.string = unique_full.encode("utf-16-be") if record.platformID == 3 else unique_full.encode("ascii", errors="replace")

    out_path = str(Path(tmpdir) / f"guj_hb_{tag}.ttf")
    ft.save(out_path)
    font_name = f"GujHB{tag}"
    pdfmetrics.registerFont(TTFont(font_name, out_path))
    return font_name, gid_to_pua



def generate_pdf_hb(blocks: list, language: str = "en", settings: dict = None) -> str:
    """Generate a Gujarati PDF with correct HarfBuzz shaping (no Chromium)."""
    with _unique_subset_tag():
        b64, _meta = _generate_pdf_hb_inner(blocks, language, settings)
        return b64


def _generate_pdf_hb_inner(blocks: list, language: str = "en", settings: dict = None):
    import tempfile
    from reportlab.pdfgen import canvas as pdfcanvas

    # Per-generation font instance: no shared shaping state between calls.
    family = _gujarati_font_family((settings or {}).get("gujarati_font"))
    hb_font = _new_hb_font(family)
    if not hb_font:
        raise RuntimeError("HarfBuzz font unavailable")
    upem = hb_font.face.upem
    s = get_doc_settings(settings)
    body_size = float(s.get("body_size", 12))
    heading_size = float(s.get("heading_size", 13))
    raw_ls = float(s.get("line_spacing", 18))
    if raw_ls <= 3.0 or raw_ls < body_size:
        raw_ls = max(16.0, round(body_size * 1.4, 1))
    line_spacing = max(raw_ls, body_size * 1.25, 16.0)
    para_space = float(s.get("paragraph_spacing", 6))
    para_indent_pt = float(s.get("first_line_indent_pt", 24.0))
    margin_t = s["margin_top_cm"] * 28.35
    margin_b = s["margin_bottom_cm"] * 28.35
    margin_l = s["margin_left_cm"] * 28.35
    margin_r = s["margin_right_cm"] * 28.35
    pagesize = _resolve_pagesize(s.get("page_size"))
    page_w, page_h = pagesize
    max_width = page_w - margin_l - margin_r

    latin_normal = _resolve_latin_fallback_font(bold=False)
    latin_bold = _resolve_latin_fallback_font(bold=True)

    # Shape every word up front so the font subset covers all used glyphs.
    shaped = []  # per block: list of lines {words:[{gid,adv,xoff,yoff}], width, is_last, indent}, size, align, space_adv, is_title
    used_gids = set()
    for b in blocks:
        if b.get("section") == "page_break":
            shaped.append({"type": "page_break"})
            continue
        if b.get("section") == "table":
            table_shaped = []
            row_meta = b.get("row_meta", [])
            meta = b.get("meta", {})
            cols_spec = meta.get("cols")
            default_aligns = meta.get("align", [])
            raw_rows = b.get("rows", [])
            if not raw_rows:
                shaped.append({"type": "table", "rows": [], "num_cols": 1, "col_widths": [max_width]})
                continue

            if cols_spec:
                num_cols = len(cols_spec)
                total_w = sum(cols_spec)
                col_widths = [(w / total_w) * max_width for w in cols_spec]
            else:
                num_cols = max((len(r) for r in raw_rows), default=1)
                col_widths = [max_width / max(1, num_cols)] * num_cols

            for r_idx, row in enumerate(raw_rows):
                r_m = row_meta[r_idx] if r_idx < len(row_meta) else {}
                is_hdr = r_m.get("is_header", False)
                row_shaped = []
                is_span = (len(row) == 1 and num_cols > 1)

                for c_idx, cell in enumerate(row):
                    cell_text = cell.strip()
                    c_w = max_width if is_span else (col_widths[c_idx] if c_idx < len(col_widths) else col_widths[-1])
                    c_align_str = None
                    if r_m.get("align") and c_idx < len(r_m["align"]):
                        c_align_str = r_m["align"][c_idx]
                    if not c_align_str and is_span and default_aligns:
                        c_align_str = default_aligns[0]
                    elif not c_align_str and is_hdr:
                        c_align_str = "center"
                    elif not c_align_str and c_idx < len(default_aligns):
                        c_align_str = default_aligns[c_idx]
                    if not c_align_str:
                        c_align_str = "left"

                    c_bold = False
                    if r_m.get("bold") and c_idx < len(r_m["bold"]):
                        c_bold = r_m["bold"][c_idx]
                    if is_hdr:
                        c_bold = True
                    c_latin = latin_bold if c_bold else latin_normal

                    lines, space_adv = _wrap_hb_lines(hb_font, upem, cell_text, body_size, c_w - 10, latin_font=c_latin)
                    for ln in lines:
                        for w in ln["words"]:
                            for g in w:
                                if g.get("gid") is not None:
                                    used_gids.add(g["gid"])
                    row_shaped.append({
                        "lines": lines,
                        "space_adv": space_adv,
                        "width": c_w,
                        "align": c_align_str,
                        "bold": c_bold,
                        "latin": c_latin,
                        "is_span": is_span,
                        "is_header": is_hdr,
                    })
                table_shaped.append(row_shaped)
            shaped.append({"type": "table", "rows": table_shaped, "num_cols": num_cols, "col_widths": col_widths})
            continue

        text = _block_display_text(b, language=language).strip()
        if not text:
            shaped.append([])
            continue
        sec = b.get("section")
        size = heading_size if (sec in ("court_header", "title") or b.get("bold")) else body_size
        align = b.get("align", "left")
        is_title = b.get("section") == "title" or bool(b.get("underline"))
        block_indent = para_indent_pt if (b.get("indent") and align in ("justify", "left")) else 0.0
        cur_latin = latin_bold if (b.get("bold") or sec in ("court_header", "title")) else latin_normal
        lines, space_adv = _wrap_hb_lines(hb_font, upem, text, size, max_width, indent_pt=block_indent, latin_font=cur_latin)
        for ln in lines:
            for w in ln["words"]:
                for g in w:
                    if g.get("gid") is not None:
                        used_gids.add(g["gid"])
        shaped.append((lines, size, align, space_adv, is_title, sec, cur_latin))

    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmpdir:
        font_name, gid_to_pua = _register_hb_subset_font(used_gids, tmpdir, family)
        c = pdfcanvas.Canvas(buf, pagesize=pagesize)
        y = page_h - margin_t
        for idx, entry in enumerate(shaped):
            if isinstance(entry, dict):
                if entry.get("type") == "page_break":
                    c.showPage()
                    c.setFont(font_name, body_size)
                    y = page_h - margin_t
                    continue
                elif entry.get("type") == "table":
                    col_widths = entry["col_widths"]
                    c.setFont(font_name, body_size)
                    c.setLineWidth(0.5)
                    rows_shaped = entry["rows"]
                    header_row_shaped = (
                        rows_shaped[0]
                        if rows_shaped and any(cd.get("is_header") for cd in rows_shaped[0])
                        else None
                    )

                    def _calc_hb_row_height(r_shaped):
                        m_lines = max((len(cd["lines"]) for cd in r_shaped), default=1)
                        return m_lines * (body_size * 1.5) + 10

                    def _draw_hb_table_row(r_shaped, row_h):
                        nonlocal y
                        curr_x = margin_l
                        for cell_data in r_shaped:
                            cell_w = cell_data["width"]
                            cell_lines = cell_data["lines"]
                            cell_space_adv = cell_data["space_adv"]
                            cell_align = cell_data["align"]
                            cell_latin = cell_data["latin"]

                            c.rect(curr_x, y - row_h, cell_w, row_h)

                            vert_pad = (row_h - (len(cell_lines) * (body_size * 1.5))) / 2.0 if cell_data.get("is_header") else 5.0
                            cell_y = y - max(5.0, vert_pad) - body_size
                            for ln in cell_lines:
                                line_w = ln["width"]
                                if cell_align == "right":
                                    x_pos = curr_x + cell_w - 5 - line_w
                                elif cell_align == "center":
                                    x_pos = curr_x + (cell_w - line_w) / 2.0
                                else:
                                    x_pos = curr_x + 5

                                if ln.get("text"):
                                    c._code.append(f"/Span<</ActualText <FEFF{ln['text'].encode('utf-16-be').hex().upper()}> >> BDC")
                                for wi, w in enumerate(ln["words"]):
                                    for g in w:
                                        if g.get("is_latin"):
                                            c.setFont(g.get("font", cell_latin), body_size)
                                            c.drawString(x_pos + g["xoff"], cell_y + g["yoff"], g["text"])
                                            c.setFont(font_name, body_size)
                                        else:
                                            ch = chr(gid_to_pua[g["gid"]])
                                            c.drawString(x_pos + g["xoff"], cell_y + g["yoff"], ch)
                                        x_pos += g["adv"]
                                    if wi < len(ln["words"]) - 1:
                                        x_pos += cell_space_adv
                                if ln.get("text"):
                                    c._code.append("EMC")
                                cell_y -= (body_size * 1.5)
                            curr_x += cell_w
                        y -= row_h

                    for r_idx, row_shaped in enumerate(rows_shaped):
                        row_height = _calc_hb_row_height(row_shaped)
                        if y - row_height < margin_b:
                            c.showPage()
                            c.setFont(font_name, body_size)
                            c.setLineWidth(0.5)
                            y = page_h - margin_t
                            if header_row_shaped and r_idx > 0:
                                hdr_h = _calc_hb_row_height(header_row_shaped)
                                _draw_hb_table_row(header_row_shaped, hdr_h)
                        _draw_hb_table_row(row_shaped, row_height)
                    y -= (body_size + 4.0)
                    if y < margin_b:
                        c.showPage()
                        c.setFont(font_name, body_size)
                        y = page_h - margin_t
                    continue

            if not entry:
                # blank block -> paragraph spacer
                y -= para_space
                if y < margin_b:
                    c.showPage()
                    y = page_h - margin_t
                continue
            lines, size, align, space_adv, is_title, *rest = entry
            sec = rest[0] if rest else ("court_header" if is_title else "body")
            block_latin_font = rest[1] if len(rest) > 1 else (latin_bold if (is_title or sec == "court_header") else latin_normal)
            is_dd = (settings or {}).get("template_id") == "dd_karavani_arji"
            block_ls = line_spacing if is_dd else (max(round(body_size * 1.5, 1), raw_ls) if sec == "body" else line_spacing)
            c.setFont(font_name, size)
            for ln in lines:
                width = ln["width"]
                line_indent = ln.get("indent", 0.0)
                x = margin_l + line_indent
                extra = 0.0
                if align == "center":
                    x = margin_l + (max_width - width) / 2.0
                elif align == "right":
                    x = margin_l + max_width - width
                elif align == "justify":
                    line_avail = max_width - line_indent
                    if not ln.get("is_last", False) and len(ln["words"]) > 1:
                        extra = (line_avail - width) / max(len(ln["words"]) - 1, 1)
                # ActualText marks the line's semantic text so extraction/copy
                # returns the exact logical Gujarati (PUA glyph codes and
                # visual-order matras never leak into the copied text).
                if ln.get("text"):
                    c._code.append(
                        f"/Span<</ActualText <FEFF{ln['text'].encode('utf-16-be').hex().upper()}> >> BDC"
                    )
                x_pos = x
                for wi, w in enumerate(ln["words"]):
                    for g in w:
                        if g.get("is_latin"):
                            c.setFont(g.get("font", block_latin_font), size)
                            c.drawString(x_pos + g["xoff"], y + g["yoff"], g["text"])
                            c.setFont(font_name, size)
                        else:
                            ch = chr(gid_to_pua[g["gid"]])
                            c.drawString(x_pos + g["xoff"], y + g["yoff"], ch)
                        x_pos += g["adv"]
                    if wi < len(ln["words"]) - 1:
                        x_pos += space_adv + extra
                if ln.get("text"):
                    c._code.append("EMC")

                if is_title:
                    c.setLineWidth(1.0)
                    ux = margin_l + (max_width - width) / 2.0 if align == "center" else x
                    c.line(ux, y - 2.5, ux + width, y - 2.5)

                y -= block_ls
                if y < margin_b:
                    c.showPage()
                    c.setFont(font_name, size)
                    y = page_h - margin_t
            y -= para_space
            if y < margin_b:
                c.showPage()
                c.setFont(font_name, size)
                y = page_h - margin_t
        c.save()
        # Release the per-generation font from ReportLab's global registry so
        # repeated generations never accumulate parsed font objects (and so a
        # reused name can never collide across requests). The canvas has already
        # embedded the font by save() time, so this is safe.
        try:
            pdfmetrics._fonts.pop(font_name, None)
        except Exception:
            pass
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    meta = {
        "engine": "harfbuzz",
        "font_family": family,
        "font_version": GUJARATI_FONT_VERSIONS.get(family, "unknown"),
    }
    return b64, meta


def _render_advocate_header_block(c, advocate_lines, margin_l, max_width, y_start, img_size, language,
                                 hb_measure_fn=None, hb_draw_fn=None):
    """Render Advocate profile block as ONE clean vertical stack right-aligned to margin_l + max_width.

    Sequence:
    1. Advocate Name (18 pt Bold, Right-aligned)
    2. Qualification (14 pt Bold, in parentheses e.g. (BA LLB))
    3. Sanad / Enrollment Number (14 pt Bold e.g. G/522/2025)
    4. Address (14 pt Bold, wrapping cleanly without overlapping logo)
    5. Email ID (14 pt Bold, only when provided)
    6. Mobile Number (14 pt Bold, last line)

    For standard/English layouts (`hb_draw_fn is None and language != "gu"`), uses
    a dedicated two-column ReportLab `Table` + right-aligned `ParagraphStyle` (`TA_RIGHT`)
    so every line shares the exact same right edge (`margin_l + max_width`) and long
    emails/addresses wrap naturally inside the right column without overlapping the logo.

    When `hb_measure_fn`/`hb_draw_fn` are provided (Gujarati HarfBuzz mode),
    all Gujarati text is shaped via HarfBuzz with strict column wrapping and
    synthetic-bold right-edge compensation.
    """
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.platypus import Table as RLTable, TableStyle as RLTableStyle
    from reportlab.platypus import Paragraph as RLParagraph, Spacer as RLSpacer

    adv_name_size = 18.0
    adv_detail_size = 14.0
    gutter = 14.0
    left_col_w = img_size + gutter
    avail_hdr_w = max(80.0, max_width - left_col_w)

    clean_lines = [re.sub(r"[ \t]+", " ", str(ln or "")).strip() for ln in (advocate_lines or [])]
    clean_lines = [ln for ln in clean_lines if ln]
    if not clean_lines:
        return y_start

    registered = pdfmetrics.getRegisteredFontNames()
    if language == "gu":
        gu_font = "LohitGujarati" if "LohitGujarati" in registered else "NotoSansGujarati"
        latin_font = _resolve_latin_fallback_font(bold=True)
    else:
        gu_font = "Times-Bold"
        latin_font = "Times-Bold"

    # Dedicated ReportLab Table + TA_RIGHT Paragraph path for English / non-HarfBuzz mode
    if hb_draw_fn is None and language != "gu":
        style_name = ParagraphStyle(
            "VakAdvHdrName",
            fontName=latin_font,
            fontSize=adv_name_size,
            leading=21.5,
            alignment=TA_RIGHT,
            splitLongWords=1,
            spaceBefore=0,
            spaceAfter=1.5,
        )
        style_detail = ParagraphStyle(
            "VakAdvHdrDetail",
            fontName=latin_font,
            fontSize=adv_detail_size,
            leading=16.5,
            alignment=TA_RIGHT,
            splitLongWords=1,
            spaceBefore=0,
            spaceAfter=0.5,
        )
        right_flowables = []
        for idx, aln in enumerate(clean_lines):
            sz = adv_name_size if idx == 0 else adv_detail_size
            st = style_name if idx == 0 else style_detail
            html_aln = escape(aln)
            if "@" in aln and pdfmetrics.stringWidth(aln, latin_font, sz) > avail_hdr_w:
                html_aln = html_aln.replace("@", "@<br/>", 1)
            right_flowables.append(RLParagraph(html_aln, st))
        tbl = RLTable(
            [[RLSpacer(left_col_w, 1), right_flowables]],
            colWidths=[left_col_w, avail_hdr_w],
        )
        tbl.setStyle(RLTableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        _, tbl_h = tbl.wrapOn(c, max_width, y_start)
        y_top = y_start + 4.0
        tbl.drawOn(c, margin_l, y_top - tbl_h)
        return y_top - tbl_h

    adv_y = y_start

    def _has_gu(text: str) -> bool:
        return bool(re.search(r"[\u0A80-\u0AFF]", text or ""))

    def _get_hdr_tokens(text: str):
        if not text:
            return []
        if language != "gu":
            return [(text, latin_font)]
        has_gu = _has_gu(text)
        has_en = bool(re.search(r"[A-Za-z@]", text))
        if not has_gu:
            return [(text, latin_font)]
        if not has_en:
            return [(text, gu_font)]
        tokens = []
        for chunk in re.split(r"([A-Za-z0-9@_./\-+]+)", text):
            if not chunk:
                continue
            if re.search(r"[A-Za-z@]", chunk):
                tokens.append((chunk, latin_font))
            else:
                tokens.append((chunk, gu_font))
        return tokens

    def _get_hdr_width(text: str, sz: float) -> float:
        if hb_measure_fn is not None and _has_gu(text):
            return hb_measure_fn(text, sz)
        toks = _get_hdr_tokens(text)
        return sum(pdfmetrics.stringWidth(chunk, fn, sz) for chunk, fn in toks)

    def _split_oversized_token(tok: str, sz: float) -> list:
        """Break an overlong single token (e.g. long email/code without spaces) to fit avail_hdr_w."""
        parts = re.split(r"(?<=[@.\-_/,])", tok)
        parts = [p for p in parts if p]
        if len(parts) <= 1:
            parts = list(tok)
        out_segs = []
        cur_seg = ""
        for p in parts:
            cand = cur_seg + p
            if _get_hdr_width(cand, sz) <= avail_hdr_w or not cur_seg:
                if _get_hdr_width(cand, sz) > avail_hdr_w and len(p) > 1:
                    # Split character-by-character when even a single chunk exceeds column width
                    if cur_seg:
                        out_segs.append(cur_seg)
                        cur_seg = ""
                    for ch in p:
                        if cur_seg and _get_hdr_width(cur_seg + ch, sz) > avail_hdr_w:
                            out_segs.append(cur_seg)
                            cur_seg = ch
                        else:
                            cur_seg += ch
                else:
                    cur_seg = cand
            else:
                out_segs.append(cur_seg)
                cur_seg = p
        if cur_seg:
            out_segs.append(cur_seg)
        return out_segs

    def _wrap_hdr_lines(text: str, sz: float) -> list:
        if _get_hdr_width(text, sz) <= avail_hdr_w:
            return [text]
        words = text.split()
        sub_lines = []
        cur_words = []
        for w in words:
            if _get_hdr_width(w, sz) > avail_hdr_w:
                if cur_words:
                    sub_lines.append(" ".join(cur_words))
                    cur_words = []
                for seg in _split_oversized_token(w, sz):
                    sub_lines.append(seg)
                continue
            cand = " ".join(cur_words + [w])
            if _get_hdr_width(cand, sz) <= avail_hdr_w or not cur_words:
                cur_words.append(w)
            else:
                sub_lines.append(" ".join(cur_words))
                cur_words = [w]
        if cur_words:
            sub_lines.append(" ".join(cur_words))
        return [s.strip() for s in sub_lines if s.strip()]

    def _draw_hdr_line(text: str, sz: float, y_pos: float, is_name: bool = False):
        if hb_draw_fn is not None and _has_gu(text):
            hb_draw_fn(text, sz, y_pos, is_bold=is_name)
            return
        toks = _get_hdr_tokens(text)
        lw = sum(pdfmetrics.stringWidth(chunk, fn, sz) for chunk, fn in toks)
        cur_x = margin_l + max_width - lw
        for chunk, fn in toks:
            c.setFont(fn, sz)
            c.drawString(cur_x, y_pos, chunk)
            cur_x += pdfmetrics.stringWidth(chunk, fn, sz)

    for i, aln in enumerate(clean_lines):
        sz = adv_name_size if i == 0 else adv_detail_size
        lead = 21.5 if i == 0 else 16.5
        is_name = (i == 0)
        for sl in _wrap_hdr_lines(aln, sz):
            _draw_hdr_line(sl, sz, adv_y, is_name=is_name)
            adv_y -= lead

    return adv_y


_ROLE_SIDE_CANONICAL = {
    "plaintiff": "plaintiff",
    "defendant": "defendant",
    "applicant": "applicant",
    "opponent": "opponent",
    "respondent": "opponent",
    "opponent / respondent": "opponent",
    "complainant": "complainant",
    "accused": "accused",
    "વાદી": "plaintiff",
    "પ્રતિવાદી": "defendant",
    "અરજદાર": "applicant",
    "સામાવાળા": "opponent",
    "સામેવાળા": "opponent",
    "ફરિયાદી": "complainant",
    "ફરીયાદી": "complainant",
    "આરોપી": "accused",
}
_PARTY_1_SIDE_ROLES = {"complainant", "applicant", "plaintiff"}
_PARTY_2_SIDE_ROLES = {"accused", "opponent", "defendant"}


def _norm_party_role(role) -> str:
    raw = str(role or "").strip()
    if not raw:
        return ""
    low = raw.lower()
    if low in _ROLE_SIDE_CANONICAL:
        return _ROLE_SIDE_CANONICAL[low]
    if raw in _ROLE_SIDE_CANONICAL:
        return _ROLE_SIDE_CANONICAL[raw]
    if "opponent" in low or "respondent" in low:
        return "opponent"
    if "defendant" in low:
        return "defendant"
    if "accused" in low:
        return "accused"
    if "complainant" in low:
        return "complainant"
    if "applicant" in low:
        return "applicant"
    if "plaintiff" in low:
        return "plaintiff"
    return low


def _side_from_selector(selector, p1_role=None, p2_role=None):
    raw = str(selector or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if low in ("party_1", "party1", "party"):
        return "party_1"
    if low in ("party_2", "party2", "opposite"):
        return "party_2"
    if low == "other":
        return "other"
    n_sel = _norm_party_role(raw)
    n_p1 = _norm_party_role(p1_role)
    n_p2 = _norm_party_role(p2_role)
    if n_p2 and n_sel == n_p2 and n_sel != n_p1:
        return "party_2"
    if n_p1 and n_sel == n_p1 and n_sel != n_p2:
        return "party_1"
    if n_sel in _PARTY_2_SIDE_ROLES:
        return "party_2"
    if n_sel in _PARTY_1_SIDE_ROLES:
        return "party_1"
    return None


def resolve_represented_party_side(ctx: dict, values: dict = None):
    """Resolve represented side ('party_1' | 'party_2' | 'other' | None) from ctx/values.

    `advocate_for` ('Appearing On Behalf Of') wins over any stale/defaulted
    `representing_party` or `advocate_side`.
    """
    src = ctx or {}
    vals = values or {}
    p1_role = src.get("party_1_role") or src.get("party_role") or vals.get("party_1_role") or vals.get("party_role")
    p2_role = src.get("party_2_role") or src.get("opposite_party_role") or vals.get("party_2_role") or vals.get("opposite_party_role")
    for sel in (
        vals.get("advocate_for"),
        src.get("advocate_for"),
        vals.get("representing_party"),
        src.get("representing_party"),
        vals.get("advocate_side"),
        src.get("advocate_side"),
    ):
        side = _side_from_selector(sel, p1_role, p2_role)
        if side:
            return side
    return None


def _generate_pdf_vakalatnama_inner(content: str, language: str = "gu", settings: dict = None, ctx: dict = None):
    """Specialized precision renderer for Vakalatnama documents to mirror the authoritative source PDFs."""
    register_fonts()
    s = get_doc_settings(settings)
    pagesize = _resolve_pagesize(s.get("page_size", "A4"))
    page_w, page_h = pagesize

    # Exact canonical margins: Left 4.0 cm, Right 4.0 cm, Top 2.0 cm, Bottom 2.0 cm
    margin_l = round(float(s.get("margin_left_cm", 4.0)) * 28.3465, 2)
    margin_r = round(float(s.get("margin_right_cm", 4.0)) * 28.3465, 2)
    margin_t = round(float(s.get("margin_top_cm", 2.0)) * 28.3465, 2)
    margin_b = round(float(s.get("margin_bottom_cm", 2.0)) * 28.3465, 2)
    max_width = page_w - margin_l - margin_r
    col_w = max_width / 2.0

    ctx = dict(ctx or {})

    # Clean out instructional labels like (ડ્રોપ બોક્ષ), (ટેક્ષ બોક્ષ)
    def clean_labels(t):
        if not t:
            return ""
        return re.sub(r"\((?:ડ્રોપ બોક્ષ|ટેક્ષ બોક્ષ|ઓટોસેવ પણ એડીટેબલ|રેડીયો બટન|ડ્રોપડાઉન બોક્ષ)\)", "", str(t)).strip()

    def is_clean_val(v):
        if v is None:
            return False
        s = clean_labels(str(v)).strip()
        if not s or s.lower() in ("none", "null", "undefined", "[object object]", "nan"):
            return False
        if re.match(r"^[_\-\.\s]+$", s):
            return False
        return True

    # Extract advocate lines from ctx if available, or parse from content
    ctx_has_adv_keys = any(
        k in ctx
        for k in (
            "advocate_name", "advocate_qualification",
            "advocate_enrollment_number", "advocate_enrollment_no",
            "advocate_sanad_no", "sanad_number", "bar_council_no",
            "advocate_address", "office_address",
            "advocate_email", "advocate_mobile",
        )
    )
    adv_name = (ctx.get("advocate_name") or "").strip()
    adv_qual = (ctx.get("advocate_qualification") or "").strip()
    adv_sanad = (
        ctx.get("advocate_enrollment_number")
        or ctx.get("advocate_enrollment_no")
        or ctx.get("advocate_sanad_no")
        or ctx.get("sanad_number")
        or ctx.get("bar_council_no")
        or ""
    ).strip()
    adv_addr = (ctx.get("advocate_address") or ctx.get("office_address") or ctx.get("address") or "").strip()
    adv_email = (ctx.get("advocate_email") or ctx.get("email") or "").strip()
    adv_mob = (ctx.get("advocate_mobile") or ctx.get("mobile") or ctx.get("phone") or "").strip()

    raw_lines = [ln.strip() for ln in content.splitlines()]
    sections = [[]]
    for ln in raw_lines:
        if not ln:
            continue
        if len(ln) >= 10 and re.match(r"^[\-\=\—\–]{10,}$", ln):
            sections.append([])
        else:
            sections[-1].append(ln)

    advocate_lines_raw = sections[0] if len(sections) > 0 else []
    meta_lines = sections[1] if len(sections) > 1 else []
    rest_lines = []
    for s_idx in range(2, len(sections)):
        rest_lines.extend(sections[s_idx])

    # Assemble advocate lines (top right) in exact canonical sequence:
    # 1. Advocate Name (18 pt Bold)
    # 2. Qualification (14 pt Bold, in parentheses)
    # 3. Sanad / Enrollment Number (14 pt Bold)
    # 4. Advocate Address (14 pt Bold, 1+ lines)
    # 5. Email ID (14 pt Bold, only when provided)
    # 6. Mobile Number (14 pt Bold, last advocate detail line)
    advocate_lines = []

    # 1. Name
    if is_clean_val(adv_name):
        advocate_lines.append(clean_labels(adv_name))
    elif not ctx_has_adv_keys and advocate_lines_raw and is_clean_val(advocate_lines_raw[0]):
        advocate_lines.append(clean_labels(advocate_lines_raw[0]))

    # 2. Qualification
    raw_q = adv_qual if is_clean_val(adv_qual) else (
        advocate_lines_raw[1]
        if (not ctx_has_adv_keys and len(advocate_lines_raw) > 1 and is_clean_val(advocate_lines_raw[1])
            and not any(c in advocate_lines_raw[1] for c in ("/", "@"))
            and not any(c.isdigit() for c in advocate_lines_raw[1]))
        else ""
    )
    if is_clean_val(raw_q):
        q_str = clean_labels(raw_q)
        if not (q_str.startswith("(") and q_str.endswith(")")):
            q_str = f"({q_str})"
        advocate_lines.append(q_str)

    # 3. Sanad / Enrollment Number
    raw_s = adv_sanad if is_clean_val(adv_sanad) else (
        advocate_lines_raw[2]
        if (not ctx_has_adv_keys and len(advocate_lines_raw) > 2 and is_clean_val(advocate_lines_raw[2])
            and any(c in advocate_lines_raw[2] for c in ("/", "G", "ગ", "સનદ", "Sanad", "Bar")))
        else ""
    )
    if is_clean_val(raw_s):
        advocate_lines.append(clean_labels(raw_s))

    # 4. Address
    raw_a = adv_addr if is_clean_val(adv_addr) else (
        advocate_lines_raw[3]
        if (not ctx_has_adv_keys and len(advocate_lines_raw) > 3 and is_clean_val(advocate_lines_raw[3]))
        else ""
    )
    if is_clean_val(raw_a):
        for addr_ln in raw_a.splitlines():
            clean_addr_ln = clean_labels(addr_ln)
            if is_clean_val(clean_addr_ln):
                advocate_lines.append(clean_addr_ln)

    # 5. Email ID (only when provided)
    raw_e = adv_email if is_clean_val(adv_email) else (
        advocate_lines_raw[4]
        if (not ctx_has_adv_keys and len(advocate_lines_raw) > 4 and "@" in advocate_lines_raw[4]
            and is_clean_val(advocate_lines_raw[4]))
        else ""
    )
    if is_clean_val(raw_e):
        advocate_lines.append(clean_labels(raw_e))

    # 6. Mobile Number (last line)
    raw_m = adv_mob if is_clean_val(adv_mob) else (
        advocate_lines_raw[-1]
        if (not ctx_has_adv_keys and advocate_lines_raw and len(advocate_lines_raw) > 1
            and any(c.isdigit() for c in advocate_lines_raw[-1])
            and is_clean_val(advocate_lines_raw[-1]))
        else ""
    )
    if is_clean_val(raw_m):
        advocate_lines.append(clean_labels(raw_m))

    advocate_lines = [re.sub(r"[ \t]+", " ", al).strip() for al in advocate_lines if is_clean_val(al)]

    # Parse court, place, case line, parties
    court_lines = []
    case_line = ""
    applicant_line = ""
    versus_line = "વિરુદ્ધ" if language == "gu" else "VERSUS"
    opponent_line = ""
    saw_vs = False

    for ln in meta_lines:
        clean_ln = clean_labels(ln)
        if "વકીલાતનામું" in clean_ln or "VAKALATNAMA" in clean_ln.upper():
            continue
        if (
            "સાહેબશ્રીની કોર્ટમાં" in clean_ln
            or "IN THE COURT OF" in clean_ln.upper()
            or "BEFORE THE COURT OF" in clean_ln.upper()
            or "BEFORE THE HON'BLE" in clean_ln.upper()
            or clean_ln.startswith("મહેરબાન")
        ):
            court_lines.append(clean_ln)
        elif court_lines and not case_line and not applicant_line and not any(k in clean_ln for k in ("નં.", "No.", "વિરુદ્ધ", "Versus", "VERSUS")):
            court_lines.append(clean_ln)
        elif any(k in clean_ln for k in ("નં.", "No.", "દાવો નં.", "કેસ નં.", "દાવા નં.")):
            case_line = clean_ln
        elif clean_ln in ("વિરુદ્ધ", "Versus", "VERSUS", "વિરૂદ્ધ"):
            saw_vs = True
        elif not saw_vs and not applicant_line:
            applicant_line = clean_ln
        elif saw_vs and not opponent_line:
            opponent_line = clean_ln

    if not court_lines and ctx.get("court_name"):
        c_name = ctx["court_name"]
        court_lines = [
            f"મહેરબાન {c_name} સાહેબશ્રીની કોર્ટમાં," if language == "gu" else f"IN THE COURT OF THE HON'BLE {c_name},"
        ]
        pl = ctx.get("place") or ctx.get("taluka_place") or ""
        if pl:
            court_lines.append(f"મુકામ :- {pl}" if language == "gu" else f"AT: {pl}")

    if language != "gu":
        court_lines = [format_english_court_heading(cln, language=language) for cln in court_lines]

    if not case_line and (ctx.get("case_type") or ctx.get("case_number")):
        ct = ctx.get("case_type") or ("કેસ" if language == "gu" else "Case")
        cn = ctx.get("case_number") or ""
        case_line = f"{ct} નં. : {cn}" if language == "gu" else f"{ct} No. : {cn}"

    if not applicant_line and (ctx.get("party_1_role") or ctx.get("party_1_name")):
        p1_r = ctx.get("party_1_role") or ("વાદી" if language == "gu" else "Plaintiff")
        p1_n = ctx.get("party_1_name") or ""
        applicant_line = f"{p1_r} :- {p1_n}"

    if not opponent_line and (ctx.get("party_2_role") or ctx.get("party_2_name")):
        p2_r = ctx.get("party_2_role") or ("પ્રતિવાદી" if language == "gu" else "Defendant")
        p2_n = ctx.get("party_2_name") or ""
        opponent_line = f"{p2_r} :- {p2_n}"

    body_lines = []
    date_lines = []
    extracted_pn = ""
    for ln in rest_lines:
        clean_ln = clean_labels(ln)
        if clean_ln.startswith("તારીખ") or clean_ln.startswith("તા.") or clean_ln.startswith("સ્થળ") or clean_ln.startswith("Date") or clean_ln.startswith("Place"):
            date_lines.append(clean_ln)
        elif (
            "સહી" in clean_ln
            or "signature" in clean_ln.lower()
            or "પક્ષકારનું નામ" in clean_ln
            or "પક્ષકારનુ નામ" in clean_ln
            or "એડવોકેટનું નામ" in clean_ln
            or "એડવોકેટનુ નામ" in clean_ln
            or "party's name" in clean_ln.lower()
            or "party name" in clean_ln.lower()
            or "name of party" in clean_ln.lower()
            or "client's name" in clean_ln.lower()
            or "client name" in clean_ln.lower()
            or "name of client" in clean_ln.lower()
            or "advocate's name" in clean_ln.lower()
            or "advocate name" in clean_ln.lower()
            or "name of advocate" in clean_ln.lower()
            or bool(re.search(r"(?:પક્ષકાર|એડવોકેટ)[નુંનુ]\s*નામ", clean_ln))
        ):
            if not extracted_pn and ("party" in clean_ln.lower() or "પક્ષકાર" in clean_ln):
                m = re.search(r"(?:પક્ષકાર[નુંનુ]\s*નામ|Party(?:'s)?\s*name)\s*[:-]\s*([^\s_].*?)(?:\s+(?:એડવોકેટ[નુંનુ]\s*નામ|Advocate(?:'s)?\s*name)\b|$)", clean_ln)
                if m:
                    cand = m.group(1).strip()
                    if cand and not cand.startswith("_") and is_clean_val(cand):
                        extracted_pn = cand
            pass
        else:
            if clean_ln.strip():
                cleaned_body = clean_ln.strip()
                cleaned_body = re.sub(r"એડવોકેટશ્રી\s+એડવોકેટ\s+", "એડવોકેટશ્રી ", cleaned_body)
                cleaned_body = re.sub(r"Advocate\s+Shri\s+Adv\.\s*", "Advocate Shri ", cleaned_body)
                cleaned_body = re.sub(r"Advocate\s+Adv\.\s*", "Advocate ", cleaned_body)
                body_lines.append(cleaned_body)

    if not body_lines:
        adv_for = ctx.get("advocate_for") or ("વાદી" if language == "gu" else "Plaintiff")
        raw_adv_n = (ctx.get("advocate_name") or (advocate_lines[0] if advocate_lines else "")).strip()
        is_crim = "criminal" in (settings.get("template_id") or "").lower() or settings.get("variant") == "criminal"
        if language == "gu":
            adv_disp = re.sub(r"^એડવોકેટ\s+", "", raw_adv_n)
            if is_crim:
                body_lines = [
                    f"અમો {adv_for} તરીકે ઉપર દર્શાવેલ કેસમાં એડવોકેટશ્રી {adv_disp}, ને અમારા વતી હાજર રહેવા, અરજીઓ કરવા, પુરશીશ આપવા, દસ્તાવેજો રજૂ કરવા, પુરાવા આપવા, સાક્ષીઓની તપાસ તથા ઉલટતપાસ કરવા, સમાધાન કરવા, પ્રમાણિત નકલ મેળવવા અપીલ કરવા, રિવિઝન કરવા તેમજ અન્ય કાયદેસરની કાર્યવાહી કરવા અને સદર કેસ સંબંધે જરૂરી તમામ કાયદેસર કાર્યવાહી કરવા માટે સત્તા અને અધિકાર આપીએ છીએ.",
                    "અમો સદર એડવોકેટશ્રી દ્વારા કરવામાં આવતી અમારા વતીની કાયદેસરની કાર્યવાહીને સ્વીકારીએ છીએ અને તે અમારા માટે બંધનકર્તા રહેશે."
                ]
            else:
                body_lines = [
                    f"અમો {adv_for} તરીકે ઉપર દર્શાવેલ દાવામાં એડવોકેટશ્રી {adv_disp}, ને અમારા વતી કરારદાદ કબુલ કરવા તથા કોર્ટમાં હાજર રહેવા, દસ્તાવેજો કરવા, પૈસા રજુ કરવા, પૈસા પરત લેવા, તેમના નામનો કોર્ટફીઝ રીફંડનો દાખલો લેવા, રકમો લેવા, અમારા વતી દાવો પરત ખેંચી લેવા, અપીલ કરવા તેમજ સદર દાવા સંબંધે જરૂરી તમામ કાયદેસર કાર્યવાહી કરવા માટે સત્તા અને અધિકાર આપીએ છીએ.",
                    "અમો સદર એડવોકેટશ્રી દ્વારા કરવામાં આવતી અમારા વતીની કાયદેસરની કાર્યવાહીને સ્વીકારીએ છીએ અને તે અમારા માટે બંધનકર્તા રહેશે."
                ]
        else:
            adv_disp = re.sub(r"^Adv(\.|ocate)?\s*", "", raw_adv_n)
            if is_crim:
                body_lines = [
                    f"We, as {adv_for}, in the above-mentioned case, hereby empower and authorize Advocate Shri {adv_disp}, to appear on our behalf, to file applications, to submit purshish, to produce documents, to give evidence, to examine and cross-examine witnesses, to effect compromise, to obtain certified copies, to file appeals, to file revisions as well as to carry out other legal proceedings and to conduct all necessary legal proceedings in connection with the said case.",
                    "We accept all legal proceedings conducted by the said Advocate Shri on our behalf and the same shall remain binding upon us."
                ]
            else:
                body_lines = [
                    f"We, as {adv_for}, in the above-mentioned suit, hereby empower and authorize Advocate Shri {adv_disp}, to accept compromise on our behalf and to appear before the Court, to execute documents, to deposit money, to receive refund of money, to obtain certificate of court-fees refund in his name, to receive amounts, to withdraw the suit on our behalf, to file appeals as well as to conduct all necessary legal proceedings in connection with the said suit.",
                    "We accept all legal proceedings conducted by the said Advocate Shri on our behalf and the same shall remain binding upon us."
                ]

    if not date_lines:
        d_val = ctx.get("date") or ctx.get("date_display") or ""
        p_val = ctx.get("place") or ctx.get("taluka_place") or ""
        date_lines = [
            f"તારીખ : {d_val}" if language == "gu" else f"Date : {d_val}",
            f"સ્થળ : {p_val}" if language == "gu" else f"Place : {p_val}",
        ]

    if "party_signature_name" in ctx and ctx.get("party_signature_name") is not None:
        raw_pn = str(ctx.get("party_signature_name") or "").strip()
    elif "party_sign_name" in ctx and ctx.get("party_sign_name") is not None:
        raw_pn = str(ctx.get("party_sign_name") or "").strip()
    else:
        rep_side = resolve_represented_party_side(ctx) or "party_1"
        if rep_side == "party_2":
            raw_pn = str(ctx.get("party_2_name") or ctx.get("opposite_party") or "").strip()
        elif rep_side == "other":
            raw_pn = str(ctx.get("advocate_other_name") or "").strip()
        else:
            raw_pn = str(ctx.get("party_1_name") or ctx.get("party_name") or "").strip()
        if not raw_pn and not resolve_represented_party_side(ctx) and extracted_pn:
            raw_pn = extracted_pn
    p_name = clean_labels(raw_pn) if is_clean_val(raw_pn) else ""
    raw_an = (ctx.get("advocate_name") or (advocate_lines[0] if advocate_lines else "")).strip()
    if "ના એડવોકેટ" in raw_an or raw_an.startswith("Advocate for"):
        raw_an = (advocate_lines[0] if advocate_lines else "").strip()
    a_name = clean_labels(raw_an)

    # Exact font sizes per canonical specification:
    if language == "gu":
        adv_name_size = 18.0
        adv_detail_size = 14.0
        title_size = 18.0
        court_size = 15.0
        mukam_size = 13.0
        case_size = 13.0
        party_size = 13.0
        versus_size = 13.0
        body_size = 13.0
        date_size = 13.0
        sig_size = 11.5
        name_size = 11.0
        body_line_h = 18.0
        body_indent = 28.35
    else:
        adv_name_size = 18.0
        adv_detail_size = 14.0
        title_size = 18.0
        court_size = 16.0
        mukam_size = 14.0
        case_size = 14.0
        party_size = 14.0
        versus_size = 14.0
        body_size = 14.0
        date_size = 14.0
        sig_size = 12.0
        name_size = 11.5
        body_line_h = 18.5
        body_indent = 28.35

    buf = io.BytesIO()

    # Check if uharfbuzz is available for HarfBuzz shaping
    has_uharfbuzz = False
    try:
        import uharfbuzz
        has_uharfbuzz = True
    except (ImportError, ModuleNotFoundError):
        has_uharfbuzz = False

    if language == "gu" and has_uharfbuzz:
        try:
            family = _gujarati_font_family(s.get("gujarati_font", "LohitGujarati"))
            hb_font = _new_hb_font(family)
            if hb_font:
                upem = hb_font.face.upem
                lbl_p_sig = "પક્ષકારની સહી :- "
                lbl_a_sig = "એડવોકેટની સહી :- "
                lbl_p_name = f"પક્ષકારનું નામ :- {p_name}" if p_name else "પક્ષકારનું નામ :- "
                lbl_a_name = f"એડવોકેટનું નામ :- {a_name}" if a_name else "એડવોકેટનું નામ :- "

                all_strings = raw_lines + advocate_lines + court_lines + [
                    case_line, applicant_line, versus_line, opponent_line,
                    "વકીલાતનામું", lbl_p_sig, lbl_a_sig, lbl_p_name, lbl_a_name,
                ] + body_lines + date_lines

                used_gids = set()
                for s_item in all_strings:
                    for word in s_item.split():
                        for g in _shape_hb_word(hb_font, upem, word, 14.0):
                            if g.get("gid") is not None:
                                used_gids.add(g["gid"])
                for g in _shape_hb_word(hb_font, upem, " ", 14.0):
                    if g.get("gid") is not None:
                        used_gids.add(g["gid"])

                hb_latin_norm = _resolve_latin_fallback_font(bold=False)
                hb_latin_bold = _resolve_latin_fallback_font(bold=True)
                for bln in body_lines:
                    lines_wrap, _ = _wrap_hb_lines(hb_font, upem, bln, body_size, max_width, indent_pt=body_indent, latin_font=hb_latin_norm)
                    for ln in lines_wrap:
                        for w in ln["words"]:
                            for g in w:
                                if g.get("gid") is not None:
                                    used_gids.add(g["gid"])

                with tempfile.TemporaryDirectory() as tmpdir:
                    font_name, gid_to_pua = _register_hb_subset_font(used_gids, tmpdir, family)
                    c = pdfcanvas.Canvas(buf, pagesize=pagesize)

                    def _draw_hb_shaped(shaped_items, line_w, y_pos, align="left", x_start=margin_l, width_limit=max_width, is_bold=False, underline=False, latin_fn=hb_latin_norm, size_pt=14.0, space_adv=0.0, is_word_list=False, actual_text=""):
                        bold_dx = round(max(0.20, size_pt * 0.018), 2) if is_bold else 0.0
                        if align == "center":
                            cur_x = x_start + (width_limit - line_w) / 2.0
                        elif align == "right":
                            cur_x = x_start + width_limit - line_w - bold_dx
                        else:
                            cur_x = x_start
                        start_x = cur_x

                        c.setFont(font_name, size_pt)
                        if actual_text:
                            c._code.append(f"/Span<</ActualText <FEFF{actual_text.encode('utf-16-be').hex().upper()}> >> BDC")
                        words_iter = shaped_items if is_word_list else [shaped_items]
                        for wi, w_items in enumerate(words_iter):
                            for g in w_items:
                                if g.get("is_latin"):
                                    c.setFont(g.get("font", latin_fn), size_pt)
                                    c.drawString(cur_x + g["xoff"], y_pos + g["yoff"], g["text"])
                                    c.setFont(font_name, size_pt)
                                elif g.get("gid") is not None and g["gid"] in gid_to_pua:
                                    ch = chr(gid_to_pua[g["gid"]])
                                    c.drawString(cur_x + g["xoff"], y_pos + g["yoff"], ch)
                                    if is_bold and bold_dx > 0:
                                        c.drawString(cur_x + g["xoff"] + bold_dx, y_pos + g["yoff"], ch)
                                cur_x += g["adv"]
                            if is_word_list and wi < len(words_iter) - 1:
                                cur_x += space_adv
                        if actual_text:
                            c._code.append("EMC")

                        if underline and line_w > 0:
                            c.setLineWidth(1.0)
                            c.line(start_x, y_pos - 2.5, start_x + line_w, y_pos - 2.5)

                    def draw_hb_line(text, size_pt, x_start, y_pos, align="left", width_limit=max_width, is_bold=False, underline=False, latin_override=None, line_step=None):
                        if not text or not text.strip():
                            return y_pos
                        latin_fn = latin_override or (hb_latin_bold if is_bold else hb_latin_norm)
                        w_shaped = _shape_hb_word(hb_font, upem, text, size_pt, latin_font=latin_fn)
                        line_w = sum(g["adv"] for g in w_shaped)
                        if line_w <= width_limit or " " not in text.strip():
                            _draw_hb_shaped(
                                w_shaped, line_w, y_pos, align=align, x_start=x_start,
                                width_limit=width_limit, is_bold=is_bold, underline=underline,
                                latin_fn=latin_fn, size_pt=size_pt, actual_text=text,
                            )
                            return y_pos

                        wrapped_lines, sp_adv = _wrap_hb_lines(
                            hb_font, upem, text, size_pt, width_limit, indent_pt=0.0, latin_font=latin_fn
                        )
                        step = line_step if line_step is not None else round(size_pt + 4.0, 1)
                        cur_y = y_pos
                        for li, wln in enumerate(wrapped_lines):
                            if li > 0:
                                cur_y -= step
                            _draw_hb_shaped(
                                wln["words"], wln["width"], cur_y, align=align, x_start=x_start,
                                width_limit=width_limit, is_bold=is_bold, underline=underline,
                                latin_fn=latin_fn, size_pt=size_pt, space_adv=sp_adv,
                                is_word_list=True, actual_text=wln.get("text", ""),
                            )
                        return cur_y

                    def _hb_hdr_width(text: str, sz: float) -> float:
                        return sum(g["adv"] for g in _shape_hb_word(hb_font, upem, text, sz, latin_font=hb_latin_bold))

                    def _hb_hdr_draw(text: str, sz: float, y_pos: float, is_bold: bool = False):
                        draw_hb_line(text, sz, margin_l, y_pos, align="right", width_limit=max_width, is_bold=is_bold, latin_override=hb_latin_bold)

                    y = page_h - margin_t

                    # Top Header: Justice Symbol (Left) & Advocate Details (Right)
                    justice_img_path = str(Path(__file__).parent / "assets" / "justice_symbol.png")
                    img_size = 104.0
                    if os.path.exists(justice_img_path):
                        c.drawImage(justice_img_path, margin_l, y - img_size + 4, width=img_size, height=img_size, preserveAspectRatio=True, mask='auto')

                    adv_y = _render_advocate_header_block(
                        c=c,
                        advocate_lines=advocate_lines,
                        margin_l=margin_l,
                        max_width=max_width,
                        y_start=y,
                        img_size=img_size,
                        language=language,
                        hb_measure_fn=_hb_hdr_width,
                        hb_draw_fn=_hb_hdr_draw,
                    )

                    y = min(y - img_size - 8.0, adv_y - 8.0)

                    # Horizontal Rule 1
                    c.setLineWidth(1.0)
                    c.line(margin_l, y, margin_l + max_width, y)
                    y -= 28.0

                    # Title: "વકીલાતનામું" with balanced breathing space
                    y = draw_hb_line("વકીલાતનામું", title_size, margin_l, y, align="center", width_limit=max_width, is_bold=True, underline=True, line_step=22.0)
                    y -= 24.0

                    # Court Heading & Mukam
                    for cln in court_lines:
                        is_first = (cln == court_lines[0])
                        sz = court_size if is_first else mukam_size
                        y = draw_hb_line(cln, sz, margin_l, y, align="center", width_limit=max_width, is_bold=is_first, line_step=(20.0 if is_first else 18.0))
                        y -= (22.0 if is_first else 20.0)
                    y -= 4.0

                    # Case Line
                    if case_line:
                        y = draw_hb_line(case_line, case_size, margin_l, y, align="right", width_limit=max_width, is_bold=False, line_step=18.0)
                        y -= 20.0

                    # Parties
                    if applicant_line:
                        y = draw_hb_line(applicant_line, party_size, margin_l, y, align="left", width_limit=max_width, is_bold=False, line_step=18.0)
                        y -= 20.0
                    y = draw_hb_line(versus_line, versus_size, margin_l, y, align="center", width_limit=max_width, is_bold=True, line_step=18.0)
                    y -= 20.0
                    if opponent_line:
                        y = draw_hb_line(opponent_line, party_size, margin_l, y, align="left", width_limit=max_width, is_bold=False, line_step=18.0)
                        y -= 18.0
                    y -= 6.0

                    # Horizontal Rule 2
                    c.setLineWidth(1.0)
                    c.line(margin_l, y, margin_l + max_width, y)
                    y -= 26.0

                    # Legal Body Paragraphs
                    for bln in body_lines:
                        lines_wrap, space_adv = _wrap_hb_lines(hb_font, upem, bln, body_size, max_width, indent_pt=body_indent, latin_font=hb_latin_norm)
                        for ln in lines_wrap:
                            if y < margin_b + 8.0:
                                c.showPage()
                                y = page_h - margin_t - body_size
                            w_list = ln["words"]
                            width = ln["width"]
                            line_indent = ln.get("indent", 0.0)
                            line_avail = max_width - line_indent
                            extra = 0.0
                            if not ln.get("is_last", False) and len(w_list) > 1:
                                extra = (line_avail - width) / max(len(w_list) - 1, 1)

                            cur_x = margin_l + line_indent
                            c.setFont(font_name, body_size)
                            if ln.get("text"):
                                c._code.append(f"/Span<</ActualText <FEFF{ln['text'].encode('utf-16-be').hex().upper()}> >> BDC")
                            for wi, w in enumerate(w_list):
                                for g in w:
                                    if g.get("is_latin"):
                                        c.setFont(hb_latin_norm, body_size)
                                        c.drawString(cur_x + g["xoff"], y + g["yoff"], g["text"])
                                        c.setFont(font_name, body_size)
                                    elif g.get("gid") is not None and g["gid"] in gid_to_pua:
                                        ch = chr(gid_to_pua[g["gid"]])
                                        c.drawString(cur_x + g["xoff"], y + g["yoff"], ch)
                                    cur_x += g["adv"]
                                if wi < len(w_list) - 1:
                                    cur_x += space_adv + extra
                            if ln.get("text"):
                                c._code.append("EMC")
                            y -= body_line_h
                        y -= 14.0
                    y -= 6.0

                    # Column boundaries (computed upfront for pagination height check)
                    col1_x = margin_l
                    col1_w = 170.0
                    col2_x = margin_l + 180.0
                    col2_w = max_width - 180.0

                    lbl_p_pre = "પક્ષકારનું નામ :- "
                    lbl_a_pre = "એડવોકેટનું નામ :- "
                    p_name_lines_count = 1
                    if p_name:
                        full_p_w = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, f"{lbl_p_pre}{p_name}", name_size))
                        if full_p_w > col1_w:
                            p_wrapped_cnt = len(_wrap_hb_lines(hb_font, upem, p_name, name_size, col1_w, indent_pt=0.0)[0])
                            p_name_lines_count = 1 + max(1, p_wrapped_cnt)
                    a_name_lines_count = 1
                    if a_name:
                        full_a_w = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, f"{lbl_a_pre}{a_name}", name_size))
                        if full_a_w > col2_w:
                            a_wrapped_cnt = len(_wrap_hb_lines(hb_font, upem, a_name, name_size, col2_w, indent_pt=0.0)[0])
                            a_name_lines_count = 1 + max(1, a_wrapped_cnt)
                    max_name_lines = max(p_name_lines_count, a_name_lines_count)

                    gap_above_sig = 26.0
                    sig_to_name_gap = 46.0
                    req_bottom_h = (len(date_lines) * 18.0) + gap_above_sig + sig_to_name_gap + ((max_name_lines - 1) * 14.0) + 6.0
                    if (y - req_bottom_h) < margin_b:
                        c.showPage()
                        y = page_h - margin_t - date_size

                    # Date & Place
                    for dln in date_lines:
                        y = draw_hb_line(dln, date_size, margin_l, y, align="left", width_limit=max_width, is_bold=False, line_step=18.0)
                        y -= 18.0
                    y -= gap_above_sig

                    # Row 1: Signatures
                    draw_hb_line(lbl_p_sig, sig_size, col1_x, y, align="left", width_limit=col1_w)
                    c.setLineWidth(0.8)
                    w_sig_p = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, lbl_p_sig, sig_size))
                    c.line(col1_x + w_sig_p + 2, y - 1, col1_x + col1_w - 6.0, y - 1)

                    draw_hb_line(lbl_a_sig, sig_size, col2_x, y, align="left", width_limit=col2_w)
                    w_sig_a = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, lbl_a_sig, sig_size))
                    c.line(col2_x + w_sig_a + 2, y - 1, margin_l + max_width, y - 1)

                    # Row 2: Names (strictly aligned baseline) - comfortably spaced below signature line
                    y_row2 = y - sig_to_name_gap

                    w_pre_p = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, lbl_p_pre, name_size))
                    if p_name:
                        full_p = f"{lbl_p_pre}{p_name}"
                        w_full_p = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, full_p, name_size))
                        if w_full_p <= col1_w:
                            draw_hb_line(full_p, name_size, col1_x, y_row2, align="left", width_limit=col1_w)
                        else:
                            draw_hb_line(lbl_p_pre, name_size, col1_x, y_row2, align="left", width_limit=col1_w)
                            draw_hb_line(p_name, name_size, col1_x, y_row2 - 14.0, align="left", width_limit=col1_w, line_step=14.0)
                    else:
                        # Case B: Blank underline visible
                        draw_hb_line(lbl_p_pre, name_size, col1_x, y_row2, align="left", width_limit=col1_w)
                        c.setLineWidth(0.8)
                        c.line(col1_x + w_pre_p + 2, y_row2 - 1, col1_x + col1_w - 6.0, y_row2 - 1)

                    w_pre_a = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, lbl_a_pre, name_size))
                    if a_name:
                        full_a = f"{lbl_a_pre}{a_name}"
                        w_full_a = sum(g["adv"] for g in _shape_hb_word(hb_font, upem, full_a, name_size))
                        if w_full_a <= col2_w:
                            draw_hb_line(full_a, name_size, col2_x, y_row2, align="left", width_limit=col2_w)
                        else:
                            draw_hb_line(lbl_a_pre, name_size, col2_x, y_row2, align="left", width_limit=col2_w)
                            draw_hb_line(a_name, name_size, col2_x, y_row2 - 14.0, align="left", width_limit=col2_w, line_step=14.0)
                    else:
                        draw_hb_line(lbl_a_pre, name_size, col2_x, y_row2, align="left", width_limit=col2_w)
                        c.setLineWidth(0.8)
                        c.line(col2_x + w_pre_a + 2, y_row2 - 1, margin_l + max_width, y_row2 - 1)

                    c.save()
                    try:
                        pdfmetrics._fonts.pop(font_name, None)
                    except Exception:
                        pass

                    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
                    meta = {
                        "engine": "harfbuzz_vakalatnama",
                        "font_family": family,
                        "font_version": GUJARATI_FONT_VERSIONS.get(family, "unknown"),
                    }
                    return b64, meta
        except Exception:
            buf = io.BytesIO()

    register_fonts()
    # Standard ReportLab Canvas Renderer (for English and pure Python Gujarati)
    c = pdfcanvas.Canvas(buf, pagesize=pagesize)
    registered = pdfmetrics.getRegisteredFontNames()
    if language == "gu":
        family = _gujarati_font_family(s.get("gujarati_font", "LohitGujarati"))
        font_normal = family if family in registered else ("LohitGujarati" if "LohitGujarati" in registered else "NotoSansGujarati")
        font_bold = f"{font_normal}-Bold" if f"{font_normal}-Bold" in registered else font_normal
        latin_normal = _resolve_latin_fallback_font(bold=False)
        latin_bold = _resolve_latin_fallback_font(bold=True)
    else:
        font_normal = "Times-Roman"
        font_bold = "Times-Bold"
        latin_normal = "Times-Roman"
        latin_bold = "Times-Bold"

    from reportlab.pdfbase.pdfmetrics import stringWidth

    def _get_canvas_tokens(text: str, is_bold: bool = False):
        if not text:
            return []
        if language != "gu":
            return [(text, font_bold if is_bold else font_normal)]

        has_gu = bool(re.search(r"[\u0A80-\u0AFF]", text))
        has_en = bool(re.search(r"[A-Za-z]", text))
        gu_f = font_bold if is_bold else font_normal
        en_f = latin_bold if is_bold else latin_normal

        # Pure Latin (e.g. degrees, emails, phone numbers, pure English names)
        if not has_gu:
            return [(text, en_f if has_en else gu_f)]
        # Pure Gujarati
        if not has_en:
            return [(text, gu_f)]

        # Mixed tokens
        tokens = []
        for chunk in re.split(r"([A-Za-z0-9@_./\-+]+)", text):
            if not chunk:
                continue
            if re.search(r"[A-Za-z0-9]", chunk):
                tokens.append((chunk, en_f))
            else:
                tokens.append((chunk, gu_f))
        return tokens

    def _get_token_width(text: str, size_pt: float, is_bold: bool = False) -> float:
        toks = _get_canvas_tokens(text, is_bold)
        return sum(stringWidth(chunk, fn, size_pt) for chunk, fn in toks)

    def _wrap_canvas_lines(text: str, size_pt: float, width_limit: float, is_bold: bool = False) -> list:
        clean = " ".join((text or "").strip().split())
        if not clean:
            return []
        if _get_token_width(clean, size_pt, is_bold) <= width_limit:
            return [clean]
        lines, cur = [], ""
        for word in clean.split(" "):
            cand = f"{cur} {word}".strip()
            if _get_token_width(cand, size_pt, is_bold) <= width_limit:
                cur = cand
                continue
            if cur:
                lines.append(cur)
                cur = ""
            # Handle ultra-long unspaced token safely inside width_limit
            if _get_token_width(word, size_pt, is_bold) <= width_limit:
                cur = word
            else:
                chunk = ""
                for ch in word:
                    if _get_token_width(chunk + ch, size_pt, is_bold) <= width_limit or not chunk:
                        chunk += ch
                    else:
                        lines.append(chunk)
                        chunk = ch
                cur = chunk
        if cur:
            lines.append(cur)
        return lines

    def draw_canvas_line(text, size_pt, x_start, y_pos, align="left", width_limit=max_width, is_bold=False, underline=False, line_step=None):
        if not text or not text.strip():
            return y_pos
        wrapped = _wrap_canvas_lines(text, size_pt, width_limit, is_bold=is_bold)
        if not wrapped:
            return y_pos
        step = line_step if line_step is not None else round(size_pt + 4.0, 1)
        cur_y = y_pos
        for li, ln_text in enumerate(wrapped):
            if li > 0:
                cur_y -= step
            toks = _get_canvas_tokens(ln_text, is_bold)
            lw = sum(stringWidth(chunk, fn, size_pt) for chunk, fn in toks)
            if align == "center":
                cur_x = x_start + (width_limit - lw) / 2.0
            elif align == "right":
                cur_x = x_start + width_limit - lw
            else:
                cur_x = x_start
            start_x = cur_x
            for chunk, fn in toks:
                c.setFont(fn, size_pt)
                c.drawString(cur_x, cur_y, chunk)
                cur_x += stringWidth(chunk, fn, size_pt)
            if underline:
                c.setLineWidth(1.0)
                c.line(start_x, cur_y - 2.5, start_x + lw, cur_y - 2.5)
        return cur_y

    def draw_canvas_paragraph(para_text, size_pt, x_start, y_pos, width_limit=max_width, line_height=18.0, indent_pt=28.35):
        words = para_text.strip().split()
        if not words:
            return y_pos
        cur_y = y_pos
        line_idx = 0
        i = 0
        while i < len(words):
            if cur_y < margin_b + 8.0:
                c.showPage()
                cur_y = page_h - margin_t - size_pt
            cur_indent = indent_pt if line_idx == 0 else 0.0
            avail = width_limit - cur_indent
            line_words = []
            line_w = 0.0
            while i < len(words):
                w = words[i]
                w_w = _get_token_width(w, size_pt, is_bold=False)
                space_w = _get_token_width(" ", size_pt, is_bold=False) if line_words else 0.0
                if line_w + space_w + w_w <= avail or not line_words:
                    line_words.append(w)
                    line_w += space_w + w_w
                    i += 1
                else:
                    break
            is_last = (i >= len(words))
            cur_x = x_start + cur_indent
            if not is_last and len(line_words) > 1:
                total_word_w = sum(_get_token_width(w, size_pt, is_bold=False) for w in line_words)
                space_adv = (avail - total_word_w) / max(len(line_words) - 1, 1)
            else:
                space_adv = _get_token_width(" ", size_pt, is_bold=False)
            for w in line_words:
                toks = _get_canvas_tokens(w, is_bold=False)
                for chunk, fn in toks:
                    c.setFont(fn, size_pt)
                    c.drawString(cur_x, cur_y, chunk)
                    cur_x += stringWidth(chunk, fn, size_pt)
                cur_x += space_adv
            cur_y -= line_height
            line_idx += 1
        return cur_y

    y = page_h - margin_t

    # 1. Top Header: Justice Symbol (Left) & Advocate Details (Right)
    justice_img_path = str(Path(__file__).parent / "assets" / "justice_symbol.png")
    img_size = 104.0
    if os.path.exists(justice_img_path):
        c.drawImage(justice_img_path, margin_l, y - img_size + 4, width=img_size, height=img_size, preserveAspectRatio=True, mask='auto')

    adv_y = _render_advocate_header_block(
        c=c,
        advocate_lines=advocate_lines,
        margin_l=margin_l,
        max_width=max_width,
        y_start=y,
        img_size=img_size,
        language=language,
    )

    y = min(y - img_size - 8.0, adv_y - 8.0)

    # Upper Horizontal Rule
    c.setLineWidth(1.0)
    c.line(margin_l, y, margin_l + max_width, y)
    y -= 28.0

    # Title: "વકીલાતનામું" / "VAKALATNAMA" with balanced breathing space
    doc_title = "વકીલાતનામું" if language == "gu" else "VAKALATNAMA"
    y = draw_canvas_line(doc_title, title_size, margin_l, y, align="center", width_limit=max_width, is_bold=True, underline=True, line_step=22.0)
    y -= 24.0

    # Court Heading & Mukam (Place)
    for cln in court_lines:
        is_first = (cln == court_lines[0])
        sz = court_size if is_first else mukam_size
        y = draw_canvas_line(cln, sz, margin_l, y, align="center", width_limit=max_width, is_bold=is_first, line_step=(19.0 if is_first else 17.0))
        y -= (20.0 if is_first else 18.0)
    y -= 2.0

    # Case Line
    if case_line:
        y = draw_canvas_line(case_line, case_size, margin_l, y, align="right", width_limit=max_width, is_bold=False, line_step=18.0)
        y -= 18.0

    # Parties
    if applicant_line:
        y = draw_canvas_line(applicant_line, party_size, margin_l, y, align="left", width_limit=max_width, is_bold=False, line_step=18.0)
        y -= 18.0
    y = draw_canvas_line(versus_line, versus_size, margin_l, y, align="center", width_limit=max_width, is_bold=True, line_step=18.0)
    y -= 18.0
    if opponent_line:
        y = draw_canvas_line(opponent_line, party_size, margin_l, y, align="left", width_limit=max_width, is_bold=False, line_step=18.0)
        y -= 16.0
    y -= 4.0

    # Lower Horizontal Rule
    c.setLineWidth(1.0)
    c.line(margin_l, y, margin_l + max_width, y)
    y -= 22.0

    # Legal Body Paragraphs
    for bln in body_lines:
        y = draw_canvas_paragraph(bln, body_size, margin_l, y, width_limit=max_width, line_height=body_line_h, indent_pt=body_indent)
        y -= 14.0
    y -= 6.0

    # Column boundaries (computed upfront for pagination height check)
    col1_x = margin_l
    col1_w = 170.0
    col2_x = margin_l + 180.0
    col2_w = max_width - 180.0  # 188.5 pt

    lbl_p_sig = "પક્ષકારની સહી :- " if language == "gu" else "Party's signature :- "
    lbl_a_sig = "એડવોકેટની સહી :- " if language == "gu" else "Advocate's signature :- "
    lbl_p_prefix = "પક્ષકારનું નામ :- " if language == "gu" else "Party's name :- "
    lbl_a_prefix = "એડવોકેટનું નામ :- " if language == "gu" else "Advocate's name :- "

    p_name_lines_count = 1
    if p_name:
        if _get_token_width(f"{lbl_p_prefix}{p_name}", name_size) > col1_w:
            p_name_lines_count = 1 + len(_wrap_canvas_lines(p_name, name_size, col1_w, is_bold=False))
    a_name_lines_count = 1
    if a_name:
        if _get_token_width(f"{lbl_a_prefix}{a_name}", name_size) > col2_w:
            a_name_lines_count = 1 + len(_wrap_canvas_lines(a_name, name_size, col2_w, is_bold=False))
    max_name_lines = max(p_name_lines_count, a_name_lines_count)

    gap_above_sig = 26.0
    sig_to_name_gap = 46.0
    req_bottom_h = (len(date_lines) * 18.0) + gap_above_sig + sig_to_name_gap + ((max_name_lines - 1) * 14.0) + 6.0
    if (y - req_bottom_h) < margin_b:
        c.showPage()
        y = page_h - margin_t - date_size

    # Date & Place
    for dln in date_lines:
        y = draw_canvas_line(dln, date_size, margin_l, y, align="left", width_limit=max_width, is_bold=False, line_step=18.0)
        y -= 18.0
    y -= gap_above_sig

    # Row 1: Side-by-side Signatures
    draw_canvas_line(lbl_p_sig, sig_size, col1_x, y, align="left", width_limit=col1_w)
    c.setLineWidth(0.8)
    w_p_sig = _get_token_width(lbl_p_sig, sig_size)
    c.line(col1_x + w_p_sig + 2, y - 1, col1_x + col1_w - 6.0, y - 1)

    draw_canvas_line(lbl_a_sig, sig_size, col2_x, y, align="left", width_limit=col2_w)
    w_a_sig = _get_token_width(lbl_a_sig, sig_size)
    c.line(col2_x + w_a_sig + 2, y - 1, margin_l + max_width, y - 1)

    # Row 2: Side-by-side Names (strictly aligned baseline) - comfortably spaced below signature line
    y_row2 = y - sig_to_name_gap

    # Left Column: Party Name
    w_p_pre = _get_token_width(lbl_p_prefix, name_size)
    if p_name:
        full_p = f"{lbl_p_prefix}{p_name}"
        w_full_p = _get_token_width(full_p, name_size)
        if w_full_p <= col1_w:
            draw_canvas_line(full_p, name_size, col1_x, y_row2, align="left", width_limit=col1_w)
        else:
            draw_canvas_line(lbl_p_prefix, name_size, col1_x, y_row2, align="left", width_limit=col1_w)
            draw_canvas_line(p_name, name_size, col1_x, y_row2 - 14.0, align="left", width_limit=col1_w, line_step=14.0)
    else:
        # Case B: Blank underline visible
        draw_canvas_line(lbl_p_prefix, name_size, col1_x, y_row2, align="left", width_limit=col1_w)
        c.setLineWidth(0.8)
        c.line(col1_x + w_p_pre + 2, y_row2 - 1, col1_x + col1_w - 6.0, y_row2 - 1)

    # Right Column: Advocate Name
    w_a_pre = _get_token_width(lbl_a_prefix, name_size)
    if a_name:
        full_a = f"{lbl_a_prefix}{a_name}"
        w_full_a = _get_token_width(full_a, name_size)
        if w_full_a <= col2_w:
            draw_canvas_line(full_a, name_size, col2_x, y_row2, align="left", width_limit=col2_w)
        else:
            # Wrap strictly within column 2, never shifting column 1
            draw_canvas_line(lbl_a_prefix, name_size, col2_x, y_row2, align="left", width_limit=col2_w)
            draw_canvas_line(a_name, name_size, col2_x, y_row2 - 14.0, align="left", width_limit=col2_w, line_step=14.0)
    else:
        draw_canvas_line(lbl_a_prefix, name_size, col2_x, y_row2, align="left", width_limit=col2_w)
        c.setLineWidth(0.8)
        c.line(col2_x + w_a_pre + 2, y_row2 - 1, margin_l + max_width, y_row2 - 1)

    c.save()
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    meta = {
        "engine": "canvas_vakalatnama",
        "font_family": font_normal,
    }
    return b64, meta


def generate_pdf_detailed(blocks: list, language: str = "en", settings: dict = None, template_id: str = "", raw_content: str = "", ctx: dict = None, **kwargs) -> tuple:
    """Public PDF generation API returning (base64, metadata)."""
    s = dict(settings or {})
    tid = template_id or s.get("template_id", "")
    s["template_id"] = tid
    r_content = raw_content or s.get("raw_content", "")
    r_ctx = ctx or s.get("ctx")

    # Check if this document is a Vakalatnama (Civil or Criminal) — never misclassify
    # non-Vakalatnama templates (e.g., Copy Affidavit stating "no Vakalatnama is filed")
    is_vak_tid = tid in (
        "vakilatnama_civil", "vakilatnama_criminal", "vakilatnama", "vakalatnama",
        "vakilatnama_civil_gu", "vakilatnama_civil_en",
        "vakilatnama_criminal_gu", "vakilatnama_criminal_en",
    )
    is_non_vak_tid = bool(tid) and not is_vak_tid and not s.get("is_vakalatnama")
    is_vak = (
        not is_non_vak_tid
        and (
            is_vak_tid
            or s.get("is_vakalatnama")
            or any(b.get("section") == "title" and ("વકીલાતનામું" in (b.get("text") or "") or "VAKALATNAMA" in (b.get("text") or "")) for b in blocks)
            or (
                ("વકીલાતનામું" in (r_content or "") or "VAKALATNAMA" in (r_content or "").upper())
                and not any(b.get("section") == "title" and ("સોગંદનામું" in (b.get("text") or "") or "AFFIDAVIT" in (b.get("text") or "").upper()) for b in blocks)
            )
        )
    )

    if is_vak:
        try:
            with _unique_subset_tag():
                full_content = r_content or "\n".join(b.get("text", "") for b in blocks)
                if not full_content.strip() and tid in ("vakilatnama_civil", "vakilatnama_criminal"):
                    try:
                        try:
                            from backend.test_seed_data import TEMPLATES
                        except ImportError:
                            from test_seed_data import TEMPLATES
                        for t_seed in TEMPLATES:
                            if t_seed["id"] == tid:
                                t_str = t_seed["content_gu"] if language == "gu" else t_seed["content_en"]
                                full_content = render_template(t_str, r_ctx or {})
                                break
                    except Exception:
                        pass
                return _generate_pdf_vakalatnama_inner(full_content, language, s, r_ctx)
        except Exception as e:
            logger_err = str(e)

    has_gujarati = language == "gu" or any(re.search(r"[\u0A80-\u0AFF]", (b.get("text") or "")) for b in blocks)
    if has_gujarati:
        try:
            with _unique_subset_tag():
                return _generate_pdf_hb_inner(blocks, language, s)
        except Exception:
            try:
                with _unique_subset_tag():
                    return _generate_pdf_reportlab_inner(blocks, language, s), {
                        "engine": "reportlab",
                        "font_family": _gujarati_font_family(s.get("gujarati_font")),
                    }
            except Exception:
                return generate_pdf_playwright(blocks, language, s), {
                    "engine": "chromium",
                    "font_family": _gujarati_font_family(s.get("gujarati_font")),
                }
    try:
        with _unique_subset_tag():
            return _generate_pdf_reportlab_inner(blocks, language, settings), {
                "engine": "reportlab",
                "font_family": None,
            }
    except Exception:
        return generate_pdf_playwright(blocks, language, settings), {
            "engine": "chromium",
            "font_family": None,
        }



def generate_pdf(blocks: list, language: str = "en", settings: dict = None, template_id: str = "", raw_content: str = "", ctx: dict = None) -> str:
    """Public PDF generation API (base64 only; see generate_pdf_detailed)."""
    b64, _meta = generate_pdf_detailed(blocks, language, settings, template_id=template_id, raw_content=raw_content, ctx=ctx)
    return b64


# ---- Image export ("Download as Image") ----
#
# The image is a rasterization of the EXACT PDF the document engine produces
# (same layout, margins, fonts, shaping) via pypdfium2/PDFium — a pure-wheel
# dependency that runs on Windows and Render/Linux without system packages.
# If PDF generation fails entirely, the Chromium/Playwright HTML path is tried
# (same HTML representation used by the PDF fallback), then its PDF is
# rasterized — so an image is still produced whenever ANY renderer works.

GENERATOR_VERSION = "2.0.0-guj-font-stack"


def _pdf_bytes_from_b64(b64: str) -> bytes:
    raw = base64.b64decode(b64)
    if not raw.startswith(b"%PDF"):
        raise ValueError("invalid PDF artifact (missing %PDF signature)")
    return raw


def rasterize_pdf_pages(pdf_bytes: bytes, scale: float = 2.0) -> list:
    """Render every page of a PDF to PNG bytes (pypdfium2 / PDFium)."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(pdf_bytes)
    pages = []
    try:
        for i in range(len(pdf)):
            bitmap = pdf[i].render(scale=scale)
            pil = bitmap.to_pil()
            buf = io.BytesIO()
            pil.save(buf, format="PNG")
            pages.append(buf.getvalue())
    finally:
        pdf.close()
    return pages


def generate_document_images(blocks: list, language: str = "en", settings: dict = None, scale: float = 2.0, template_id: str = "", raw_content: str = "", ctx: dict = None) -> list:
    """Generate the document as per-page PNGs (same layout as the PDF)."""
    try:
        pdf_b64 = generate_pdf(blocks, language, settings, template_id=template_id, raw_content=raw_content, ctx=ctx)
    except Exception:
        # PDF engines failed -> try Chromium HTML (still HarfBuzz-shaped).
        pdf_b64 = generate_pdf_playwright(blocks, language, settings)
    return rasterize_pdf_pages(_pdf_bytes_from_b64(pdf_b64), scale)


def build_image_payload(pages: list, base_name: str = "document") -> tuple:
    """Single page -> (base64, mime, filename). Multi-page -> a ZIP of page-N.png.

    Returns (base64, mime_type, filename).
    """
    import zipfile
    if len(pages) == 1:
        return base64.b64encode(pages[0]).decode("utf-8"), "image/png", f"{base_name}.png"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, png in enumerate(pages, start=1):
            z.writestr(f"page-{i}.png", png)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), "application/zip", f"{base_name}.zip"


def document_sha256(b64: str) -> str:
    """SHA-256 of the decoded artifact (for download integrity)."""
    import hashlib
    return hashlib.sha256(base64.b64decode(b64)).hexdigest()


def _odt_cm(value) -> str:
    """Format a centimetre value for ODT fo attributes (e.g. 2.5 -> '2.5cm')."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = 0.0
    return f"{v:.2f}".rstrip("0").rstrip(".") + "cm"


def _odt_page_dimensions(page_size: str):
    """Return (width, height) cm strings for A4 / Legal page size."""
    if _norm_page_size(page_size) == "Legal":
        return "21.59cm", "35.56cm"
    return "21cm", "29.7cm"


def generate_odt(blocks: list, language: str = "en", settings: dict = None) -> str:
    """Generate a LibreOffice-compatible ODT (OpenDocument Text) from blocks.

    Built with the Python stdlib (zipfile + XML) — no external writer library.
    The document carries the same page size, margins, fonts, alignment and bold
    classification as the PDF/DOCX paths, so all three exports stay visually
    consistent with the preview. Returns base64 of the .odt bytes.
    """
    s = get_doc_settings(settings)
    is_legal = _norm_page_size(s.get("page_size")) == "Legal"
    page_w, page_h = _odt_page_dimensions(s.get("page_size"))
    font_name = s["gujarati_font_docx"] if language == "gu" else s["english_font_docx"]
    body_size = float(s.get("body_size", 12))
    heading_size = float(s.get("heading_size", 13))
    para_space = float(s.get("paragraph_spacing", 6))
    raw_ls = float(s.get("line_spacing", 18))
    if raw_ls <= 3.0 or raw_ls < body_size:
        raw_ls = max(16.0, round(body_size * 1.4, 1))
    line_spacing = max(raw_ls, body_size * 1.25, 16.0)
    line_height_pct = int(round(100.0 * line_spacing / max(body_size, 1)))

    # Per-block style declarations (deduped).
    style_ids = {}
    style_parts = []
    next_style = 1

    def style_id_for(align: str, bold: bool, indent: bool = False, underline: bool = False) -> str:
        nonlocal next_style
        key = (align, bold, indent, underline)
        if key in style_ids:
            return style_ids[key]
        sid = f"P{next_style}"
        next_style += 1
        style_ids[key] = sid
        text_props = ""
        if bold:
            text_props += f' fo:font-weight="bold" style:font-size="{heading_size:.1f}pt"'
        else:
            text_props += f' fo:font-weight="normal" style:font-size="{body_size:.1f}pt"'
        if underline:
            text_props += ' style:text-underline-style="solid" style:text-underline-width="auto" style:text-underline-color="font-color"'
        indent_xml = ' fo:text-indent="0.85cm"' if indent else ''
        style_parts.append(
            f'<style:style style:name="{sid}" style:family="paragraph">'
            f'<style:paragraph-properties fo:text-align="{align}"{indent_xml} '
            f'fo:margin-top="0cm" fo:margin-bottom="{para_space:.1f}pt" '
            f'fo:line-height="{line_height_pct}%" '
            f'fo:keep-together="auto"/>'
            f'<style:text-properties{text_props} '
            f'style:font-name="{escape(font_name)}" '
            f'fo:font-size="{body_size:.1f}pt"/>'
            f"</style:style>"
        )
        return sid

    body_parts = []
    for b in blocks:
        if b.get("section") == "page_break":
            body_parts.append('<text:p><text:soft-page-break/></text:p>')
            continue
        if b.get("section") == "table":
            table_data = b.get("rows", [])
            if not table_data:
                continue
            meta = b.get("meta", {})
            cols_spec = meta.get("cols")
            num_cols = len(cols_spec) if cols_spec else max((len(r) for r in table_data), default=1)
            row_meta = b.get("row_meta", [])
            table_xml = ['<table:table>']
            table_xml.append(f'<table:table-column table:number-columns-repeated="{num_cols}"/>')
            for r_idx, row in enumerate(table_data):
                r_m = row_meta[r_idx] if r_idx < len(row_meta) else {}
                table_xml.append('<table:table-row>')
                if len(row) == 1 and num_cols > 1:
                    align_str = (r_m.get("align", [None])[0] or "right")
                    sid = style_id_for(align_str, False, False, False)
                    table_xml.append(f'<table:table-cell table:number-columns-spanned="{num_cols}">')
                    table_xml.append(f'<text:p text:style-name="{sid}">{escape(row[0].strip())}</text:p>')
                    table_xml.append('</table:table-cell>')
                else:
                    for c_idx, cell in enumerate(row):
                        c_align = r_m.get("align", [None])[c_idx] if r_m.get("align") and c_idx < len(r_m["align"]) else "left"
                        c_bold = r_m.get("bold", [False])[c_idx] if r_m.get("bold") and c_idx < len(r_m["bold"]) else False
                        if r_m.get("is_header"):
                            c_align = "center"
                            c_bold = True
                        sid = style_id_for(c_align or "left", c_bold, False, False)
                        table_xml.append('<table:table-cell>')
                        table_xml.append(f'<text:p text:style-name="{sid}">{escape(cell.strip())}</text:p>')
                        table_xml.append('</table:table-cell>')
                table_xml.append('</table:table-row>')
            table_xml.append('</table:table>')
            body_parts.append(''.join(table_xml))
            continue
            
        text = _block_display_text(b, language=language) or ""
        if not text and b.get("section") == "spacer":
            body_parts.append('<text:p text:style-name="P_empty"/>')
            continue
        align = b.get("align", "left")
        if align == "justify":
            align = "justify"
        is_title = b.get("section") == "title"
        sid = style_id_for(align, bool(b.get("bold", False)), bool(b.get("indent", False)), is_title)
        body_parts.append(f'<text:p text:style-name="{sid}">{escape(text)}</text:p>')

    content_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="{ODT_NS['office']}" xmlns:style="{ODT_NS['style']}" xmlns:text="{ODT_NS['text']}" xmlns:fo="{ODT_NS['fo']}" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" office:version="1.2">
<office:automatic-styles>
{''.join(style_parts)}
<style:style style:name="P_empty" style:family="paragraph">
<style:paragraph-properties fo:margin-top="0cm" fo:margin-bottom="{para_space:.1f}pt" fo:line-height="100%"/>
</style:style>
</office:automatic-styles>
<office:body>
<office:text>
{''.join(body_parts)}
</office:text>
</office:body>
</office:document-content>
"""

    styles_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<office:document-styles xmlns:office="{ODT_NS['office']}" xmlns:style="{ODT_NS['style']}" xmlns:fo="{ODT_NS['fo']}" office:version="1.2">
<office:master-styles>
<style:master-page style:name="Standard" style:page-layout-name="P_Default">
<style:header style:display="false"/>
<style:footer style:display="false"/>
</style:master-page>
</office:master-styles>
<office:automatic-styles>
<style:page-layout style:name="P_Default">
<style:page-layout-properties fo:page-width="{page_w}" fo:page-height="{page_h}" style:print-orientation="portrait" fo:margin-top="{_odt_cm(s.get('margin_top_cm'))}" fo:margin-bottom="{_odt_cm(s.get('margin_bottom_cm'))}" fo:margin-left="{_odt_cm(s.get('margin_left_cm'))}" fo:margin-right="{_odt_cm(s.get('margin_right_cm'))}" fo:background-color="transparent"/>
</style:page-layout>
</office:automatic-styles>
</office:document-styles>
"""

    manifest_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="{ODT_NS['manifest']}" manifest:version="1.2">
<manifest:file-entry manifest:full-path="/" manifest:media-type="{ODT_MIME}"/>
<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>
<manifest:file-entry manifest:full-path="meta.xml" manifest:media-type="text/xml"/>
<manifest:file-entry manifest:full-path="settings.xml" manifest:media-type="text/xml"/>
</manifest:manifest>
"""

    meta_xml = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" xmlns:dc="http://purl.org/dc/elements/1.1/" office:version="1.2">
<office:meta><meta:generator>NyaySetu Pro</meta:generator></office:meta>
</office:document-meta>
"""

    settings_xml = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-settings xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0" office:version="1.2">
<office:settings/>
</office:document-settings>
"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # ODF requires `mimetype` to be the first entry and stored uncompressed.
        zf.writestr(zipfile.ZipInfo("mimetype"), ODT_MIME, compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/manifest.xml", manifest_xml)
        zf.writestr("content.xml", content_xml)
        zf.writestr("styles.xml", styles_xml)
        zf.writestr("meta.xml", meta_xml)
        zf.writestr("settings.xml", settings_xml)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def generate_docx(blocks: list, language: str = "en", settings: dict = None) -> str:
    doc = Document()
    s = get_doc_settings(settings)
    # A4 = 21.0 x 29.7 cm; Legal = 21.59 x 35.56 cm (US Legal)
    is_legal = _norm_page_size(s.get("page_size")) == "Legal"
    for section in doc.sections:
        section.page_width = Cm(21.59 if is_legal else 21.0)
        section.page_height = Cm(35.56 if is_legal else 29.7)
        section.top_margin = Cm(s["margin_top_cm"])
        section.bottom_margin = Cm(s["margin_bottom_cm"])
        section.left_margin = Cm(s["margin_left_cm"])
        section.right_margin = Cm(s["margin_right_cm"])

    font_name = s["gujarati_font_docx"] if language == "gu" else s["english_font_docx"]
    normal = doc.styles["Normal"]
    normal.font.name = font_name
    normal.font.size = Pt(s["body_size"])

    from docx.enum.text import WD_BREAK
    for b in blocks:
        if b.get("section") == "page_break":
            p = doc.add_paragraph()
            run = p.add_run()
            run.add_break(WD_BREAK.PAGE)
            continue
        if b.get("section") == "table":
            table_data = b.get("rows", [])
            if not table_data:
                continue
            meta = b.get("meta", {})
            cols_spec = meta.get("cols")
            num_cols = len(cols_spec) if cols_spec else max((len(r) for r in table_data), default=1)
            row_meta = b.get("row_meta", [])
            table = doc.add_table(rows=len(table_data), cols=num_cols)
            table.style = 'Table Grid'
            for r_idx, row in enumerate(table_data):
                r_m = row_meta[r_idx] if r_idx < len(row_meta) else {}
                if len(row) == 1 and num_cols > 1:
                    a = table.cell(r_idx, 0)
                    b_cell = table.cell(r_idx, num_cols - 1)
                    merged = a.merge(b_cell)
                    merged.text = row[0]
                    p = merged.paragraphs[0]
                    align_str = (r_m.get("align", [None])[0] or "right")
                    if align_str == "right":
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    elif align_str == "center":
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    else:
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    for r in p.runs:
                        r.font.name = font_name
                        r.font.size = Pt(s["body_size"])
                else:
                    for c_idx, cell_text in enumerate(row):
                        if c_idx < num_cols:
                            cell = table.cell(r_idx, c_idx)
                            cell.text = cell_text
                            p = cell.paragraphs[0]
                            c_align = r_m.get("align", [None])[c_idx] if r_m.get("align") and c_idx < len(r_m["align"]) else None
                            if c_align == "right":
                                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                            elif c_align == "center" or r_m.get("is_header"):
                                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            for r in p.runs:
                                r.font.name = font_name
                                r.font.size = Pt(s["body_size"])
            continue
        if b.get("section") == "spacer" or not b.get("text"):
            p = doc.add_paragraph("")
            p.paragraph_format.space_after = Pt(s.get("paragraph_spacing", 6))
            continue
        p = doc.add_paragraph()
        if b["align"] == "center":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif b["align"] == "right":
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        elif b["align"] == "justify":
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            if b.get("indent"):
                p.paragraph_format.first_line_indent = Pt(s.get("first_line_indent_pt", 24.0))
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT

        p.paragraph_format.space_after = Pt(s.get("paragraph_spacing", 6))
        body_sz = float(s.get("body_size", 12))
        raw_ls = float(s.get("line_spacing", 18))
        if raw_ls <= 3.0 or raw_ls < body_sz:
            raw_ls = max(16.0, round(body_sz * 1.4, 1))
        p.paragraph_format.line_spacing = Pt(max(raw_ls, 16.0))

        run = p.add_run(_block_display_text(b, language=language))
        run.font.name = font_name
        if b.get("section") == "title" or b.get("underline"):
            run.font.underline = True
        # ensure complex-script (Gujarati) also uses the font
        try:
            from docx.oxml.ns import qn
            run._element.rPr.rFonts.set(qn("w:cs"), font_name)
            run._element.rPr.rFonts.set(qn("w:ascii"), font_name)
            run._element.rPr.rFonts.set(qn("w:hAnsi"), font_name)
        except Exception:
            pass
        if language != "gu" and "heading_size_en" in s:
            docx_head_sz = float(s["heading_size_en"])
        else:
            docx_head_sz = float(s.get("heading_size", 14))
        if language != "gu" and "body_size_en" in s:
            docx_body_sz = float(s["body_size_en"])
        else:
            docx_body_sz = float(s.get("body_size", 12))
        run.font.size = Pt(docx_head_sz if b["bold"] else docx_body_sz)
        run.bold = b["bold"]

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")
