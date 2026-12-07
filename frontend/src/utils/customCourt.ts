const OTHER_COURT_MARKERS = new Set([
  "other",
  "અન્ય",
  "અન્ય કોર્ટ",
  "other / અન્ય કોર્ટ",
  "other / custom court",
]);

export function isOtherCourtValue(val: unknown): boolean {
  const s = String(val ?? "").trim();
  if (!s) return false;
  return OTHER_COURT_MARKERS.has(s.toLowerCase()) || s === "અન્ય" || s === "અન્ય કોર્ટ";
}

export function isOtherCourtSelected(values: Record<string, any> | null | undefined): boolean {
  if (!values) return false;
  return (
    isOtherCourtValue(values.court) ||
    isOtherCourtValue(values.court_name) ||
    values.court_source === "custom"
  );
}

export function getMissingCustomCourtField(
  values: Record<string, any> | null | undefined,
  language: "en" | "gu" | string
): "custom_court_name_gu" | "custom_court_name_en" | null {
  if (!isOtherCourtSelected(values)) return null;
  if (language === "gu") {
    return String(values?.custom_court_name_gu ?? "").trim() ? null : "custom_court_name_gu";
  }
  return String(values?.custom_court_name_en ?? "").trim() ? null : "custom_court_name_en";
}

export function resolveCustomCourtLabel(
  values: Record<string, any> | null | undefined,
  language: "en" | "gu" | string
): string {
  const gu = String(values?.custom_court_name_gu ?? "").trim();
  const en = String(values?.custom_court_name_en ?? "").trim();
  const legacy = String(values?.court_custom ?? "").trim();
  if (language === "gu") {
    return gu || en || legacy;
  }
  return en || gu || legacy;
}

/**
 * Authoritatively resolves court fields for Preview & Download payloads strictly
 * from explicit arguments (never from component closure state).
 */
export function applyCourtDocValues(
  out: Record<string, any>,
  values: Record<string, any> | null | undefined,
  language: "en" | "gu" | string,
  courts: any[] = []
): Record<string, any> {
  const src = values || out;
  const isCustomCourt = isOtherCourtSelected(out) || isOtherCourtSelected(src);
  if (isCustomCourt) {
    const customGu = String(src?.custom_court_name_gu ?? out["custom_court_name_gu"] ?? "").trim();
    const customEn = String(src?.custom_court_name_en ?? out["custom_court_name_en"] ?? "").trim();
    const customCourt = resolveCustomCourtLabel(
      { ...out, ...src, custom_court_name_gu: customGu, custom_court_name_en: customEn },
      language
    );
    out["court_source"] = "custom";
    out["court_id"] = null;
    out["custom_court_name_gu"] = customGu;
    out["custom_court_name_en"] = customEn;
    out["court"] = customCourt;
    out["court_name"] = customCourt;
    return out;
  }

  const rawCourt = out["court"] || out["court_name"];
  if (rawCourt) {
    const cMatch = Array.isArray(courts)
      ? courts.find((c: any) => c.id === rawCourt || c.en === rawCourt || c.gu === rawCourt)
      : null;
    if (cMatch) {
      const localizedCourt = language === "gu" ? cMatch.gu : cMatch.en;
      out["court"] = localizedCourt;
      out["court_name"] = localizedCourt;
      out["court_id"] = cMatch.id;
      out["court_source"] = "catalog";
    } else {
      out["court"] = rawCourt;
      out["court_name"] = rawCourt;
    }
  }
  return out;
}

const PLACE_OR_MUKAM_RE =
  /^(?:place\b\s*[:\-]|at\b(?:\s*[:.\-]|\s+|$)|મુકામ\b|મુ\.?\s*[:\-]|તા\.|જી\.|જિ\.)/i;
const GUJARATI_SCRIPT_RE = /[\u0A80-\u0AFF]/;

export function formatCourtHeadingForDisplay(
  text: string | null | undefined,
  language?: string | null
): string {
  const raw = String(text ?? "");
  if (!raw) return "";
  if (String(language ?? "").trim().toLowerCase() === "gu") {
    return raw;
  }
  if (GUJARATI_SCRIPT_RE.test(raw)) {
    return raw;
  }
  if (PLACE_OR_MUKAM_RE.test(raw.trim())) {
    return raw;
  }
  return raw.toUpperCase();
}
