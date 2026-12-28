import assert from "assert";
import fs from "fs";
import Module from "module";
import path from "path";

const FRONTEND = path.resolve(__dirname, "..");

function loadUseFirebaseAuth(opts: {
  platformOs: "android" | "web";
  nativeMod: any;
  webConfigured?: boolean;
  webFirebaseAuth?: any;
}) {
  const sucrase = require(path.join(FRONTEND, "node_modules/sucrase"));
  const filePath = path.join(FRONTEND, "src/hooks/useFirebaseAuth.ts");
  const code = sucrase.transform(fs.readFileSync(filePath, "utf8"), {
    transforms: ["typescript", "imports"],
    filePath,
  }).code;

  const origLoad = (Module as any)._load;
  (Module as any)._load = function (request: string, parent: any, isMain: boolean) {
    if (request === "react-native") return { Platform: { OS: opts.platformOs } };
    if (request === "@react-native-firebase/auth") return opts.nativeMod;
    if (request === "firebase/auth") return opts.webFirebaseAuth || {};
    if (request === "@/src/firebase/config") {
      return {
        firebaseConfigured: Boolean(opts.webConfigured),
        getFirebaseAuth: () => (opts.webConfigured ? { web: true } : null),
      };
    }
    return origLoad.call(this, request, parent, isMain);
  };

  try {
    const mod = { exports: {} as any };
    const fn = new Function("exports", "require", "module", code);
    fn(mod.exports, (r: string) => (Module as any)._load(r, null, false), mod);
    return mod.exports;
  } finally {
    (Module as any)._load = origLoad;
  }
}

