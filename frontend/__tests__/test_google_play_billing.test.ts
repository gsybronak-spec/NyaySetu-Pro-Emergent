import assert from "assert";
import crypto from "crypto";
import fs from "fs";
import path from "path";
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

function createMockIap() {
  let purchaseCb: ((p: any) => void) | null = null;
  let errorCb: ((e: any) => void) | null = null;
  const finishCalls: any[] = [];
  const requestCalls: any[] = [];
  let availablePurchases: any[] = [];
  let fetchedProducts: any[] = [
    { id: "nyaysetu_credits_299", displayPrice: "₹299.00", currency: "INR", price: 299 },
    { id: "nyaysetu_credits_499", displayPrice: "₹499.00", currency: "INR", price: 499 },
    { id: "nyaysetu_credits_999", displayPrice: "₹999.00", currency: "INR", price: 999 },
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
  console.log("=== EXECUTING GOOGLE PLAY BILLING FRONTEND TESTS ===");

  // 1. Authoritative SKU mapping & exact credit quantities & single pack disabled guard
  assert.strictEqual(GOOGLE_PLAY_PACKAGE_NAME, "com.emergent.nyaysetupro.l2myp0");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.single.productId, "nyaysetu_credits_9");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.single.credits, 1);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.single.enabledOnAndroid, false);

  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_299.productId, "nyaysetu_credits_299");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_299.credits, 51);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_299.enabledOnAndroid, true);

  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_499.productId, "nyaysetu_credits_499");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_499.credits, 251);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_499.enabledOnAndroid, true);

  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_999.productId, "nyaysetu_credits_999");
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_999.credits, 1111);
  assert.strictEqual(GOOGLE_PLAY_PRODUCTS.plan_999.enabledOnAndroid, true);

  const enabledSkus = getEnabledAndroidSkus();
  assert.deepStrictEqual(enabledSkus, [
    "nyaysetu_credits_299",
    "nyaysetu_credits_499",
    "nyaysetu_credits_999",
  ]);
  assert.ok(!enabledSkus.includes("nyaysetu_credits_9"), "₹9 SKU must stay disabled on Android");
  assert.strictEqual(getPlanIdForPlaySku("nyaysetu_credits_499"), "plan_499");
  assert.strictEqual(getPlaySkuForPlan("plan_999")?.credits, 1111);

  // Verify pure-TS SHA-256 matches Node crypto sha256 exactly
  const sampleUid = "6f0354f8-31d5-420b-92c8-f6fe0f4f69b7";
  assert.strictEqual(
    sha256Hex(sampleUid),
    crypto.createHash("sha256").update(sampleUid).digest("hex")
  );
  assert.strictEqual(getObfuscatedAccountId(sampleUid)?.length, 64);

  // 2. Display pricing must come ONLY from Play Billing (never hardcoded on Android)
  const storeMap = {
    nyaysetu_credits_299: { id: "nyaysetu_credits_299", displayPrice: "$3.99" },
  };
  const disp299 = resolveAndroidPlanDisplay({ id: "plan_299", credits: 51 }, storeMap, false, null, "en");
  assert.strictEqual(disp299.enabled, true);
  assert.strictEqual(disp299.priceLabel, "$3.99");

  const disp499Missing = resolveAndroidPlanDisplay({ id: "plan_499", credits: 251 }, storeMap, false, null, "en");
  assert.strictEqual(disp499Missing.enabled, false);
  assert.strictEqual(disp499Missing.priceLabel, "Unavailable");

  const dispSingle = resolveAndroidPlanDisplay({ id: "single", credits: 1 }, storeMap, false, null, "en");
  assert.strictEqual(dispSingle.enabled, false);
  assert.strictEqual(dispSingle.isSingleDisabled, true);

  // 3. Successful purchase -> verify BEFORE consume -> updates balance
  {
    const mockIap = createMockIap();
    const events: string[] = [];
    let currentBal = 10;
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async (payload) => {
        events.push(`verify:${payload.product_id}`);
        assert.strictEqual(mockIap.finishCalls.length, 0, "must verify before calling finishTransaction");
        currentBal += 51;
        return { success: true, verified: true, already_processed: false, balance: currentBal, transaction_id: "gp_tx_1" };
      },
      onBalanceUpdated: (bal) => events.push(`balance:${bal}`),
    });

    await ctrl.connectAndLoadProducts(true);
    const purchasePromise = ctrl.purchasePlan("plan_299", sampleUid);
    // Wait a tick for async requestPurchase launch
    await new Promise((r) => setTimeout(r, 15));
    assert.strictEqual(mockIap.requestCalls.length, 1);
    assert.strictEqual(mockIap.requestCalls[0].request.google.obfuscatedAccountId, sha256Hex(sampleUid));

    // Concurrent second purchase click must fail fast
    await assert.rejects(() => ctrl.purchasePlan("plan_499", sampleUid), /currently in progress/i);

    // Emit duplicate purchase callbacks simultaneously -> only 1 verify and 1 finishTransaction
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
    assert.strictEqual(out.cancelled, false);
    assert.strictEqual(out.pending, false);
    assert.strictEqual(out.balance, 61);
    assert.strictEqual(mockIap.finishCalls.length, 1);
    assert.strictEqual(mockIap.finishCalls[0].isConsumable, true);
    assert.strictEqual(events.filter((e) => e.startsWith("verify:")).length, 1);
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
      productId: "nyaysetu_credits_999",
      purchaseToken: "tok_android_retry_999",
      purchaseState: "purchased",
      transactionId: "GPA.RETRY.999",
    };
    let shouldSucceed = false;
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async () => {
        if (!shouldSucceed) throw new Error("Temporary 502 from verification server");
        return { success: true, verified: true, already_processed: false, balance: 1121 };
      },
    });
    await ctrl.connectAndLoadProducts(true);
    const p = ctrl.purchasePlan("plan_999", sampleUid);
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
    assert.strictEqual(ctrl.getState().lastVerifiedBalance, 1121);
    ctrl.dispose();
  }

  // 7. Disabled ₹9 single SKU cannot purchase on Android
  {
    const mockIap = createMockIap();
    const ctrl = createPlayBillingController({
      isAndroid: () => true,
      isAuthenticated: async () => true,
      getAdapter: () => mockIap.adapter,
      verifyPurchase: async () => ({}),
    });
    await assert.rejects(() => ctrl.purchasePlan("single", sampleUid), /unavailable/i);
    assert.strictEqual(mockIap.requestCalls.length, 0);
    ctrl.dispose();
  }

  // 8. Static platform separation & config checks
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

  console.log("PASS: All Google Play Billing frontend unit & platform-separation checks passed!");
}
