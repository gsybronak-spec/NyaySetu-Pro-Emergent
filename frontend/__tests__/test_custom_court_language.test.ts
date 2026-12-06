import assert from "assert";
import fs from "fs";
import path from "path";
import {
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

  // 4. Source wiring check: template/[id].tsx renders custom court strictly per active language
  const tplSrc = fs.readFileSync(path.join(FRONTEND, "app/template/[id].tsx"), "utf8");
  assert.ok(tplSrc.includes("renderCustomCourtFields"), "template/[id].tsx must use shared renderCustomCourtFields");
  assert.ok(tplSrc.includes("getMissingCustomCourtField"), "template/[id].tsx must use getMissingCustomCourtField");
  assert.ok(tplSrc.includes('language === "gu" ? ('), "renderCustomCourtFields must branch on language");
  console.log("PASS 4: Source wiring verified in template/[id].tsx.");
}

if (typeof require !== "undefined" && require.main === module) {
  runCustomCourtLanguageTests();
}
