import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  applyCaseFormFieldChange,
  applyTemplateDropdownDependencies,
  canClearDropdown,
  DROPDOWN_TEXT,
  getDropdownClearAccessibilityLabel,
  getDropdownClearLabel,
  hasDropdownValue,
  normalizeDropdownValue,
} from "../src/utils/dropdown";

const FRONTEND = path.resolve(__dirname, "..");

export function runDropdownClearTests() {
  console.log("=== EXECUTING DROPDOWN CLEAR FEATURE TESTS ===");

  // 1. Clear action visibility & optional vs required fields
  assert.equal(hasDropdownValue(null), false);
  assert.equal(hasDropdownValue(undefined), false);
  assert.equal(hasDropdownValue(""), false);
  assert.equal(hasDropdownValue("   \t\n "), false);
  assert.equal(hasDropdownValue("ahmedabad"), true);
  assert.equal(normalizeDropdownValue("  ahmedabad  "), "ahmedabad");
  assert.equal(normalizeDropdownValue("   "), null);

  assert.equal(
    canClearDropdown({ value: null, required: false }),
    false,
    "Clear action must be hidden when no option is selected"
  );
  assert.equal(
    canClearDropdown({ value: "ahmedabad", disabled: true, required: false }),
    false,
    "Clear action must be hidden when dropdown is disabled"
  );
  assert.equal(
    canClearDropdown({ value: "ahmedabad", required: false }),
    true,
    "Clear action must be visible on optional dropdown with a selected value"
  );
  assert.equal(
    canClearDropdown({ value: "ahmedabad", required: true }),
    false,
    "Clear action must be hidden by default on required dropdowns to prevent silent invalidation"
  );
  assert.equal(
    canClearDropdown({ value: "ahmedabad", required: false, allowClear: false }),
    false,
    "Explicit allowClear=false must hide clear action"
  );
  assert.equal(
    canClearDropdown({ value: "ahmedabad", required: true, allowClear: true }),
    true,
    "Explicit allowClear=true overrides default required hiding when caller validates inline"
  );
  console.log("PASS 1: Clear action visibility handles empty, disabled, optional, and required fields.");

  // 2. Bilingual EN & GU labels and accessibility labels
  assert.equal(getDropdownClearLabel("en"), "Clear selection");
  assert.equal(getDropdownClearLabel("gu"), "પસંદગી દૂર કરો");
  assert.equal(getDropdownClearLabel("gu", "Custom Clear"), "Custom Clear");
  assert.equal(getDropdownClearAccessibilityLabel("Taluka (Optional)", "en"), "Clear Taluka (Optional)");
  assert.equal(
    getDropdownClearAccessibilityLabel("જિલ્લો *", "gu"),
    "જિલ્લો પસંદગી દૂર કરો"
  );
  assert.equal(getDropdownClearAccessibilityLabel(undefined, "gu"), DROPDOWN_TEXT.gu.clearSelection);
  console.log("PASS 2: Gujarati & English labels and accessibility labels verified.");

  // 3. District dependency reset (CaseForm) — clears Taluka, Court & Custom Court, retains unrelated fields
  const caseWithDistrictAndCourt = {
    nickname: "Patel Matter",
    case_number: "CR/102/2026",
    party_name: "Ramesh Patel",
    opposite_party: "State of Gujarat",
    case_type_id: "criminal_case",
    law_id: "bns",
    section_id: "bns_302",
    district_id: "ahmedabad",
    taluka_id: "daskroi",
    court_id: "other",
    court_source: "custom",
    court_custom: "Special Court",
    custom_court_name_gu: "ખાસ કોર્ટ",
    custom_court_name_en: "Special Court",
    notes: "Important hearing",
  };
  const clearedDistrictRes = applyCaseFormFieldChange(
    caseWithDistrictAndCourt,
    { fir_number: "44/2026" },
    "district_id",
    ""
  );
  assert.equal(clearedDistrictRes.form.district_id, null);
  assert.equal(clearedDistrictRes.form.taluka_id, null);
  assert.equal(clearedDistrictRes.form.court_id, null);
  assert.equal(clearedDistrictRes.form.court_source, "catalog");
  assert.equal(clearedDistrictRes.form.court_custom, "");
  assert.equal(clearedDistrictRes.form.custom_court_name_gu, "");
  assert.equal(clearedDistrictRes.form.custom_court_name_en, "");
  assert.equal(clearedDistrictRes.resetTalukas, true);
  // Unrelated fields remain intact
  assert.equal(clearedDistrictRes.form.nickname, "Patel Matter");
  assert.equal(clearedDistrictRes.form.case_number, "CR/102/2026");
  assert.equal(clearedDistrictRes.form.party_name, "Ramesh Patel");
  assert.equal(clearedDistrictRes.form.case_type_id, "criminal_case");
  assert.equal(clearedDistrictRes.form.law_id, "bns");
  assert.equal(clearedDistrictRes.form.section_id, "bns_302");
  assert.equal(clearedDistrictRes.customValues.fir_number, "44/2026");

  // Re-selecting the SAME district must NOT wipe taluka or court
  const sameDistrictRes = applyCaseFormFieldChange(
    caseWithDistrictAndCourt,
    {},
    "district_id",
    "ahmedabad"
  );
  assert.equal(sameDistrictRes.form.taluka_id, "daskroi");
  assert.equal(sameDistrictRes.form.court_id, "other");
  assert.equal(sameDistrictRes.resetTalukas, false);
  console.log("PASS 3: Clearing District clears Taluka, Court, and Custom Court while keeping unrelated fields.");

  // 4. Clearing Taluka retains District & Court
  const clearedTalukaRes = applyCaseFormFieldChange(
    caseWithDistrictAndCourt,
    {},
    "taluka_id",
    ""
  );
  assert.equal(clearedTalukaRes.form.taluka_id, null);
  assert.equal(clearedTalukaRes.form.district_id, "ahmedabad");
  assert.equal(clearedTalukaRes.form.court_id, "other");
  assert.equal(clearedTalukaRes.form.custom_court_name_en, "Special Court");

  const tplTalukaCleared = applyTemplateDropdownDependencies(
    {
      district: "gandhinagar",
      taluka: "Kalol",
      court: "cjm",
      court_name: "cjm",
    },
    "taluka",
    ""
  );
  assert.equal(tplTalukaCleared.taluka, "");
  assert.equal(tplTalukaCleared.district, "gandhinagar");
  assert.equal(tplTalukaCleared.court, "cjm");
  console.log("PASS 4: Clearing Taluka retains District & Court in both CaseForm and Templates.");

  // 5. Clearing Case Type clears dependent dynamic & custom fields, retains District/Parties
  const caseWithDynamicFields = {
    nickname: "Civil Dispute",
    party_name: "Suresh Shah",
    district_id: "surat",
    taluka_id: "olpad",
    court_id: "civil_judge",
    case_type_id: "other",
    case_type_custom: "Arbitration Case",
    complaint_type: "police",
    complaint_custom: "Custom Complaint",
    law_id: "ipc",
    law_custom: "Custom Law",
    section_id: "ipc_420",
    police_station_id: "other",
    police_station_custom: "Athwa Lines",
  };
  const clearedCaseTypeRes = applyCaseFormFieldChange(
    caseWithDynamicFields,
    { fir_number: "99/2026", custom_claim_amount: "50000" },
    "case_type_id",
    "",
    ["fir_number", "custom_claim_amount"]
  );
  assert.equal(clearedCaseTypeRes.form.case_type_id, null);
  assert.equal(clearedCaseTypeRes.form.case_type_custom, "");
  assert.equal(clearedCaseTypeRes.form.complaint_type, null);
  assert.equal(clearedCaseTypeRes.form.complaint_custom, "");
  assert.equal(clearedCaseTypeRes.form.law_id, null);
  assert.equal(clearedCaseTypeRes.form.law_custom, "");
  assert.equal(clearedCaseTypeRes.form.section_id, null);
  assert.equal(clearedCaseTypeRes.form.police_station_id, null);
  assert.equal(clearedCaseTypeRes.form.police_station_custom, "");
  assert.deepEqual(clearedCaseTypeRes.customValues, {});
  assert.equal(clearedCaseTypeRes.resetDynamicFields, true);
  assert.equal(clearedCaseTypeRes.resetSections, true);
  // District/Taluka/Court/Parties preserved
  assert.equal(clearedCaseTypeRes.form.district_id, "surat");
  assert.equal(clearedCaseTypeRes.form.taluka_id, "olpad");
  assert.equal(clearedCaseTypeRes.form.court_id, "civil_judge");
  assert.equal(clearedCaseTypeRes.form.party_name, "Suresh Shah");

  // Switching Case Type clears old case-type dynamic fields & case_type_custom
  const switchedCaseTypeRes = applyCaseFormFieldChange(
    caseWithDynamicFields,
    { fir_number: "99/2026", shared_note: "keep_shared" },
    "case_type_id",
    "civil_suit",
    ["fir_number"]
  );
  assert.equal(switchedCaseTypeRes.form.case_type_id, "civil_suit");
  assert.equal(switchedCaseTypeRes.form.case_type_custom, "");
  assert.equal(switchedCaseTypeRes.customValues.fir_number, undefined);
  assert.equal(switchedCaseTypeRes.customValues.shared_note, "keep_shared");
  console.log("PASS 5: Clearing & switching Case Type resets dependent custom/dynamic fields cleanly.");

  // 6. Clearing Law clears Section; clearing Section retains Law; clearing Complaint Type clears Law & Police fields
  const clearedLawRes = applyCaseFormFieldChange(
    { ...caseWithDynamicFields, law_id: "bns", law_custom: "Legacy Custom Law", section_id: "bns_302" },
    {},
    "law_id",
    ""
  );
  assert.equal(clearedLawRes.form.law_id, null);
  assert.equal(clearedLawRes.form.law_custom, "");
  assert.equal(clearedLawRes.form.section_id, null);
  assert.equal(clearedLawRes.resetSections, true);
  assert.equal(clearedLawRes.form.district_id, "surat");

  const switchedLawRes = applyCaseFormFieldChange(
    { law_id: "ipc", law_custom: "", section_id: "ipc_420" },
    {},
    "law_id",
    "bns"
  );
  assert.equal(switchedLawRes.form.law_id, "bns");
  assert.equal(switchedLawRes.form.section_id, null);

  const clearedSectionRes = applyCaseFormFieldChange(
    { law_id: "bns", section_id: "bns_302" },
    {},
    "section_id",
    ""
  );
  assert.equal(clearedSectionRes.form.section_id, null);
  assert.equal(clearedSectionRes.form.law_id, "bns");

  const clearedComplaintRes = applyCaseFormFieldChange(
    caseWithDynamicFields,
    { fir_number: "99/2026", arrest_date: "2026-01-01", custom_note: "keep" },
    "complaint_type",
    ""
  );
  assert.equal(clearedComplaintRes.form.complaint_type, null);
  assert.equal(clearedComplaintRes.form.complaint_custom, "");
  assert.equal(clearedComplaintRes.form.law_id, null);
  assert.equal(clearedComplaintRes.form.section_id, null);
  assert.equal(clearedComplaintRes.form.police_station_id, null);
  assert.equal(clearedComplaintRes.form.police_station_custom, "");
  assert.equal(clearedComplaintRes.customValues.fir_number, undefined);
  assert.equal(clearedComplaintRes.customValues.arrest_date, undefined);
  assert.equal(clearedComplaintRes.customValues.custom_note, "keep");
  console.log("PASS 6: Clearing Law, Section, and Complaint Type obey parent-child dependencies.");

  // 7. Template dependencies (District -> Taluka + Court + Custom Court; Case Type; Custom Reason dropdowns; no fake placeholders)
  const tplDistrictReset = applyTemplateDropdownDependencies(
    {
      district: "ahmedabad",
      taluka: "Sanand",
      court: "other",
      court_name: "other",
      court_id: null,
      court_source: "custom",
      custom_court_name_en: "Tribunal",
      custom_court_name_gu: "ટ્રિબ્યુનલ",
      case_type: "civil_suit",
    },
    "district",
    ""
  );
  assert.equal(tplDistrictReset.district, "");
  assert.equal(tplDistrictReset.taluka, "");
  assert.equal(tplDistrictReset.court, "");
  assert.equal(tplDistrictReset.court_name, "");
  assert.equal(tplDistrictReset.court_id, null);
  assert.equal(tplDistrictReset.court_source, "catalog");
  assert.equal(tplDistrictReset.custom_court_name_en, "");
  assert.equal(tplDistrictReset.custom_court_name_gu, "");
  assert.equal(tplDistrictReset.case_type, "civil_suit");

  const tplReasonCleared = applyTemplateDropdownDependencies(
    {
      argument_failure_reason: "other",
      argument_failure_reason_custom: "Advocate unwell",
      adjournment_reason: "અન્ય",
      other_adjournment_reason: "Custom",
      adjournment_reason_custom: "Custom",
    },
    "argument_failure_reason",
    ""
  );
  assert.equal(tplReasonCleared.argument_failure_reason_custom, "");

  const tplAdjCleared = applyTemplateDropdownDependencies(tplReasonCleared, "adjournment_reason", "");
  assert.equal(tplAdjCleared.other_adjournment_reason, "");
  assert.equal(tplAdjCleared.adjournment_reason_custom, "");

  const tplCaseTypeCleared = applyTemplateDropdownDependencies(
    { case_type: "other", case_type_id: "other", case_type_custom: "Family Petition" },
    "case_type",
    ""
  );
  assert.equal(tplCaseTypeCleared.case_type, "");
  assert.equal(tplCaseTypeCleared.case_type_id, "");
  assert.equal(tplCaseTypeCleared.case_type_custom, "");

  // Normal selection & re-selection after clearing store exact values (never placeholders)
  const reselectedCourt = applyTemplateDropdownDependencies(tplDistrictReset, "court", "cjm");
  assert.equal(reselectedCourt.court, "cjm");
  assert.equal(reselectedCourt.court_name, "cjm");
  assert.equal(reselectedCourt.court_id, "cjm");
  assert.equal(reselectedCourt.court_source, "catalog");
  assert.notEqual(reselectedCourt.court, DROPDOWN_TEXT.en.clearSelection);
  assert.notEqual(reselectedCourt.court, DROPDOWN_TEXT.gu.clearSelection);
  console.log("PASS 7: Template cascading resets and normal selection regression verified.");

  // 8. Source wiring verification across Dropdown, CaseForm, ProfileForm, and template/[id]
  const dropdownSrc = fs.readFileSync(path.join(FRONTEND, "src/components/Dropdown.tsx"), "utf8");
  const caseFormSrc = fs.readFileSync(path.join(FRONTEND, "src/components/CaseForm.tsx"), "utf8");
  const profileFormSrc = fs.readFileSync(path.join(FRONTEND, "src/components/ProfileForm.tsx"), "utf8");
  const templateSrc = fs.readFileSync(path.join(FRONTEND, "app/template/[id].tsx"), "utf8");

  assert.ok(dropdownSrc.includes("canClearDropdown"), "Dropdown.tsx must gate Clear via canClearDropdown");
  assert.ok(dropdownSrc.includes("-clear-btn"), "Dropdown.tsx must expose inline clear testID");
  assert.ok(dropdownSrc.includes("-clear-opt"), "Dropdown.tsx must expose in-modal clear testID");
  assert.ok(dropdownSrc.includes("handleClear") && dropdownSrc.includes("close()") && dropdownSrc.includes('onChange("")'), "handleClear must close modal, reset query via close(), and emit empty string");
  assert.ok(dropdownSrc.includes("accessibilityLabel={clearA11yLabel}"), "Dropdown clear actions must declare EN/GU accessibility labels");
  assert.ok(dropdownSrc.includes('testID={testID ? `${testID}-search` : undefined}'), "Search input must stay intact");
  assert.ok(dropdownSrc.includes("validationError"), "Dropdown must support inline validation error display");

  assert.ok(caseFormSrc.includes("applyCaseFormFieldChange"), "CaseForm.tsx must use applyCaseFormFieldChange");
  assert.ok(caseFormSrc.includes("setDynamicFields([])"), "CaseForm.tsx must clear dynamicFields when case_type_id clears");

  assert.ok(
    profileFormSrc.includes('testID="setup-district"') && /\n\s+required\b/.test(profileFormSrc),
    "ProfileForm.tsx must mark setup-district required so it cannot silently clear"
  );

  assert.ok(templateSrc.includes("applyTemplateDropdownDependencies"), "template/[id].tsx must use applyTemplateDropdownDependencies");
  assert.ok(
    templateSrc.includes('testID="field-taluka"') && templateSrc.includes('onChange={(v) => update("district", v)}'),
    "template/[id].tsx must update district through unified dependency reset handler"
  );
  console.log("PASS 8: Source wiring verified across Dropdown, CaseForm, ProfileForm, and template/[id].tsx.");
  console.log("DROPDOWN CLEAR TESTS: ALL 8 GROUPS PASSED");
}
