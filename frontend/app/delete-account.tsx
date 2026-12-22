import React, { useState } from "react";
import { Alert, KeyboardAvoidingView, Linking, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";

import { useTheme } from "@/src/theme/ThemeContext";
import { useAuth } from "@/src/context/AuthContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { Button } from "@/src/components/Button";
import { KeyboardAwareScrollView } from "@/src/components/KeyboardAwareScrollView";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { safeBack } from "@/src/utils/navigation";
import { OFFICIAL_SUPPORT_EMAIL } from "@/src/data/legalDocs";

export default function DeleteAccountScreen() {
  const { colors } = useTheme();
  const { t, ui } = useAppLanguage();
  const { isDesktop } = useResponsive();
  const { user, deleteAccount } = useAuth();

  const [confirmText, setConfirmText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const canDelete = confirmText.trim().toUpperCase() === "DELETE";

  const handleDelete = async () => {
    if (!canDelete || busy) return;
    setErr(null);
    setBusy(true);
    try {
      await deleteAccount();
      setDone(true);
      if (Platform.OS !== "web") {
        Alert.alert(
          ui("Account Deleted", "એકાઉન્ટ કાઢી નાખ્યું"),
          ui("Your account and personal data have been permanently deleted.", "તમારું એકાઉન્ટ અને વ્યક્તિગત માહિતી કાયમ માટે કાઢી નાખવામાં આવી છે."),
          [{ text: t("ok"), onPress: () => router.replace("/(auth)/login") }]
        );
      } else {
        setTimeout(() => router.replace("/(auth)/login"), 1400);
      }
    } catch (e: any) {
      setErr(e?.message || ui("Could not delete account. Please try again.", "એકાઉન્ટ કાઢી શકાયું નથી. કૃપા કરીને ફરી પ્રયાસ કરો."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.header, { borderBottomColor: colors.border }]}>
          <Pressable
            testID="delete-account-back"
            onPress={() => safeBack(user ? "/(tabs)/profile" : "/(auth)/login")}
            hitSlop={12}
          >
            <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
          </Pressable>
          <Text style={[styles.h1, { color: colors.onSurface }]}>{ui("Delete Account", "એકાઉન્ટ કાઢી નાખો")}</Text>
          <View style={{ width: 24 }} />
        </View>

        <KeyboardAwareScrollView
          contentContainerStyle={[styles.container, isDesktop && styles.desktopContainer]}
          keyboardShouldPersistTaps="handled"
        >
          <View style={[styles.card, { backgroundColor: colors.surfaceSecondary, borderColor: colors.error + "50" }]}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 10, marginBottom: Spacing.sm }}>
              <View style={[styles.iconCircle, { backgroundColor: colors.error + "1A" }]}>
                <Ionicons name="warning-outline" size={22} color={colors.error} />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={[styles.title, { color: colors.onSurface }]}>
                  {ui("Permanent Account Deletion", "એકાઉન્ટ કાયમ માટે કાઢી નાખો")}
                </Text>
              </View>
            </View>

            <Text style={[styles.body, { color: colors.onSurfaceSecondary }]}>
              {ui(
                "Deleting your NyaySetu Pro account permanently erases your profile details (including saved favourites and template order), saved cases, draft applications, generated document history, notifications, private feedback, pending OTPs, signup identity claims, and any remaining wallet credits. This action cannot be undone. Certain financial (`payment_orders`, `transactions` including credit usage, refunds, signup bonuses, and legacy Play records), referral, pre-existing administrative `audit_logs`, pseudonymized coupon claims (internal `user_id` retained), and SHA-256 anti-abuse markers (mobile, email, `firebase_uid`) may be retained; internal identifiers and payment gateway IDs may remain, so historical records are not claimed to be completely anonymized.",
                "તમારું એકાઉન્ટ ડિલીટ કરવાથી પ્રોફાઇલ (સેવ કરેલા favourites અને template order સહિત), સેવ કરેલા કેસ, ડ્રાફ્ટ્સ, ડોક્યુમેન્ટ હિસ્ટ્રી, સૂચનાઓ, ખાનગી ફીડબેક, બાકી OTP, signup identity claims અને વોલેટ ક્રેડિટ્સ કાયમ માટે ભૂંસાઈ જશે. આ ક્રિયા પાછી લઈ શકાતી નથી. હિસાબી/ટેક્સ/કાયદેસર અને દુરુપયોગ નિવારણ માટે `payment_orders` અને `transactions` (ક્રેડિટ વપરાશ, રિફંડ, સાઇનઅપ બોનસ અને જૂના Google Play રેકોર્ડ્સ સહિત), રેફરલ, જૂના એડમિન `audit_logs`, pseudonymized કૂપન રેકોર્ડ્સ (આંતરિક `user_id` સહિત) અને SHA-256 anti-abuse markers (મોબાઇલ, ઈમેલ, `firebase_uid`) જળવાઈ શકે છે; તેમાં આંતરિક IDs અને પેમેન્ટ ગેટવે IDs રહી શકે છે (સંપૂર્ણ anonymization નો દાવો કરવામાં આવતો નથી)."
              )}
            </Text>
          </View>

          {done ? (
            <View style={[styles.card, { backgroundColor: "#10B9811A", borderColor: "#10B981" }]}>
              <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 15 }}>
                {ui("Account permanently deleted. Redirecting...", "એકાઉન્ટ કાયમ માટે કાઢી નાખવામાં આવ્યું છે. રીડાયરેક્ટ થઈ રહ્યું છે...")}
              </Text>
            </View>
          ) : user ? (
            <View style={[styles.card, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
              <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 14, marginBottom: 4 }}>
                {ui("Signed in as:", "સાઇન ઇન કરેલ એકાઉન્ટ:")} {user.mobile ? `+91 ${user.mobile}` : user.email || user.name || user.id}
              </Text>
              <Text style={{ color: colors.muted, fontSize: 13, marginBottom: Spacing.md }}>
                {ui("Type DELETE below to confirm permanent account deletion:", "કાયમ માટે એકાઉન્ટ ડિલીટ કરવાની ખાતરી કરવા નીચે DELETE લખો:")}
              </Text>
              <TextInput
                testID="delete-account-confirm-input"
                value={confirmText}
                onChangeText={setConfirmText}
                placeholder={ui("Type DELETE", "DELETE લખો")}
                placeholderTextColor={colors.muted}
                autoCapitalize="characters"
                autoCorrect={false}
                style={[
                  styles.input,
                  { color: colors.onSurface, backgroundColor: colors.surface, borderColor: colors.border },
                ]}
              />
              {err ? (
                <Text style={{ color: colors.error, fontSize: 12.5, marginTop: Spacing.xs, fontWeight: "600" }}>{err}</Text>
              ) : null}

              <View style={{ marginTop: Spacing.lg }}>
                <Button
                  testID="delete-account-submit-btn"
                  title={ui("Permanently Delete My Account", "મારું એકાઉન્ટ કાયમ માટે કાઢી નાખો")}
                  variant="secondary"
                  style={{ backgroundColor: colors.error }}
                  disabled={!canDelete}
                  loading={busy}
                  onPress={handleDelete}
                />
              </View>
            </View>
          ) : (
            <View style={[styles.card, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
              <Text style={[styles.title, { color: colors.onSurface, marginBottom: Spacing.xs }]}>
                {ui("How to Delete Your Account", "તમારું એકાઉન્ટ કેવી રીતે કાઢી નાખવું")}
              </Text>
              <Text style={[styles.body, { color: colors.onSurfaceSecondary }]}>
                {ui(
                  `1. Sign in to NyaySetu Pro with your registered mobile number or email.\n2. Open Profile → Delete Account, type DELETE, and confirm for immediate deletion.\n\nIf you cannot access your account, email ${OFFICIAL_SUPPORT_EMAIL} from your registered email address or share your registered mobile number; we will verify ownership and delete your account within 7 days.`,
                  `૧. તમારા રજિસ્ટર્ડ મોબાઇલ નંબર અથવા ઈમેલથી NyaySetu Pro માં સાઇન ઇન કરો.\n૨. પ્રોફાઇલ → એકાઉન્ટ કાઢી નાખો ખોલો, DELETE લખો અને કન્ફર્મ કરો.\n\nજો તમે લૉગિન ન કરી શકો તો ${OFFICIAL_SUPPORT_EMAIL} પર ઈમેલ કરો.`
                )}
              </Text>
              <Pressable
                testID="delete-account-email-link"
                onPress={() =>
                  Linking.openURL(`mailto:${OFFICIAL_SUPPORT_EMAIL}?subject=NyaySetu%20Pro%20Account%20Deletion%20Request`).catch(() => {
                    Alert.alert(ui("Contact Support", "સહાય સંપર્ક"), OFFICIAL_SUPPORT_EMAIL);
                  })
                }
                accessibilityRole="link"
                style={{ flexDirection: "row", alignItems: "center", gap: 6, marginTop: Spacing.sm }}
              >
                <Ionicons name="mail-outline" size={16} color={colors.brandPrimary} />
                <Text style={{ color: colors.brandPrimary, fontSize: 13.5, fontWeight: "700", textDecorationLine: "underline" }}>
                  {OFFICIAL_SUPPORT_EMAIL}
                </Text>
              </Pressable>
              <View style={{ marginTop: Spacing.lg }}>
                <Button
                  testID="delete-account-login-btn"
                  title={ui("Sign In to Delete Account", "એકાઉન્ટ કાઢી નાખવા સાઇન ઇન કરો")}
                  onPress={() => router.push("/(auth)/login")}
                />
              </View>
            </View>
          )}
        </KeyboardAwareScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  h1: { fontSize: 18, fontWeight: "700", fontFamily: "serif" },
  container: { padding: Spacing.lg, gap: Spacing.md, paddingBottom: 100 },
  desktopContainer: { maxWidth: 640, width: "100%", alignSelf: "center", paddingTop: Spacing.xl },
  card: { padding: Spacing.lg, borderRadius: Radius.md, borderWidth: 1 },
  iconCircle: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
  title: { fontSize: 15, fontWeight: "700" },
  body: { fontSize: 13.5, lineHeight: 20 },
  input: {
    borderWidth: 1,
    borderRadius: Radius.sm,
    paddingHorizontal: Spacing.md,
    paddingVertical: 11,
    fontSize: 14,
    fontWeight: "700",
  },
});
