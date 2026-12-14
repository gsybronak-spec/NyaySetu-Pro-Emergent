import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import {
  findTemplatePair,
  getActiveTemplatePairs,
  resolveTemplateId,
} from "../src/data/templateCatalogPairs";
import { SEED_PUBLISHED_TEMPLATES, SEED_TEMPLATE_ORDER } from "../src/services/catalogSeed";
import { searchTemplatePairs } from "../src/utils/templateSearch";
import {
  WITHDRAW_PURSHIS_TEMPLATE_ID,
  isWithdrawPurshisTemplate,
  resolveEvidenceAdvocateRole,
  resolveLocalizedPlaceFromMaster,
  resolveWithdrawPurshisSignatureText,
} from "../src/utils/documentaryEvidence";
import { resolveDropdownSelectionValue, CLEAR_DROPDOWN_OPTION_ID } from "../src/utils/dropdown";

export function runWithdrawPurshisTests() {
  console.log("=== EXECUTING WITHDRAWAL PURSHIS FRONTEND TESTS ===");

  // 1. Registration, bilingual resolution & seed presence
  const pair = findTemplatePair(WITHDRAW_PURSHIS_TEMPLATE_ID);
  assert.ok(pair, "withdraw_purshis must exist in TEMPLATE_LOGICAL_PAIRS");
  assert.strictEqual(pair.name_gu, "વિડ્રો પુરસીસ");
  assert.strictEqual(pair.name_en, "Withdrawal Purshis");
  assert.strictEqual(resolveTemplateId("withdraw_purshis", "gu"), "withdraw_purshis");
  assert.strictEqual(resolveTemplateId("withdraw_purshis", "en"), "withdraw_purshis");
  assert.ok(SEED_TEMPLATE_ORDER.includes("withdraw_purshis"), "SEED_TEMPLATE_ORDER must include withdraw_purshis");
  assert.ok(
    SEED_PUBLISHED_TEMPLATES.some((t: any) => t.id === "withdraw_purshis"),
    "SEED_PUBLISHED_TEMPLATES must include withdraw_purshis"
  );
  assert.strictEqual(isWithdrawPurshisTemplate("withdraw_purshis"), true);
  assert.strictEqual(isWithdrawPurshisTemplate("withdraw_purshis_gu"), true);

  // 2. Category availability (All, Civil, Criminal, General) & bilingual search
  const activePairs = getActiveTemplatePairs();
  for (const cat of ["All", "Civil", "Criminal", "General"]) {
    const res = searchTemplatePairs("", cat, undefined, activePairs);
    assert.ok(
      res.some((r) => r.pair.baseKey === "withdraw_purshis"),
      `Withdrawal Purshis must appear under category '${cat}'`
    );
  }
  assert.ok(
    searchTemplatePairs("વિડ્રો પુરસીસ", "Civil", undefined, activePairs).some(
      (r) => r.pair.baseKey === "withdraw_purshis"
    ),
    "Gujarati query under Civil must match withdraw_purshis"
  );
  assert.ok(
    searchTemplatePairs("Withdrawal Purshis", "Criminal", undefined, activePairs).some(
      (r) => r.pair.baseKey === "withdraw_purshis"
    ),
    "English query under Criminal must match withdraw_purshis"
  );
  console.log("PASS 1: Registration, Civil/Criminal/General categories, and bilingual search verified.");

  // 3. All 6 Advocate Side -> Role & Signature label mappings (GU & EN)
  const expectedSigCases: Array<[string, string, string, string, string]> = [
    ["complainant", "ફરિયાદી", "ફરિયાદી ના એડવોકેટ.", "Complainant", "Advocate for the Complainant."],
    ["applicant", "અરજદાર", "અરજદાર ના એડવોકેટ.", "Applicant", "Advocate for the Applicant."],
    ["plaintiff", "વાદી", "વાદી ના એડવોકેટ.", "Plaintiff", "Advocate for the Plaintiff."],
    ["accused", "આરોપી", "આરોપી ના એડવોકેટ.", "Accused", "Advocate for the Accused."],
    ["opponent", "સામાવાળા", "સામાવાળા ના એડવોકેટ.", "Opponent", "Advocate for the Opponent."],
    ["defendant", "પ્રતિવાદી", "પ્રતિવાદી ના એડવોકેટ.", "Defendant", "Advocate for the Defendant."],
  ];
  for (const [val, guRole, guSig, enRole, enSig] of expectedSigCases) {
    assert.strictEqual(resolveEvidenceAdvocateRole(val, "gu"), guRole);
    assert.strictEqual(resolveWithdrawPurshisSignatureText(val, "gu"), guSig);
    assert.strictEqual(resolveEvidenceAdvocateRole(val, "en"), enRole);
    assert.strictEqual(resolveWithdrawPurshisSignatureText(val, "en"), enSig);
  }
  // Global dropdown clear on advocate_for clears signature label
  assert.strictEqual(
    resolveWithdrawPurshisSignatureText(resolveDropdownSelectionValue(CLEAR_DROPDOWN_OPTION_ID), "gu"),
    ""
  );
  console.log("PASS 2: All 6 advocate role and signature label mappings verified.");

  // 4. Taluka-before-District ordering & optional Taluka
  const districts = [
    { id: "gandhinagar", en: "Gandhinagar", gu: "ગાંધીનગર" },
    { id: "ahmedabad", en: "Ahmedabad", gu: "અમદાવાદ" },
  ];
  const talukas = [
    { id: "kalol", district_id: "gandhinagar", en: "Kalol", gu: "કલોલ" },
  ];
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster("kalol", "gandhinagar", talukas, districts, "gu"),
    "કલોલ, ગાંધીનગર"
  );
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster("kalol", "gandhinagar", talukas, districts, "en"),
    "Kalol, Gandhinagar"
  );
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster("", "gandhinagar", talukas, districts, "en"),
    "Gandhinagar"
  );
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster("kalol", "ahmedabad", talukas, districts, "en"),
    "Ahmedabad"
  );
  console.log("PASS 3: Taluka-before-District & mismatch clear verified.");

  // 5. Form integration check in app/template/[id].tsx
  const screenSrc = fs.readFileSync(
    path.resolve(__dirname, "../app/template/[id].tsx"),
    "utf8"
  );
  assert.ok(screenSrc.includes("isWithdrawPurshis"), "[id].tsx must wire isWithdrawPurshis");
  assert.ok(screenSrc.includes("resolveWithdrawPurshisSignatureText"), "[id].tsx must compute Withdrawal Purshis advocate signature");
  assert.ok(screenSrc.includes("HybridDateInput"), "[id].tsx must use hybrid manual/calendar date input");
  console.log("PASS 4: Frontend form screen wiring verified.");
  console.log("=== ALL WITHDRAWAL PURSHIS FRONTEND TESTS PASSED ===");
}
