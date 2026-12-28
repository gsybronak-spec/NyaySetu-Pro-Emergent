import { Platform } from 'react-native';
import {
  ConfirmationResult,
  RecaptchaVerifier,
  User,
  confirmPasswordReset,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPhoneNumber,
  signOut as fbSignOut,
  verifyPasswordResetCode,
} from 'firebase/auth';

import { firebaseConfigured, getFirebaseAuth } from '@/src/firebase/config';

let nativeAuthMod: any = null;
if (Platform.OS !== 'web') {
  try {
    nativeAuthMod = require('@react-native-firebase/auth');
  } catch (e) {
    console.warn('React Native Firebase Auth not available', e);
  }
}

function getNativeAuth(): any | null {
  if (Platform.OS === 'web' || !nativeAuthMod) return null;
  try {
    if (typeof nativeAuthMod.getAuth === 'function') {
      return nativeAuthMod.getAuth();
    }
    if (typeof nativeAuthMod.default === 'function') {
      return nativeAuthMod.default();
    }
  } catch (e) {
    console.warn('Native Firebase Auth not initialized', e);
  }
  return null;
}

function callNativeAuth(fnName: string, authInstance: any, ...args: any[]) {
  if (typeof nativeAuthMod?.[fnName] === 'function') {
    return nativeAuthMod[fnName](authInstance, ...args);
  }
  if (typeof authInstance?.[fnName] === 'function') {
    return authInstance[fnName](...args);
  }
  throw new Error(`Native Firebase Auth method ${fnName} is unavailable`);
}

export { firebaseConfigured };

let pendingConfirmation: any | null = null;
let pendingNativeSession: { phoneE164: string; consumed: boolean; confirmation?: any } | null = null;
const consumedConfirmations = new WeakSet<object>();
let activeVerifier: RecaptchaVerifier | null = null;

function isVerifierValid(verifier: RecaptchaVerifier | null): boolean {
  if (!verifier) return false;
  if ((verifier as any).destroyed) return false;
  const container = (verifier as any).container;
  if (typeof document !== 'undefined' && container) {
    if (typeof container === 'string') {
      const el = document.getElementById(container);
      if (!el || !document.body.contains(el)) return false;
    } else if (container instanceof HTMLElement) {
      if (!document.body.contains(container)) return false;
    }
  }
  return true;
}

function resolveVerifierElement(
  verifierElement: HTMLElement | string | null
): HTMLElement | string | null {
  if (typeof document === 'undefined') return verifierElement;
  if (verifierElement && typeof verifierElement !== 'string' && (verifierElement as any).nodeType) {
    if (document.body.contains(verifierElement as HTMLElement)) {
      return verifierElement;
    }
  }
  if (typeof verifierElement === 'string') {
    const el = document.getElementById(verifierElement);
    if (el && document.body.contains(el)) return el;
  }
  const defaultEl = document.getElementById('recaptcha-container');
  if (defaultEl && document.body.contains(defaultEl)) {
    return defaultEl;
  }
  return verifierElement || 'recaptcha-container';
}

function clearActiveVerifier() {
  if (Platform.OS === 'web' && activeVerifier) {
    try {
      if (!(activeVerifier as any).destroyed) {
        activeVerifier.clear();
      }
    } catch {
    }
    activeVerifier = null;
  }
}

export function getPendingPhoneConfirmation(): any | null {
  return pendingConfirmation;
}

export function clearPendingPhoneConfirmation() {
  pendingConfirmation = null;
  pendingNativeSession = null;
}

function getNativeUserIdToken(fbUser: any, forceRefresh = false): Promise<string> {
  if (typeof fbUser?.getIdToken === 'function') {
    return fbUser.getIdToken(forceRefresh);
  }
  return nativeAuthMod.getIdToken(fbUser, forceRefresh);
}

export function getNativeFirebaseCurrentUser(): any | null {
  if (Platform.OS === 'web') return null;
  const auth = getNativeAuth();
  return auth?.currentUser ?? null;
}

export async function getNativeFirebaseIdToken(forceRefresh = true): Promise<string | null> {
  if (Platform.OS === 'web') return null;
  const fbUser = getNativeFirebaseCurrentUser();
  if (!fbUser) return null;
  return await getNativeUserIdToken(fbUser, forceRefresh);
}

