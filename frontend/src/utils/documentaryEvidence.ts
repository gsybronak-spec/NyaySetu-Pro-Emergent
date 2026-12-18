export interface EvidenceItemRow {
  description: string;
  date: string;
}

export interface RolePair {
  gu: string;
  en: string;
}

export const DASTAVEJI_PURAVA_LIST_TEMPLATE_ID = "dastaveji_purava_list";
export const WITHDRAW_PURSHIS_TEMPLATE_ID = "withdraw_purshis";

const EVIDENCE_ROLE_MAP: Record<string, RolePair> = {
  complainant: { gu: "ફરિયાદી", en: "Complainant" },
  "for the complainant": { gu: "ફરિયાદી", en: "Complainant" },
  "ફરિયાદી": { gu: "ફરિયાદી", en: "Complainant" },
  "ફરીયાદી": { gu: "ફરિયાદી", en: "Complainant" },
  "ફરિયાદી તરફે": { gu: "ફરિયાદી", en: "Complainant" },
  "ફરીયાદી તરફે": { gu: "ફરિયાદી", en: "Complainant" },
  applicant: { gu: "અરજદાર", en: "Applicant" },
  "for the applicant": { gu: "અરજદાર", en: "Applicant" },
  "અરજદાર": { gu: "અરજદાર", en: "Applicant" },
  "અરજદાર તરફે": { gu: "અરજદાર", en: "Applicant" },
  plaintiff: { gu: "વાદી", en: "Plaintiff" },
  "for the plaintiff": { gu: "વાદી", en: "Plaintiff" },
  "વાદી": { gu: "વાદી", en: "Plaintiff" },
  "વાદી તરફે": { gu: "વાદી", en: "Plaintiff" },
  accused: { gu: "આરોપી", en: "Accused" },
  "for the accused": { gu: "આરોપી", en: "Accused" },
  "આરોપી": { gu: "આરોપી", en: "Accused" },
  "આરોપી તરફે": { gu: "આરોપી", en: "Accused" },
  opponent: { gu: "સામાવાળા", en: "Opponent" },
  "for the opponent": { gu: "સામાવાળા", en: "Opponent" },
  "સામાવાળા": { gu: "સામાવાળા", en: "Opponent" },
  "સામાવાળા તરફે": { gu: "સામાવાળા", en: "Opponent" },
  defendant: { gu: "પ્રતિવાદી", en: "Defendant" },
  "for the defendant": { gu: "પ્રતિવાદી", en: "Defendant" },
  "પ્રતિવાદી": { gu: "પ્રતિવાદી", en: "Defendant" },
  "પ્રતિવાદી તરફે": { gu: "પ્રતિવાદી", en: "Defendant" },
};

const GUJARATI_DIGITS = ["૦", "૧", "૨", "૩", "૪", "૫", "૬", "૭", "૮", "૯"];

export function isDastavejiPuravaListTemplate(templateId?: string | null): boolean {
  if (!templateId) return false;
  const clean = String(templateId).trim().replace(/_(gu|en)$/, "");
  return clean === DASTAVEJI_PURAVA_LIST_TEMPLATE_ID;
}

export function isWithdrawPurshisTemplate(templateId?: string | null): boolean {
  if (!templateId) return false;
  const clean = String(templateId).trim().replace(/_(gu|en)$/, "");
  return (
    clean === WITHDRAW_PURSHIS_TEMPLATE_ID ||
    clean === "withdrawal_purshis" ||
    clean === "widraw_purshish"
  );
}

export function createEmptyEvidenceRow(): EvidenceItemRow {
  return { description: "", date: "" };
}

export function formatEvidenceSerial(indexOneBased: number, language: "en" | "gu"): string {
  const s = String(indexOneBased);
  if (language !== "gu") return s;
  return s.replace(/\d/g, (d) => GUJARATI_DIGITS[Number(d)] ?? d);
}

export function sanitizeEvidenceRows(rows: unknown): EvidenceItemRow[] {
  if (!Array.isArray(rows)) return [];
  return rows
    .filter((item): item is Record<string, any> => Boolean(item && typeof item === "object"))
    .map((item) => ({
      description: String(item.description ?? ""),
      date: String(item.date ?? ""),
    }));
}

