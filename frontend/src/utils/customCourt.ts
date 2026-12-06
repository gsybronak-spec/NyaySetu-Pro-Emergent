export function isOtherCourtSelected(values: Record<string, any> | null | undefined): boolean {
  if (!values) return false;
  return (
    values.court === "other" ||
    values.court_name === "other" ||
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
  if (language === "gu") {
    return gu || en;
  }
  return en || gu;
}
