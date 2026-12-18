import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";
import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { Radius, Spacing } from "@/src/theme/tokens";
import { api } from "@/src/api/client";
import { filterAllowedPlans, getCachedPlans, setCachedPlans, setCachedWallet } from "@/src/constants/plans";
import { resolveAndroidPlanDisplay } from "@/src/constants/playProducts";
import { useAuth } from "@/src/context/AuthContext";
import { usePlayBilling } from "@/src/services/playBilling";
import {
  buyPlanWithWebRazorpay,
  isWebRazorpayEnabled,
  preloadWebRazorpay,
} from "@/src/utils/razorpayCheckout";

interface PlanPurchaseModalProps {
  visible: boolean;
  onClose: () => void;
  onSuccess?: (newBalance: number) => void;
  currentBalance?: number;
}

export function PlanPurchaseModal({
  visible,
  onClose,
  onSuccess,
  currentBalance = 0,
}: PlanPurchaseModalProps) {
  const { colors } = useTheme();
  const { appLang, t, ui } = useAppLanguage();
  const { user, refresh: refreshAuth } = useAuth();
  const isAndroid = Platform.OS === "android";
  // Instant initial plans from in-memory cache — zero blank loading delay
  const [plans, setPlans] = useState<any[]>(() => getCachedPlans());
  const [loading, setLoading] = useState(false);
  const [buyingId, setBuyingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingInfo, setPendingInfo] = useState<string | null>(null);
  const playBilling = usePlayBilling(visible && isAndroid);

  useEffect(() => {
    if (visible) {
      if (Platform.OS === "web") {
        preloadWebRazorpay();
      }
      setError(null);
      setPendingInfo(null);
      api
        .plans()
        .then((p: any) => {
          const list = Array.isArray(p) ? p : [];
          const active = filterAllowedPlans(list).filter((x: any) => x.active !== false);
          if (active.length > 0) {
            setPlans(active);
            setCachedPlans(active);
          }
        })
        .catch(() => {
          // Gracefully retain cached plans
        })
        .finally(() => setLoading(false));
    }
  }, [visible]);

  const handlePurchase = async (plan: any) => {
    if (buyingId !== null || playBilling.buyingPlanId !== null) return;
    setBuyingId(plan.id);
    setError(null);
    setPendingInfo(null);
    try {
      if (isAndroid) {
        const outcome = await playBilling.purchasePlan(plan.id, user?.id || "");
        if (outcome.cancelled) return;
        if (outcome.pending) {
          setPendingInfo(
            ui(
              "Your Google Play payment is pending confirmation. Credits will be added automatically once payment succeeds.",
              "તમારું Google Play પેમેન્ટ કન્ફર્મ થવાની પ્રક્રિયામાં છે. ચુકવણી પૂર્ણ થતાં ક્રેડિટ્સ આપોઆપ ઉમેરાશે."
            )
          );
          return;
        }
        const nextBalance =
          typeof outcome.balance === "number" ? outcome.balance : currentBalance;
        setCachedWallet({ balance: nextBalance, total_used: 0 });
        void refreshAuth().catch(() => {});
        Alert.alert(
          t("successTitle"),
          ui(
            `Payment Successful! ${plan.credits || ""} credits added. New balance: ${nextBalance} credits.`,
            `ચુકવણી સફળ! ${plan.credits || ""} ક્રેડિટ્સ ઉમેરાઈ. નવું બેલેન્સ: ${nextBalance} ક્રેડિટ્સ.`
          )
        );
        if (onSuccess) onSuccess(nextBalance);
        onClose();
        return;
      }

      if (Platform.OS !== "web") {
        throw new Error(
          ui(
            "In-app purchases on this device require Android Google Play or the NyaySetu Pro website.",
            "આ ડિવાઇસ પર ખરીદી માટે Android Google Play અથવા વેબસાઇટનો ઉપયોગ કરો."
          )
        );
      }

      const res = isWebRazorpayEnabled()
        ? await buyPlanWithWebRazorpay(plan.id, user)
        : await api.purchase(plan.id);
      const balance = typeof res?.balance === "number" ? res.balance : currentBalance;

      const msg = ui(
        `Payment Successful! ${plan.credits || ""} credits added. New balance: ${balance} credits.`,
        `ચુકવણી સફળ! ${plan.credits || ""} ક્રેડિટ્સ ઉમેરાઈ. નવું બેલેન્સ: ${balance} ક્રેડિટ્સ.`
      );
      if (Platform.OS === "web" && typeof window !== "undefined") {
        window.alert(msg);
      } else {
        Alert.alert(t("successTitle"), msg);
      }

      if (onSuccess) onSuccess(balance);
      onClose();
    } catch (e: any) {
      const msg = e?.message || ui("Purchase could not be completed.", "ખરીદી પૂર્ણ થઈ શકી નથી.");
      setError(msg);
    } finally {
      setBuyingId(null);
    }
  };

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onRequestClose={onClose}
    >
      <Pressable style={styles.overlay} onPress={onClose}>
        <Pressable
          style={[
            styles.modalContainer,
            { backgroundColor: colors.surface, borderColor: colors.border },
          ]}
          onPress={(e) => e.stopPropagation()}
        >
          {/* Header */}
          <View style={styles.header}>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <Ionicons name="diamond" size={20} color="#C5A059" />
                <Text style={[styles.headerTitle, { color: colors.onSurface }]}>
                  {ui("Purchase Template Credits", "અરજી ક્રેડિટ્સ ખરીદો")}
                </Text>
              </View>
              <Text style={[styles.headerSub, { color: colors.muted }]}>
                {ui("You have run out of credits • Choose a plan", "તમારી પાસે ક્રેડિટ સમાપ્ત થઈ ગઈ છે • યોજના પસંદ કરો")}
              </Text>
            </View>
            <Pressable
              testID="close-plan-modal"
              onPress={onClose}
              hitSlop={10}
              style={[styles.closeBtn, { backgroundColor: colors.surfaceSecondary }]}
            >
              <Ionicons name="close" size={20} color={colors.muted} />
            </Pressable>
          </View>

          {/* Balance Pill */}
          <View
            style={[
              styles.balancePill,
              { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
            ]}
          >
            <Ionicons name="wallet-outline" size={16} color={colors.muted} />
            <Text style={{ fontSize: 13, color: colors.muted }}>
              {ui("Current Balance:", "વર્તમાન બેલેન્સ:")}{" "}
              <Text style={{ fontWeight: "700", color: currentBalance > 0 ? "#10B981" : "#EF4444" }}>
                {currentBalance} {t("credits")}
              </Text>
            </Text>
          </View>

          {error && (
            <View style={styles.errorBox}>
              <Ionicons name="alert-circle" size={16} color="#EF4444" />
              <Text style={styles.errorText}>{error}</Text>
            </View>
          )}

          {pendingInfo || (isAndroid && playBilling.pendingMessage) ? (
            <View style={[styles.balancePill, { backgroundColor: colors.surfaceSecondary, borderColor: colors.brandPrimary, marginBottom: Spacing.md }]}>
              <Ionicons name="time-outline" size={16} color={colors.brandPrimary} />
              <Text style={{ fontSize: 12, color: colors.onSurface, flex: 1 }}>
                {pendingInfo || playBilling.pendingMessage}
              </Text>
            </View>
          ) : null}

          {isAndroid && playBilling.storeError ? (
            <View style={[styles.balancePill, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border, marginBottom: Spacing.md }]}>
              <Ionicons name="information-circle-outline" size={16} color={colors.brandPrimary} />
              <Text style={{ fontSize: 12, color: colors.muted, flex: 1 }}>{playBilling.storeError}</Text>
              <Pressable onPress={() => void playBilling.reloadProducts()}>
                <Text style={{ fontSize: 12, fontWeight: "700", color: colors.brandPrimary }}>{ui("Retry", "ફરી પ્રયાસ કરો")}</Text>
              </Pressable>
            </View>
          ) : null}

          {/* Plans List */}
          {loading ? (
            <View style={{ padding: Spacing.xl, alignItems: "center" }}>
              <ActivityIndicator size="large" color={colors.brandPrimary} />
              <Text style={{ marginTop: Spacing.md, color: colors.muted, fontSize: 13 }}>
                {ui("Loading plans...", "પ્લાન્સ લોડ થઈ રહ્યા છે...")}
              </Text>
            </View>
          ) : (
            <ScrollView style={{ maxHeight: 380 }} contentContainerStyle={{ gap: Spacing.md }}>
              {plans.length === 0 ? (
                <Text style={{ textAlign: "center", color: colors.muted, padding: Spacing.lg }}>
                  {ui("No active plans available right now. Please contact support.", "હાલમાં કોઈ સક્રિય પ્લાન ઉપલબ્ધ નથી. કૃપા કરીને સપોર્ટનો સંપર્ક કરો.")}
                </Text>
              ) : (
                plans.map((p) => {
                  const isBuying = buyingId === p.id || playBilling.buyingPlanId === p.id;
                  const priceInRupees = typeof p.price === "number" ? (p.price > 1000 ? p.price / 100 : p.price) : p.price;
                  const pricePerCredit = p.credits ? Math.round(priceInRupees / p.credits) : 0;
                  const playDisp = isAndroid
                    ? resolveAndroidPlanDisplay(
                        p,
                        playBilling.storeProducts,
                        playBilling.loadingProducts,
                        playBilling.storeError,
                        appLang
                      )
                    : null;
                  const btnDisabled = isAndroid
                    ? !playDisp?.enabled || buyingId !== null || playBilling.buyingPlanId !== null
                    : buyingId !== null;
                  const priceLabel = isAndroid
                    ? playDisp?.priceLabel || ui("Unavailable", "ઉપલબ્ધ નથી")
                    : `₹${priceInRupees}`;

                  return (
                    <View
                      key={p.id}
                      style={[
                        styles.planCard,
                        {
                          borderColor: p.popular ? colors.brandPrimary : colors.border,
                          backgroundColor: colors.surfaceSecondary,
                          opacity: isAndroid && !playDisp?.enabled ? 0.78 : 1,
                        },
                      ]}
                    >
                      {p.popular && (
                        <View style={[styles.popularBadge, { backgroundColor: colors.brandPrimary }]}>
                          <Text style={[styles.popularText, { color: colors.onBrandPrimary }]}>
                            {ui("MOST POPULAR", "સૌથી લોકપ્રિય")}
                          </Text>
                        </View>
                      )}
                      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                        <View style={{ flex: 1 }}>
                          <Text style={[styles.planName, { color: colors.onSurface }]}>
                            {p.name}
                          </Text>
                          <Text style={[styles.planCredits, { color: colors.brandPrimary }]}>
                            {p.credits} {ui("Template Credits", "અરજી ક્રેડિટ્સ")}
                          </Text>
                          {!isAndroid && pricePerCredit > 0 && (
                            <Text style={{ fontSize: 11, color: colors.muted, marginTop: 2 }}>
                              {ui(`₹${pricePerCredit} per document • Never expires`, `₹${pricePerCredit} પ્રતિ અરજી • ક્યારેય એક્સપાયર નહીં`)}
                            </Text>
                          )}
                          {isAndroid && playDisp?.statusText ? (
                            <Text style={{ fontSize: 11, color: colors.muted, marginTop: 2 }}>
                              {playDisp.statusText}
                            </Text>
                          ) : null}
                        </View>
                        <View style={{ alignItems: "flex-end" }}>
                          <Text style={[styles.planPrice, { color: colors.onSurface, fontSize: isAndroid && !playDisp?.enabled ? 13 : 20 }]}>
                            {priceLabel}
                          </Text>
                          <Pressable
                            testID={`buy-plan-${p.id}`}
                            disabled={btnDisabled}
                            onPress={() => handlePurchase(p)}
                            style={({ pressed }) => [
                              styles.buyBtn,
                              { backgroundColor: colors.brandPrimary, opacity: btnDisabled ? 0.5 : 1 },
                              (pressed || isBuying) && !btnDisabled && { opacity: 0.8 },
                            ]}
                          >
                            {isBuying ? (
                              <ActivityIndicator size="small" color={colors.onBrandPrimary} />
                            ) : (
                              <Text style={[styles.buyBtnText, { color: colors.onBrandPrimary }]}>
                                {isAndroid && !playDisp?.enabled
                                  ? ui("Unavailable", "ઉપલબ્ધ નથી")
                                  : ui("Buy Now", "હવે ખરીદો")}
                              </Text>
                            )}
                          </Pressable>
                        </View>
                      </View>
                    </View>
                  );
                })
              )}
            </ScrollView>
          )}

          {/* Footer */}
          <View style={styles.footer}>
            <Pressable
              testID="cancel-plan-modal"
              onPress={onClose}
              style={({ pressed }) => [
                styles.cancelBtn,
                { borderColor: colors.border },
                pressed && { opacity: 0.7 },
              ]}
            >
              <Text style={[styles.cancelBtnText, { color: colors.muted }]}>{t("close")}</Text>
            </Pressable>
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: "rgba(0, 0, 0, 0.6)",
    justifyContent: "center",
    alignItems: "center",
    padding: Spacing.lg,
  },
  modalContainer: {
    width: "100%",
    maxWidth: 500,
    borderRadius: Radius.lg,
    borderWidth: 1,
    padding: Spacing.xl,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 10 },
    shadowOpacity: 0.3,
    shadowRadius: 28,
    elevation: 12,
  },
  header: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
    marginBottom: Spacing.md,
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: "700",
  },
  headerSub: {
    fontSize: 12,
    marginTop: 2,
  },
  closeBtn: {
    width: 32,
    height: 32,
    borderRadius: 16,
    justifyContent: "center",
    alignItems: "center",
  },
  balancePill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: Spacing.md,
    paddingVertical: 8,
    borderRadius: Radius.md,
    borderWidth: 1,
    marginBottom: Spacing.md,
  },
  errorBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: "rgba(239, 68, 68, 0.12)",
    borderWidth: 1,
    borderColor: "rgba(239, 68, 68, 0.3)",
    padding: Spacing.sm,
    borderRadius: Radius.md,
    marginBottom: Spacing.md,
  },
  errorText: {
    color: "#EF4444",
    fontSize: 12,
    flex: 1,
  },
  planCard: {
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1.5,
    position: "relative",
  },
  popularBadge: {
    position: "absolute",
    top: -10,
    right: 12,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 4,
  },
  popularText: {
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 0.5,
  },
  planName: {
    fontSize: 15,
    fontWeight: "700",
  },
  planCredits: {
    fontSize: 13,
    fontWeight: "600",
    marginTop: 2,
  },
  planPrice: {
    fontSize: 18,
    fontWeight: "800",
    marginBottom: 6,
  },
  buyBtn: {
    paddingHorizontal: Spacing.md,
    paddingVertical: 6,
    borderRadius: Radius.sm,
    minWidth: 84,
    alignItems: "center",
    justifyContent: "center",
  },
  buyBtnText: {
    fontSize: 12,
    fontWeight: "700",
  },
  footer: {
    marginTop: Spacing.lg,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: "rgba(255,255,255,0.1)",
    paddingTop: Spacing.sm,
  },
  cancelBtn: {
    paddingVertical: Spacing.sm,
    borderRadius: Radius.md,
    alignItems: "center",
    justifyContent: "center",
  },
  cancelBtnText: {
    fontSize: 13,
    fontWeight: "600",
  },
});