export function subscribeNativeAuthStateChanged(listener: (fbUser: any | null) => void): () => void {
  if (Platform.OS === 'web') return () => {};
  const auth = getNativeAuth();
  if (!auth) return () => {};
  try {
    if (typeof nativeAuthMod?.onAuthStateChanged === 'function') {
      return nativeAuthMod.onAuthStateChanged(auth, listener);
    }
    if (typeof auth.onAuthStateChanged === 'function') {
      return auth.onAuthStateChanged(listener);
    }
  } catch (e) {
    console.warn('[useFirebaseAuth] native onAuthStateChanged failed', e);
  }
  return () => {};
}

export async function consumeAutoVerifiedNativeIdToken(
  expectedMobile10: string,
  fbUser?: any | null
): Promise<string | null> {
  if (Platform.OS === 'web') return null;
  const expectedPhone = `+91${expectedMobile10}`;
  const session = pendingNativeSession;
  if (!session || session.consumed || session.phoneE164 !== expectedPhone) return null;
  const user = fbUser ?? getNativeFirebaseCurrentUser();
  if (!user || user.phoneNumber !== expectedPhone) return null;
  session.consumed = true;
  if (session.confirmation && typeof session.confirmation === 'object') {
    consumedConfirmations.add(session.confirmation);
  }
  pendingConfirmation = null;
  pendingNativeSession = null;
  return await getNativeUserIdToken(user, true);
}

export function isFirebaseConfigured(): boolean {
  if (Platform.OS !== 'web') {
    return Boolean(getNativeAuth());
  }
  return firebaseConfigured;
}

export async function firebaseEmailPasswordLogin(
  email: string,
  password: string
): Promise<{ idToken: string; firebaseUser: any } | null> {
  if (Platform.OS === 'web') {
    const auth = getFirebaseAuth();
    if (!auth) return null;
    const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
    return { idToken: await cred.user.getIdToken(), firebaseUser: cred.user };
  } else {
    const auth = getNativeAuth();
    if (!auth) return null;
    const cred = await callNativeAuth('signInWithEmailAndPassword', auth, email.trim(), password);
    const idToken =
      typeof cred.user?.getIdToken === 'function'
        ? await cred.user.getIdToken()
        : await nativeAuthMod.getIdToken(cred.user);
    return { idToken, firebaseUser: cred.user };
  }
}

export function getOrCreateRecaptchaVerifier(
  verifierElement: HTMLElement | string | null = 'recaptcha-container'
): RecaptchaVerifier | null {
  if (Platform.OS !== 'web') return null;
  const auth = getFirebaseAuth();
  if (!auth) return null;

  const target = resolveVerifierElement(verifierElement);

  if (activeVerifier && isVerifierValid(activeVerifier)) {
    return activeVerifier;
  }

  clearActiveVerifier();

  let mountTarget: HTMLElement | string = (target as any) || 'recaptcha-container';
  if (typeof document !== 'undefined') {
    let parentEl: HTMLElement | null = null;
    if (typeof target === 'string') {
      parentEl = document.getElementById(target);
    } else if (target && typeof target === 'object' && 'appendChild' in target) {
      parentEl = target as HTMLElement;
    }
    if (parentEl) {
      try {
        parentEl.innerHTML = '';
        const freshChild = document.createElement('div');
        freshChild.id = `recaptcha-mount-${Date.now()}`;
        parentEl.appendChild(freshChild);
        mountTarget = freshChild;
      } catch {}
    }
  }

  try {
    const verifier = new RecaptchaVerifier(auth, mountTarget as any, {
      size: 'invisible',
      callback: () => {},
      'expired-callback': () => {
        clearActiveVerifier();
      },
      'error-callback': () => {
        clearActiveVerifier();
      },
    });
    activeVerifier = verifier;
    return verifier;
  } catch (e) {
    console.warn('[useFirebaseAuth] could not initialize RecaptchaVerifier', e);
    return null;
  }
}

function isRetryableWebOtpError(e: any): boolean {
  const code = e?.code as string | undefined;
  const msg = (typeof e?.message === 'string' ? e.message : '').toLowerCase();
  return (
    code === 'auth/session-expired' ||
    code === 'auth/code-expired' ||
    code === 'auth/invalid-app-credential' ||
    msg.includes('recaptcha') ||
    msg.includes('client element has been removed') ||
    msg.includes('destroyed') ||
    msg.includes('already rendered')
  );
}

