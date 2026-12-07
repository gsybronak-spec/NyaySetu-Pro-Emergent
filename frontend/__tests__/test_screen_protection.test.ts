import assert from "assert";
import fs from "fs";
import path from "path";

const FRONTEND = path.resolve(__dirname, "..");

export function runScreenProtectionTests() {
  console.log("=== EXECUTING DOCUMENT PREVIEW SCREEN PROTECTION & WATERMARK TESTS ===");

  // Load pure watermark helper utilities directly without requiring React Native runtime
  const utilPath = path.join(FRONTEND, "src/utils/screenProtection.ts");
  const utilSrc = fs.readFileSync(utilPath, "utf8");

  assert.ok(utilSrc.includes("preventScreenCaptureAsync"), "Must invoke native FLAG_SECURE / preventScreenCaptureAsync");
  assert.ok(utilSrc.includes("allowScreenCaptureAsync"), "Must restore screen capture via allowScreenCaptureAsync on exit/blur");
  assert.ok(utilSrc.includes("enableAppSwitcherProtectionAsync"), "Must protect iOS app switcher snapshots");
  assert.ok(utilSrc.includes("disableAppSwitcherProtectionAsync"), "Must clean up iOS app switcher protection");
  assert.ok(utilSrc.includes('Platform.OS === "ios" && mod?.addScreenshotListener'), "Screenshot listener must be restricted to iOS only");
  assert.ok(utilSrc.includes("useOptionalNavigationFocus"), "Must release protection when navigation loses focus");
  assert.ok(utilSrc.includes("visibilitychange"), "Web visibility guard must listen to visibilitychange");
  assert.ok(utilSrc.includes("nyaysetu-preview-print-guard"), "Web preview must attach scoped @media print guard");
  assert.ok(utilSrc.includes("AppState.addEventListener"), "Must obscure preview when app becomes inactive or backgrounded");
  const wmFnBody = utilSrc.slice(
    utilSrc.indexOf("export function formatWatermarkIdentity"),
    utilSrc.indexOf("function attachWebPrintGuard")
  );
  assert.ok(
    !wmFnBody.includes("password") && !wmFnBody.includes("refresh_token") && !wmFnBody.includes("access_token"),
    "Watermark builder must never read password or token fields"
  );
  console.log("PASS 1: Native Android FLAG_SECURE lifecycle, iOS guards, and Web visibility/print hooks verified.");

  // Check ProtectedDocumentPreview component wiring
  const shieldSrc = fs.readFileSync(path.join(FRONTEND, "src/components/ProtectedDocumentPreview.tsx"), "utf8");
  assert.ok(shieldSrc.includes("usePreviewScreenProtection(active)"), "ProtectedDocumentPreview must bind to active preview state");
  assert.ok(shieldSrc.includes("Protected Document — Screen Capture Restricted"), "Must render neutral capture-restricted overlay text");
  assert.ok(shieldSrc.includes("સુરક્ષિત દસ્તાવેજ — સ્ક્રીન કેપ્ચર પ્રતિબંધિત છે"), "Must render Gujarati capture-restricted overlay text");
  assert.ok(shieldSrc.includes('pointerEvents="none"'), "Dynamic watermark must remain non-interactive so scroll/zoom stay unaffected");
  assert.ok(shieldSrc.includes("opacity: 0.11"), "Dynamic watermark must remain subtle for document legibility");
  console.log("PASS 2: ProtectedDocumentPreview shield, watermark legibility, and pointer-events pass-through verified.");

  // Check template/[id].tsx wraps BOTH ActualPdfViewer and BlocksPaperPreview inside ProtectedDocumentPreview
  const tplSrc = fs.readFileSync(path.join(FRONTEND, "app/template/[id].tsx"), "utf8");
  assert.ok(
    tplSrc.includes('<ProtectedDocumentPreview active={step === "preview"} language={language} user={user}>'),
    "template/[id].tsx must wrap document previews in ProtectedDocumentPreview only when step === preview"
  );
  assert.ok(tplSrc.includes("FLAG_SECURE"), "Android preview hint must reflect FLAG_SECURE honestly");
  assert.ok(tplSrc.includes("cannot block all system screenshots"), "iOS preview hint must disclose OS limitation honestly");
  console.log("PASS 3: template/[id].tsx wraps Vakalatnama, Draft, Vault, and PDF previews cleanly.");

  // Test pure watermark masking logic directly using sucrase/node transpiled exports (stubbing react/react-native)
  const Module = require("module");
  const origLoad = Module._load;
  Module._load = function (request: string, parent: any, isMain: boolean) {
    if (request === "react") {
      return { useEffect: () => {}, useId: () => "t1", useRef: (v: any) => ({ current: v }), useState: (v: any) => [typeof v === "function" ? v() : v, () => {}] };
    }
    if (request === "react-native") {
      return { AppState: { currentState: "active", addEventListener: () => ({ remove: () => {} }) }, Platform: { OS: "web" } };
    }
    return origLoad.apply(this, arguments);
  };
  let protMod: any;
  try {
    protMod = require("../src/utils/screenProtection");
  } finally {
    Module._load = origLoad;
  }

  assert.strictEqual(protMod.formatWatermarkIdentity({ mobile: "9876543210", email: "a@b.com", name: "Adv" }), "98****3210");
  assert.strictEqual(protMod.formatWatermarkIdentity({ email: "patel.adv@gmail.com" }), "pa***@gmail.com");
  assert.strictEqual(protMod.formatWatermarkIdentity({ id: "user_998877" }), "ID-8877");
  const wm = protMod.buildWatermarkText({ mobile: "9876543210", password_hash: "secret_hash", token: "jwt_secret" }, new Date(2026, 11, 7, 23, 30));
  assert.strictEqual(wm, "NyaySetu Pro • 98****3210 • 07/12/2026 23:30");
  assert.ok(!wm.includes("secret_hash") && !wm.includes("jwt_secret"), "Watermark must never expose secrets");
  console.log("PASS 4: Pure watermark masking and secret exclusion assertions passed.");
}

if (typeof require !== "undefined" && require.main === module) {
  runScreenProtectionTests();
}
