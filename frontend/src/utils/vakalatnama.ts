const ROLE_CANONICAL: Record<string, string> = {
  plaintiff: "plaintiff",
  defendant: "defendant",
  applicant: "applicant",
  opponent: "opponent",
  respondent: "opponent",
  "opponent / respondent": "opponent",
  complainant: "complainant",
  accused: "accused",
  "વાદી": "plaintiff",
  "પ્રતિવાદી": "defendant",
  "અરજદાર": "applicant",
  "સામાવાળા": "opponent",
  "સામેવાળા": "opponent",
  "ફરિયાદી": "complainant",
  "ફરીયાદી": "complainant",
  "આરોપી": "accused",
};

const PARTY_1_CANONICAL = new Set(["complainant", "applicant", "plaintiff"]);
const PARTY_2_CANONICAL = new Set(["accused", "opponent", "defendant"]);

const VAKALATNAMA_SYNC_KEYS = new Set([
  "advocate_for",
  "representing_party",
  "advocate_side",
  "party_1_name",
  "party_name",
  "party_2_name",
  "opposite_party",
  "party_1_role",
  "party_role",
  "party_2_role",
  "opposite_party_role",
]);

export function normalizeVakalatnamaRole(role: unknown): string {
  const raw = String(role ?? "").trim();
  if (!raw) return "";
  const lower = raw.toLowerCase();
  if (ROLE_CANONICAL[lower]) return ROLE_CANONICAL[lower];
  if (ROLE_CANONICAL[raw]) return ROLE_CANONICAL[raw];
  if (lower.includes("opponent") || lower.includes("respondent")) return "opponent";
  if (lower.includes("defendant")) return "defendant";
  if (lower.includes("accused")) return "accused";
  if (lower.includes("complainant")) return "complainant";
  if (lower.includes("applicant")) return "applicant";
  if (lower.includes("plaintiff")) return "plaintiff";
  return lower;
}

function sideFromSelector(
  selector: unknown,
  party1Role: unknown,
  party2Role: unknown
): "party_1" | "party_2" | "other" | null {
  const raw = String(selector ?? "").trim();
  if (!raw) return null;
  const lower = raw.toLowerCase();

  if (lower === "party_1" || lower === "party1" || lower === "party") return "party_1";
  if (lower === "party_2" || lower === "party2" || lower === "opposite") return "party_2";
  if (lower === "other") return "other";

  const normSel = normalizeVakalatnamaRole(raw);
  const normP1 = normalizeVakalatnamaRole(party1Role);
  const normP2 = normalizeVakalatnamaRole(party2Role);

  if (normP2 && normSel === normP2 && normSel !== normP1) return "party_2";
  if (normP1 && normSel === normP1 && normSel !== normP2) return "party_1";

  if (PARTY_2_CANONICAL.has(normSel)) return "party_2";
  if (PARTY_1_CANONICAL.has(normSel)) return "party_1";
  return null;
}

/**
 * Determine which party side ("party_1" | "party_2" | "other" | null) the advocate represents.
 * `advocate_for` ("Appearing On Behalf Of") takes precedence over any default/stale
 * `representing_party` / `advocate_side`.
 */
export function resolveVakalatnamaPartySide(
  values: Record<string, any>
): "party_1" | "party_2" | "other" | null {
  const p1Role = values?.party_1_role || values?.party_role;
  const p2Role = values?.party_2_role || values?.opposite_party_role;

  const fromAdvFor = sideFromSelector(values?.advocate_for, p1Role, p2Role);
  if (fromAdvFor) return fromAdvFor;

  const fromRep = sideFromSelector(values?.representing_party, p1Role, p2Role);
  if (fromRep) return fromRep;

  const fromSide = sideFromSelector(values?.advocate_side, p1Role, p2Role);
  if (fromSide) return fromSide;

  return null;
}

/**
 * Return the default party signing name strictly for the currently selected side.
 * Returns "" if no side is selected or if the selected party's name is empty
 * (never falls back to the opposite party's name).
 */
export function resolveVakalatnamaDefaultSigningName(values: Record<string, any>): string {
  const side = resolveVakalatnamaPartySide(values);
  if (side === "party_2") {
    return String(values?.party_2_name ?? values?.opposite_party ?? "");
  }
  if (side === "party_1") {
    return String(values?.party_1_name ?? values?.party_name ?? "");
  }
  if (side === "other") {
    return String(values?.advocate_other_name ?? "");
  }
  return "";
}

/**
 * Initialize Vakalatnama signing state on template open, Vault re-edit, or draft restore.
 */
export function initVakalatnamaSigningState(
  mergedValues: Record<string, any>,
  isVakalatnama: boolean
): { nextValues: Record<string, any>; isManual: boolean } {
  if (!isVakalatnama) {
    return { nextValues: mergedValues, isManual: false };
  }

  const next = { ...mergedValues };
  const side = resolveVakalatnamaPartySide(next);
  if (side === "party_1" || side === "party_2") {
    next.representing_party = side;
    next.advocate_side = side === "party_2" ? "opposite" : "party";
  }

  const defaultName = resolveVakalatnamaDefaultSigningName(next);
  const existing = next.party_signature_name;
  const existingStr = typeof existing === "string" ? existing : "";

  if (existingStr.trim() !== "") {
    if (existingStr.trim() !== defaultName.trim()) {
      return { nextValues: next, isManual: true };
    }
    return { nextValues: next, isManual: false };
  }

  next.party_signature_name = defaultName;
  return { nextValues: next, isManual: false };
}

/**
 * Apply a single field change to Vakalatnama values while keeping aliases synced and
 * respecting manual vs auto-managed signing name state.
 */
export function applyVakalatnamaFieldUpdate(
  prev: Record<string, any>,
  key: string,
  val: any,
  isVakalatnama: boolean,
  isManual: boolean
): { next: Record<string, any>; nextManual: boolean } {
  const next: Record<string, any> = { ...prev, [key]: val };

  if (key === "party_1_name") next.party_name = val;
  else if (key === "party_name") next.party_1_name = val;
  else if (key === "party_2_name") next.opposite_party = val;
  else if (key === "opposite_party") next.party_2_name = val;
  else if (key === "party_1_role") next.party_role = val;
  else if (key === "party_role") next.party_1_role = val;
  else if (key === "party_2_role") next.opposite_party_role = val;
  else if (key === "opposite_party_role") next.party_2_role = val;

  if (!isVakalatnama) {
    return { next, nextManual: isManual };
  }

  if (key === "party_signature_name") {
    const strVal = String(val ?? "");
    if (strVal.trim() === "") {
      // Cleared by user -> return to auto-managed mode (refilled on blur / role change / submit)
      return { next, nextManual: false };
    }
    const defaultName = resolveVakalatnamaDefaultSigningName(next);
    const manual = strVal.trim() !== defaultName.trim();
    return { next, nextManual: manual };
  }

  if (VAKALATNAMA_SYNC_KEYS.has(key)) {
    const side = resolveVakalatnamaPartySide(next);
    if (side === "party_1" || side === "party_2") {
      next.representing_party = side;
      next.advocate_side = side === "party_2" ? "opposite" : "party";
    }
    if (!isManual) {
      next.party_signature_name = resolveVakalatnamaDefaultSigningName(next);
    }
  }

  return { next, nextManual: isManual };
}
