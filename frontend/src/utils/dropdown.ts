/**
 * Shared helpers for accessible dropdown clearing, required/optional gating,
 * bilingual labels (English / Gujarati), and cascading dependent-field resets.
 */

export const DROPDOWN_TEXT = {
  en: {
    clearSelection: "Clear selection",
    selectOption: "Select...",
    clearFieldPrefix: "Clear",
    requiredError: "This selection is required.",
  },
  gu: {
    clearSelection: "પસંદગી દૂર કરો",
    selectOption: "પસંદ કરો...",
    clearFieldPrefix: "દૂર કરો",
    requiredError: "આ વિગત પસંદ કરવી જરૂરી છે.",
  },
} as const;

export const CLEAR_DROPDOWN_OPTION_ID = "__SELECT_CLEAR__";

export interface DropdownOption {
  id: string;
  label: string;
  sublabel?: string;
  pinnable?: boolean;
  isClearOption?: boolean;
}

export function isClearDropdownOptionId(optionId: unknown): boolean {
  return optionId === CLEAR_DROPDOWN_OPTION_ID;
}

export function hasDropdownValue(value: string | null | undefined): boolean {
  if (value === null || value === undefined || isClearDropdownOptionId(value)) return false;
  return typeof value === "string" ? value.trim().length > 0 : Boolean(value);
}

export function normalizeDropdownValue(value: string | null | undefined): string | null {
  if (!hasDropdownValue(value)) return null;
  return String(value).trim();
}

export function canClearDropdown(opts: {
  value?: string | null;
  disabled?: boolean;
  required?: boolean;
  allowClear?: boolean;
}): boolean {
  const { value, disabled = false, required = false, allowClear } = opts;
  if (disabled || !hasDropdownValue(value)) return false;
  if (allowClear === false) return false;
  if (allowClear === true) return true;
  return !required;
}

export function getDropdownClearLabel(
  language: "en" | "gu" | string,
  customLabel?: string
): string {
  if (customLabel && customLabel.trim()) return customLabel.trim();
  return language === "gu"
    ? DROPDOWN_TEXT.gu.clearSelection
    : DROPDOWN_TEXT.en.clearSelection;
}

export function getDropdownSelectOptionLabel(
  language: "en" | "gu" | string = "en"
): string {
  return language === "gu"
    ? DROPDOWN_TEXT.gu.selectOption
    : DROPDOWN_TEXT.en.selectOption;
}

export function getDropdownClearAccessibilityLabel(
  fieldLabel: string | undefined,
  language: "en" | "gu" | string,
  customLabel?: string
): string {
  if (customLabel && customLabel.trim()) return customLabel.trim();
  const cleanField = (fieldLabel || "").replace(/\s*\*+\s*$/, "").trim();
  if (!cleanField) {
    return getDropdownClearLabel(language);
  }
  return language === "gu"
    ? `${cleanField} પસંદગી દૂર કરો`
    : `Clear ${cleanField}`;
}

export interface CaseFormDependentResult<T extends Record<string, any>> {
  form: T;
  customValues: Record<string, any>;
  resetDynamicFields: boolean;
  resetSections: boolean;
  resetTalukas: boolean;
}

/**
 * Applies a dropdown change/clear in CaseForm while resetting only true
 * dependent child fields and never leaving stale dependent data or
 * clearing unrelated fields.
 */
