import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import { TEMPLATE_LOGICAL_PAIRS, resolveTemplateId } from "../src/data/templateCatalogPairs";
import { SEED_PUBLISHED_TEMPLATES, SEED_TEMPLATE_ORDER } from "../src/services/catalogSeed";
import {
  isCertifiedUncertifiedCopyTemplate,
  parsePositiveCopyCount,
  resolveCertUncertDateTypeLabel,
  resolveCertUncertReasonText,
  resolveLocalizedPlaceFromMaster,
} from "../src/utils/documentaryEvidence";
import { searchTemplatePairs } from "../src/utils/templateSearch";

export function runCertifiedUncertifiedCopyTests() {
  console.log("=== EXECUTING CERTIFIED / UNCERTIFIED COPY APPLICATION TESTS ===");

  const pair = TEMPLATE_LOGICAL_PAIRS.find((p) => p.baseKey === "certified_uncertified_copy_application");
  assert.ok(pair, "certified_uncertified_copy_application must exist in TEMPLATE_LOGICAL_PAIRS");
  assert.strictEqual(pair.name_gu, "પ્રમાણિત / અપ્રમાણિત નકલ મેળવવા બાબત");
  assert.strictEqual(pair.name_en, "Application for Obtaining Certified / Uncertified Copy");
  assert.strictEqual(resolveTemplateId("certified_uncertified_copy_application", "gu"), "certified_uncertified_copy_application");
  assert.ok(SEED_TEMPLATE_ORDER.includes("certified_uncertified_copy_application"));
  assert.ok(SEED_PUBLISHED_TEMPLATES.some((t: any) => t.id === "certified_uncertified_copy_application"));
  assert.strictEqual(isCertifiedUncertifiedCopyTemplate("certified_uncertified_copy_application"), true);
  assert.strictEqual(isCertifiedUncertifiedCopyTemplate("certified_copy_application"), false);

  // Existing certified_copy_application remains unchanged
  const oldPair = TEMPLATE_LOGICAL_PAIRS.find((p) => p.baseKey === "certified_copy_application");
  assert.strictEqual(oldPair?.name_gu, "પ્રમાણિત નકલ મેળવવા બાબત");

  // Search matching
  assert.ok(
    searchTemplatePairs("અપ્રમાણિત નકલ", "All", undefined, TEMPLATE_LOGICAL_PAIRS).some(
      (r) => r.pair.baseKey === "certified_uncertified_copy_application"
    )
  );
  assert.ok(
    searchTemplatePairs("certified uncertified report", "All", undefined, TEMPLATE_LOGICAL_PAIRS).some(
      (r) => r.pair.baseKey === "certified_uncertified_copy_application"
    )
  );

  // Helpers: date type, reason incl. custom, positive copy count (ASCII + Gujarati digits)
  assert.strictEqual(resolveCertUncertDateTypeLabel("muddat_date", "gu"), "મુદ્દત તારીખ");
  assert.strictEqual(resolveCertUncertDateTypeLabel("judgment_date", "gu"), "ફેંસલ તારીખ");
  assert.strictEqual(resolveCertUncertReasonText("study", "", "gu"), "અભ્યાસ");
  assert.strictEqual(resolveCertUncertReasonText("other", "ખાસ કારણ", "gu"), "ખાસ કારણ");
  assert.strictEqual(parsePositiveCopyCount(""), null);
  assert.strictEqual(parsePositiveCopyCount("0"), null);
  assert.strictEqual(parsePositiveCopyCount("-3"), null);
  assert.strictEqual(parsePositiveCopyCount("abc"), null);
  assert.strictEqual(parsePositiveCopyCount("2"), 2);
  assert.strictEqual(parsePositiveCopyCount("૨"), 2);

  // District-only place vs Taluka, District
  const districts = [{ id: "gandhinagar", en: "Gandhinagar", gu: "ગાંધીનગર" }];
  const talukas = [{ id: "kalol", district_id: "gandhinagar", en: "Kalol", gu: "કલોલ" }];
  assert.strictEqual(resolveLocalizedPlaceFromMaster("kalol", "gandhinagar", talukas, districts, "gu"), "કલોલ, ગાંધીનગર");
  assert.strictEqual(resolveLocalizedPlaceFromMaster("", "gandhinagar", talukas, districts, "gu"), "ગાંધીનગર");

  // Form wiring
  const tplSrc = fs.readFileSync(path.resolve(__dirname, "../app/template/[id].tsx"), "utf8");
  assert.ok(tplSrc.includes("isCertUncertCopy"));
  assert.ok(tplSrc.includes("field-copy_reason_custom"));
  assert.ok(tplSrc.includes("parsePositiveCopyCount(values.number_of_copies)"));

  console.log("=== ALL CERTIFIED / UNCERTIFIED COPY APPLICATION TESTS PASSED ===");
}
