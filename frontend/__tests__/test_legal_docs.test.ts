import assert from "assert";
import fs from "fs";
import path from "path";
import {
  LEGAL_DOCS,
  LEGAL_LAST_UPDATED_EN,
  LEGAL_LAST_UPDATED_GU,
  LegalDocKey,
  LegalDocumentLocalized,
  OFFICIAL_SUPPORT_EMAIL,
} from "../src/data/legalDocs";

const FRONTEND = path.resolve(__dirname, "..");

function flattenDocText(doc: LegalDocumentLocalized): string {
  const parts: string[] = [doc.title, doc.shortTitle, doc.subtitle, doc.jurisdictionBadge];
  for (const s of doc.sections) {
    parts.push(s.heading);
    if (s.paragraphs) parts.push(...s.paragraphs);
    if (s.bullets) parts.push(...s.bullets);
    if (s.subsections) {
      for (const sub of s.subsections) {
        parts.push(sub.title);
        if (sub.paragraphs) parts.push(...sub.paragraphs);
        if (sub.bullets) parts.push(...sub.bullets);
      }
    }
    if (s.actions) {
      for (const act of s.actions) parts.push(act.label, act.target);
    }
  }
  return parts.join("\n");
}

export function runLegalDocsTests() {
  console.log("=== EXECUTING PRIVACY POLICY & TERMS TESTS ===");

  assert.strictEqual(OFFICIAL_SUPPORT_EMAIL, "nyaysetupro@gmail.com");
  assert.ok(LEGAL_LAST_UPDATED_EN.length > 5, "English last-updated date required");
  assert.ok(LEGAL_LAST_UPDATED_GU.length > 5, "Gujarati last-updated date required");

  const docKeys: LegalDocKey[] = ["privacy", "terms", "refund"];
  for (const key of docKeys) {
    const bundle = LEGAL_DOCS[key];
    assert.ok(bundle, `Missing legal document bundle: ${key}`);
    assert.strictEqual(
      bundle.en.sections.length,
      bundle.gu.sections.length,
      `${key}: EN and GU section counts must match`
    );
    assert.deepStrictEqual(
      bundle.en.sections.map((s) => s.id),
      bundle.gu.sections.map((s) => s.id),
      `${key}: EN and GU section IDs must align`
    );

    const enText = flattenDocText(bundle.en);
    const guText = flattenDocText(bundle.gu);
    assert.ok(enText.includes(OFFICIAL_SUPPORT_EMAIL), `${key} EN must contain ${OFFICIAL_SUPPORT_EMAIL}`);
    assert.ok(guText.includes(OFFICIAL_SUPPORT_EMAIL), `${key} GU must contain ${OFFICIAL_SUPPORT_EMAIL}`);
    assert.ok(/[\u0A80-\u0AFF]/.test(guText), `${key} GU must contain Gujarati text`);
  }
  console.log("PASS 1: All three legal docs have aligned EN/GU sections and official support email.");

  const bannedPhrases = [
    /pending legal review/i,
    /not yet legally approved/i,
    /yet not legally approved/i,
    /finalized with our legal counsel/i,
    /support@nyaysetupro\.in/i,
  ];

  const filesToCheck = [
    "src/data/legalDocs.ts",
    "app/legal/[doc].tsx",
    "app/support.tsx",
    "app/delete-account.tsx",
    "app/about.tsx",
    "app/(auth)/login.tsx",
    "app/(auth)/signup.tsx",
    "src/components/AuthLegalFooter.tsx",
  ];

  for (const rel of filesToCheck) {
    const content = fs.readFileSync(path.join(FRONTEND, rel), "utf8");
    for (const pat of bannedPhrases) {
      assert.ok(!pat.test(content), `${rel} contains banned/stale phrase matching ${pat}`);
    }
  }
  console.log("PASS 2: Zero unapproved/draft banners or stale support@nyaysetupro.in references.");

  // Check mandatory Privacy Policy commitments and accuracy
  const privacyEn = flattenDocText(LEGAL_DOCS.privacy.en);
  for (const requiredPhrase of [
    "Firebase",
    "Vercel",
    "Razorpay",
    "do NOT sell",
    "NEVER used for targeted advertising",
    "admin",
    "nyaysetupro@gmail.com",
    "18 years",
  ]) {
    assert.ok(privacyEn.includes(requiredPhrase), `Privacy EN missing required disclosure: ${requiredPhrase}`);
  }

  assert.strictEqual(LEGAL_DOCS.privacy.en.sections.length, 15, "Privacy EN must retain all 15 sections");
  assert.strictEqual(LEGAL_DOCS.terms.en.sections.length, 19, "Terms EN must include all 19 sections");
  assert.strictEqual(LEGAL_DOCS.refund.en.sections.length, 4, "Refund EN must retain all 4 sections");

  // Check mandatory Terms & Conditions disclosures (EN + GU)
  const termsEn = flattenDocText(LEGAL_DOCS.terms.en);
  const termsGu = flattenDocText(LEGAL_DOCS.terms.gu);
  for (const requiredPhrase of [
    "User Responsibility for Court Submissions",
    "solely responsible for verifying",
    "No Court Acceptance or Outcome Guarantee",
    "No Attorney-Client Relationship",
    "Independent Legal Advice",
    "cannot legally be excluded",
    "Advocate Name, Identity, Credentials, and Signature Misuse",
    "unauthorized or fraudulent use",
    "Document Preview Screen Protection",
    "FLAG_SECURE",
    "does not guarantee screenshot blocking on iOS",
    "cannot reliably prevent operating-system screenshots",
    "Razorpay",
    "India",
    "Gujarat",
    "nyaysetupro@gmail.com",
  ]) {
    assert.ok(termsEn.includes(requiredPhrase), `Terms EN missing required disclosure: ${requiredPhrase}`);
  }
  for (const requiredGu of [
    "કોર્ટમાં રજૂઆત અને અધિકૃત ફાઇલિંગ માટે વપરાશકર્તાની જવાબદારી",
    "સંપૂર્ણ જવાબદારી વપરાશકર્તાની",
    "કોર્ટ સ્વીકૃતિ કે હુકમની કોઈ ખાતરી નહીં",
    "એડવોકેટનું નામ, ઓળખ, સનદ અને સહીના દુરુપયોગ પર પ્રતિબંધ",
    "દસ્તાવેજ પ્રીવ્યૂ સ્ક્રીન સુરક્ષા અને પ્લેટફોર્મની મર્યાદાઓ",
    "FLAG_SECURE",
    "nyaysetupro@gmail.com",
  ]) {
    assert.ok(termsGu.includes(requiredGu), `Terms GU missing required disclosure: ${requiredGu}`);
  }
  console.log("PASS 3: Mandatory Privacy & Terms commitments verified against codebase audit.");

  // Check screen wiring & navigation links
  const legalScreen = fs.readFileSync(path.join(FRONTEND, "app/legal/[doc].tsx"), "utf8");
  assert.ok(legalScreen.includes("useAppLanguage"), "legal/[doc].tsx must use useAppLanguage");
  assert.ok(legalScreen.includes("useResponsive"), "legal/[doc].tsx must support responsive desktop layout");
  assert.ok(legalScreen.includes("legal-lang-toggle"), "legal/[doc].tsx must expose EN/GU switcher");
  assert.ok(legalScreen.includes("mailto:"), "legal/[doc].tsx must use clickable mailto links");
  assert.ok(
    legalScreen.includes('maxWidth: "100%"') && legalScreen.includes("flexShrink: 1"),
    "legal/[doc].tsx TOC pills and sections must constrain width to prevent mobile horizontal overflow"
  );

  const loginSrc = fs.readFileSync(path.join(FRONTEND, "app/(auth)/login.tsx"), "utf8");
  const signupSrc = fs.readFileSync(path.join(FRONTEND, "app/(auth)/signup.tsx"), "utf8");
  const authFooterSrc = fs.readFileSync(path.join(FRONTEND, "src/components/AuthLegalFooter.tsx"), "utf8");
  assert.ok(loginSrc.includes("AuthLegalFooter"), "login.tsx must render AuthLegalFooter");
  assert.ok(signupSrc.includes("AuthLegalFooter"), "signup.tsx must render AuthLegalFooter");
  assert.ok(authFooterSrc.includes("/legal/terms"), "AuthLegalFooter must link to /legal/terms");
  assert.ok(authFooterSrc.includes("/legal/privacy"), "AuthLegalFooter must link to /legal/privacy");

  const supportSrc = fs.readFileSync(path.join(FRONTEND, "app/support.tsx"), "utf8");
  const deleteSrc = fs.readFileSync(path.join(FRONTEND, "app/delete-account.tsx"), "utf8");
  const aboutSrc = fs.readFileSync(path.join(FRONTEND, "app/about.tsx"), "utf8");
  for (const [name, src] of [
    ["support.tsx", supportSrc],
    ["delete-account.tsx", deleteSrc],
    ["about.tsx", aboutSrc],
  ]) {
    assert.ok(src.includes("OFFICIAL_SUPPORT_EMAIL"), `${name} must use OFFICIAL_SUPPORT_EMAIL`);
    assert.ok(src.includes("mailto:"), `${name} must provide clickable mailto action`);
  }

  const sitemap = fs.readFileSync(path.join(FRONTEND, "public/sitemap.xml"), "utf8");
  assert.ok(sitemap.includes("/legal/privacy"), "sitemap.xml must include /legal/privacy");
  assert.ok(sitemap.includes("/legal/terms"), "sitemap.xml must include /legal/terms");

  // Verify Phase 2 privacy disclosures & removal of unsupported About/UserGuide marketing claims
  const privacyGu = flattenDocText(LEGAL_DOCS.privacy.gu);
  assert.ok(
    privacyEn.includes("strictly within your own saved cases") &&
      privacyEn.includes("mask mobile numbers and email addresses"),
    "Privacy EN must disclose scoped client lookup and masked OTP/password-reset logs"
  );
  assert.ok(
    privacyGu.includes("પોતાના સેવ કરેલા કેસો") && privacyGu.includes("માસ્ક"),
    "Privacy GU must disclose scoped client lookup and masked OTP/password-reset logs"
  );

  const userGuideSrc = fs.readFileSync(path.join(FRONTEND, "app/user-guide.tsx"), "utf8");
  const userGuideModalSrc = fs.readFileSync(path.join(FRONTEND, "src/components/UserGuideModal.tsx"), "utf8");
  const congratsSrc = fs.readFileSync(path.join(FRONTEND, "app/(auth)/congrats.tsx"), "utf8");
  for (const [name, src] of [
    ["about.tsx", aboutSrc],
    ["user-guide.tsx", userGuideSrc],
    ["UserGuideModal.tsx", userGuideModalSrc],
    ["congrats.tsx", congratsSrc],
  ]) {
    for (const pat of [/Bank-Grade/i, /21 Authoritative/i, /100% legal verbatim/i, /Version 2\.5/i, /Court-Compliant/i, /કોર્ટ-માન્ય/, /હા, ૧૦૦% માન્ય છે/]) {
      assert.ok(!pat.test(src), `${name} contains unsupported/inconsistent claim matching ${pat}`);
    }
  }
  console.log("PASS 4: Screen wiring, clickable auth/footer links, sitemap, and accurate copy verified.");
}

if (typeof require !== "undefined" && require.main === module) {
  runLegalDocsTests();
}
