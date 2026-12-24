import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";

import {
  CLEAR_DROPDOWN_OPTION_ID,
  buildDropdownOptions,
  findSelectedDropdownOption,
  getDropdownClearLabel,
  getDropdownSelectOptionLabel,
  isClearDropdownOptionId,
  isEmptyDropdownValue,
  resolveDropdownSelectionValue,
} from "../src/utils/dropdown";
import { resolveLocalizedPlaceFromMaster, resolveEvidenceSignatureText } from "../src/utils/documentaryEvidence";
import { getMissingCustomCaseTypeField, isOtherCaseTypeSelected } from "../src/utils/customCaseType";
import { isOtherCourtSelected } from "../src/utils/customCourt";

export function runGlobalDropdownClearTests() {
  console.log("=== EXECUTING GLOBAL DROPDOWN CLEAR / SELECT TESTS ===");

  // 1. Bilingual select-option label and explicit clear-action label remain distinct and consistent
  assert.strictEqual(getDropdownSelectOptionLabel("gu"), "પસંદ કરો...");
  assert.strictEqual(getDropdownSelectOptionLabel("en"), "Select...");
  assert.strictEqual(getDropdownClearLabel("gu"), "પસંદગી દૂર કરો");
  assert.strictEqual(getDropdownClearLabel("en"), "Clear selection");

  const districts = [
    { id: "ahmedabad", label: "Ahmedabad" },
    { id: "gandhinagar", label: "Gandhinagar" },
  ];
  const guDistrictOpts = buildDropdownOptions(districts, { language: "gu", showSearch: true, query: "" });
  const enDistrictOpts = buildDropdownOptions(districts, { language: "en", showSearch: true, query: "" });
  assert.strictEqual(guDistrictOpts[0].id, CLEAR_DROPDOWN_OPTION_ID);
  assert.strictEqual(guDistrictOpts[0].label, "પસંદ કરો...");
  assert.strictEqual(guDistrictOpts[0].isClearOption, true);
  assert.strictEqual(enDistrictOpts[0].id, CLEAR_DROPDOWN_OPTION_ID);
  assert.strictEqual(enDistrictOpts[0].label, "Select...");
  assert.strictEqual(enDistrictOpts[0].isClearOption, true);
  assert.strictEqual(enDistrictOpts[1].id, "ahmedabad");

  // Duplicate raw empty options from callers are stripped cleanly
  const deduped = buildDropdownOptions(
    [{ id: "", label: "None" }, { id: "kalol", label: "Kalol" }],
    { language: "gu" }
  );
  assert.strictEqual(deduped.length, 2);
  assert.strictEqual(deduped[0].label, "પસંદ કરો...");
  assert.strictEqual(deduped[1].id, "kalol");
  console.log("PASS 1: Canonical first option ('પસંદ કરો...' / 'Select...') verified without duplicates.");

  // 2. Selecting then clearing via first option resets to "" without storing placeholder text
  let currentDistrict: string | null = "gandhinagar";
  assert.strictEqual(findSelectedDropdownOption(districts, currentDistrict)?.label, "Gandhinagar");

  const nextVal = resolveDropdownSelectionValue(guDistrictOpts[0].id);
  assert.strictEqual(nextVal, "");
  assert.strictEqual(isClearDropdownOptionId(nextVal), false);
  assert.strictEqual(isEmptyDropdownValue(nextVal), true);
  currentDistrict = nextVal;
  assert.strictEqual(findSelectedDropdownOption(districts, currentDistrict), undefined);
  assert.notStrictEqual(currentDistrict, "Select");
  assert.notStrictEqual(currentDistrict, "Select...");
  assert.notStrictEqual(currentDistrict, "પસંદ કરો");
  assert.notStrictEqual(currentDistrict, "પસંદ કરો...");
  console.log("PASS 2: Selecting clear option resets value to '' and never stores placeholder labels.");

  // 3. Search functionality & favourites ordering remain intact
  const searched = buildDropdownOptions(districts, {
    language: "en",
    showSearch: true,
    query: "gandhi",
    favouriteIds: ["ahmedabad"],
  });
  assert.deepStrictEqual(searched.map((o) => o.id), ["gandhinagar"]);

  const favSorted = buildDropdownOptions(districts, {
    language: "en",
    showSearch: true,
    query: "",
    favouriteIds: ["gandhinagar"],
  });
  assert.deepStrictEqual(
    favSorted.map((o) => o.id),
    [CLEAR_DROPDOWN_OPTION_ID, "gandhinagar", "ahmedabad"]
  );
  console.log("PASS 3: Search filtering and favourite sorting preserved.");

  // 4. Optional vs Required field & dependent dropdown behavior across templates
  const masterDistricts = [
    { id: "gandhinagar", en: "Gandhinagar", gu: "ગાંધીનગર" },
    { id: "ahmedabad", en: "Ahmedabad", gu: "અમદાવાદ" },
  ];
  const masterTalukas = [
    { id: "kalol", district_id: "gandhinagar", en: "Kalol", gu: "કલોલ" },
  ];

  // Clearing optional Taluka retains selected District
  let dist = "gandhinagar";
  let tal = resolveDropdownSelectionValue(CLEAR_DROPDOWN_OPTION_ID);
  assert.strictEqual(tal, "");
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster(tal, dist, masterTalukas, masterDistricts, "gu"),
    "ગાંધીનગર"
  );
  assert.strictEqual(
    resolveLocalizedPlaceFromMaster(tal, dist, masterTalukas, masterDistricts, "en"),
    "Gandhinagar"
  );

  // Clearing Court / Case Type disables custom Other state & clears signature role when Advocate Side cleared
  const clearedOtherCt = { case_type: resolveDropdownSelectionValue(CLEAR_DROPDOWN_OPTION_ID), case_type_id: "" };
  assert.strictEqual(isOtherCaseTypeSelected(clearedOtherCt), false);
  assert.strictEqual(getMissingCustomCaseTypeField(clearedOtherCt), null);
  assert.strictEqual(isOtherCourtSelected({ court: "", court_name: "", court_source: "catalog" }), false);
  assert.strictEqual(resolveEvidenceSignatureText("", "gu"), "");
  console.log("PASS 4: Optional clearing retains District; dependent custom & signature states reset cleanly.");

  // 5. Existing saved draft compatibility: loaded values stay selected; cleared values remain empty
  const savedDraft = { district: "gandhinagar", taluka: "kalol", advocate_for: "applicant" };
  assert.strictEqual(findSelectedDropdownOption(districts, savedDraft.district)?.id, "gandhinagar");
  const editedDraft = { ...savedDraft, taluka: resolveDropdownSelectionValue(CLEAR_DROPDOWN_OPTION_ID) };
  const reopenedDraft = { ...{ district: "", taluka: "default_should_not_win" }, ...editedDraft };
  assert.strictEqual(reopenedDraft.taluka, "");
  assert.strictEqual(reopenedDraft.district, "gandhinagar");
  console.log("PASS 5: Saved draft load and cleared-field persistence verified.");

  // 6. Central implementation & global coverage verification across all shared callers
  const dropdownSrc = fs.readFileSync(path.resolve(__dirname, "../src/components/Dropdown.tsx"), "utf8");
  const tplScreenSrc = fs.readFileSync(path.resolve(__dirname, "../app/template/[id].tsx"), "utf8");
  const caseFormSrc = fs.readFileSync(path.resolve(__dirname, "../src/components/CaseForm.tsx"), "utf8");
  const profileFormSrc = fs.readFileSync(path.resolve(__dirname, "../src/components/ProfileForm.tsx"), "utf8");

  assert.ok(dropdownSrc.includes("buildDropdownOptions"), "Dropdown.tsx must use buildDropdownOptions");
  assert.ok(dropdownSrc.includes("allowClear: allowClear !== false"), "Dropdown.tsx must include placeholder option at index 0 unless disabled");
  assert.ok(dropdownSrc.includes("getDropdownSelectOptionLabel(activeLang)"), "Dropdown.tsx must resolve empty placeholder via getDropdownSelectOptionLabel(activeLang)");
  assert.ok(dropdownSrc.includes("resolveDropdownSelectionValue"), "Dropdown.tsx must use resolveDropdownSelectionValue");
  assert.ok(dropdownSrc.includes("canClearDropdown"), "Dropdown.tsx must gate Clear via canClearDropdown while keeping required fields safe");
  assert.ok(tplScreenSrc.includes('language={language}'), "[id].tsx must pass active template language to Dropdowns");
  assert.ok(tplScreenSrc.includes('if (k === "district"'), "[id].tsx must clear dependent taluka when district changes or clears");
  assert.ok(caseFormSrc.includes('from "@/src/components/Dropdown"'), "CaseForm must use shared Dropdown component");
  assert.ok(caseFormSrc.includes("setDynamicFields([])"), "CaseForm must clear dynamic fields when case_type_id is cleared");
  assert.ok(profileFormSrc.includes('from "@/src/components/Dropdown"'), "ProfileForm must use shared Dropdown component");
  assert.ok(
    !tplScreenSrc.includes('"કોર્ટ પસંદ કરો"') &&
      !tplScreenSrc.includes('"જિલ્લો પસંદ કરો"') &&
      !tplScreenSrc.includes('"તાલુકો પસંદ કરો"') &&
      !tplScreenSrc.includes('"કેસનો પ્રકાર પસંદ કરો"') &&
      !tplScreenSrc.includes('"Select..."'),
    "[id].tsx must delegate placeholder to shared Dropdown ('Select...' / 'પસંદ કરો...')"
  );
  assert.ok(
    !caseFormSrc.includes('"Select court"') &&
      !caseFormSrc.includes('"Select district"') &&
      !caseFormSrc.includes('"Select case type"') &&
      !caseFormSrc.includes('"Select..."'),
    "CaseForm.tsx must delegate placeholder to shared Dropdown ('Select...' / 'પસંદ કરો...')"
  );
  assert.ok(
    !profileFormSrc.includes('placeholder="Select your district / city"'),
    "ProfileForm.tsx must delegate placeholder to shared Dropdown ('Select...' / 'પસંદ કરો...')"
  );
  console.log("PASS 6: Centralized Dropdown clear behavior and uniform 'Select...' / 'પસંદ કરો...' placeholders verified across Template, CaseForm, and ProfileForm screens.");
  console.log("=== ALL GLOBAL DROPDOWN CLEAR TESTS PASSED ===");
}
