const OTHER_CASE_TYPE_MARKERS = new Set([
  "other",
  "અન્ય",
  "other (અન્ય)",
  "અન્ય (other)",
]);

export function isOtherCaseTypeValue(val: unknown): boolean {
  const s = String(val ?? "").trim();
  if (!s) return false;
  return OTHER_CASE_TYPE_MARKERS.has(s.toLowerCase()) || s === "અન્ય";
}

export function isOtherCaseTypeSelected(
  values: Record<string, any> | null | undefined
): boolean {
  if (!values) return false;
  const ct = String(values.case_type ?? "").trim();
  if (ct) {
    return isOtherCaseTypeValue(ct);
  }
  return isOtherCaseTypeValue(values.case_type_id);
}

export function getMissingCustomCaseTypeField(
  values: Record<string, any> | null | undefined
): "case_type_custom" | null {
  if (!isOtherCaseTypeSelected(values)) return null;
  return String(values?.case_type_custom ?? "").trim()
    ? null
    : "case_type_custom";
}

export function getCustomCaseTypeFieldMeta(language: "en" | "gu" | string): {
  label: string;
  placeholder: string;
} {
  if (language === "gu") {
    return {
      label: "કેસનો પ્રકાર લખો *",
      placeholder: "કેસનો પ્રકાર લખો",
    };
  }
  return {
    label: "Specify Case Type *",
    placeholder: "Enter case type",
  };
}

export function getCustomCaseTypeValidationMessage(
  language: "en" | "gu" | string
): string {
  if (language === "gu") {
    return "કૃપા કરીને કેસનો પ્રકાર લખો.";
  }
  return "Please specify the custom case type.";
}

export function resolveCustomCaseTypeLabel(
  values: Record<string, any> | null | undefined
): string {
  if (!isOtherCaseTypeSelected(values)) return "";
  return String(values?.case_type_custom ?? "").trim();
}

export function applyCaseTypeDocValues(
  out: Record<string, any>,
  values: Record<string, any> | null | undefined
): Record<string, any> {
  if (isOtherCaseTypeSelected(values)) {
    const customCaseType = String(values?.case_type_custom ?? "").trim();
    out["case_type"] = customCaseType;
    out["case_type_id"] = "other";
    out["case_type_custom"] = customCaseType;
  } else {
    delete out["case_type_custom"];
    if (isOtherCaseTypeValue(out["case_type_id"])) {
      if (out["case_type"]) {
        out["case_type_id"] = out["case_type"];
      } else {
        delete out["case_type_id"];
      }
    }
    if (typeof out["case_type"] === "string") {
      out["case_type"] = out["case_type"].trim();
    }
  }
  return out;
}

export function sanitizeCaseTypeFormValuesForSave(
  values: Record<string, any>
): Record<string, any> {
  if (isOtherCaseTypeSelected(values)) {
    return {
      ...values,
      case_type: "other",
      case_type_id: "other",
      case_type_custom: String(values.case_type_custom ?? "").trim(),
    };
  }
  const next: Record<string, any> = { ...values };
  delete next.case_type_custom;
  if (isOtherCaseTypeValue(next.case_type_id)) {
    next.case_type_id = next.case_type || null;
  }
  return next;
}

export function normalizeRestoredCaseTypeValues(
  values: Record<string, any>
): Record<string, any> {
  const next = { ...values };
  const customTrim = String(next.case_type_custom ?? "").trim();
  const ctTrim = String(next.case_type ?? "").trim();

  if (isOtherCaseTypeValue(next.case_type)) {
    next.case_type = "other";
    next.case_type_id = "other";
  } else if (
    isOtherCaseTypeValue(next.case_type_id) &&
    (!ctTrim || ctTrim === customTrim)
  ) {
    next.case_type = "other";
    next.case_type_id = "other";
  } else if (!ctTrim && next.case_type_id) {
    next.case_type = next.case_type_id;
  }
  return next;
}
