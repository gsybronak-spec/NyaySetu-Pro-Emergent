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
import {
  CREDIT_PURCHASE_INFO_MESSAGE,
  CREDIT_PURCHASE_INFO_TITLE,
  filterAllowedPlans,
  getCachedPlans,
  setCachedPlans,
  setCachedWallet,
} from "@/src/constants/plans";
import { useAuth } from "@/src/context/AuthContext";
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
  const { t, ui } = useAppLanguage();
  const { user, refresh: refreshAuth } = useAuth();
  const isWeb = Platform.OS === "web";
  // Instant initial plans from in-memory cache — zero blank loading delay
  const [plans, setPlans] = useState<any[]>(() => (isWeb ? getCachedPlans() : []));
  const [loading, setLoading] = useState(false);
  const [buyingId, setBuyingId] = useState<string | null>(null);
  const [refreshingBalance, setRefreshingBalance] = useState(false);
  const [localBalance, setLocalBalance] = useState<number>(currentBalance);
  const [error, setError] = useState<string | null>(null);
  const [infoStatus, setInfoStatus] = useState<string | null>(null);

  useEffect(() => {
    setLocalBalance(currentBalance);
  }, [currentBalance]);

  useEffect(() => {
    if (!visible) return;
    setError(null);
    setInfoStatus(null);
    if (!isWeb) {
      api
        .wallet()
        .then((w: any) => {
          if (typeof w?.balance === "number") {
            setLocalBalance(w.balance);
            setCachedWallet({ balance: w.balance, total_used: w.total_used ?? 0 });
            if (w.balance !== currentBalance) {
              onSuccess?.(w.balance);
            }
          }
        })
        .catch(() => {});
      return;
    }

    preloadWebRazorpay();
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
  }, [visible, isWeb, currentBalance, onSuccess]);

  const handleRefreshNativeWallet = async () => {
    if (refreshingBalance) return;
    setRefreshingBalance(true);
    setError(null);
    setInfoStatus(null);
    try {
      const [w] = await Promise.all([api.wallet(), refreshAuth().catch(() => undefined)]);
      const nextBal = typeof w?.balance === "number" ? w.balance : localBalance;
      setLocalBalance(nextBal);
      setCachedWallet({ balance: nextBal, total_used: w?.total_used ?? 0 });
      if (nextBal > 0) {
        onSuccess?.(nextBal);
        onClose();
        return;
      }
      setInfoStatus(ui("Credit balance refreshed. Still 0 credits remaining.", "ક્રેડિટ બેલેન્સ રિફ્રેશ થયું. હાલ ૦ ક્રેડિટ બાકી છે."));
    } catch (e: any) {
      setError(e?.message || ui("Could not refresh balance.", "બેલેન્સ રિફ્રેશ થઈ શક્યું નથી."));
    } finally {
      setRefreshingBalance(false);
    }
  };

  const handlePurchase = async (plan: any) => {
    if (!isWeb) return;
    if (buyingId !== null) return;
    setBuyingId(plan.id);
    setError(null);
    try {
      const res = isWebRazorpayEnabled()
        ? await buyPlanWithWebRazorpay(plan.id, user)
        : await api.purchase(plan.id);
      const balance = typeof res?.balance === "number" ? res.balance : currentBalance;
      setCachedWallet({ balance, total_used: 0 });
      void refreshAuth().catch(() => {});

      const msg = ui(
        `Payment Successful! ${plan.credits || ""} credits added. New balance: ${balance} credits.`,
        `ચુકવણી સફળ! ${plan.credits || ""} ક્રેડિટ્સ ઉમેરાઈ. નવું બેલેન્સ: ${balance} ક્રેડિટ્સ.`
      );
      if (typeof window !== "undefined" && typeof window.alert === "function") {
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

  const effectiveBalance = isWeb ? currentBalance : localBalance;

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
                <Ionicons name={isWeb ? "diamond" : "wallet-outline"} size={20} color="#C5A059" />
                <Text style={[styles.headerTitle, { color: colors.onSurface }]}>
                  {isWeb
                    ? ui("Purchase Template Credits", "અરજી ક્રેડિટ્સ ખરીદો")
                    : ui(CREDIT_PURCHASE_INFO_TITLE.en, CREDIT_PURCHASE_INFO_TITLE.gu)}
                </Text>
              </View>
              <Text style={[styles.headerSub, { color: colors.muted }]}>
                {isWeb
                  ? ui("You have run out of credits • Choose a plan", "તમારી પાસે ક્રેડિટ સમાપ્ત થઈ ગઈ છે • યોજના પસંદ કરો")
                  : effectiveBalance <= 0
                    ? ui("No template credits remaining", "કોઈ અરજી ક્રેડિટ બાકી નથી")
                    : ui("Account credit balance and usage status", "એકાઉન્ટ ક્રેડિટ બેલેન્સ અને વપરાશ સ્થિતિ")}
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
              <Text style={{ fontWeight: "700", color: effectiveBalance > 0 ? "#10B981" : "#EF4444" }}>
                {effectiveBalance} {t("credits")}
              </Text>
            </Text>
          </View>

          {error && (
            <View style={styles.errorBox}>
              <Ionicons name="alert-circle" size={16} color="#EF4444" />
              <Text style={styles.errorText}>{error}</Text>
            </View>
          )}

          {infoStatus ? (
            <View style={[styles.balancePill, { backgroundColor: colors.surfaceSecondary, borderColor: colors.brandPrimary }]}>
              <Ionicons name="information-circle-outline" size={16} color={colors.brandPrimary} />
              <Text style={{ fontSize: 12, color: colors.onSurface, flex: 1 }}>{infoStatus}</Text>
            </View>
          ) : null}

          {!isWeb ? (
            <View style={{ gap: Spacing.md }}>
              <View
                testID="modal-credit-purchase-info"
                style={[styles.planCard, { borderColor: colors.brandPrimary + "55", backgroundColor: colors.surfaceSecondary }]}
              >
                <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 14, marginBottom: 6 }}>
                  {ui(CREDIT_PURCHASE_INFO_TITLE.en, CREDIT_PURCHASE_INFO_TITLE.gu)}
                </Text>
                <Text style={{ color: colors.onSurfaceSecondary, fontSize: 13, lineHeight: 20 }}>
                  {ui(CREDIT_PURCHASE_INFO_MESSAGE.en, CREDIT_PURCHASE_INFO_MESSAGE.gu)}
                </Text>
              </View>
              <Pressable
                testID="modal-refresh-wallet"
                disabled={refreshingBalance}
                onPress={handleRefreshNativeWallet}
                style={({ pressed }) => [
                  styles.buyBtn,
                  {
                    backgroundColor: colors.brandPrimary,
                    paddingVertical: 11,
                    opacity: refreshingBalance ? 0.6 : pressed ? 0.85 : 1,
                    flexDirection: "row",
                    gap: 8,
                  },
                ]}
              >
                {refreshingBalance ? (
                  <ActivityIndicator size="small" color={colors.onBrandPrimary} />
                ) : (
                  <Ionicons name="refresh-outline" size={16} color={colors.onBrandPrimary} />
                )}
                <Text style={[styles.buyBtnText, { color: colors.onBrandPrimary, fontSize: 13 }]}>
                  {ui("Refresh Balance", "બેલેન્સ રિફ્રેશ કરો")}
                </Text>
              </Pressable>
            </View>
          ) : loading ? (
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
                  const isBuying = buyingId === p.id;
                  const priceInRupees = typeof p.price === "number" ? (p.price > 1000 ? p.price / 100 : p.price) : p.price;
                  const pricePerCredit = p.credits ? Math.round(priceInRupees / p.credits) : 0;
                  const btnDisabled = buyingId !== null;
                  const priceLabel = `₹${priceInRupees}`;

                  return (
                    <View
                      key={p.id}
                      style={[
                        styles.planCard,
                        {
                          borderColor: p.popular ? colors.brandPrimary : colors.border,
                          backgroundColor: colors.surfaceSecondary,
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
                          {pricePerCredit > 0 && (
                            <Text style={{ fontSize: 11, color: colors.muted, marginTop: 2 }}>
                              {ui(`₹${pricePerCredit} per document • Never expires`, `₹${pricePerCredit} પ્રતિ અરજી • ક્યારેય એક્સપાયર નહીં`)}
                            </Text>
                          )}
                        </View>
                        <View style={{ alignItems: "flex-end" }}>
                          <Text style={[styles.planPrice, { color: colors.onSurface, fontSize: 20 }]}>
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
                                {ui("Buy Now", "હવે ખરીદો")}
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
