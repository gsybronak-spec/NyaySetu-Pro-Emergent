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
export const SOGANDNAMU_NAKAL_MATE_TEMPLATE_ID = "sogandnamu_nakal_mate";
export const CERTIFIED_UNCERTIFIED_COPY_TEMPLATE_ID = "certified_uncertified_copy_application";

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

export function isSogandnamuNakalMateTemplate(templateId?: string | null): boolean {
  if (!templateId) return false;
  const clean = String(templateId).trim().replace(/_(gu|en)$/, "");
  return (
    clean === SOGANDNAMU_NAKAL_MATE_TEMPLATE_ID ||
    clean === "affidavit_copy_application" ||
    clean === "affidavit_for_copy" ||
    clean === "affidavit_certified_uncertified_copy"
  );
}

const COPY_TYPE_LABEL_MAP: Record<string, RolePair> = {
  certified: { gu: "પ્રમાણિત", en: "Certified" },
  "પ્રમાણિત": { gu: "પ્રમાણિત", en: "Certified" },
  uncertified: { gu: "અપ્રમાણિત", en: "Uncertified" },
  "અપ્રમાણિત": { gu: "અપ્રમાણિત", en: "Uncertified" },
};

const COPY_PURPOSE_LABEL_MAP: Record<string, RolePair> = {
  study: { gu: "અભ્યાસ અર્થે", en: "for study purposes" },
  "અભ્યાસ અર્થે": { gu: "અભ્યાસ અર્થે", en: "for study purposes" },
  "for study purposes": { gu: "અભ્યાસ અર્થે", en: "for study purposes" },
  judicial_proceedings: { gu: "ન્યાયિક કાર્યવાહી અર્થે", en: "for judicial proceedings" },
  "ન્યાયિક કાર્યવાહી અર્થે": { gu: "ન્યાયિક કાર્યવાહી અર્થે", en: "for judicial proceedings" },
  "for judicial proceedings": { gu: "ન્યાયિક કાર્યવાહી અર્થે", en: "for judicial proceedings" },
  appeal_submission: { gu: "અપીલના કામે રજૂ કરવા સારું", en: "for submission in appeal proceedings" },
  "અપીલના કામે રજૂ કરવા સારું": { gu: "અપીલના કામે રજૂ કરવા સારું", en: "for submission in appeal proceedings" },
  "for submission in appeal proceedings": { gu: "અપીલના કામે રજૂ કરવા સારું", en: "for submission in appeal proceedings" },
  study_and_appeal: { gu: "અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", en: "for study as well as filing an appeal" },
  "અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું": { gu: "અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", en: "for study as well as filing an appeal" },
  "for study as well as filing an appeal": { gu: "અભ્યાસ તેમજ અપીલ દાખલ કરવા સારું", en: "for study as well as filing an appeal" },
};

export function resolveCopyTypeLabel(copyType: unknown, language: "en" | "gu"): string {
  const raw = String(copyType ?? "").trim();
  if (!raw) return "";
  const pair = COPY_TYPE_LABEL_MAP[raw] || COPY_TYPE_LABEL_MAP[raw.toLowerCase()];
  if (!pair) return raw;
  return language === "gu" ? pair.gu : pair.en;
}

export function resolveCopyPurposeText(
  purpose: unknown,
  customPurpose: unknown,
  language: "en" | "gu"
): string {
  const raw = String(purpose ?? "").trim();
  if (!raw) return "";
  const low = raw.toLowerCase();
  if (low === "other" || raw === "અન્ય") {
    const custom = String(customPurpose ?? "").trim();
    if (!custom) return "";
    if (language === "gu") return custom;
    const lowC = custom.toLowerCase();
    if (lowC.startsWith("for ") || lowC.startsWith("to ")) {
      return custom[0].toLowerCase() + custom.slice(1);
    }
    return `for the purpose of ${custom}`;
  }
  const pair = COPY_PURPOSE_LABEL_MAP[raw] || COPY_PURPOSE_LABEL_MAP[low];
  if (!pair) return raw;
  return language === "gu" ? pair.gu : pair.en;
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

export function isCertifiedUncertifiedCopyTemplate(templateId?: string | null): boolean {
  if (!templateId) return false;
  const clean = String(templateId).trim().replace(/_(gu|en)$/, "");
  return clean === CERTIFIED_UNCERTIFIED_COPY_TEMPLATE_ID;
}

const CERT_UNCERT_DATE_TYPE_MAP: Record<string, { gu: string; en: string }> = {
  muddat_date: { gu: "મુદ્દત તારીખ", en: "Adjournment Date" },
  adjournment_date: { gu: "મુદ્દત તારીખ", en: "Adjournment Date" },
  "મુદ્દત તારીખ": { gu: "મુદ્દત તારીખ", en: "Adjournment Date" },
  judgment_date: { gu: "ફેંસલ તારીખ", en: "Judgment Date" },
  decision_date: { gu: "ફેંસલ તારીખ", en: "Judgment Date" },
  "ફેંસલ તારીખ": { gu: "ફેંસલ તારીખ", en: "Judgment Date" },
};

const CERT_UNCERT_REASON_MAP: Record<string, { gu: string; en: string }> = {
  study: { gu: "અભ્યાસ", en: "study" },
  "અભ્યાસ": { gu: "અભ્યાસ", en: "study" },
  judicial_proceedings: { gu: "ન્યાયિક કાર્યવાહી", en: "judicial proceedings" },
  "ન્યાયિક કાર્યવાહી": { gu: "ન્યાયિક કાર્યવાહી", en: "judicial proceedings" },
  appeal_submission: { gu: "અપીલના કામે રજૂ કરવા", en: "submission in appeal proceedings" },
  "અપીલના કામે રજૂ કરવા": { gu: "અપીલના કામે રજૂ કરવા", en: "submission in appeal proceedings" },
};

export function resolveCertUncertDateTypeLabel(rawType: unknown, language: "en" | "gu"): string {
  const s = String(rawType ?? "").trim();
  const entry = CERT_UNCERT_DATE_TYPE_MAP[s] || CERT_UNCERT_DATE_TYPE_MAP[s.toLowerCase()];
  if (entry) return language === "gu" ? entry.gu : entry.en;
  return s;
}

export function resolveCertUncertReasonText(
  rawReason: unknown,
  customReason: unknown,
  language: "en" | "gu"
): string {
  const r = String(rawReason ?? "").trim();
  if (r.toLowerCase() === "other" || r === "અન્ય") {
    return String(customReason ?? "").trim();
  }
  const entry = CERT_UNCERT_REASON_MAP[r] || CERT_UNCERT_REASON_MAP[r.toLowerCase()];
  if (entry) return language === "gu" ? entry.gu : entry.en;
  return r;
}

export function parsePositiveCopyCount(rawVal: unknown): number | null {
  const s = String(rawVal ?? "").trim();
  if (!s) return null;
  let ascii = "";
  for (const ch of s) {
    const idx = GUJARATI_DIGITS.indexOf(ch);
    ascii += idx >= 0 ? String(idx) : ch;
  }
  if (!/^\d+$/.test(ascii)) return null;
  const n = Number(ascii);
  return Number.isFinite(n) && n > 0 ? n : null;
}
