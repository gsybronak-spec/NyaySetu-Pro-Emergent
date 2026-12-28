import { useEffect, useRef, useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router, useLocalSearchParams } from "expo-router";

import { Button } from "@/src/components/Button";
import { Field } from "@/src/components/Field";
import { KeyboardAwareScrollView } from "@/src/components/KeyboardAwareScrollView";
import { ResendOtpRow } from "@/src/components/ResendOtpRow";
import { useAuth } from "@/src/context/AuthContext";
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
import { storage } from "@/src/utils/storage";

export default function Otp() {
  const { mobile, referral, firebase } = useLocalSearchParams<{ mobile: string; referral?: string; firebase?: string }>();
  const { verifyOtp, signInOtp, firebaseExchange, loading } = useAuth();
  const [otp, setOtp] = useState("");
  const [err, setErr] = useState<string>();
  const [resendBusy, setResendBusy] = useState(false);
  const [resendMsg, setResendMsg] = useState<string>();
  const recaptchaAnchorRef = useRef<View | null>(null);
  const autoVerifyingRef = useRef(false);
  const { cooldown, startCooldown } = useResendCooldown(60);

  useEffect(() => {
    startCooldown(60);
    return () => destroyFirebaseRecaptcha();
  }, [startCooldown]);

  useEffect(() => {
    if (Platform.OS === "web" || firebase !== "1") return;
    const cleanMobile = String(mobile || "").trim();
    if (!/^\d{10}$/.test(cleanMobile)) return;
    return subscribeNativeAuthStateChanged(async (fbUser) => {
      if (!fbUser || autoVerifyingRef.current) return;
      try {
        const idToken = await consumeAutoVerifiedNativeIdToken(cleanMobile, fbUser);
        if (!idToken) return;
        autoVerifyingRef.current = true;
        const storedRef = (await storage.getItem("nyaysetu_pending_referral", "")) || undefined;
        const effectiveRef = referral ? String(referral).trim() : storedRef;
        const { is_profile_complete, profile_completed } = await firebaseExchange(idToken, effectiveRef);
        await storage.removeItem("nyaysetu_pending_referral");
        const isComplete = profile_completed ?? is_profile_complete ?? true;
        router.replace((isComplete ? "/(tabs)/home" : "/profile-completion") as any);
      } catch (e: any) {
        autoVerifyingRef.current = false;
        setErr(mapPhoneOtpError(e, "Verification failed. Please try again."));
      }
    });
  }, [firebase, mobile, referral]);

  const resend = async () => {
    if (resendBusy || cooldown > 0) return;
    const cleanMobile = String(mobile || "").trim();
    if (!/^\d{10}$/.test(cleanMobile)) {
      setErr("Invalid mobile number. Please go back and try again.");
      return;
    }
    setErr(undefined);
    setResendMsg(undefined);
    setResendBusy(true);
    autoVerifyingRef.current = false;
    try {
      if (firebase === "1" && isFirebaseConfigured() && (Platform.OS !== "web" || recaptchaAnchorRef.current)) {
        await firebaseSendPhoneOtp(
          cleanMobile,
          Platform.OS === "web" ? (recaptchaAnchorRef.current as any) : null,
          true
        );
      } else {
        await signInOtp(cleanMobile);
      }
      setOtp("");
      startCooldown(60);
      setResendMsg(`A new OTP has been sent to +91 ${cleanMobile}`);
    } catch (e: any) {
      setErr(mapPhoneOtpError(e, "Could not resend OTP. Please try again."));
    } finally {
      setResendBusy(false);
    }
  };

  const submit = async () => {
    setErr(undefined);
    if (autoVerifyingRef.current) return;
    if (!/^\d{6}$/.test(otp)) {
      setErr("Enter the 6-digit OTP");
      return;
    }
    try {
      const storedRef = (await storage.getItem("nyaysetu_pending_referral", "")) || undefined;
      const effectiveRef = referral ? String(referral).trim() : storedRef;
      // Firebase phone-auth OTP: confirm with Firebase, exchange the ID token.
      if (firebase === "1") {
        const confirmation = getPendingPhoneConfirmation();
        if (!confirmation) {
          if (Platform.OS !== "web") {
            const recovered = await consumeAutoVerifiedNativeIdToken(String(mobile || "").trim());
            if (recovered) {
              autoVerifyingRef.current = true;
              const { is_profile_complete, profile_completed } = await firebaseExchange(recovered, effectiveRef);
              await storage.removeItem("nyaysetu_pending_referral");
              const isComplete = profile_completed ?? is_profile_complete ?? true;
              router.replace((isComplete ? "/(tabs)/home" : "/profile-completion") as any);
              return;
            }
          }
          setErr("OTP session expired. Please go back and request a new OTP.");
          return;
        }
        autoVerifyingRef.current = true;
        const idToken = await firebaseConfirmPhoneOtp(confirmation, otp);
        const { is_new, is_profile_complete, profile_completed } = await firebaseExchange(idToken, effectiveRef);
        await storage.removeItem("nyaysetu_pending_referral");
        const isComplete = profile_completed ?? is_profile_complete ?? true;
        router.replace((isComplete ? "/(tabs)/home" : "/profile-completion") as any);
        return;
      }
      const { is_new, is_profile_complete, profile_completed } = await verifyOtp(String(mobile), otp, effectiveRef);
      await storage.removeItem("nyaysetu_pending_referral");
      const isComplete = profile_completed ?? is_profile_complete ?? true;
      router.replace((isComplete ? "/(tabs)/home" : "/profile-completion") as any);
    } catch (e: any) {
      autoVerifyingRef.current = false;
      setErr(mapPhoneOtpError(e, "Verification failed. Please try again."));
    }
  };

  return (
    <LinearGradient colors={["#061024", "#0B1B3D"]} style={{ flex: 1 }}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1 }}>
        <KeyboardAwareScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <View style={styles.logo}>
            <Image
              source={Platform.OS === "web" ? "/logo.webp" : require("../../assets/images/logo.png")}
              style={styles.logoImage}
              contentFit="contain"
             accessibilityLabel="NyaySetu Pro Logo" />
          </View>
          <Text style={styles.title}>Verify OTP</Text>
          <Text style={styles.sub}>
            We've sent a 6-digit code to {"\n"}
            <Text style={{ color: "#FDFDFD", fontWeight: "700" }}>+91 {mobile}</Text>
          </Text>

          <View style={styles.card}>
            <Field
              testID="otp-input"
              label="Enter OTP"
              labelColor="#D1D8E5"
              placeholder="123456"
              keyboardType="number-pad"
              maxLength={6}
              value={otp}
              onChangeText={setOtp}
              error={err}
            />
            <Button testID="otp-verify-button" title="Verify & Continue" loading={loading} onPress={submit} />
            <ResendOtpRow
              testIdPrefix="otp"
              cooldown={cooldown}
              busy={resendBusy}
              sentMessage={resendMsg}
              onResend={resend}
              onChangeNumber={() => {
                clearPendingPhoneConfirmation();
                router.back();
              }}
            />
            <View ref={recaptchaAnchorRef as any} style={styles.recaptchaAnchor} collapsable={false} />
            {/* Dev-only hint for the legacy NyaySetu OTP path — never shown when
                the OTP comes from Firebase SMS. */}
            {firebase !== "1" && <Text style={styles.hint}>For testing use OTP: 123456</Text>}
          </View>
        </KeyboardAwareScrollView>
      </KeyboardAvoidingView>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  container: { flexGrow: 1, padding: Spacing.xl, justifyContent: "center" },
  logo: {
    alignSelf: "center",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: Spacing.lg,
  },
  logoImage: {
    width: 92,
    height: 99,
  },
  title: { color: "#FDFDFD", fontSize: 26, fontWeight: "700", textAlign: "center", fontFamily: "serif" },
  sub: { color: "#A6B1C2", fontSize: 14, textAlign: "center", marginTop: 6, marginBottom: Spacing.xl },
  card: {
    backgroundColor: "rgba(255,255,255,0.06)",
    borderRadius: 20,
    padding: Spacing.xl,
    borderWidth: 1,
    borderColor: "rgba(197,160,89,0.15)",
  },
  hint: { color: "#C5A059", fontSize: 12, textAlign: "center", marginTop: Spacing.md },
  recaptchaAnchor: { position: "absolute", left: -9999, top: -9999, width: 1, height: 1, opacity: 0, overflow: "hidden", pointerEvents: "none" },
});
