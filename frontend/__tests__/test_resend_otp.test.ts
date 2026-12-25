import assert from "assert";
import fs from "fs";
import path from "path";

const FRONTEND = path.resolve(__dirname, "..");

function read(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND, relPath), "utf8");
}

export function runResendOtpTests() {
  console.log("=== EXECUTING RESEND OTP & FIREBASE PHONE AUTH TESTS ===");

  const cooldownHook = read("src/hooks/useResendCooldown.ts");
  assert.ok(cooldownHook.includes("export function useResendCooldown"), "useResendCooldown export missing");
  assert.ok(cooldownHook.includes("Date.now()"), "Cooldown must use monotonic timestamp delta");
  assert.ok(cooldownHook.includes("clearInterval"), "Cooldown must clear interval cleanly");

  const resendRow = read("src/components/ResendOtpRow.tsx");
  assert.ok(resendRow.includes("Resend OTP in {cooldown}s"), "Must show live countdown text");
  assert.ok(resendRow.includes("Resend OTP"), "Must show Resend OTP action when ready");
  assert.ok(resendRow.includes("${testIdPrefix}-resend-otp-button"), "Resend button testID required");
  assert.ok(resendRow.includes("${testIdPrefix}-resend-otp-disabled"), "Cooldown disabled testID required");
  assert.ok(resendRow.includes("Change mobile number"), "Change mobile number link required");

  const fbAuth = read("src/hooks/useFirebaseAuth.ts");
  assert.ok(
    fbAuth.includes("forceResend = false"),
    "firebaseSendPhoneOtp must accept forceResend parameter"
  );
  assert.ok(
    fbAuth.includes("auth.signInWithPhoneNumber(`+91${mobile10}`, Boolean(forceResend))"),
    "Native Android/iOS resend must call auth.signInWithPhoneNumber with forceResend boolean so mForceResendingToken is preserved"
  );
  assert.ok(
    fbAuth.includes("clearActiveVerifier();") && fbAuth.includes("'expired-callback'") && fbAuth.includes("'error-callback'"),
    "Web OTP flow must clear verifier before every request and clean up on expired/error callbacks"
  );
  assert.ok(fbAuth.includes("export function mapPhoneOtpError"), "Shared mapPhoneOtpError helper missing");
  assert.ok(
    fbAuth.includes("pendingConfirmation = null;"),
    "firebaseSendPhoneOtp must clear stale pendingConfirmation before starting a new request"
  );

  const signup = read("app/(auth)/signup.tsx");
  assert.ok(signup.includes("useResendCooldown(60)"), "Signup must enforce 60s OTP resend cooldown");
  assert.ok(signup.includes("() => sendOtp(false)"), "Initial Send OTP button must invoke sendOtp(false)");
  assert.ok(signup.includes("() => sendOtp(true)"), "Resend OTP must invoke sendOtp(true)");
  assert.ok(signup.includes('testIdPrefix="signup"'), "Signup must render ResendOtpRow with testIdPrefix='signup'");
  assert.ok(
    signup.indexOf("recaptchaAnchorRef as any") > signup.indexOf("<ResendOtpRow"),
    "recaptchaAnchorRef must stay mounted outside the !otpSent branch so web Resend OTP works"
  );

  const otp = read("app/(auth)/otp.tsx");
  assert.ok(otp.includes("useResendCooldown(60)"), "Login OTP screen must enforce 60s resend cooldown");
  assert.ok(otp.includes("startCooldown(60)"), "Login OTP screen must start 60s cooldown on mount/resend");
  assert.ok(otp.includes("firebaseSendPhoneOtp"), "Login OTP screen must support Firebase resend");
  assert.ok(otp.includes("signInOtp"), "Login OTP screen must preserve backend OTP resend fallback");
  assert.ok(otp.includes('testIdPrefix="otp"'), "Login OTP screen must render ResendOtpRow with testIdPrefix='otp'");
  assert.ok(otp.includes("destroyFirebaseRecaptcha"), "Login OTP screen must clean up reCAPTCHA on unmount");

  console.log("ALL RESEND OTP & FIREBASE PHONE AUTH TESTS PASSED.");
}