export function applyCaseFormFieldChange<T extends Record<string, any>>(
  form: T,
  customValues: Record<string, any>,
  key: string,
  rawValue: string | null | undefined,
  dynamicFieldKeys: string[] = []
): CaseFormDependentResult<T> {
  const nextVal = normalizeDropdownValue(rawValue);
  const nextForm: Record<string, any> = { ...form };
  let nextCustom: Record<string, any> = { ...customValues };
  let resetDynamicFields = false;
  let resetSections = false;
  let resetTalukas = false;

  if (key === "district_id") {
    const prevDistrict = normalizeDropdownValue(form.district_id);
    nextForm.district_id = nextVal;
    if (!nextVal || nextVal !== prevDistrict) {
      nextForm.taluka_id = null;
      nextForm.court_id = null;
      nextForm.court_source = "catalog";
      nextForm.court_custom = "";
      nextForm.custom_court_name_gu = "";
      nextForm.custom_court_name_en = "";
      resetTalukas = !nextVal;
    }
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "taluka_id") {
    // Clearing Taluka explicitly retains District and Court.
    nextForm.taluka_id = nextVal;
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "court_id") {
    if (nextVal === "other") {
      nextForm.court_id = "other";
      nextForm.court_source = "custom";
    } else {
      nextForm.court_id = nextVal;
      nextForm.court_source = "catalog";
      nextForm.custom_court_name_gu = "";
      nextForm.custom_court_name_en = "";
      nextForm.court_custom = "";
    }
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "case_type_id") {
    const prevCaseType = normalizeDropdownValue(form.case_type_id);
    nextForm.case_type_id = nextVal;
    if (!nextVal) {
      nextForm.case_type_custom = "";
      nextForm.complaint_type = null;
      nextForm.complaint_custom = "";
      nextForm.law_id = null;
      nextForm.law_custom = "";
      nextForm.section_id = null;
      nextForm.police_station_id = null;
      nextForm.police_station_custom = "";
      nextCustom = {};
      resetDynamicFields = true;
      resetSections = true;
    } else if (nextVal !== prevCaseType) {
      if (nextVal !== "other") {
        nextForm.case_type_custom = "";
      }
      for (const dk of dynamicFieldKeys) {
        delete nextCustom[dk];
      }
    }
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "complaint_type") {
    nextForm.complaint_type = nextVal;
    if (nextVal !== "private") {
      nextForm.law_id = null;
      nextForm.law_custom = "";
      nextForm.section_id = null;
      resetSections = true;
    }
    if (nextVal !== "police") {
      nextForm.police_station_id = null;
      nextForm.police_station_custom = "";
      delete nextCustom.fir_number;
      delete nextCustom.police_station;
      delete nextCustom.investigating_officer;
      delete nextCustom.arrest_date;
    }
    if (nextVal !== "other") {
      nextForm.complaint_custom = "";
    }
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "law_id") {
    const prevLaw = normalizeDropdownValue(form.law_id);
    nextForm.law_id = nextVal;
    if (!nextVal || nextVal !== prevLaw) {
      nextForm.section_id = null;
      if (nextVal !== "other_law") {
        nextForm.law_custom = "";
      }
      if (!nextVal || nextVal === "other_law") {
        resetSections = true;
      }
    }
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "section_id") {
    // Clearing Section retains parent Law.
    nextForm.section_id = nextVal;
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  if (key === "police_station_id") {
    nextForm.police_station_id = nextVal;
    if (nextVal !== "other") {
      nextForm.police_station_custom = "";
    }
    return {
      form: nextForm as T,
      customValues: nextCustom,
      resetDynamicFields,
      resetSections,
      resetTalukas,
    };
  }

  nextForm[key] = rawValue;
  return {
    form: nextForm as T,
    customValues: nextCustom,
    resetDynamicFields,
    resetSections,
    resetTalukas,
  };
}

const OTHER_REASON_DEPENDENT_KEYS: Record<string, string[]> = {
  reason: ["custom_reason", "reopen_reason_other"],
  reopen_reason: ["custom_reason", "reopen_reason_other"],
  absence_reason: ["absence_reason_custom", "absence_reason_other"],
  urgent_reason: ["urgent_reason_custom"],
  argument_failure_reason: ["argument_failure_reason_custom"],
  fs_failure_reason: ["fs_failure_reason_custom"],
  dismissal_reason: ["dismissal_reason_custom"],
  adjournment_reason: ["other_adjournment_reason", "adjournment_reason_custom"],
  copy_request_purpose: ["other_copy_request_purpose", "copy_request_purpose_custom"],
};

function isOtherMarker(v: any): boolean {
  const s = String(v ?? "").trim();
  return s === "અન્ય" || s.toLowerCase() === "other";
}

/**
 * Clears dependent child fields in template forms when a dropdown changes or is cleared.
 */
export function applyTemplateDropdownDependencies(
  next: Record<string, any>,
  key: string,
  rawValue: any
): Record<string, any> {
  const strVal = normalizeDropdownValue(rawValue) ?? "";

  if (key === "district") {
    next.district = strVal;
    next.taluka = "";
    next.court = "";
    next.court_name = "";
    next.court_id = null;
    next.court_source = "catalog";
    next.court_custom = "";
    next.custom_court_name_gu = "";
    next.custom_court_name_en = "";
    return next;
  }

  if (key === "taluka") {
    // Retain district and court when clearing taluka.
    next.taluka = strVal;
    return next;
  }

  if (key === "court" || key === "court_name") {
    if (strVal === "other") {
      next.court = "other";
      next.court_name = "other";
      next.court_id = null;
      next.court_source = "custom";
    } else {
      next.court = strVal;
      next.court_name = strVal;
      next.court_id = strVal || null;
      next.court_source = "catalog";
      next.court_custom = "";
      next.custom_court_name_gu = "";
      next.custom_court_name_en = "";
    }
    return next;
  }

  if (key === "case_type" || key === "case_type_id") {
    next.case_type = strVal;
    next.case_type_id = strVal;
    if (!strVal) {
      next.case_type_custom = "";
    }
    return next;
  }

  const dependentCustomKeys = OTHER_REASON_DEPENDENT_KEYS[key];
  if (dependentCustomKeys && !isOtherMarker(rawValue)) {
    for (const dk of dependentCustomKeys) {
      next[dk] = "";
    }
  }

  return next;
}

export function resolveDropdownSelectionValue(optionId: string): string {
  if (!optionId || isClearDropdownOptionId(optionId)) {
    return "";
  }
  return optionId;
}

export function isEmptyDropdownValue(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  if (isClearDropdownOptionId(value)) return true;
  return String(value).trim() === "";
}

export function findSelectedDropdownOption<T extends DropdownOption>(
  options: T[],
  value: string | null | undefined
): T | undefined {
  if (isEmptyDropdownValue(value)) return undefined;
  const valStr = String(value).toLowerCase();
  return options.find(
    (o) =>
      o.id !== "" &&
      !o.isClearOption &&
      (o.id === value ||
        o.id?.toLowerCase() === valStr ||
        o.label === value ||
        o.label?.toLowerCase() === valStr ||
        o.sublabel === value)
  );
}

export interface BuildDropdownOptionsConfig {
  language?: "en" | "gu";
  query?: string;
  showSearch?: boolean;
  favouriteIds?: string[];
  currentValue?: string | null;
  allowClear?: boolean;
}

export function buildDropdownOptions(
  rawOptions: DropdownOption[] = [],
  config: BuildDropdownOptionsConfig = {}
): DropdownOption[] {
  const {
    language = "en",
    query = "",
    showSearch = false,
    favouriteIds,
    currentValue,
    allowClear = true,
  } = config;

  // Strip any stray empty/placeholder entries from caller options so only one canonical clear row exists.
  const baseOptions = (Array.isArray(rawOptions) ? rawOptions : []).filter(
    (o) => o && o.id !== "" && !isClearDropdownOptionId(o.id) && !o.isClearOption
  );

  const q = showSearch ? query.toLowerCase().trim() : "";
  let realFiltered = baseOptions;
  if (q) {
    realFiltered = baseOptions.filter(
      (o) =>
        (o.label || "").toLowerCase().includes(q) ||
        (o.sublabel || "").toLowerCase().includes(q) ||
        (o.id || "").toLowerCase().includes(q)
    );
  }

  if (favouriteIds && favouriteIds.length > 0) {
    const favSet = new Set(favouriteIds);
    const favs = realFiltered.filter((o) => favSet.has(o.id));
    const rest = realFiltered.filter((o) => !favSet.has(o.id));
    realFiltered = [...favs, ...rest];
  }

  if (!allowClear) {
    return realFiltered;
  }

  const selectLabel = getDropdownSelectOptionLabel(language);
  const clearMatchesQuery =
    !q ||
    selectLabel.toLowerCase().includes(q) ||
    "select...".includes(q) ||
    "પસંદ કરો...".includes(q);
  const hasRealContent = realFiltered.length > 0 || !isEmptyDropdownValue(currentValue);

  if (clearMatchesQuery && hasRealContent) {
    const clearOption: DropdownOption = {
      id: CLEAR_DROPDOWN_OPTION_ID,
      label: selectLabel,
      pinnable: false,
      isClearOption: true,
    };
    return [clearOption, ...realFiltered];
  }

  return realFiltered;
}
