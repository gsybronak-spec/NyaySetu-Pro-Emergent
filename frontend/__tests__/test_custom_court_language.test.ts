import assert from "assert";
import fs from "fs";
import path from "path";
import {
  applyCourtDocValues,
  getMissingCustomCourtField,
  isOtherCourtSelected,
  resolveCustomCourtLabel,
} from "../src/utils/customCourt";

const FRONTEND = path.resolve(__dirname, "..");

export function runCustomCourtLanguageTests() {
  console.log("=== EXECUTING CUSTOM COURT LANGUAGE-ONLY INPUT TESTS ===");

  // 1. English template + Other court -> requires ONLY custom_court_name_en (NOT gu)
  const enOtherEmpty = { court: "other", court_name: "other", court_source: "custom" };
  assert.strictEqual(isOtherCourtSelected(enOtherEmpty), true);
  assert.strictEqual(getMissingCustomCourtField(enOtherEmpty, "en"), "custom_court_name_en");

  const enOtherFilled = {
    court: "other",
    court_name: "other",
    court_source: "custom",
    custom_court_name_en: "Juvenile Justice Board",
    custom_court_name_gu: "",
  };
  assert.strictEqual(getMissingCustomCourtField(enOtherFilled, "en"), null);
  assert.strictEqual(resolveCustomCourtLabel(enOtherFilled, "en"), "Juvenile Justice Board");
  console.log("PASS 1: English template with Other court only requires & resolves English Court Name.");

  // 2. Gujarati template + Other court -> requires ONLY custom_court_name_gu (NOT en)
  assert.strictEqual(getMissingCustomCourtField(enOtherEmpty, "gu"), "custom_court_name_gu");
  const guOtherFilled = {
    court: "other",
    court_name: "other",
    court_source: "custom",
    custom_court_name_gu: "મહે. જુવેનાઇલ જસ્ટિસ બોર્ડ",
    custom_court_name_en: "",
  };
  assert.strictEqual(getMissingCustomCourtField(guOtherFilled, "gu"), null);
  assert.strictEqual(resolveCustomCourtLabel(guOtherFilled, "gu"), "મહે. જુવેનાઇલ જસ્ટિસ બોર્ડ");
  console.log("PASS 2: Gujarati template with Other court only requires & resolves Gujarati Court Name.");

  // 3. Catalog court -> no custom court missing
  assert.strictEqual(isOtherCourtSelected({ court: "chief_judicial_magistrate", court_source: "catalog" }), false);
  assert.strictEqual(getMissingCustomCourtField({ court: "chief_judicial_magistrate", court_source: "catalog" }, "en"), null);
  assert.strictEqual(getMissingCustomCourtField({ court: "chief_judicial_magistrate", court_source: "catalog" }, "gu"), null);
  console.log("PASS 3: Catalog court selection requires neither custom court field.");

  // 4. applyCourtDocValues resolves custom court strictly from passed argument (Preview & Download parity)
  const previewArgValues = {
    court: "other",
    court_name: "other",
    court_source: "custom",
    custom_court_name_en: "  XxxxxxxxxX  ",
    custom_court_name_gu: "",
  };
  const outFromStaleCaller = applyCourtDocValues({ ...previewArgValues }, previewArgValues, "en", []);
  assert.strictEqual(outFromStaleCaller.court, "XxxxxxxxxX");
  assert.strictEqual(outFromStaleCaller.court_name, "XxxxxxxxxX");
  assert.strictEqual(outFromStaleCaller.custom_court_name_en, "XxxxxxxxxX");
  assert.strictEqual(outFromStaleCaller.court_source, "custom");
  assert.strictEqual(outFromStaleCaller.court_id, null);

  const guPreviewArg = {
    court: "other",
    court_name: "other",
    court_source: "custom",
    custom_court_name_gu: "  મહે. જુવેનાઇલ જસ્ટિસ બોર્ડ  ",
    custom_court_name_en: "",
  };
  const outGu = applyCourtDocValues({ ...guPreviewArg }, guPreviewArg, "gu", []);
  assert.strictEqual(outGu.court, "મહે. જુવેનાઇલ જસ્ટિસ બોર્ડ");
  assert.strictEqual(outGu.court_name, "મહે. જુવેનાઇલ જસ્ટિસ બોર્ડ");

  // Catalog court localized cleanly using latest courts list
  const catalogOut = applyCourtDocValues(
    { court: "cjm", court_name: "cjm" },
    { court: "cjm", court_name: "cjm" },
    "en",
    [{ id: "cjm", en: "Chief Judicial Magistrate", gu: "ચીફ જ્યુડિશિયલ મેજિસ્ટ્રેટ" }]
  );
  assert.strictEqual(catalogOut.court, "Chief Judicial Magistrate");
  assert.strictEqual(catalogOut.court_name, "Chief Judicial Magistrate");
  assert.strictEqual(catalogOut.court_id, "cjm");
  assert.strictEqual(catalogOut.court_source, "catalog");
  console.log("PASS 4: applyCourtDocValues resolves EN/GU custom & catalog courts purely from arguments.");

  // 5. Source wiring check: template/[id].tsx renders custom court per active language & avoids closure staleness
  const tplSrc = fs.readFileSync(path.join(FRONTEND, "app/template/[id].tsx"), "utf8");
  assert.ok(tplSrc.includes("renderCustomCourtFields"), "template/[id].tsx must use shared renderCustomCourtFields");
  assert.ok(tplSrc.includes("getMissingCustomCourtField"), "template/[id].tsx must use getMissingCustomCourtField");
  assert.ok(tplSrc.includes("applyCourtDocValues"), "template/[id].tsx must use pure applyCourtDocValues helper");
  assert.ok(tplSrc.includes("applyCourtDocValues(out, v, activeLang, courtsRef.current)"), "toDocValues must never read closure values/language/courts");
  assert.ok(tplSrc.includes("toDocValuesRef.current"), "fetchPreviewPdf must invoke latest toDocValuesRef");
  assert.ok(tplSrc.includes("lastPreviewKeyRef"), "genPreview/fetchPreviewPdf must deduplicate identical preview payloads");
  assert.ok(tplSrc.includes('language === "gu" ? ('), "renderCustomCourtFields must branch on language");
  console.log("PASS 5: Source wiring verified in template/[id].tsx.");
}

if (typeof require !== "undefined" && require.main === module) {
  runCustomCourtLanguageTests();
}