export async function runFirebaseNativeAuthTests() {
  console.log("=== EXECUTING NATIVE FIREBASE AUTH (RNFB v26 MODULAR) TESTS ===");

  // Verify installed @react-native-firebase/auth package exposes modular API without default export
  const rnfbDist = fs.readFileSync(
    path.join(FRONTEND, "node_modules/@react-native-firebase/auth/dist/module/index.js"),
    "utf8"
  );
  assert.ok(rnfbDist.includes("export function getAuth("), "Installed RNFB auth must export getAuth");
  assert.ok(rnfbDist.includes("export function signInWithPhoneNumber("), "Installed RNFB auth must export signInWithPhoneNumber");
  assert.ok(!rnfbDist.includes("export default"), "RNFB v26 has no export default (regression guard)");

  const authInstance = { _authTag: "rnfb-auth-v26" };
  const calls: string[] = [];

  // 1. Modular v26 API WITHOUT .default
  const modularAuth = loadUseFirebaseAuth({
    platformOs: "android",
    nativeMod: {
      getAuth: () => authInstance,
      signInWithPhoneNumber: async (auth: any, phone: string) => {
        assert.strictEqual(auth, authInstance);
        assert.strictEqual(phone, "+919898000001");
        calls.push("phone:" + phone);
        return {
          verificationId: "vid-1",
          confirm: async (otp: string) => {
            assert.strictEqual(otp, "654321");
            return { user: { getIdToken: async () => "fb-id-token-123" } };
          },
        };
      },
      signInWithEmailAndPassword: async (auth: any, email: string, pwd: string) => {
        assert.strictEqual(auth, authInstance);
        calls.push(`email:${email}:${pwd}`);
        return { user: { getIdToken: async () => "fb-email-token" } };
      },
      sendPasswordResetEmail: async (auth: any, email: string) => {
        assert.strictEqual(auth, authInstance);
        calls.push("reset:" + email);
      },
      verifyPasswordResetCode: async (auth: any, code: string) => {
        assert.strictEqual(auth, authInstance);
        calls.push("verify:" + code);
        return "user@example.com";
      },
      confirmPasswordReset: async (auth: any, code: string, pwd: string) => {
        assert.strictEqual(auth, authInstance);
        calls.push(`confirmReset:${code}:${pwd}`);
      },
      signOut: async (auth: any) => {
        assert.strictEqual(auth, authInstance);
        calls.push("signOut");
      },
    },
  });

  assert.strictEqual(modularAuth.isFirebaseConfigured(), true, "isFirebaseConfigured must return true for modular RNFB v26");
  const conf = await modularAuth.firebaseSendPhoneOtp("9898000001", null);
  assert.ok(conf && modularAuth.getPendingPhoneConfirmation() === conf);
  const idToken = await modularAuth.firebaseConfirmPhoneOtp(conf, "654321");
  assert.strictEqual(idToken, "fb-id-token-123");
  assert.strictEqual(modularAuth.getPendingPhoneConfirmation(), null);

  const emailRes = await modularAuth.firebaseEmailPasswordLogin("adv@example.com", "secret");
  assert.strictEqual(emailRes?.idToken, "fb-email-token");
  assert.strictEqual(await modularAuth.firebaseSendPasswordReset("adv@example.com"), true);
  assert.strictEqual(await modularAuth.firebaseVerifyPasswordResetCode("oob-1"), "user@example.com");
  await modularAuth.firebaseConfirmPasswordReset("oob-1", "NewPass123");
  await modularAuth.firebaseSignOutClient();

  assert.deepStrictEqual(calls, [
    "phone:+919898000001",
    "email:adv@example.com:secret",
    "reset:adv@example.com",
    "verify:oob-1",
    "confirmReset:oob-1:NewPass123",
    "signOut",
  ]);
  console.log("PASS 1: RNFB v26 modular Android Phone OTP, Email, Reset, SignOut verified.");

  // 2. Expo Go fallback when TurboModule is unlinked (getAuth throws)
  const expoGoFallback = loadUseFirebaseAuth({
    platformOs: "android",
    nativeMod: {
      getAuth: () => {
        throw new Error("Native module RNFBAuthModule is not registered.");
      },
    },
  });
  assert.strictEqual(expoGoFallback.isFirebaseConfigured(), false, "Expo Go without native RNFB must degrade safely to false");
  assert.strictEqual(await expoGoFallback.firebaseSendPhoneOtp("9898000001", null), null);
  console.log("PASS 2: Unlinked native module fallback verified.");

  // 3. Stale pendingConfirmation cleared before failed native OTP request
  let shouldFailNative = false;
  const nativeResetAuth = loadUseFirebaseAuth({
    platformOs: "android",
    nativeMod: {
      getAuth: () => ({
        signInWithPhoneNumber: async () => {
          if (shouldFailNative) {
            const err: any = new Error("expired");
            err.code = "auth/session-expired";
            throw err;
          }
          return { verificationId: "vid-initial" };
        },
      }),
    },
  });
  const firstConf = await nativeResetAuth.firebaseSendPhoneOtp("9898000001", null);
  assert.strictEqual(nativeResetAuth.getPendingPhoneConfirmation(), firstConf);
  shouldFailNative = true;
  await assert.rejects(() => nativeResetAuth.firebaseSendPhoneOtp("9898000002", null), { code: "auth/session-expired" });
  assert.strictEqual(nativeResetAuth.getPendingPhoneConfirmation(), null, "Failed OTP send must leave pendingConfirmation null");

  // 4. Web RecaptchaVerifier lifecycle (fresh verifier, expired/error callbacks, single retry on expired/invalid credential)
  let verifierCount = 0;
  let clearedCount = 0;
  const capturedCallbacks: any[] = [];
  let webAttempts: any[] = [];
  const webOutcomes: Array<"ok" | { code: string; message: string }> = [];

  class MockRecaptchaVerifier {
    id: number;
    destroyed = false;
    opts: any;
    constructor(_auth: any, _target: any, opts: any) {
      this.id = ++verifierCount;
      this.opts = opts;
      capturedCallbacks.push(opts);
    }
    clear() {
      this.destroyed = true;
      clearedCount++;
    }
  }

  const webAuth = loadUseFirebaseAuth({
    platformOs: "web",
    nativeMod: null,
    webConfigured: true,
    webFirebaseAuth: {
      RecaptchaVerifier: MockRecaptchaVerifier,
      signInWithPhoneNumber: async (_auth: any, phone: string, verifier: any) => {
        webAttempts.push({ phone, verifierId: verifier.id });
        const next = webOutcomes.shift() || "ok";
        if (next === "ok") return { verificationId: `web-vid-${verifier.id}` };
        const e: any = new Error(next.message);
        e.code = next.code;
        throw e;
      },
    },
  });

  // 4a. Retry once on auth/session-expired with a newly initialized verifier
  webOutcomes.push({ code: "auth/session-expired", message: "expired" }, "ok");
  const retryRes = await webAuth.firebaseSendPhoneOtp("9898000001", "recaptcha-container", false);
  assert.strictEqual(retryRes.verificationId, "web-vid-2");
  assert.strictEqual(webAttempts.length, 2, "Must retry exactly once on auth/session-expired");
  assert.notStrictEqual(webAttempts[0].verifierId, webAttempts[1].verifierId, "Retry must use a fresh verifier");
  assert.ok(typeof capturedCallbacks[0]["expired-callback"] === "function");
  assert.ok(typeof capturedCallbacks[0]["error-callback"] === "function");

  // 4b. Subsequent fresh request must NOT reuse verifier 2; expired-callback clears active verifier
  const prevCleared = clearedCount;
  capturedCallbacks[1]["expired-callback"]();
  assert.strictEqual(clearedCount, prevCleared + 1, "expired-callback must clear active verifier");
  webAttempts = [];
  webOutcomes.push("ok");
  await webAuth.firebaseSendPhoneOtp("9898000001", "recaptcha-container", false);
  assert.strictEqual(webAttempts[0].verifierId, 3, "Fresh request must create a new verifier");

  // 4c. error-callback clears active verifier
  const prevCleared2 = clearedCount;
  capturedCallbacks[2]["error-callback"]();
  assert.strictEqual(clearedCount, prevCleared2 + 1, "error-callback must clear active verifier");

  // 4d. Retry capped at 1 on repeated auth/invalid-app-credential
  webAttempts = [];
  webOutcomes.push(
    { code: "auth/invalid-app-credential", message: "bad cred 1" },
    { code: "auth/invalid-app-credential", message: "bad cred 2" }
  );
  await assert.rejects(() => webAuth.firebaseSendPhoneOtp("9898000001", "recaptcha-container", false), {
    code: "auth/invalid-app-credential",
  });
  assert.strictEqual(webAttempts.length, 2, "Retry must stop after 1 retry attempt");

  // 4e. Non-retryable error (auth/too-many-requests) must NOT retry
  webAttempts = [];
  webOutcomes.push({ code: "auth/too-many-requests", message: "rate limited" });
  await assert.rejects(() => webAuth.firebaseSendPhoneOtp("9898000001", "recaptcha-container", false), {
    code: "auth/too-many-requests",
  });
  assert.strictEqual(webAttempts.length, 1, "Non-retryable error must not retry");

  // 4f. Shared mapPhoneOtpError mappings
  assert.strictEqual(
    webAuth.mapPhoneOtpError({ code: "auth/session-expired", message: "raw" }),
    "Verification session expired. Please request a new OTP and try again."
  );
  assert.strictEqual(
    webAuth.mapPhoneOtpError({ code: "auth/invalid-app-credential", message: "raw" }),
    "Could not verify this app request. Please try again."
  );
  assert.strictEqual(
    webAuth.mapPhoneOtpError({ code: "auth/network-request-failed", message: "raw" }),
    "Network error while verifying OTP. Please check your connection and try again."
  );
  assert.strictEqual(
    webAuth.mapPhoneOtpError({ code: "auth/app-not-authorized", message: "raw" }),
    "App verification failed. Please update the app or try again later."
  );
  assert.strictEqual(
    webAuth.mapPhoneOtpError({ code: "auth/too-many-requests", message: "raw" }),
    "Too many OTP requests. Please wait a minute and try again."
  );
  // Web must safely no-op native helpers
  assert.strictEqual(await webAuth.getNativeFirebaseIdToken(true), null);
  assert.strictEqual(await webAuth.consumeAutoVerifiedNativeIdToken("9898000001"), null);
  assert.strictEqual(typeof webAuth.subscribeNativeAuthStateChanged(() => {}), "function");
  console.log("PASS 3: Web RecaptchaVerifier lifecycle, single retry, stale confirmation cleanup, and error mapping verified.");

  // 4. Phase 2 Android auto-verification & consumed-session guard
  let confirmCalls = 0;
  let currentNativeUser: any = null;
  let listenerCb: ((u: any) => void) | null = null;
  const p2Auth = loadUseFirebaseAuth({
    platformOs: "android",
    nativeMod: {
      getAuth: () => ({
        get currentUser() {
          return currentNativeUser;
        },
        signInWithPhoneNumber: async () => ({
          verificationId: "vid-p2",
          confirm: async () => {
            confirmCalls++;
            const err: any = new Error("expired");
            err.code = "auth/session-expired";
            throw err;
          },
        }),
      }),
      onAuthStateChanged: (_auth: any, cb: (u: any) => void) => {
        listenerCb = cb;
        return () => {
          listenerCb = null;
        };
      },
    },
  });

  // 4a. Matching auto-verified currentUser recovers token on auth/session-expired and marks consumed
  const p2Conf = await p2Auth.firebaseSendPhoneOtp("9898000001", null);
  currentNativeUser = {
    phoneNumber: "+919898000001",
    getIdToken: async (force?: boolean) => (force ? "auto-verified-token-fresh" : "auto-verified-token"),
  };
  assert.strictEqual(await p2Auth.firebaseConfirmPhoneOtp(p2Conf, "123456"), "auto-verified-token-fresh");
  assert.strictEqual(confirmCalls, 1);
  assert.strictEqual(p2Auth.getPendingPhoneConfirmation(), null);

  // 4b. Re-submitting consumed confirmation throws auth/session-expired without calling native confirm() again
  await assert.rejects(() => p2Auth.firebaseConfirmPhoneOtp(p2Conf, "123456"), { code: "auth/session-expired" });
  assert.strictEqual(confirmCalls, 1, "Consumed confirmation must never call native confirm() twice");

  // 4c. Wrong phone number MUST NOT recover (zero bypass)
  confirmCalls = 0;
  const p2ConfWrong = await p2Auth.firebaseSendPhoneOtp("9898000002", null);
  currentNativeUser = {
    phoneNumber: "+919999900000",
    getIdToken: async () => "wrong-user-token",
  };
  await assert.rejects(() => p2Auth.firebaseConfirmPhoneOtp(p2ConfWrong, "123456"), { code: "auth/session-expired" });
  assert.strictEqual(confirmCalls, 1);
  assert.strictEqual(await p2Auth.consumeAutoVerifiedNativeIdToken("9898000002", currentNativeUser), null);

  // 4d. subscribeNativeAuthStateChanged + consumeAutoVerifiedNativeIdToken succeeds for matching phone
  const unsub = p2Auth.subscribeNativeAuthStateChanged((u: any) => {
    currentNativeUser = u;
  });
  await p2Auth.firebaseSendPhoneOtp("9898000003", null);
  assert.ok(listenerCb, "Native onAuthStateChanged listener must register");
  (listenerCb as any)({
    phoneNumber: "+919898000003",
    getIdToken: async () => "listener-auto-token",
  });
  assert.strictEqual(await p2Auth.consumeAutoVerifiedNativeIdToken("9898000003"), "listener-auto-token");
  assert.strictEqual(await p2Auth.consumeAutoVerifiedNativeIdToken("9898000003"), null, "Auto-verified token must only be consumed once");
  assert.strictEqual(await p2Auth.getNativeFirebaseIdToken(true), "listener-auto-token");
  unsub();
  assert.strictEqual(listenerCb, null);
  console.log("PASS 4: Phase 2 Android auto-verification, matching-phone guard, consumed-session protection, and native AuthContext helper verified.");
}

if (typeof require !== "undefined" && require.main === module) {
  runFirebaseNativeAuthTests().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
