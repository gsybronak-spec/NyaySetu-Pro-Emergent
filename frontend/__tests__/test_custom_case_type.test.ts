import assert from "assert";
import fs from "fs";
import path from "path";
import {
  applyCaseTypeDocValues,
  getCustomCaseTypeFieldMeta,
  getCustomCaseTypeValidationMessage,
  getMissingCustomCaseTypeField,
  isOtherCaseTypeSelected,
  normalizeRestoredCaseTypeValues,
  resolveCustomCaseTypeLabel,
  sanitizeCaseTypeFormValuesForSave,
} from "../src/utils/customCaseType";

const FRONTEND = path.resolve(__dirname, "..");

export function runCustomCaseTypeTests() {
  console.log("=== EXECUTING CUSTOM CASE TYPE TESTS ===");

  // 1. Selecting Other displays custom input; predefined Case Type hides it
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "other" }), true);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "Other" }), true);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "અન્ય" }), true);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "Other (અન્ય)" }), true);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "civil_suit" }), false);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "other_civil" }), false);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: "other_criminal" }), false);
  assert.strictEqual(isOtherCaseTypeSelected({ case_type: null }), false);
  console.log("PASS 1 & 2: Other selection shows custom input; predefined selections (incl. other_civil/other_criminal) hide it.");

  // 3. Empty & 4. Whitespace-only values are rejected
  assert.strictEqual(getMissingCustomCaseTypeField({ case_type: "other" }), "case_type_custom");
  assert.strictEqual(getMissingCustomCaseTypeField({ case_type: "other", case_type_custom: "" }), "case_type_custom");
  assert.strictEqual(getMissingCustomCaseTypeField({ case_type: "other", case_type_custom: "   \t\n " }), "case_type_custom");
  // Predefined type does NOT require custom field
  assert.strictEqual(getMissingCustomCaseTypeField({ case_type: "civil_suit", case_type_custom: "" }), null);
  console.log("PASS 3 & 4: Empty and whitespace-only custom case type values rejected.");

  // 5. Valid custom Case Type accepted & trimmed
  const validEn = { case_type: "other", case_type_custom: "  Motor Accident Claim Petition  " };
  assert.strictEqual(getMissingCustomCaseTypeField(validEn), null);
  assert.strictEqual(resolveCustomCaseTypeLabel(validEn), "Motor Accident Claim Petition");
  const docOut = applyCaseTypeDocValues({ ...validEn }, validEn);
  assert.strictEqual(docOut.case_type, "Motor Accident Claim Petition");
  assert.strictEqual(docOut.case_type_id, "other");
  assert.strictEqual(docOut.case_type_custom, "Motor Accident Claim Petition");
  console.log("PASS 5: Valid custom case type accepted, trimmed, and resolved cleanly in payload.");

  // 6 & 7. English & Gujarati UI labels, placeholders, and validation messages
  const enMeta = getCustomCaseTypeFieldMeta("en");
  assert.strictEqual(enMeta.label, "Specify Case Type *");
  assert.strictEqual(enMeta.placeholder, "Enter case type");
  assert.strictEqual(getCustomCaseTypeValidationMessage("en"), "Please specify the custom case type.");

  const guMeta = getCustomCaseTypeFieldMeta("gu");
  assert.strictEqual(guMeta.label, "કેસનો પ્રકાર લખો *");
  assert.strictEqual(guMeta.placeholder, "કેસનો પ્રકાર લખો");
  assert.strictEqual(getCustomCaseTypeValidationMessage("gu"), "કૃપા કરીને કેસનો પ્રકાર લખો.");
  console.log("PASS 6 & 7: English and Gujarati labels, placeholders, and validation messages verified.");

  // 8. Switching between Other -> Predefined -> Other
  const sessionState: Record<string, any> = {
    case_type: "other",
    case_type_id: "other",
    case_type_custom: "Arbitration Petition",
  };
  // User switches to predefined civil_suit (UI keeps session custom value in state, but payload strips it)
  sessionState.case_type = "civil_suit";
  sessionState.case_type_id = "civil_suit";
  assert.strictEqual(isOtherCaseTypeSelected(sessionState), false);
  const predefinedDoc = applyCaseTypeDocValues({ ...sessionState }, sessionState);
  assert.strictEqual(predefinedDoc.case_type, "civil_suit");
  assert.strictEqual(predefinedDoc.case_type_custom, undefined);
  const savedPredefined = sanitizeCaseTypeFormValuesForSave(sessionState);
  assert.strictEqual(savedPredefined.case_type_custom, undefined);

  // User switches back to Other within same form session -> previous custom value preserved
  sessionState.case_type = "other";
  sessionState.case_type_id = "other";
  assert.strictEqual(isOtherCaseTypeSelected(sessionState), true);
  assert.strictEqual(sessionState.case_type_custom, "Arbitration Petition");
  console.log("PASS 8: Switching between Other and predefined types prevents stale submission while preserving session value when returning to Other.");

  // 12 & 13. Vault save & restore normalization
  const vaultSaved = sanitizeCaseTypeFormValuesForSave({
    case_type: "other",
    case_type_custom: "  Consumer Complaint  ",
  });
  assert.strictEqual(vaultSaved.case_type, "other");
  assert.strictEqual(vaultSaved.case_type_id, "other");
  assert.strictEqual(vaultSaved.case_type_custom, "Consumer Complaint");

  const restoredFromFormValues = normalizeRestoredCaseTypeValues(vaultSaved);
  assert.strictEqual(isOtherCaseTypeSelected(restoredFromFormValues), true);
  assert.strictEqual(restoredFromFormValues.case_type, "other");
  assert.strictEqual(restoredFromFormValues.case_type_custom, "Consumer Complaint");

  // Also test restoring if only doc.values was present
  const restoredFromDocValues = normalizeRestoredCaseTypeValues({
    case_type: "Consumer Complaint",
    case_type_id: "other",
    case_type_custom: "Consumer Complaint",
  });
  assert.strictEqual(isOtherCaseTypeSelected(restoredFromDocValues), true);
  assert.strictEqual(restoredFromDocValues.case_type, "other");
  assert.strictEqual(restoredFromDocValues.case_type_custom, "Consumer Complaint");
  console.log("PASS 12 & 13: Vault save and restore normalization verified.");

  // Source wiring checks in app/template/[id].tsx
  const tplSrc = fs.readFileSync(path.join(FRONTEND, "app/template/[id].tsx"), "utf8");
  assert.ok(tplSrc.includes("renderCustomCaseTypeField"), "template/[id].tsx must define renderCustomCaseTypeField");
  assert.ok(tplSrc.includes('testID="field-case_type_custom"'), "template/[id].tsx must render field-case_type_custom");
  assert.ok(tplSrc.includes("isOtherCaseTypeSelected"), "template/[id].tsx must use isOtherCaseTypeSelected");
  assert.ok(tplSrc.includes("getMissingCustomCaseTypeField"), "template/[id].tsx must validate custom case type");
  assert.ok(tplSrc.includes("applyCaseTypeDocValues"), "template/[id].tsx must apply custom case type in toDocValues");
  assert.ok(tplSrc.includes("sanitizeCaseTypeFormValuesForSave"), "template/[id].tsx must sanitize form_values for save");
  assert.ok(tplSrc.includes("normalizeRestoredCaseTypeValues"), "template/[id].tsx must normalize restored Vault values");
  // Ensure 03caa49 Custom Court language fix remains intact
  assert.ok(tplSrc.includes("renderCustomCourtFields"), "Existing Custom Court language fix must remain intact");
  assert.ok(tplSrc.includes("getMissingCustomCourtField"), "Existing Custom Court validation must remain intact");
  console.log("PASS: Source wiring & preservation of Custom Court fix verified.");
}

if (typeof require !== "undefined" && require.main === module) {
  runCustomCaseTypeTests();
}
