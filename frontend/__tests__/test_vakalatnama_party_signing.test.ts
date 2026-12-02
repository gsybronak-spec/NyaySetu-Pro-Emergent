import assert from "assert";
import fs from "fs";
import path from "path";
import {
  applyVakalatnamaFieldUpdate,
  initVakalatnamaSigningState,
  resolveVakalatnamaDefaultSigningName,
  resolveVakalatnamaPartySide,
} from "../src/utils/vakalatnama";

const FRONTEND = path.resolve(__dirname, "..");

export function runVakalatnamaPartySigningTests() {
  console.log("=== EXECUTING VAKALATNAMA PARTY SIGNING AUTO-FILL TESTS ===");

  // Test 1: Complainant = Ajay, Accused = Satkar, Select Accused -> Name of Party Signing = Satkar
  let values: Record<string, any> = {
    party_1_role: "complainant",
    party_1_name: "Ajay",
    party_2_role: "accused",
    party_2_name: "Satkar",
  };
  let isManual = false;

  let res = applyVakalatnamaFieldUpdate(values, "advocate_for", "આરોપી", true, isManual);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(resolveVakalatnamaPartySide(values), "party_2");
  assert.strictEqual(values.party_signature_name, "Satkar", "Test 1 failed: Accused selected must auto-fill Satkar");
  assert.strictEqual(isManual, false);
  console.log("PASS Test 1: Complainant=Ajay, Accused=Satkar, Select Accused -> Satkar.");

  // Test 2: Switch Appearing On Behalf Of -> Complainant -> Name of Party Signing = Ajay
  res = applyVakalatnamaFieldUpdate(values, "advocate_for", "ફરીયાદી", true, isManual);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(resolveVakalatnamaPartySide(values), "party_1");
  assert.strictEqual(values.party_signature_name, "Ajay", "Test 2 failed: Complainant selected must auto-fill Ajay");
  assert.strictEqual(isManual, false);
  console.log("PASS Test 2: Select Complainant -> Ajay.");

  // Additional Role Coverage (Applicant, Plaintiff, Opponent/Respondent, Defendant)
  for (const [roleSel, expectedSide, expectedName] of [
    ["અરજદાર", "party_1", "Ajay"],
    ["Plaintiff", "party_1", "Ajay"],
    ["સામાવાળા", "party_2", "Satkar"],
    ["Opponent / Respondent", "party_2", "Satkar"],
    ["Defendant", "party_2", "Satkar"],
    ["પ્રતિવાદી", "party_2", "Satkar"],
  ] as const) {
    const r = applyVakalatnamaFieldUpdate(values, "advocate_for", roleSel, true, false);
    assert.strictEqual(resolveVakalatnamaPartySide(r.next), expectedSide, `Role ${roleSel} side`);
    assert.strictEqual(r.next.party_signature_name, expectedName, `Role ${roleSel} name`);
  }
  console.log("PASS Role Coverage: Applicant, Plaintiff, Opponent/Respondent, Defendant resolved accurately.");

  // Test 3: Select Accused, manually change Name of Party Signing to "Satkarbhai" -> stays unchanged
  res = applyVakalatnamaFieldUpdate(values, "advocate_for", "Accused", true, false);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(values.party_signature_name, "Satkar");

  res = applyVakalatnamaFieldUpdate(values, "party_signature_name", "Satkarbhai", true, isManual);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(isManual, true, "Manual edit must set isManual=true");
  assert.strictEqual(values.party_signature_name, "Satkarbhai");

  // Switching role or updating party name must NOT overwrite manual value
  res = applyVakalatnamaFieldUpdate(values, "advocate_for", "ફરીયાદી", true, isManual);
  values = res.next;
  assert.strictEqual(values.party_signature_name, "Satkarbhai", "Test 3 failed: role change overwrote manual value");
  res = applyVakalatnamaFieldUpdate(values, "advocate_for", "આરોપી", true, isManual);
  values = res.next;
  res = applyVakalatnamaFieldUpdate(values, "party_2_name", "Satkar Kumar", true, isManual);
  values = res.next;
  assert.strictEqual(values.party_signature_name, "Satkarbhai", "Test 3 failed: party name edit overwrote manual value");
  console.log("PASS Test 3: Manual override 'Satkarbhai' preserved across role/name changes.");

  // Test 4: Clear manually entered name -> returns to auto mode and restores Accused's default name
  values = { ...values, party_2_name: "Satkar", opposite_party: "Satkar" };
  res = applyVakalatnamaFieldUpdate(values, "party_signature_name", "", true, isManual);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(isManual, false, "Clearing manual value resets manual tracking");
  assert.strictEqual(resolveVakalatnamaDefaultSigningName(values), "Satkar");
  // Simulate blur / submit sync restoring default
  const restoredOnBlur = resolveVakalatnamaDefaultSigningName(values);
  res = applyVakalatnamaFieldUpdate(values, "party_signature_name", restoredOnBlur, true, isManual);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(values.party_signature_name, "Satkar");
  assert.strictEqual(isManual, false);
  console.log("PASS Test 4: Clearing manual name resets auto-managed default ('Satkar').");

  // Test 5: Change Accused name to "Ramesh" while auto-managed -> Name of Party Signing becomes "Ramesh"
  res = applyVakalatnamaFieldUpdate(values, "party_2_name", "Ramesh", true, isManual);
  values = res.next;
  isManual = res.nextManual;
  assert.strictEqual(values.party_signature_name, "Ramesh", "Test 5 failed: Accused renamed to Ramesh must update signing name");
  console.log("PASS Test 5: Updating Accused to 'Ramesh' automatically updates Party Signing name.");

  // Test 6: Selected Accused name is empty -> stays empty, NEVER falls back to Complainant ("Ajay")
  res = applyVakalatnamaFieldUpdate(values, "party_2_name", "", true, isManual);
  values = res.next;
  assert.strictEqual(values.party_signature_name, "", "Test 6 failed: Empty Accused name must NOT fall back to Ajay");
  assert.strictEqual(resolveVakalatnamaDefaultSigningName({ ...values, opposite_party: "" }), "");
  console.log("PASS Test 6: Empty Accused name stays empty (zero fallback to Complainant).");

  // Test 7: Vault re-edit restores manual value and selected party cleanly (even with stale representing_party)
  const vaultManualInit = initVakalatnamaSigningState(
    {
      party_1_name: "Ajay",
      party_2_name: "Satkar",
      advocate_for: "આરોપી",
      representing_party: "party", // stale bug value
      party_signature_name: "Satkarbhai",
    },
    true
  );
  assert.strictEqual(vaultManualInit.isManual, true);
  assert.strictEqual(vaultManualInit.nextValues.representing_party, "party_2");
  assert.strictEqual(vaultManualInit.nextValues.party_signature_name, "Satkarbhai");

  const vaultAutoInit = initVakalatnamaSigningState(
    {
      party_1_name: "Ajay",
      party_2_name: "Satkar",
      advocate_for: "આરોપી",
      representing_party: "party", // stale bug value
    },
    true
  );
  assert.strictEqual(vaultAutoInit.isManual, false);
  assert.strictEqual(vaultAutoInit.nextValues.representing_party, "party_2");
  assert.strictEqual(vaultAutoInit.nextValues.party_signature_name, "Satkar");
  console.log("PASS Test 7: Vault re-edit preserves manual override & selected Accused side cleanly.");

  // Source wiring safety checks in template/[id].tsx
  const tplSrc = fs.readFileSync(path.join(FRONTEND, "app/template/[id].tsx"), "utf8");
  assert.ok(!tplSrc.includes("placeholder={values.party_1_name"), "Must never hardcode values.party_1_name as signing placeholder");
  assert.ok(tplSrc.includes("resolveVakalatnamaDefaultSigningName"), "template/[id].tsx must use resolveVakalatnamaDefaultSigningName");
  assert.ok(tplSrc.includes("resolveVakalatnamaPartySide"), "template/[id].tsx must use resolveVakalatnamaPartySide");
  assert.ok(tplSrc.includes("applyVakalatnamaFieldUpdate"), "template/[id].tsx must use applyVakalatnamaFieldUpdate");
  console.log("PASS Source Check: template/[id].tsx properly wired without Complainant hardcode.");

  console.log("=== ALL VAKALATNAMA PARTY SIGNING TESTS PASSED ===");
}

if (typeof require !== "undefined" && require.main === module) {
  runVakalatnamaPartySigningTests();
}