export function validateEvidenceRows(
  rows: unknown,
  language: "en" | "gu"
): string | undefined {
  if (!Array.isArray(rows) || rows.length === 0) {
    return language === "gu"
      ? "કૃપા કરીને ઓછામાં ઓછો એક દસ્તાવેજ ઉમેરો."
      : "Please add at least one documentary evidence entry.";
  }

  for (let i = 0; i < rows.length; i++) {
    const row = rows[i] as Record<string, any> | undefined;
    const desc = String(row?.description ?? "").trim();
    const dt = String(row?.date ?? "").trim();
    if (!desc && !dt) {
      return language === "gu"
        ? `ક્રમ ${formatEvidenceSerial(i + 1, "gu")} માં દસ્તાવેજની વિગત અને તારીખ દાખલ કરો અથવા ખાલી પંક્તિ દૂર કરો.`
        : `Please fill in description and date for document row ${i + 1}, or remove the empty row.`;
    }
    if (!desc) {
      return language === "gu"
        ? `ક્રમ ${formatEvidenceSerial(i + 1, "gu")} માટે દસ્તાવેજની વિગત દાખલ કરો.`
        : `Please enter document description for row ${i + 1}.`;
    }
    if (!dt) {
      return language === "gu"
        ? `ક્રમ ${formatEvidenceSerial(i + 1, "gu")} માટે દસ્તાવેજની તારીખ દાખલ કરો.`
        : `Please enter or pick document date for row ${i + 1}.`;
    }
  }
  return undefined;
}

export function resolveEvidenceAdvocateRole(
  advocateFor: unknown,
  language: "en" | "gu"
): string {
  const raw = String(advocateFor ?? "").trim();
  if (!raw) return "";
  const pair = EVIDENCE_ROLE_MAP[raw] || EVIDENCE_ROLE_MAP[raw.toLowerCase()];
  if (!pair) return "";
  return language === "gu" ? pair.gu : pair.en;
}

export function resolveEvidenceSignatureText(
  advocateFor: unknown,
  language: "en" | "gu"
): string {
  const role = resolveEvidenceAdvocateRole(advocateFor, language);
  if (!role) return "";
  return language === "gu" ? `${role}ની સહી.` : `${role}'s Signature.`;
}

export function resolveWithdrawPurshisSignatureText(
  advocateFor: unknown,
  language: "en" | "gu"
): string {
  const role = resolveEvidenceAdvocateRole(advocateFor, language);
  if (!role) return "";
  return language === "gu" ? `${role} ના એડવોકેટ.` : `Advocate for the ${role}.`;
}

export function resolveLocalizedPlaceFromMaster(
  rawTaluka: unknown,
  rawDistrict: unknown,
  talukas: Array<{ id?: string; en?: string; gu?: string; district_id?: string }>,
  districts: Array<{ id?: string; en?: string; gu?: string }>,
  language: "en" | "gu"
): string {
  const distStr = String(rawDistrict ?? "").trim();
  const talStr = String(rawTaluka ?? "").trim();

  const distObj = districts.find(
    (d) =>
      d.id === distStr ||
      d.gu === distStr ||
      d.en === distStr ||
      (distStr && d.en?.toLowerCase() === distStr.toLowerCase())
  );
  const talObj = talukas.find(
    (t) =>
      t.id === talStr ||
      t.gu === talStr ||
      t.en === talStr ||
      (talStr && t.en?.toLowerCase() === talStr.toLowerCase())
  );

  // Enforce district ownership if master data provides district_id
  const validTalObj =
    talObj && distObj && talObj.district_id && distObj.id && talObj.district_id !== distObj.id
      ? undefined
      : talObj;

  const distLabel = distObj
    ? (language === "gu" ? distObj.gu : distObj.en) || distStr
    : distStr;
  const talLabel = validTalObj
    ? (language === "gu" ? validTalObj.gu : validTalObj.en) || talStr
    : talObj
    ? ""
    : talStr;

  if (talLabel && distLabel) return `${talLabel}, ${distLabel}`;
  return distLabel || talLabel || "";
}
