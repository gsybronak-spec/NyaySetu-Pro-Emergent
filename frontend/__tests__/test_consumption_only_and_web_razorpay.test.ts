import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  CREDIT_PURCHASE_INFO_MESSAGE,
  CREDIT_PURCHASE_INFO_TITLE,
  DEFAULT_PLANS,
  filterAllowedPlans,
} from "../src/constants/plans";
import {
  buyPlanWithWebRazorpay,
  isWebRazorpayEnabled,
  runWebRazorpayOrderCheckout,
} from "../src/utils/razorpayCheckout";

const FRONTEND = path.resolve(__dirname, "..");

function readFrontend(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND, relPath), "utf8");
}

function listFilesRecursive(dir: string): string[] {
  const out: string[] = [];
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...listFilesRecursive(full));
    } else if (/\.(ts|tsx|js|jsx|json)$/.test(entry.name)) {
      out.push(full);
    }
  }
  return out;
}

export async function runConsumptionOnlyAndWebRazorpayTests() {
  console.log("=== EXECUTING ANDROID CONSUMPTION-ONLY & WEB RAZORPAY TESTS ===");

  // 1. Plans catalog keeps exact 3 plans and excludes plan_999
  assert.deepEqual(
    DEFAULT_PLANS.map((p) => p.id),
    ["single", "plan_299", "plan_499"]
  );
  assert.equal(DEFAULT_PLANS.find((p) => p.id === "single")?.credits, 1);
  assert.equal(DEFAULT_PLANS.find((p) => p.id === "plan_299")?.credits, 51);
  assert.equal(DEFAULT_PLANS.find((p) => p.id === "plan_499")?.credits, 251);
  assert.equal(
    DEFAULT_PLANS.some((p) => (p.id as string) === "plan_999"),
    false,
    "plan_999 must stay removed"
  );
  const filtered = filterAllowedPlans([
    ...DEFAULT_PLANS,
    { id: "plan_999", credits: 1111, price: 999, active: true },
  ]);
  assert.deepEqual(
    filtered.map((p) => p.id),
    ["single", "plan_299", "plan_499"]
  );

  // 2. Exact informational EN & GU copy (non-clickable plain text)
  const expectedEn =
    "To purchase credits, visit our website at nyaysetupro.in. Log in using your existing account ID and password, purchase credits on the website, and then use those credits in the Nyaay Setu Pro app by logging in with the same account.";
  const expectedGu =
    "ક્રેડિટ ખરીદવા માટે અમારી વેબસાઇટ nyaysetupro.in ની મુલાકાત લો. તમારા હાલના ID અને Password વડે Login કરો અને વેબસાઇટ પર ક્રેડિટ ખરીદો. ત્યારબાદ એ જ એકાઉન્ટથી Nyaay Setu Pro એપમાં Login કરીને તમારા ક્રેડિટનો ઉપયોગ કરી શકો છો.";

  assert.equal(CREDIT_PURCHASE_INFO_TITLE.en, "Credit Purchase Information");
  assert.ok(CREDIT_PURCHASE_INFO_TITLE.gu.length > 0);
  assert.equal(CREDIT_PURCHASE_INFO_MESSAGE.en, expectedEn);
  assert.equal(CREDIT_PURCHASE_INFO_MESSAGE.gu, expectedGu);
  assert.ok(!expectedEn.includes("https://"), "Informational message must not contain a clickable URL scheme");
  assert.ok(!expectedGu.includes("https://"), "Gujarati informational message must not contain a URL scheme");

  // 3. Google Play Billing completely removed from dependencies, plugins, files, and runtime code
  const pkg = JSON.parse(readFrontend("package.json"));
  assert.equal(pkg.dependencies["expo-iap"], undefined, "expo-iap must be removed from package.json");
  assert.equal(pkg.dependencies["react-native-iap"], undefined);
  assert.equal(pkg.dependencies["expo-in-app-purchases"], undefined);

  const appJson = JSON.parse(readFrontend("app.json"));
  const plugins = JSON.stringify(appJson.expo.plugins || []);
  const permissions = appJson.expo.android?.permissions || [];
  assert.ok(!plugins.includes("expo-iap"), "app.json plugins must not include expo-iap");
  assert.ok(!permissions.includes("com.android.vending.BILLING"), "BILLING permission must not be in app.json");

  for (const deletedFile of [
    "src/services/playBilling.ts",
    "src/services/playBillingCore.ts",
    "src/constants/playProducts.ts",
  ]) {
    assert.equal(
      fs.existsSync(path.join(FRONTEND, deletedFile)),
      false,
      `${deletedFile} must be deleted`
    );
  }

  const runtimeFiles = [
    ...listFilesRecursive(path.join(FRONTEND, "src")),
    ...listFilesRecursive(path.join(FRONTEND, "app")),
  ];
  const forbiddenPatterns = [
    "playBilling",
    "playProducts",
    "expo-iap",
    "googlePlayVerify",
    "googlePlayConfig",
    "reconcileAndroidPlayPurchases",
    "nyaysetu_credits_",
    "com.android.vending.BILLING",
  ];
  for (const absPath of runtimeFiles) {
    const content = fs.readFileSync(absPath, "utf8");
    const rel = path.relative(FRONTEND, absPath);
    for (const pat of forbiddenPatterns) {
      assert.equal(
        content.includes(pat),
        false,
        `Runtime file ${rel} must not contain leftover Play Billing reference "${pat}"`
      );
    }
  }

  // 4. Platform guards in Android consumption screens (no purchase CTA, no payment links, no prices)
  const subscriptionSrc = readFrontend("app/(tabs)/subscription.tsx");
  const isWebSplitIdx = subscriptionSrc.indexOf("if (!isWeb) {");
  const webSectionIdx = subscriptionSrc.indexOf("// ------------------------- WEBSITE");
  assert.ok(isWebSplitIdx > -1 && webSectionIdx > isWebSplitIdx, "subscription.tsx must split explicitly on if (!isWeb) { before web UI");
  const nativeOnlySubscriptionBlock = subscriptionSrc.slice(isWebSplitIdx, webSectionIdx);
  assert.ok(nativeOnlySubscriptionBlock.includes('testID="credit-purchase-info"'));
  assert.ok(nativeOnlySubscriptionBlock.includes("CREDIT_PURCHASE_INFO_TITLE"));
  assert.ok(nativeOnlySubscriptionBlock.includes("CREDIT_PURCHASE_INFO_MESSAGE"));
  assert.ok(nativeOnlySubscriptionBlock.includes('testID="wallet-refresh-btn"'));
  assert.ok(nativeOnlySubscriptionBlock.includes('testID="txn-link"'));
  for (const forbidden of [
    "buyPlanWithWebRazorpay",
    "RazorpayCheckoutButton",
    "Linking.openURL",
    "https://",
    "plan-card-",
    "₹9",
    "₹10",
    "₹299",
    "₹499",
  ]) {
    assert.equal(
      nativeOnlySubscriptionBlock.includes(forbidden),
      false,
      `Android subscription UI must not include "${forbidden}"`
    );
  }

  const modalSrc = readFrontend("src/components/PlanPurchaseModal.tsx");
  const modalNativeIdx = modalSrc.indexOf("{!isWeb ? (");
  const modalWebBranchIdx = modalSrc.indexOf(") : loading ? (");
  assert.ok(modalNativeIdx > -1 && modalWebBranchIdx > modalNativeIdx, "PlanPurchaseModal.tsx must handle !isWeb cleanly");
  const modalNativeBlock = modalSrc.slice(modalNativeIdx, modalWebBranchIdx);
  assert.ok(modalNativeBlock.includes('testID="modal-credit-purchase-info"'));
  assert.ok(modalNativeBlock.includes('testID="modal-refresh-wallet"'));
  assert.ok(modalNativeBlock.includes("CREDIT_PURCHASE_INFO_TITLE"));
  assert.ok(modalNativeBlock.includes("CREDIT_PURCHASE_INFO_MESSAGE"));
  for (const forbidden of [
    "buyPlanWithWebRazorpay",
    "RazorpayCheckoutButton",
    "Linking.openURL",
    "https://",
    "₹299",
    "₹499",
  ]) {
    assert.equal(
      modalNativeBlock.includes(forbidden),
      false,
      `Android PlanPurchaseModal must not include "${forbidden}"`
    );
  }

  // 5. Navigation, profile, template 402 notice, guide, auth resume sync
  const profileSrc = readFrontend("app/(tabs)/profile.tsx");
  assert.ok(profileSrc.includes('Platform.OS === "web"'));
  assert.ok(profileSrc.includes("Credit Wallet"));
  const profileNativeLine = profileSrc
    .split("\n")
    .find((line) => line.includes("Credit Wallet:"));
  assert.ok(profileNativeLine && !profileNativeLine.includes("Buy Credits"));
  const plansFetchIdx = profileSrc.indexOf("api.plans()");
  const webGuardIdx = profileSrc.indexOf('if (Platform.OS === "web")');
  assert.ok(webGuardIdx > -1 && plansFetchIdx > webGuardIdx, "profile.tsx must gate api.plans() behind Platform.OS === web");

  const homeSrc = readFrontend("app/(tabs)/home.tsx");
  const sidebarSrc = readFrontend("src/components/DesktopSidebar.tsx");
  assert.ok(homeSrc.includes("Credit Wallet"));
  assert.ok(sidebarSrc.includes("Credit Wallet"));

  const templateSrc = readFrontend("app/template/[id].tsx");
  assert.ok(templateSrc.includes("nyaysetupro.in"));
  assert.ok(templateSrc.includes("PlanPurchaseModal"));
  assert.ok(templateSrc.includes("user?.wallet_balance"));
  assert.ok(!/No credits remaining.*https:\/\//i.test(templateSrc));

  const authSrc = readFrontend("src/context/AuthContext.tsx");
  assert.ok(authSrc.includes("void syncWallet(true)"), "AppState resume on mobile must refresh backend wallet");

  // 6. Native razorpayCheckout stub strictly blocks mobile checkout & mentions no Play Billing
  const nativeStubSrc = readFrontend("src/utils/razorpayCheckout.ts");
  assert.ok(!/google play|play billing/i.test(nativeStubSrc));
  assert.equal(isWebRazorpayEnabled(), false);
  await assert.rejects(
    () => buyPlanWithWebRazorpay("plan_299", null),
    /not available in the mobile app/i
  );
  await assert.rejects(
    () => runWebRazorpayOrderCheckout({ order_id: "order_test_123" }),
    /not available in the mobile app/i
  );

  // 7. react-native.config.js excludes react-native-razorpay on Android; web checkout uses Razorpay API
  const rnConfigSrc = readFrontend("react-native.config.js");
  assert.ok(rnConfigSrc.includes('"react-native-razorpay"') && rnConfigSrc.includes("android: null"));

  const razorpayHelperSrc = readFrontend("src/utils/razorpay.ts");
  assert.ok(razorpayHelperSrc.includes("https://checkout.razorpay.com/v1/checkout.js"));
  const webCheckoutSrc = readFrontend("src/utils/razorpayCheckout.web.ts");
  assert.ok(webCheckoutSrc.includes("api.razorpayCreateOrder"));
  assert.ok(webCheckoutSrc.includes("api.razorpayVerify"));
  assert.ok(
    subscriptionSrc.includes("buyPlanWithWebRazorpay") &&
      subscriptionSrc.includes("isWebRazorpayEnabled") &&
      subscriptionSrc.includes("refreshAuth") &&
      subscriptionSrc.includes("!isWeb")
  );
  assert.ok(
    modalSrc.includes("buyPlanWithWebRazorpay") &&
      modalSrc.includes("isWebRazorpayEnabled") &&
      modalSrc.includes("refreshAuth")
  );
  assert.ok(!subscriptionSrc.includes("plan_999") && !modalSrc.includes("plan_999"));

  // 8. Legal docs reflect website-only Razorpay & Android consumption-only model consistently
  const legalSrc = readFrontend("src/data/legalDocs.ts");
  assert.ok(!/Android.*Google Play Billing/i.test(legalSrc));
  assert.ok(!/offered in the app/i.test(legalSrc), "Terms must not say credit packs are offered in the app");
  assert.ok(!/not automated in the app/i.test(legalSrc) && !/not automated inside the app/i.test(legalSrc));
  assert.ok(legalSrc.includes("nyaysetupro.in"));
  assert.ok(legalSrc.includes("consumption-only"));

  console.log("PASS: All Android consumption-only & Web Razorpay frontend checks passed!");
}

if (require.main === module) {
  runConsumptionOnlyAndWebRazorpayTests().catch((err) => {
    console.error("FAIL:", err);
    process.exit(1);
  });
}
