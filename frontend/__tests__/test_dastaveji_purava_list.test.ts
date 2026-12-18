import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import {
  TEMPLATE_LOGICAL_PAIRS,
  findTemplatePair,
  getActiveTemplatePairs,
  resolveTemplateId,
} from "../src/data/templateCatalogPairs";
import { SEED_PUBLISHED_TEMPLATES, SEED_TEMPLATE_ORDER } from "../src/services/catalogSeed";
import { searchTemplatePairs } from "../src/utils/templateSearch";
import {
  DASTAVEJI_PURAVA_LIST_TEMPLATE_ID,
  createEmptyEvidenceRow,
  formatEvidenceSerial,
  isDastavejiPuravaListTemplate,
  resolveEvidenceAdvocateRole,
  resolveEvidenceSignatureText,
  resolveLocalizedPlaceFromMaster,
  sanitizeEvidenceRows,
  validateEvidenceRows,
} from "../src/utils/documentaryEvidence";

export function runDastavejiPuravaListTests() {
  console.log("=== EXECUTING DASTAVEJI PURAVA LIST FRONTEND TESTS ===");

  // 1. Catalog & seed registration + bilingual resolution
  const pair = findTemplatePair(DASTAVEJI_PURAVA_LIST_TEMPLATE_ID);
  assert.ok(pair, "dastaveji_purava_list must exist in TEMPLATE_LOGICAL_PAIRS");
  assert.strictEqual(pair.name_gu, "દસ્તાવેજી પુરાવા લીસ્ટ");
  assert.strictEqual(pair.name_en, "List of Documentary Evidence");
  assert.strictEqual(resolveTemplateId("dastaveji_purava_list", "gu"), "dastaveji_purava_list");
  assert.strictEqual(resolveTemplateId("dastaveji_purava_list", "en"), "dastaveji_purava_list");
  assert.ok(SEED_TEMPLATE_ORDER.includes("dastaveji_purava_list"), "SEED_TEMPLATE_ORDER must include dastaveji_purava_list");
  assert.ok(
    SEED_PUBLISHED_TEMPLATES.some((t: any) => t.id === "dastaveji_purava_list"),
    "SEED_PUBLISHED_TEMPLATES must include dastaveji_purava_list"
  );
  assert.strictEqual(isDastavejiPuravaListTemplate("dastaveji_purava_list"), true);
  assert.strictEqual(isDastavejiPuravaListTemplate("dastaveji_purava_list_gu"), true);

  // 2. Category availability: appears under Civil, Criminal, General, and All
  const activePairs = getActiveTemplatePairs();
  for (const cat of ["All", "Civil", "Criminal", "General"]) {
    const res = searchTemplatePairs("", cat, undefined, activePairs);
    assert.ok(
      res.some((r) => r.pair.baseKey === "dastaveji_purava_list"),
      `Template must appear under category '${cat}'`
    );
  }
  assert.ok(
    searchTemplatePairs("દસ્તાવેજી પુરાવા", "Civil", undefined, activePairs).some(
      (r) => r.pair.baseKey === "dastaveji_purava_list"
    ),
    "Gujarati query under Civil must match"
  );
  assert.ok(
    searchTemplatePairs("List of Documentary Evidence", "Criminal", undefined, activePairs).some(
      (r) => r.pair.baseKey === "dastaveji_purava_list"
    ),
    "English query under Criminal must match"
  );
  console.log("PASS 1: Registered under Civil, Criminal, General, All with Gujarati/English search.");

  // 3. Dynamic row management & continuous serial numbering
  assert.deepStrictEqual(createEmptyEvidenceRow(), { description: "", date: "" });
  const fiveRows = [
    { description: "આધાર કાર્ડની નકલ", date: "01/01/2025" },
    { description: "બેંક સ્ટેટમેન્ટ", date: "2025-02-14" },
    { description: "વેચાણ કરાર", date: "20/03/2025" },
    { description: "કાયદેસરની નોટિસ", date: "05/04/2025" },
    { description: "રજિસ્ટર્ડ પોસ્ટ રસીદ", date: "10/04/2025" },
  ];
  assert.strictEqual(validateEvidenceRows(fiveRows, "gu"), undefined);
  assert.strictEqual(validateEvidenceRows(fiveRows, "en"), undefined);

  // Removing middle row (#3, index 2) keeps remaining 4 rows continuous 1..4 / ૧..૪
  const afterDelete = fiveRows.filter((_, idx) => idx !== 2);
  assert.strictEqual(afterDelete.length, 4);
  assert.deepStrictEqual(
    afterDelete.map((_, idx) => formatEvidenceSerial(idx + 1, "gu")),
    ["૧", "૨", "૩", "૪"]
  );
  assert.deepStrictEqual(
    afterDelete.map((_, idx) => formatEvidenceSerial(idx + 1, "en")),
    ["1", "2", "3", "4"]
  );

  // Large list (12 rows) validates cleanly
  const twelveRows = Array.from({ length: 12 }, (_, i) => ({
    description: `Very detailed documentary evidence item number ${i + 1} with annexure reference`,
    date: `0${(i % 9) + 1}/05/2025`,
  }));
  assert.strictEqual(validateEvidenceRows(twelveRows, "en"), undefined);
  assert.strictEqual(sanitizeEvidenceRows(twelveRows).length, 12);
  console.log("PASS 2: Dynamic 1..12 rows, continuous numbering after middle delete, and sanitization verified.");

  // 4. Validation rejects empty array, blank row, whitespace description, or missing date
  assert.ok(validateEvidenceRows([], "gu"), "Empty row list must be rejected in Gujarati");
  assert.ok(validateEvidenceRows([], "en"), "Empty row list must be rejected in English");
  assert.ok(validateEvidenceRows([{ description: "   ", date: "01/01/2025" }], "en"));
  assert.ok(validateEvidenceRows([{ description: "Agreement", date: "  " }], "gu"));
  assert.ok(validateEvidenceRows([{ description: "", date: "" }], "en"));
  console.log("PASS 3: Empty / whitespace / incomplete evidence rows strictly rejected in GU & EN.");

  // 5. Taluka-District logic (Taluka first, District second; optional Taluka; cross-district clear)
  const districts = [
    { id: "gandhinagar", en: "Gandhinagar", gu: "ગાંધીનગર" },
    { id: "ahmedabad", en: "Ahmedabad", gu: "અમદાવાદ" },
  ];
  const talukas = [
    { id: "kalol", district_id: "gandhinagar", en: "Kalol", gu: "કલોલ" },
    { id: "daskroi", district_id: "ahmedabad", en: "Daskroi", gu: "દસક્રોઈ" },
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
    resolveLocalizedPlaceFromMaster("", "gandhinagar", talukas, districts, "gu"),
    "ગાંધીનગર"
  );
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster("", "gandhinagar", talukas, districts, "en"),
    "Gandhinagar"
  );
  // Stale taluka belonging to Gandhinagar under Ahmedabad must be ignored
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster("kalol", "ahmedabad", talukas, districts, "en"),
    "Ahmedabad"
  );
  console.log("PASS 4: Taluka-first ordering & cross-district validation verified in GU & EN.");

  // 6. All 6 Advocate Side -> Signature role mappings (GU & EN)
  const expectedSigCases: Array<[string, string, string, string, string]> = [
    ["complainant", "ફરિયાદી", "ફરિયાદીની સહી.", "Complainant", "Complainant's Signature."],
    ["applicant", "અરજદાર", "અરજદારની સહી.", "Applicant", "Applicant's Signature."],
    ["plaintiff", "વાદી", "વાદીની સહી.", "Plaintiff", "Plaintiff's Signature."],
    ["accused", "આરોપી", "આરોપીની સહી.", "Accused", "Accused's Signature."],
    ["opponent", "સામાવાળા", "સામાવાળાની સહી.", "Opponent", "Opponent's Signature."],
    ["defendant", "પ્રતિવાદી", "પ્રતિવાદીની સહી.", "Defendant", "Defendant's Signature."],
  ];
  for (const [val, guRole, guSig, enRole, enSig] of expectedSigCases) {
    assert.strictEqual(resolveEvidenceAdvocateRole(val, "gu"), guRole);
    assert.strictEqual(resolveEvidenceSignatureText(val, "gu"), guSig);
    assert.strictEqual(resolveEvidenceAdvocateRole(val, "en"), enRole);
    assert.strictEqual(resolveEvidenceSignatureText(val, "en"), enSig);
  }
  console.log("PASS 5: All 6 Advocate Side choices map to exact signature labels in GU & EN.");

  // 7. Form integration wiring check in app/template/[id].tsx
  const screenSrc = fs.readFileSync(
    path.resolve(__dirname, "../app/template/[id].tsx"),
    "utf8"
  );
  assert.ok(screenSrc.includes("EvidenceRowsField"), "[id].tsx must wire EvidenceRowsField");
  assert.ok(screenSrc.includes("HybridDateInput"), "[id].tsx must wire HybridDateInput");
  assert.ok(screenSrc.includes("isDastavejiPurava"), "[id].tsx must handle dastaveji_purava_list");
  assert.ok(screenSrc.includes("resolveLocalizedPlaceFromMaster"), "[id].tsx must resolve Taluka-District place");
  console.log("PASS 6: Frontend form screen wiring verified.");
  console.log("=== ALL DASTAVEJI PURAVA LIST FRONTEND TESTS PASSED ===");
}
