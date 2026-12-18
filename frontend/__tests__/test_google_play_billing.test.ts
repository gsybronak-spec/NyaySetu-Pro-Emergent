import assert from "assert";
import crypto from "crypto";
import fs from "fs";
import path from "path";
import {
  DEFAULT_PLANS,
  filterAllowedPlans,
  getCachedPlans,
  setCachedPlans,
} from "../src/constants/plans";
import {
  getEnabledAndroidSkus,
  getObfuscatedAccountId,
  getPlanIdForPlaySku,
  getPlaySkuForPlan,
  GOOGLE_PLAY_PACKAGE_NAME,
  GOOGLE_PLAY_PRODUCTS,
  resolveAndroidPlanDisplay,
  sha256Hex,
} from "../src/constants/playProducts";
import { createPlayBillingController, type PlayIapAdapter } from "../src/services/playBillingCore";

const FRONTEND = path.resolve(__dirname, "..");

function createMockIap(singleDisplayPrice = "₹9.00") {
  let purchaseCb: ((p: any) => void) | null = null;
  let errorCb: ((e: any) => void) | null = null;
  const finishCalls: any[] = [];
  const requestCalls: any[] = [];
  let availablePurchases: any[] = [];
  let fetchedProducts: any[] = [
    { id: "nyaysetu_credits_9", displayPrice: singleDisplayPrice, currency: "INR", price: singleDisplayPrice.includes("10") ? 10 : 9 },
    { id: "nyaysetu_credits_299", displayPrice: "₹299.00", currency: "INR", price: 299 },
    { id: "nyaysetu_credits_499", displayPrice: "₹499.00", currency: "INR", price: 499 },
  ];

  const adapter: PlayIapAdapter = {
    initConnection: async () => true,
    fetchProducts: async () => fetchedProducts,
    requestPurchase: async (req) => {
      requestCalls.push(req);
      return req;
    },
    getAvailablePurchases: async () => availablePurchases,
    finishTransaction: async (req) => {
      finishCalls.push(req);
      return true;
    },
    purchaseUpdatedListener: (cb) => {
      purchaseCb = cb;
      return { remove: () => { purchaseCb = null; } };
    },
    purchaseErrorListener: (cb) => {
      errorCb = cb;
      return { remove: () => { errorCb = null; } };
    },
  };

  return {
    adapter,
    finishCalls,
    requestCalls,
    setProducts: (list: any[]) => { fetchedProducts = list; },
    setAvailablePurchases: (list: any[]) => { availablePurchases = list; },
    emitPurchase: (p: any) => { purchaseCb?.(p); },
    emitError: (e: any) => { errorCb?.(e); },
  };
}

