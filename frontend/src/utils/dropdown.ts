export const CLEAR_DROPDOWN_OPTION_ID = "__SELECT_CLEAR__";

export interface DropdownOption {
  id: string;
  label: string;
  sublabel?: string;
  pinnable?: boolean;
  isClearOption?: boolean;
}

export function getDropdownClearLabel(language: "en" | "gu" | string = "en"): string {
  return language === "gu" ? "પસંદ કરો" : "Select";
}

export function isClearDropdownOptionId(optionId: unknown): boolean {
  return optionId === CLEAR_DROPDOWN_OPTION_ID;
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

  const clearLabel = getDropdownClearLabel(language);
  const clearMatchesQuery =
    !q ||
    clearLabel.toLowerCase().includes(q) ||
    "select".includes(q) ||
    "પસંદ કરો".includes(q);
  const hasRealContent = realFiltered.length > 0 || !isEmptyDropdownValue(currentValue);

  if (clearMatchesQuery && hasRealContent) {
    const clearOption: DropdownOption = {
      id: CLEAR_DROPDOWN_OPTION_ID,
      label: clearLabel,
      pinnable: false,
      isClearOption: true,
    };
    return [clearOption, ...realFiltered];
  }

  return realFiltered;
}
