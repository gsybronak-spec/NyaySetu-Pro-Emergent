import assert from "assert";
import fs from "fs";
import path from "path";
import {
  formatCourtHeadingForDisplay,
  resolveCustomCourtLabel,
} from "../src/utils/customCourt";

const FRONTEND = path.resolve(__dirname, "..");

export function runEnglishCourtUppercaseTests() {
  console.log("=== EXECUTING ENGLISH COURT HEADING UPPERCASE TESTS ===");

  // 1. Predefined and common court headings -> FULL UPPERCASE
  assert.strictEqual(
    formatCourtHeadingForDisplay("In the Court of the Hon'ble Judicial Magistrate First Class,", "en"),
    "IN THE COURT OF THE HON'BLE JUDICIAL MAGISTRATE FIRST CLASS,"
  );
  assert.strictEqual(
    formatCourtHeadingForDisplay("In the Court of the Hon'ble Civil Judge Senior Division,", "en"),
    "IN THE COURT OF THE HON'BLE CIVIL JUDGE SENIOR DIVISION,"
  );
  assert.strictEqual(
    formatCourtHeadingForDisplay("BEFORE THE COURT OF THE HON'BLE Juvenile Justice Board", "en"),
    "BEFORE THE COURT OF THE HON'BLE JUVENILE JUSTICE BOARD"
  );
  assert.strictEqual(
    formatCourtHeadingForDisplay("IN THE COURT OF District and Sessions Court,", "en"),
    "IN THE COURT OF DISTRICT AND SESSIONS COURT,"
  );

  // 2. Custom / lowercase / mixed-case / multiline headings -> FULL UPPERCASE
  assert.strictEqual(
    formatCourtHeadingForDisplay("family court ahmedabad rural", "en"),
    "FAMILY COURT AHMEDABAD RURAL"
  );
  assert.strictEqual(
    formatCourtHeadingForDisplay("Principal Senior Civil Judge,\nAnand Division", "en"),
    "PRINCIPAL SENIOR CIVIL JUDGE,\nANAND DIVISION"
  );

  // 3. Place / AT / Mukam lines remain untouched
  assert.strictEqual(formatCourtHeadingForDisplay("Place :- Anand", "en"), "Place :- Anand");
  assert.strictEqual(formatCourtHeadingForDisplay("AT: Ahmedabad", "en"), "AT: Ahmedabad");
  assert.strictEqual(formatCourtHeadingForDisplay("At Anand", "en"), "At Anand");
  assert.strictEqual(formatCourtHeadingForDisplay("મુકામ :- આણંદ", "gu"), "મુકામ :- આણંદ");

  // 4. Gujarati headings & Gujarati language remain completely untouched
  const guHeading = "મહેરબાન Judicial Magistrate First Class સાહેબશ્રીની કોર્ટમાં,";
  assert.strictEqual(formatCourtHeadingForDisplay(guHeading, "gu"), guHeading);
  assert.strictEqual(formatCourtHeadingForDisplay(guHeading, "en"), guHeading);
  assert.strictEqual(
    formatCourtHeadingForDisplay("Some ASCII text when language is gu", "gu"),
    "Some ASCII text when language is gu"
  );

  // 5. Original saved/user-entered form values remain unmodified
  const formValues = {
    court: "other",
    court_name: "other",
    custom_court_name_en: "Special CBI Court Judge",
    custom_court_name_gu: "સ્પેશિયલ સી.બી.આઈ. કોર્ટ જજ",
  };
  assert.strictEqual(resolveCustomCourtLabel(formValues, "en"), "Special CBI Court Judge");
  assert.strictEqual(resolveCustomCourtLabel(formValues, "gu"), "સ્પેશિયલ સી.બી.આઈ. કોર્ટ જજ");
  assert.strictEqual(formValues.custom_court_name_en, "Special CBI Court Judge");

  // 6. Verify ActualPdfViewer & template/[id].tsx wire BlocksPaperPreview through formatCourtHeadingForDisplay + language
  const viewerSrc = fs.readFileSync(
    path.join(FRONTEND, "src/components/ActualPdfViewer.tsx"),
    "utf8"
  );
  const templateScreenSrc = fs.readFileSync(
    path.join(FRONTEND, "app/template/[id].tsx"),
    "utf8"
  );
  assert.ok(
    viewerSrc.includes("formatCourtHeadingForDisplay(b.text, language)") &&
      viewerSrc.includes('b.section === "court_header"'),
    "BlocksPaperPreview must format court_header blocks via formatCourtHeadingForDisplay"
  );
  assert.ok(
    viewerSrc.includes("<BlocksPaperPreview blocks={blocks} language={language}"),
    "ActualPdfViewer native fallback must pass language to BlocksPaperPreview"
  );
  assert.ok(
    templateScreenSrc.includes("<BlocksPaperPreview\n                  blocks={blocks}\n                  language={language}"),
    "Template preview fallback must pass language to BlocksPaperPreview"
  );

  console.log("ALL ENGLISH COURT HEADING UPPERCASE FRONTEND TESTS PASSED!");
}
