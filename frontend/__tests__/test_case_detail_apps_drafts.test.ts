import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

export function runCaseDetailAppsAndDraftsTests() {
  const root = path.resolve(__dirname, "..");
  const clientSrc = fs.readFileSync(path.join(root, "src/api/client.ts"), "utf8");
  const caseDetailSrc = fs.readFileSync(path.join(root, "app/case/[id].tsx"), "utf8");

  // 1. Client supports optional case_id query on history() and drafts()
  assert.ok(
    clientSrc.includes("/applications/history?case_id=${encodeURIComponent(caseId)}") &&
      clientSrc.includes("/drafts?case_id=${encodeURIComponent(caseId)}"),
    "API client must support optional case_id filter on history() and drafts()"
  );

  // 2. Case Detail loads case, case applications, and case drafts concurrently
  assert.ok(
    caseDetailSrc.includes("api.getCase(caseIdStr)") &&
      caseDetailSrc.includes("api.history(caseIdStr)") &&
      caseDetailSrc.includes("api.drafts(caseIdStr)"),
    "Case Detail must load case info, applications, and drafts concurrently"
  );

  // 3. Layout priority check: Created Applications MUST render BEFORE Saved Drafts, which renders BEFORE Case Info & Templates on BOTH Desktop and Mobile
  const idxDesktopApps = caseDetailSrc.indexOf("{caseAppsAndDraftsSections}");
  const idxDesktopInfo = caseDetailSrc.indexOf("CASE INFORMATION", idxDesktopApps);
  assert.ok(
    idxDesktopApps !== -1 && idxDesktopInfo > idxDesktopApps,
    "Desktop view must render caseAppsAndDraftsSections BEFORE CASE INFORMATION"
  );

  const idxMobileMarker = caseDetailSrc.indexOf("// ------------------------- MOBILE -------------------------");
  const idxMobileApps = caseDetailSrc.indexOf("{caseAppsAndDraftsSections}", idxMobileMarker);
  const idxMobileInfo = caseDetailSrc.indexOf("CASE INFORMATION", idxMobileApps);
  const idxMobileCreate = caseDetailSrc.indexOf('ui("Create Application"', idxMobileInfo);
  assert.ok(
    idxMobileApps !== -1 && idxMobileInfo > idxMobileApps && idxMobileCreate > idxMobileInfo,
    "Mobile view must render caseAppsAndDraftsSections FIRST before Case Information and Create Application"
  );

  const idxCreatedSec = caseDetailSrc.indexOf('testID="case-created-applications-section"');
  const idxDraftsSec = caseDetailSrc.indexOf('testID="case-saved-drafts-section"');
  assert.ok(
    idxCreatedSec !== -1 && idxDraftsSec > idxCreatedSec,
    "Within Case top sections, Created Applications appears first, followed immediately by Saved Drafts"
  );

  // 4. Re-download & Edit controls on created applications
  assert.ok(
    caseDetailSrc.includes("case-app-edit-${appId}") &&
      caseDetailSrc.includes("application_id: appId") &&
      caseDetailSrc.includes("case-app-download-${appId}") &&
      caseDetailSrc.includes("handleReDownloadApp(app)") &&
      caseDetailSrc.includes('testID="case-apps-badge"'),
    "Created Applications section must display count badge, zero-credit Edit route, and direct Re-download button"
  );

  // 5. Draft count, Edit Draft, and Delete Draft controls preserved cleanly
  assert.ok(
    caseDetailSrc.includes('testID="case-drafts-badge"') &&
      caseDetailSrc.includes("case-resume-draft-${draftId}") &&
      caseDetailSrc.includes('draft: "1"') &&
      caseDetailSrc.includes("case-del-draft-${draftId}"),
    "Saved Drafts section must display count badge, Edit Draft, and Delete Draft buttons"
  );

  // 6. Clean bilingual language separation in case/[id].tsx literals & JSX text
  const mixedSlashRegex = /([A-Za-z][A-Za-z0-9\s]*\s+\/\s+[^\n]*[\u0A80-\u0AFF])|([\u0A80-\u0AFF][^\n]*\s+\/\s+[A-Za-z])/;
  const literals = [...caseDetailSrc.matchAll(/"([^"\\\n]|\\.)*"|'([^'\\\n]|\\.)*'|`([^`\\]|\\.)*`|>([^<>{}\n]+)</g)].map((m) => m[0]);
  assert.equal(
    literals.some((lit) => mixedSlashRegex.test(lit)),
    false,
    "case/[id].tsx must keep English and Gujarati text separated inside ui(...)"
  );

  console.log("test_case_detail_apps_drafts.test.ts: ALL 6 TESTS PASSED");
}
