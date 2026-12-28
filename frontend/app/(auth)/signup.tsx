import { useEffect, useRef, useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";

import { Button } from "@/src/components/Button";
import { Field } from "@/src/components/Field";
import { KeyboardAwareScrollView } from "@/src/components/KeyboardAwareScrollView";
import { AuthLegalFooter } from "@/src/components/AuthLegalFooter";
import { ResendOtpRow } from "@/src/components/ResendOtpRow";
import { useAuth } from "@/src/context/AuthContext";
import { api } from "@/src/api/client";
import {
  clearPendingPhoneConfirmation,
  consumeAutoVerifiedNativeIdToken,
  destroyFirebaseRecaptcha,
  firebaseConfirmPhoneOtp,
  firebaseSendPhoneOtp,
  getPendingPhoneConfirmation,
  isFirebaseConfigured,
  mapPhoneOtpError,
  subscribeNativeAuthStateChanged,
} from "@/src/hooks/useFirebaseAuth";
import { useResendCooldown } from "@/src/hooks/useResendCooldown";
import { Spacing } from "@/src/theme/tokens";

export default function Signup() {
  const { registerAccount, firebaseExchange, signOut, loading } = useAuth();
  // Empty anchor inside the Send OTP button wrapper where Firebase renders its
  // INVISIBLE reCAPTCHA (reCAPTCHA's render() requires an empty container). It
  // is off-screen — no checkbox, no badge, no CAPTCHA UI on the signup page.
  const recaptchaAnchorRef = useRef<View | null>(null);
  // True when this signup's OTP was sent via Firebase Phone Auth (SMS + OTP
  // verification happen entirely in Firebase); the account is then created via
  // the verified-token exchange instead of the legacy OTP record.
  const [usedFirebase, setUsedFirebase] = useState(false);
  const autoVerifyingRef = useRef(false);
  // Destroy the invisible reCAPTCHA widget when leaving the screen so no stale
  // widget/iframe is ever left behind (one verifier at a time).
  useEffect(() => () => destroyFirebaseRecaptcha(), []);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [mobile, setMobile] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [referral, setReferral] = useState("");
  const [showReferral, setShowReferral] = useState(false);
  const [otpSent, setOtpSent] = useState(false);
  const [otp, setOtp] = useState("");
  const [otpBusy, setOtpBusy] = useState(false);
  const [err, setErr] = useState<string>();
  const [otpErr, setOtpErr] = useState<string>();
  const [resendMsg, setResendMsg] = useState<string>();
  const { cooldown, startCooldown, resetCooldown } = useResendCooldown(60);

  const validateBasics = (): string | undefined => {
    if (!mobile.trim()) return "Enter your mobile number";
    if (!/^\d{10}$/.test(mobile.trim())) return "Enter a valid 10-digit mobile number";
    if (password.length < 8) return "Password must be at least 8 characters";
    if (password !== confirm) return "Passwords do not match";
    if (email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) return "Enter a valid email address";
    return undefined;
  };

  const sendOtp = async (isResend = false) => {
    if (otpBusy || (isResend && cooldown > 0)) return;
    setErr(undefined);
    setResendMsg(undefined);
    const v = validateBasics();
    if (v) {
      setErr(v);
      return;
    }
    setOtpBusy(true);
    autoVerifyingRef.current = false;
    clearPendingPhoneConfirmation();
    try {
      // Firebase Phone Auth sends the SMS and verifies the OTP (invisible
      // reCAPTCHA on web; native Firebase Auth / Play Integrity on Android/iOS).
      // When Firebase is not configured (local dev / tests) we fall back cleanly.
      const cleanMobile = mobile.trim();
      if (isFirebaseConfigured() && (Platform.OS !== "web" || recaptchaAnchorRef.current)) {
        await firebaseSendPhoneOtp(
          cleanMobile,
          Platform.OS === "web" ? (recaptchaAnchorRef.current as any) : null,
          isResend
        );
        setUsedFirebase(true);
      } else {
        setUsedFirebase(false);
        await api.sendOtp(cleanMobile);
      }
      setOtpSent(true);
      setOtpErr(undefined);
      startCooldown(60);
      if (isResend) {
        setOtp("");
        setResendMsg(`A new OTP has been sent to +91 ${cleanMobile}`);
      }
    } catch (e: any) {
      const msg = mapPhoneOtpError(
        e,
        isResend ? "Could not resend OTP. Please try again." : "Could not send OTP. Please try again."
      );
      if (isResend) {
        setOtpErr(msg);
      } else {
        setErr(msg);
      }
    } finally {
      setOtpBusy(false);
    }
  };

  const completeFirebaseSignup = async (idToken: string) => {
    const { is_new, is_profile_complete, profile_completed } = await firebaseExchange(idToken, referral.trim() || undefined);
    if (!is_new) {
      // Existing registered user verified via OTP — log in directly (never show 'already exists' error)
      const isComplete = profile_completed ?? is_profile_complete ?? true;
      router.replace((isComplete ? "/(tabs)/home" : "/profile-completion") as any);
      return;
    }
    // New account: attach the chosen password + profile fields to the
    // Firebase-created user so mobile/email + password login also works.
    if (password) await api.setPassword(password);
    const profile: Record<string, string> = {};
    if (name.trim()) profile.name = name.trim();
    if (email.trim()) profile.email = email.trim().toLowerCase();
    if (Object.keys(profile).length) await api.updateProfile(profile);
    router.replace("/(auth)/onboarding");
  };

  useEffect(() => {
    if (Platform.OS === "web" || !otpSent || !usedFirebase) return;
    const cleanMobile = mobile.trim();
    if (!/^\d{10}$/.test(cleanMobile)) return;
    return subscribeNativeAuthStateChanged(async (fbUser) => {
      if (!fbUser || autoVerifyingRef.current) return;
      try {
        const idToken = await consumeAutoVerifiedNativeIdToken(cleanMobile, fbUser);
        if (!idToken) return;
        autoVerifyingRef.current = true;
        await completeFirebaseSignup(idToken);
      } catch (e: any) {
        autoVerifyingRef.current = false;
        setOtpErr(mapPhoneOtpError(e, "Account creation failed. Please try again."));
      }
    });
  }, [otpSent, usedFirebase, mobile, password, name, email, referral]);

  const createAccount = async () => {
    setOtpErr(undefined);
    if (autoVerifyingRef.current) return;
    if (!/^\d{6}$/.test(otp)) {
      setOtpErr("Enter the 6-digit OTP");
      return;
    }
    try {
      if (usedFirebase) {
        const confirmation = getPendingPhoneConfirmation();
        if (!confirmation) {
          if (Platform.OS !== "web") {
            const recovered = await consumeAutoVerifiedNativeIdToken(mobile.trim());
            if (recovered) {
              autoVerifyingRef.current = true;
              await completeFirebaseSignup(recovered);
              return;
            }
          }
          setOtpErr("OTP session expired. Please go back and request a new OTP.");
          return;
        }
        autoVerifyingRef.current = true;
        const idToken = await firebaseConfirmPhoneOtp(confirmation, otp.trim());
        await completeFirebaseSignup(idToken);
        return;
      }
      const res = await registerAccount({
        mobile: mobile.trim(),
        otp: otp.trim(),
        password,
        name: name.trim() || undefined,
        email: email.trim() || undefined,
        referralCode: referral.trim() || undefined,
      });
      if (!res.is_new) {
        const isComplete = res.profile_completed ?? res.is_profile_complete ?? true;
        router.replace((isComplete ? "/(tabs)/home" : "/profile-completion") as any);
        return;
      }
      router.replace("/(auth)/onboarding");
    } catch (e: any) {
      autoVerifyingRef.current = false;
      setOtpErr(mapPhoneOtpError(e, "Account creation failed. Please try again."));
    }
  };

  return (
    <LinearGradient colors={["#061024", "#0B1B3D"]} style={{ flex: 1 }}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : undefined}
        style={{ flex: 1 }}
      >
        <KeyboardAwareScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <View style={styles.brandBlock}>
            <View style={styles.logo}>
              <Image
                source={Platform.OS === "web" ? "/logo.webp" : require("../../assets/images/logo.png")}
                style={styles.logoImage}
                contentFit="contain"
               accessibilityLabel="NyaySetu Pro Logo" />
            </View>
            <Text style={styles.title}>NyaySetu Pro</Text>
            <Text style={styles.tagline}>The New Era of Advocacy</Text>
          </View>

          <View style={styles.card}>
            <Text style={styles.cardTitle}>Create Account</Text>
            <Text style={styles.cardSub}>Register with your mobile number and a password</Text>

            <Field
              testID="signup-name-input"
              label="Advocate Name"
              labelColor="#D1D8E5"
              placeholder="Full name (optional)"
              value={name}
              onChangeText={setName}
            />
            <Field
              testID="signup-email-input"
              label="Email"
              labelColor="#D1D8E5"
              placeholder="you@example.com (optional)"
              keyboardType="email-address"
              autoCapitalize="none"
              autoCorrect={false}
              value={email}
              onChangeText={setEmail}
            />
            <Field
              testID="signup-mobile-input"
              label="Mobile Number"
              labelColor="#D1D8E5"
              placeholder="10-digit mobile"
              keyboardType="number-pad"
              maxLength={10}
              value={mobile}
              onChangeText={setMobile}
              error={err}
            />
            <View>
              <Field
                testID="signup-password-input"
                label="Password"
                labelColor="#D1D8E5"
                placeholder="Minimum 8 characters"
                secureTextEntry={!showPassword}
                autoCapitalize="none"
                value={password}
                onChangeText={setPassword}
              />
              <Pressable
                testID="signup-show-password"
                onPress={() => setShowPassword((v) => !v)}
                style={styles.eyeBtn}
                hitSlop={8}
              >
                <Ionicons name={showPassword ? "eye-off-outline" : "eye-outline"} size={20} color="#A6B1C2" />
              </Pressable>
            </View>
            <Field
              testID="signup-confirm-input"
              label="Confirm Password"
              labelColor="#D1D8E5"
              placeholder="Re-enter your password"
              secureTextEntry={!showPassword}
              autoCapitalize="none"
              value={confirm}
              onChangeText={setConfirm}
            />

            {showReferral ? (
              <Field
                testID="signup-referral-input"
                label="Referral Code (optional)"
                labelColor="#D1D8E5"
                placeholder="e.g. NSA1B2C3"
                autoCapitalize="characters"
                value={referral}
                onChangeText={setReferral}
              />
            ) : (
              <Pressable testID="signup-referral-toggle" onPress={() => setShowReferral(true)} style={{ marginBottom: Spacing.md }}>
                <Text style={{ color: "#C5A059", fontSize: 13, fontWeight: "600" }}>Have a referral code?</Text>
              </Pressable>
            )}

            {!otpSent ? (
              <Button testID="signup-send-otp-button" title="Send OTP" loading={otpBusy} onPress={() => sendOtp(false)} />
            ) : (
              <>
                <Text style={styles.otpNote}>
                  We've sent a 6-digit code to <Text style={{ color: "#FDFDFD", fontWeight: "700" }}>+91 {mobile}</Text>
                </Text>
                <Field
                  testID="signup-otp-input"
                  label="Enter OTP"
                  labelColor="#D1D8E5"
                  placeholder="6-digit code"
                  keyboardType="number-pad"
                  maxLength={6}
                  value={otp}
                  onChangeText={setOtp}
                  error={otpErr}
                />
                <Button testID="signup-create-button" title="Create Account" loading={loading} onPress={createAccount} />
                <ResendOtpRow
                  testIdPrefix="signup"
                  cooldown={cooldown}
                  busy={otpBusy}
                  sentMessage={resendMsg}
                  onResend={() => sendOtp(true)}
                  onChangeNumber={() => {
                    autoVerifyingRef.current = false;
                    clearPendingPhoneConfirmation();
                    setOtpSent(false);
                    setOtp("");
                    setOtpErr(undefined);
                    setResendMsg(undefined);
                    resetCooldown();
                  }}
                />
              </>
            )}

            {/* Empty off-screen anchor for Firebase's INVISIBLE reCAPTCHA (kept mounted
                across both initial send and resend) — no visible CAPTCHA UI. */}
            <View ref={recaptchaAnchorRef as any} style={styles.recaptchaAnchor} collapsable={false} />

            <Pressable testID="signup-back-login" onPress={() => router.replace("/(auth)/login")} style={{ marginTop: Spacing.lg, alignItems: "center" }}>
              <Text style={{ color: "#A6B1C2", fontSize: 13 }}>
                Already have an account? <Text style={{ color: "#C5A059", fontWeight: "700" }}>Login</Text>
              </Text>
            </Pressable>

            <AuthLegalFooter prefix="By creating an account, you agree to our" />
          </View>
        </KeyboardAwareScrollView>
      </KeyboardAvoidingView>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  container: { flexGrow: 1, padding: Spacing.xl, justifyContent: "center" },
  brandBlock: { alignItems: "center", marginBottom: Spacing.lg },
  logo: { alignItems: "center", justifyContent: "center" },
  logoImage: { width: 88, height: 95 },
  title: { color: "#FDFDFD", fontSize: 26, fontWeight: "700", marginTop: Spacing.md, fontFamily: "serif" },
  tagline: { color: "#C5A059", fontSize: 11, marginTop: 4, letterSpacing: 2, textTransform: "uppercase" },
  card: {
    backgroundColor: "rgba(255,255,255,0.06)",
    borderRadius: 20,
    padding: Spacing.xl,
    borderWidth: 1,
    borderColor: "rgba(197,160,89,0.15)",
  },
  cardTitle: { color: "#FDFDFD", fontSize: 22, fontWeight: "700", marginBottom: 4 },
  cardSub: { color: "#A6B1C2", fontSize: 13, marginBottom: Spacing.lg },
  eyeBtn: { position: "absolute", right: 12, top: 42 },
  otpNote: { color: "#A6B1C2", fontSize: 13, marginBottom: Spacing.md, lineHeight: 18 },
  // Empty, off-screen anchor for the INVISIBLE reCAPTCHA widget. Must remain
  // empty (Firebase render() requires it) and truly invisible — no checkbox,
  // no badge, no iframe visible on the signup page.
  recaptchaAnchor: { position: "absolute", left: -9999, top: -9999, width: 1, height: 1, opacity: 0, overflow: "hidden", pointerEvents: "none" },
});