export async function runGooglePlayBillingTests() {
  console.log("=== EXECUTING GOOGLE PLAY BILLING FRONTEND TESTS (3-PLAN CATALOG) ===");

  // 1. Authoritative 3-plan catalog & exact credit quantities (₹999 completely removed)
  assert.strictEqual(GOOGLE_PLAY_PACKAGE_NAME, "com.emergent.nyaysetupro.l2myp0");
  assert.deepStrictEqual(
    DEFAULT_PLANS.map((p) => p.id),
    ["single", "plan_299", "plan_499"]
  );
  assert.deepStrictEqual(
    Object.keys(GOOGLE_PLAY_PRODUCTS),
    ["single", "plan_299", "plan_499"]
  );
  assert.strictEqual((GOOGLE_PLAY_PRODUCTS as any).plan_999, undefined);
  assert.strictEqual(getPlaySkuForPlan("plan_999"), null);
  assert.strictEqual(getPlanIdForPlaySku("nyaysetu_credits_999"), null);

  // Stale plan_999 stripped by plan cache filter
  setCachedPlans([
    ...DEFAULT_PLANS,
    { id: "plan_999", name: "Old 999", price: 999, credits: 1111, popular: false, per_template: 0.9 },
  ]);
  assert.deepStrictEqual(getCachedPlans().map((p) => p.id), ["single", "plan_299", "plan_499"]);
  assert.strictEqual(filterAllowedPlans([{ id: "single" }, { id: "plan_999" }]).length, 1);

  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.single.productId, "nyaysetu_credits_9");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.single.credits, 1);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.single.enabledOnAndroid, true);

  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_299.productId, "nyaysetu_credits_299");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_299.credits, 51);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_299.enabledOnAndroid, true);

  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_499.productId, "nyaysetu_credits_499");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_499.credits, 251);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_499.enabledOnAndroid, true);

  const enabledSkus = getEnabledAndroidSkus();
  assert.deepStrictEqual(enabledSkus, [
    "nyaysetu_credits_9",
    "nyaysetu_credits_299",
    "nyaysetu_credits_499",
  ]);
  assert.strictEqual(getPlanIdForPlaySku("nyaysetu_credits_9"), "single");
  assert.strictEqual(getPlanIdForPlaySku("nyaysetu_credits_499"), "plan_499");

  const sampleUid = "6f0354f8-31d5-420b-92c8-f6fe0f4f69b7";
  assert.strictEqual(
    sha256Hex(sampleUid),
    crypto.createHash("sha256").update(sampleUid).digest("hex")
  );
  assert.strictEqual(getObfuscatedAccountId(sampleUid)?.length, 64);

  // 2. Display pricing reflects Google Play's returned displayPrice (₹9 or ₹10 for single)
  const storeMap9 = {
    nyaysetu_credits_9: { id: "nyaysetu_credits_9", displayPrice: "₹9.00" },
    nyaysetu_credits_299: { id: "nyaysetu_credits_299", displayPrice: "$3.99" },
  };
  const storeMap10 = {
    nyaysetu_credits_9: { id: "nyaysetu_credits_9", displayPrice: "₹10.00" },
  };
  const dispSingle9 = resolveAndroidPlanDisplay({ id: "single", credits: 1 }, storeMap9, false, null, "en");
  assert.strictEqual(dispSingle9.enabled, true);
  assert.strictEqual(dispSingle9.priceLabel, "₹9.00");

  const dispSingle10 = resolveAndroidPlanDisplay({ id: "single", credits: 1 }, storeMap10, false, null, "en");
  assert.strictEqual(dispSingle10.enabled, true);
  assert.strictEqual(dispSingle10.priceLabel, "₹10.00");

  const disp299 = resolveAndroidPlanDisplay({ id: "plan_299", credits: 51 }, storeMap9, false, null, "en");
  assert.strictEqual(disp299.enabled, true);
  assert.strictEqual(disp299.priceLabel, "$3.99");

  const disp499Missing = resolveAndroidPlanDisplay({ id: "plan_499", credits: 251 }, storeMap9, false, null, "en");
  assert.strictEqual(disp499Missing.enabled, false);
  assert.strictEqual(disp499Missing.priceLabel, "Unavailable");

  // 3. Successful Single Pack (`nyaysetu_credits_9`) & Plan 299 purchase + duplicate callback deduplication
  {
    const mockIap = createMockIap("₹10.00");
    const events: string[] = [];
    let currentBal = 10;
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async (payload) => {
        events.push(`verify:${payload.product_id}`);
        assert.strictEqual(
          mockIap.finishCalls.some((c) => c.purchase?.productId === payload.product_id),
          false,
          "must verify before finishTransaction for this product"
        );
        const add = payload.product_id === "nyaysetu_credits_9" ? 1 : 51;
        currentBal += add;
        return { success: true, verified: true, already_processed: false, balance: currentBal, transaction_id: "gp_tx_1" };
      },
      onBalanceUpdated: (bal) => events.push(`balance:${bal}`),
    });

    await ctrl.connectAndLoadProducts(true);
    assert.strictEqual(ctrl.getState().storeProducts.nyaysetu_credits_9.displayPrice, "₹10.00");

    // Buy Single Pack (1 credit)
    const pSingle = ctrl.purchasePlan("single", sampleUid);
    await new Promise((r) => setTimeout(r, 15));
    mockIap.emitPurchase({
      productId: "nyaysetu_credits_9",
      purchaseToken: "tok_single_ok_1",
      purchaseState: "purchased",
      transactionId: "GPA.SINGLE.1",
    });
    const resSingle = await pSingle;
    assert.strictEqual(resSingle.success, true);
    assert.strictEqual(resSingle.balance, 11);

    // Buy Starter Pack (51 credits) + duplicate callbacks + concurrent click guard
    const purchasePromise = ctrl.purchasePlan("plan_299", sampleUid);
    await new Promise((r) => setTimeout(r, 15));
    assert.strictEqual(mockIap.requestCalls[1].request.google.obfuscatedAccountId, sha256Hex(sampleUid));

    await assert.rejects(() => ctrl.purchasePlan("plan_499", sampleUid), /currently in progress/i);

    const purchaseObj = {
      productId: "nyaysetu_credits_299",
      purchaseToken: "tok_android_ok_1",
      purchaseState: "purchased",
      transactionId: "GPA.1234",
    };
    mockIap.emitPurchase(purchaseObj);
    mockIap.emitPurchase(purchaseObj);

    const out = await purchasePromise;
    assert.strictEqual(out.success, true);
    assert.strictEqual(out.balance, 62);
    assert.strictEqual(mockIap.finishCalls.length, 2);
    assert.strictEqual(events.filter((e) => e.startsWith("verify:")).length, 2);
    ctrl.dispose();
  }

  // 4. Pending purchase -> NO verify/credits & NO finishTransaction
  {
    const mockIap = createMockIap();
    let verifyCalls = 0;
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async () => {
        verifyCalls++;
        return { success: false, pending: true };
      },
    });
    await ctrl.connectAndLoadProducts(true);
    const p = ctrl.purchasePlan("plan_499", sampleUid);
    await new Promise((r) => setTimeout(r, 15));
    mockIap.emitPurchase({
      productId: "nyaysetu_credits_499",
      purchaseToken: "tok_android_pending_1",
      purchaseState: "pending",
    });
    const out = await p;
    assert.strictEqual(out.pending, true);
    assert.strictEqual(out.success, false);
    assert.strictEqual(verifyCalls, 0);
    assert.strictEqual(mockIap.finishCalls.length, 0);
    assert.ok(ctrl.getState().pendingMessage);
    ctrl.dispose();
  }

  // 5. User cancellation clears lock without crashing
  {
    const mockIap = createMockIap();
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async () => ({}),
    });
    await ctrl.connectAndLoadProducts(true);
    const p = ctrl.purchasePlan("plan_299", sampleUid);
    await new Promise((r) => setTimeout(r, 15));
    mockIap.emitError({ code: "user-cancelled", message: "User cancelled" });
    const out = await p;
    assert.strictEqual(out.cancelled, true);
    assert.strictEqual(out.success, false);
    assert.strictEqual(ctrl.getState().buyingPlanId, null);
    ctrl.dispose();
  }

  // 6. Backend verification failure -> NEVER calls finishTransaction + recovers on resume
  {
    const mockIap = createMockIap();
    const pendingPlayPurchase = {
      productId: "nyaysetu_credits_499",
      purchaseToken: "tok_android_retry_499",
      purchaseState: "purchased",
      transactionId: "GPA.RETRY.499",
    };
    let shouldSucceed = false;
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async () => {
        if (!shouldSucceed) throw new Error("Temporary 502 from verification server");
        return { success: true, verified: true, already_processed: false, balance: 261 };
      },
    });
    await ctrl.connectAndLoadProducts(true);
    const p = ctrl.purchasePlan("plan_499", sampleUid);
    const rejectAssertion = assert.rejects(p, /502/);
    await new Promise((r) => setTimeout(r, 15));
    mockIap.emitPurchase(pendingPlayPurchase);
    await rejectAssertion;
    assert.strictEqual(mockIap.finishCalls.length, 0, "must not consume when backend verify failed");

    // App resumes and reconciles
    mockIap.setAvailablePurchases([pendingPlayPurchase]);
    shouldSucceed = true;
    await ctrl.reconcileAvailablePurchases();
    assert.strictEqual(mockIap.finishCalls.length, 1, "must consume on successful recovery");
    assert.strictEqual(ctrl.getState().lastVerifiedBalance, 261);
    ctrl.dispose();
  }

  // 7. Removed plan_999 cannot be initiated on Android
  {
    const mockIap = createMockIap();
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async () => ({}),
    });
    await assert.rejects(() => ctrl.purchasePlan("plan_999", sampleUid), /unsupported/i);
    assert.strictEqual(mockIap.requestCalls.length, 0);
    ctrl.dispose();
  }

  // 8. Static platform separation, autolinking exclusion, and zero plan_999 in runtime code
  const filesWithoutNativeRazorpay = [
    "app/(tabs)/subscription.tsx",
    "app/(tabs)/profile.tsx",
    "src/components/PlanPurchaseModal.tsx",
    "src/components/RazorpayCheckoutButton.tsx",
    "src/utils/razorpayCheckout.ts",
  ];
  for (const rel of filesWithoutNativeRazorpay) {
    const content = fs.readFileSync(path.join(FRONTEND, rel), "utf8");
    assert.ok(
      !content.includes("react-native-razorpay"),
      `${rel} must never reference react-native-razorpay`
    );
  }
  const webRz = fs.readFileSync(path.join(FRONTEND, "src/utils/razorpayCheckout.web.ts"), "utf8");
  assert.ok(webRz.includes("razorpayCreateOrder") && webRz.includes("razorpayVerify"));

  const rnCfg = fs.readFileSync(path.join(FRONTEND, "react-native.config.js"), "utf8");
  assert.ok(rnCfg.includes("react-native-razorpay") && rnCfg.includes("android: null"));

  const appJson = JSON.parse(fs.readFileSync(path.join(FRONTEND, "app.json"), "utf8"));
  assert.ok(appJson.expo.plugins.includes("expo-iap"), "app.json plugins must include expo-iap");

  const playProdSrc = fs.readFileSync(path.join(FRONTEND, "src/constants/playProducts.ts"), "utf8");
  assert.ok(!playProdSrc.includes("nyaysetu_credits_999"), "nyaysetu_credits_999 must be removed");

  console.log("PASS: All 3-plan Google Play Billing frontend unit & platform-separation checks passed!");
}