function logPhoneOtpFailure(stage: string, e: any) {
  console.warn('[useFirebaseAuth] phone OTP error', {
    platform: Platform.OS,
    stage,
    code: e?.code ?? null,
    nativeErrorCode: e?.nativeErrorCode ?? null,
    nativeErrorMessage: typeof e?.nativeErrorMessage === 'string' ? e.nativeErrorMessage : null,
  });
}

export async function firebaseSendPhoneOtp(
  mobile10: string,
  verifierElement: HTMLElement | string | null,
  forceResend = false
): Promise<any | null> {
  pendingConfirmation = null;
  pendingNativeSession = null;
  if (Platform.OS === 'web') {
    const auth = getFirebaseAuth();
    if (!auth) return null;

    // Never reuse a potentially stale/consumed invisible reCAPTCHA verifier across OTP requests.
    clearActiveVerifier();

    const verifier = getOrCreateRecaptchaVerifier(verifierElement);
    if (!verifier) {
      throw new Error('Could not initialize reCAPTCHA verifier. Please try again.');
    }

    try {
      const result = await signInWithPhoneNumber(auth, `+91${mobile10}`, verifier);
      pendingConfirmation = result;
      return result;
    } catch (e: any) {
      logPhoneOtpFailure(forceResend ? 'web_resend' : 'web_send', e);
      // Retry once with a fresh verifier only for expired/invalid app credentials or reCAPTCHA lifecycle errors.
      if (isRetryableWebOtpError(e)) {
        clearActiveVerifier();
        const retryVerifier = getOrCreateRecaptchaVerifier(verifierElement);
        if (retryVerifier) {
          try {
            const result = await signInWithPhoneNumber(auth, `+91${mobile10}`, retryVerifier);
            pendingConfirmation = result;
            return result;
          } catch (retryErr) {
            logPhoneOtpFailure('web_retry', retryErr);
            clearActiveVerifier();
            throw retryErr;
          }
        }
      }
      clearActiveVerifier();
      throw e;
    }
  } else {
    const auth = getNativeAuth();
    if (!auth) return null;
    try {
      // Use auth.signInWithPhoneNumber(phone, forceResend) directly so RNFB's
      // mForceResendingToken is preserved on native resend requests.
      const phoneE164 = `+91${mobile10}`;
      pendingNativeSession = { phoneE164, consumed: false };
      const result =
        typeof auth.signInWithPhoneNumber === 'function'
          ? await auth.signInWithPhoneNumber(`+91${mobile10}`, Boolean(forceResend))
          : await callNativeAuth('signInWithPhoneNumber', auth, `+91${mobile10}`);
      if (pendingNativeSession && !pendingNativeSession.consumed && pendingNativeSession.phoneE164 === phoneE164) {
        pendingNativeSession.confirmation = result;
        pendingConfirmation = result;
      } else if (result && typeof result === 'object') {
        consumedConfirmations.add(result);
      }
      return result;
    } catch (e: any) {
      pendingNativeSession = null;
      logPhoneOtpFailure(forceResend ? 'native_resend' : 'native_send', e);
      throw e;
    }
  }
}

export function mapPhoneOtpError(
  e: any,
  fallback = 'Could not send OTP. Please try again.'
): string {
  const code = e?.code as string | undefined;
  const rawMsg = typeof e?.message === 'string' ? e.message : '';
  const msg = rawMsg.toLowerCase();
  if (code === 'auth/session-expired' || code === 'auth/code-expired') {
    return 'Verification session expired. Please request a new OTP and try again.';
  }
  if (code === 'auth/invalid-app-credential') {
    return 'Could not verify this app request. Please try again.';
  }
  if (code === 'auth/missing-client-identifier' || code === 'auth/app-not-authorized') {
    return 'App verification failed. Please update the app or try again later.';
  }
  if (code === 'auth/network-request-failed') {
    return 'Network error while verifying OTP. Please check your connection and try again.';
  }
  if (code === 'auth/operation-not-allowed' || code === 'auth/unauthorized-continue-uri') {
    return 'SMS OTP is temporarily unavailable for this region. Please try again later or use password login.';
  }
  if (code === 'auth/too-many-requests') {
    return 'Too many OTP requests. Please wait a minute and try again.';
  }
  if (code === 'auth/invalid-phone-number') {
    return 'Enter a valid 10-digit mobile number.';
  }
  if (code === 'auth/quota-exceeded') {
    return 'SMS quota exceeded for today. Please use password login or contact support.';
  }
  if (code === 'auth/captcha-check-failed' || rawMsg.includes('Hostname match not found')) {
    return 'Firebase domain authorization is required for nyaysetupro.in in Firebase Console. Please add nyaysetupro.in to Authorized Domains.';
  }
  if (
    msg.includes('recaptcha') ||
    msg.includes('client element has been removed') ||
    code === 'auth/internal-error'
  ) {
    return 'Unable to send OTP right now. Please try again.';
  }
  return rawMsg || fallback;
}

