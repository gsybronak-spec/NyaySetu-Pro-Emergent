import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { getActiveTemplatePairs, resolveTemplateId } from "../src/data/templateCatalogPairs";
import { SEED_PUBLISHED_TEMPLATES, SEED_TEMPLATE_ORDER } from "../src/services/catalogSeed";
import { searchTemplatePairs } from "../src/utils/templateSearch";
import {
  isSogandnamuNakalMateTemplate,
  resolveCopyPurposeText,
  resolveCopyTypeLabel,
  resolveLocalizedPlaceFromMaster,
} from "../src/utils/documentaryEvidence";
import { CLEAR_DROPDOWN_OPTION_ID, resolveDropdownSelectionValue } from "../src/utils/dropdown";

export function runSogandnamuNakalMateTests() {
  console.log("=== EXECUTING AFFIDAVIT FOR COPY (sogandnamu_nakal_mate) FRONTEND TESTS ===");

  // 1. Registration & non-duplication
  assert.strictEqual(resolveTemplateId("sogandnamu_nakal_mate", "gu"), "sogandnamu_nakal_mate");
  assert.strictEqual(resolveTemplateId("sogandnamu_nakal_mate", "en"), "sogandnamu_nakal_mate");
  assert.ok(SEED_TEMPLATE_ORDER.includes("sogandnamu_nakal_mate"), "SEED_TEMPLATE_ORDER must include sogandnamu_nakal_mate");
  assert.ok(
    SEED_PUBLISHED_TEMPLATES.some((t: any) => t.id === "sogandnamu_nakal_mate"),
    "SEED_PUBLISHED_TEMPLATES must include sogandnamu_nakal_mate"
  );
  assert.strictEqual(isSogandnamuNakalMateTemplate("sogandnamu_nakal_mate"), true);
  assert.strictEqual(isSogandnamuNakalMateTemplate("affidavit_copy_application"), true);
  assert.strictEqual(isSogandnamuNakalMateTemplate("affidavit"), false);
  assert.strictEqual(isSogandnamuNakalMateTemplate("certified_copy_application"), false);

  // 2. Category availability & bilingual search
  const activePairs = getActiveTemplatePairs();
  for (const cat of ["All", "Civil", "Criminal", "General"]) {
    const res = searchTemplatePairs("", cat, undefined, activePairs);
    assert.ok(
      res.some((r) => r.pair.baseKey === "sogandnamu_nakal_mate"),
      `sogandnamu_nakal_mate must appear under category '${cat}'`
    );
  }
  assert.ok(
    searchTemplatePairs("સોગંદનામું", "Civil", undefined, activePairs).some(
      (r) => r.pair.baseKey === "sogandnamu_nakal_mate"
    ),
    "Gujarati query under Civil must match sogandnamu_nakal_mate"
  );
  assert.ok(
    searchTemplatePairs("Affidavit for Obtaining Certified", "Criminal", undefined, activePairs).some(
      (r) => r.pair.baseKey === "sogandnamu_nakal_mate"
    ),
    "English query under Criminal must match sogandnamu_nakal_mate"
  );

  // 3. Copy type & Purpose mapping + global dropdown clear
  assert.strictEqual(resolveCopyTypeLabel("certified", "gu"), "પ્રમાણિત");
  assert.strictEqual(resolveCopyTypeLabel("uncertified", "gu"), "અપ્રમાણિત");
  assert.strictEqual(resolveCopyTypeLabel("certified", "en"), "Certified");
  assert.strictEqual(resolveCopyTypeLabel("uncertified", "en"), "Uncertified");

  assert.strictEqual(resolveCopyPurposeText("study", "", "gu"), "અભ્યાસ અર્થે");
  assert.strictEqual(resolveCopyPurposeText("judicial_proceedings", "", "en"), "for judicial proceedings");
  assert.strictEqual(resolveCopyPurposeText("appeal_submission", "", "gu"), "અપીલના કામે રજૂ કરવા સારું");
  assert.strictEqual(resolveCopyPurposeText("study_and_appeal", "", "en"), "for study as well as filing an appeal");
  assert.strictEqual(resolveCopyPurposeText("other", "Bank KYC", "en"), "for the purpose of Bank KYC");
  assert.strictEqual(resolveCopyPurposeText("other", "For bank loan", "en"), "for bank loan");
  assert.strictEqual(
    resolveCopyPurposeText(resolveDropdownSelectionValue(CLEAR_DROPDOWN_OPTION_ID), "", "gu"),
    ""
  );

  // 4. Taluka-before-District ordering
  const districts = [{ id: "gandhinagar", en: "Gandhinagar", gu: "ગાંધીનગર" }];
  const talukas = [{ id: "kalol", district_id: "gandhinagar", en: "Kalol", gu: "કલોલ" }];
  assert.strictEqual(resolveLocalizedPlaceFromMaster("kalol", "gandhinagar", talukas, districts, "gu"), "કલોલ, ગાંધીનગર");
  assert.strictEqual(resolveLocalizedPlaceFromMaster("kalol", "gandhinagar", talukas, districts, "en"), "Kalol, Gandhinagar");
  assert.strictEqual(resolveLocalizedPlaceFromMaster("", "gandhinagar", talukas, districts, "en"), "Gandhinagar");

  // 5. Screen wiring verification
  const screenSrc = fs.readFileSync(path.resolve(__dirname, "../app/template/[id].tsx"), "utf8");
  assert.ok(screenSrc.includes("isCopyAffidavit"), "[id].tsx must wire isCopyAffidavit");
  assert.ok(screenSrc.includes("field-copy_purpose_custom"), "[id].tsx must support Other custom copy purpose input");
  assert.ok(screenSrc.includes("field-deponent_signature_name"), "[id].tsx must auto-fill read-only Deponent Name");
  assert.ok(screenSrc.includes('"Respondent"'), "[id].tsx must show Respondent for Party 2 in English");
  console.log("=== ALL AFFIDAVIT FOR COPY FRONTEND TESTS PASSED ===");
}
