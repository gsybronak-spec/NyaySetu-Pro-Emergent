const path = require("path");
const Module = require("module");

// Hook require to resolve '@/...' to frontend/... and transpile ts files with sucrase
const originalResolveFilename = Module._resolveFilename;
Module._resolveFilename = function (request, parent, isMain, options) {
  if (request.startsWith("@/")) {
    const sub = request.slice(2);
    const resolvedPath = path.resolve(__dirname, "..", sub);
    return originalResolveFilename.call(this, resolvedPath, parent, isMain, options);
  }
  return originalResolveFilename.call(this, request, parent, isMain, options);
};

let transpile;
try {
  const sucrase = require("../node_modules/sucrase");
  transpile = (code, filename) => sucrase.transform(code, { transforms: ["typescript", "imports"], filePath: filename }).code;
} catch {
  const ts = require(path.resolve(__dirname, "../../admin/node_modules/typescript"));
  transpile = (code, filename) => ts.transpileModule(code, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, esModuleInterop: true },
    fileName: filename
  }).outputText;
}

require.extensions[".ts"] = function (module, filename) {
  const fs = require("fs");
  const code = fs.readFileSync(filename, "utf8");
  module._compile(transpile(code, filename), filename);
};

require("./test_template_opening.test.ts");
const { runCatalogPaginationTests } = require("./catalog_pagination.test.ts");
runCatalogPaginationTests();
const { runFinalThreeRequirementsFrontendTests } = require("./final_three_requirements.test.ts");
runFinalThreeRequirementsFrontendTests();
const { runTemplateOrderConsistencyTests } = require("./test_template_order_consistency.test.ts");
runTemplateOrderConsistencyTests();
const { runInstantStartupCacheTests } = require("./test_instant_startup_cache.test.ts");
runInstantStartupCacheTests();
const { runDraftBulkDeleteTests } = require("./test_draft_bulk_delete.test.ts");
const { runFinalUIFixesTests } = require("./test_final_ui_fixes.test.ts");
const { runAppLanguageToggleTests } = require("./test_app_language_toggle.test.ts");
const { runVakalatnamaPartySigningTests } = require("./test_vakalatnama_party_signing.test.ts");
const { runCustomCourtLanguageTests } = require("./test_custom_court_language.test.ts");
const { runCustomCaseTypeTests } = require("./test_custom_case_type.test.ts");
const { runEnglishCourtUppercaseTests } = require("./test_english_court_uppercase.test.ts");
const { runLegalDocsTests } = require("./test_legal_docs.test.ts");
const { runScreenProtectionTests } = require("./test_screen_protection.test.ts");
const { runSignupBonusFrontendTests } = require("./test_signup_bonus.test.ts");
const { runResendOtpTests } = require("./test_resend_otp.test.ts");
const { runFeedbackFrontendTests } = require("./test_feedback.test.ts");
const { runCaseDetailAppsAndDraftsTests } = require("./test_case_detail_apps_drafts.test.ts");
const { runDropdownClearTests } = require("./test_dropdown_clear.test.ts");
const { runConsumptionOnlyAndWebRazorpayTests } = require("./test_consumption_only_and_web_razorpay.test.ts");
const { runDastavejiPuravaListTests } = require("./test_dastaveji_purava_list.test.ts");
const { runGlobalDropdownClearTests } = require("./test_global_dropdown_clear.test.ts");
const { runWithdrawPurshisTests } = require("./test_withdraw_purshis.test.ts");
const { runSogandnamuNakalMateTests } = require("./test_sogandnamu_nakal_mate.test.ts");
const { runCertifiedUncertifiedCopyTests } = require("./test_certified_uncertified_copy.test.ts");
(async () => {
  await runDraftBulkDeleteTests();
  await runFinalUIFixesTests();
  await runAppLanguageToggleTests();
  runVakalatnamaPartySigningTests();
  runCustomCourtLanguageTests();
  runCustomCaseTypeTests();
  runEnglishCourtUppercaseTests();
  runLegalDocsTests();
  runScreenProtectionTests();
  runSignupBonusFrontendTests();
  runResendOtpTests();
  runFeedbackFrontendTests();
  runCaseDetailAppsAndDraftsTests();
  runDropdownClearTests();
  await runConsumptionOnlyAndWebRazorpayTests();
  runDastavejiPuravaListTests();
  runGlobalDropdownClearTests();
  runWithdrawPurshisTests();
  runSogandnamuNakalMateTests();
  runCertifiedUncertifiedCopyTests();
  require("./verify_browser_behavior.js");
})().catch((err) => {
  console.error("Test runner failed:", err);
  process.exit(1);
});