export function destroyFirebaseRecaptcha() {
  clearActiveVerifier();
}

export async function firebaseConfirmPhoneOtp(
  confirmation: any,
  otp: string
): Promise<string> {
  if (Platform.OS !== 'web') {
    const session = pendingNativeSession;
    const isConsumed =
      Boolean(session?.consumed) ||
      Boolean(confirmation && typeof confirmation === 'object' && consumedConfirmations.has(confirmation));
    if (isConsumed) {
      const err: any = new Error('Verification session expired. Please request a new OTP and try again.');
      err.code = 'auth/session-expired';
      throw err;
    }
    try {
      const cred = await confirmation.confirm(otp);
      const idToken = await getNativeUserIdToken(cred.user, false);
      if (session) session.consumed = true;
      if (confirmation && typeof confirmation === 'object') consumedConfirmations.add(confirmation);
      pendingConfirmation = null;
      pendingNativeSession = null;
      return idToken;
    } catch (e: any) {
      const code = e?.code as string | undefined;
      if (code === 'auth/session-expired' || code === 'auth/code-expired') {
        // RNFB signInWithPhoneNumber may silently complete via onVerificationCompleted,
        // leaving currentUser verified for this exact phone while manual confirm fails.
        const expectedMobile10 = session?.phoneE164?.startsWith('+91') ? session.phoneE164.slice(3) : '';
        if (expectedMobile10) {
          const recoveredToken = await consumeAutoVerifiedNativeIdToken(expectedMobile10);
          if (recoveredToken) return recoveredToken;
        }
        if (session) session.consumed = true;
        if (confirmation && typeof confirmation === 'object') consumedConfirmations.add(confirmation);
        pendingConfirmation = null;
        pendingNativeSession = null;
      }
      throw e;
    }
  }
  const cred = await confirmation.confirm(otp);
  const idToken = await cred.user.getIdToken();
  pendingConfirmation = null;
  return idToken;
}

export async function firebaseSendPasswordReset(email: string): Promise<boolean> {
  if (Platform.OS === 'web') {
    const auth = getFirebaseAuth();
    if (!auth) return false;
    await sendPasswordResetEmail(auth, email.trim());
    return true;
  } else {
    const auth = getNativeAuth();
    if (!auth) return false;
    await callNativeAuth('sendPasswordResetEmail', auth, email.trim());
    return true;
  }
}

export async function firebaseVerifyPasswordResetCode(code: string): Promise<string | null> {
  if (Platform.OS === 'web') {
    const auth = getFirebaseAuth();
    if (!auth) return null;
    return await verifyPasswordResetCode(auth, code);
  } else {
    const auth = getNativeAuth();
    if (!auth) return null;
    return await callNativeAuth('verifyPasswordResetCode', auth, code);
  }
}

export async function firebaseConfirmPasswordReset(code: string, newPassword: string): Promise<void> {
  if (Platform.OS === 'web') {
    const auth = getFirebaseAuth();
    if (!auth) throw new Error('Firebase Auth not available');
    await confirmPasswordReset(auth, code, newPassword);
  } else {
    const auth = getNativeAuth();
    if (!auth) throw new Error('Firebase Auth not available');
    await callNativeAuth('confirmPasswordReset', auth, code, newPassword);
  }
}

export async function firebaseSignOutClient(): Promise<void> {
  if (Platform.OS === 'web') {
    const auth = getFirebaseAuth();
    if (!auth) return;
    try {
      await fbSignOut(auth);
    } catch {}
  } else {
    const auth = getNativeAuth();
    if (!auth) return;
    try {
      await callNativeAuth('signOut', auth);
    } catch {}
  }
  pendingConfirmation = null;
}
