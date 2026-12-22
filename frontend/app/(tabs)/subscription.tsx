import { useCallback, useEffect, useState } from "react";
import { ActivityIndicator, Alert, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { LinearGradient } from "expo-linear-gradient";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router, useFocusEffect } from "expo-router";

import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { api } from "@/src/api/client";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { DesktopPage } from "@/src/components/DesktopPage";
import { safeBack } from "@/src/utils/navigation";
import { useAuth } from "@/src/context/AuthContext";
import {
  CREDIT_PURCHASE_INFO_MESSAGE,
  CREDIT_PURCHASE_INFO_TITLE,
  filterAllowedPlans,
  getCachedPlans,
  getCachedWallet,
  setCachedPlans,
  setCachedWallet,
} from "@/src/constants/plans";
import {
  buyPlanWithWebRazorpay,
  isWebRazorpayEnabled,
  preloadWebRazorpay,
} from "@/src/utils/razorpayCheckout";

export default function Subscription() {
  const { colors, isDark } = useTheme();
  const { t, ui } = useAppLanguage();
  const { isDesktop } = useResponsive();
  const insets = useSafeAreaInsets();
  const { user, refresh: refreshAuth } = useAuth();
  const isWeb = Platform.OS === "web";

  // Instant render from cache — 0ms blank delay
  const [plans, setPlans] = useState<any[]>(() => (isWeb ? getCachedPlans() : []));
  const [wallet, setWallet] = useState(() => getCachedWallet() || {
    balance: user?.wallet_balance ?? 0,
    total_used: user?.total_credits_used ?? 0,
  });
  const [buying, setBuying] = useState<string | null>(null);
  const [refreshingWallet, setRefreshingWallet] = useState(false);
  const [paymentStatus, setPaymentStatus] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Sync wallet display when AuthContext updates balance (e.g. foreground resume on Android)
  useEffect(() => {
    if (typeof user?.wallet_balance === "number") {
      setWallet((prev) => ({
        balance: user.wallet_balance!,
        total_used: user.total_credits_used ?? prev.total_used,
      }));
    }
  }, [user?.wallet_balance, user?.total_credits_used]);

  // Proactively prefetch Razorpay Checkout script only on web
  useEffect(() => {
    if (isWeb) {
      preloadWebRazorpay();
    }
  }, [isWeb]);

  const isUnlimited = Boolean(user?.unlimited_access || user?.is_owner || user?.is_partner || (wallet as any)?.unlimited || (wallet as any)?.unlimited_access);

  const loadWalletAndPlans = useCallback(async () => {
    const [p, w] = await Promise.all([
      isWeb ? api.plans().catch(() => getCachedPlans()) : Promise.resolve([]),
      api.wallet().catch(() => getCachedWallet() || { balance: user?.wallet_balance ?? 0, total_used: user?.total_credits_used ?? 0 }),
    ]);
    return { p, w };
  }, [isWeb, user?.total_credits_used, user?.wallet_balance]);

  useFocusEffect(useCallback(() => {
    let active = true;
    (async () => {
      try {
        const { p, w } = await loadWalletAndPlans();
        if (isWeb && active && Array.isArray(p) && p.length > 0) {
          const filtered = filterAllowedPlans(p);
          if (filtered.length > 0) {
            setPlans(filtered);
            setCachedPlans(filtered);
          }
        }
        if (active && w && typeof w === "object") {
          setWallet(w);
          setCachedWallet(w);
        }
      } catch {
        // Retain current plans and wallet gracefully
      }
    })();
    return () => {
      active = false;
    };
  }, [isWeb, loadWalletAndPlans]));

  const refreshWalletBalance = async () => {
    if (refreshingWallet) return;
    setRefreshingWallet(true);
    setPaymentStatus(null);
    try {
      const [w] = await Promise.all([api.wallet(), refreshAuth().catch(() => undefined)]);
      if (w && typeof w === "object") {
        setWallet(w);
        setCachedWallet(w);
      }
      setPaymentStatus({
        type: "success",
        text: ui("Credit balance refreshed from server.", "સર્વર પરથી ક્રેડિટ બેલેન્સ અપડેટ થયું છે."),
      });
    } catch (e: any) {
      setPaymentStatus({
        type: "error",
        text: e?.message || ui("Could not refresh balance.", "બેલેન્સ રિફ્રેશ થઈ શક્યું નથી."),
      });
    } finally {
      setRefreshingWallet(false);
    }
  };

  const buy = async (id: string) => {
    if (!isWeb) return;
    if (buying !== null) return;
    setBuying(id);
    setPaymentStatus(null);
    try {
      const res = isWebRazorpayEnabled()
        ? await buyPlanWithWebRazorpay(id, user)
        : await api.purchase(id);
      const nextBalance = typeof res?.balance === "number" ? res.balance : wallet.balance;
      setWallet({ balance: nextBalance, total_used: wallet.total_used });
      setCachedWallet({ balance: nextBalance, total_used: wallet.total_used });
      void refreshAuth().catch(() => {});
      const okMsg = ui(
        `Credits added to your wallet. New balance: ${nextBalance} credits.`,
        `તમારા વૉલેટમાં ક્રેડિટ્સ ઉમેરાઈ ગઈ છે. નવું બેલેન્સ: ${nextBalance} ક્રેડિટ્સ.`
      );
      setPaymentStatus({ type: "success", text: okMsg });
      if (typeof window !== "undefined" && typeof window.alert === "function") {
        window.alert(`${ui("Payment Successful", "ચુકવણી સફળ")} — ${okMsg}`);
      } else {
        Alert.alert(ui("Payment Successful", "ચુકવણી સફળ"), okMsg);
      }
    } catch (e: any) {
      const failMsg = e?.message || ui("Payment could not be completed", "ચુકવણી પૂર્ણ થઈ શકી નથી");
      setPaymentStatus({ type: "error", text: failMsg });
      if (typeof window !== "undefined" && typeof window.alert === "function") {
        window.alert(failMsg);
      } else {
        Alert.alert(ui("Payment Failed", "ચુકવણી નિષ્ફળ"), failMsg);
      }
    } finally {
      setBuying(null);
    }
  };

  // ------------------------- ANDROID / MOBILE CONSUMPTION-ONLY -------------------------
  if (!isWeb) {
    const heroStats = (
      <View style={styles.heroStats}>
        <View style={styles.heroStat}>
          <Text style={styles.heroStatVal}>{wallet.total_used}</Text>
          <Text style={styles.heroStatLbl}>{ui("Used", "વપરાયેલ")}</Text>
        </View>
        <View style={styles.heroDivider} />
        <View style={styles.heroStat}>
          <Text style={styles.heroStatVal}>{ui("1 Credit", "૧ ક્રેડિટ")}</Text>
          <Text style={styles.heroStatLbl}>{ui("Per Template", "પ્રતિ અરજી")}</Text>
        </View>
      </View>
    );

    const body = (
      <>
        <LinearGradient
          colors={isDark ? ["#0B1B3D", "#061024"] : ["#0B1B3D", "#112240"]}
          style={isDesktop ? styles.dHero : styles.hero}
        >
          <View style={isDesktop ? { flex: 1 } : { alignItems: "center" }}>
            <Text style={styles.heroLabel}>
              {isUnlimited
                ? (user?.is_owner ? ui("OWNER UNLIMITED ACCESS", "માલિક અમર્યાદિત ઍક્સેસ") : ui("PARTNER UNLIMITED ACCESS", "પાર્ટનર અમર્યાદિત ઍક્સેસ"))
                : ui("YOUR WALLET", "તમારું વૉલેટ")}
            </Text>
            <Text style={styles.heroBalance}>{isUnlimited ? t("unlimited") : wallet.balance}</Text>
            <Text style={styles.heroSub}>
              {isUnlimited ? ui("Templates Access Active", "અરજીઓનો ઍક્સેસ સક્રિય") : ui("Credits Remaining", "ક્રેડિટ્સ બાકી")}
            </Text>
          </View>
          {isDesktop ? <View style={styles.dHeroStats}>{heroStats}</View> : heroStats}
        </LinearGradient>

        <View style={{ paddingHorizontal: isDesktop ? 0 : Spacing.lg, gap: Spacing.md }}>
          {paymentStatus ? (
            <View
              testID="wallet-status-banner"
              style={[
                styles.statusBanner,
                {
                  backgroundColor: paymentStatus.type === "success" ? "rgba(16,185,129,0.12)" : "rgba(239,68,68,0.12)",
                  borderColor: paymentStatus.type === "success" ? "#10B981" : "#EF4444",
                },
              ]}
            >
              <Ionicons
                name={paymentStatus.type === "success" ? "checkmark-circle" : "alert-circle"}
                size={18}
                color={paymentStatus.type === "success" ? "#10B981" : "#EF4444"}
              />
              <Text style={{ flex: 1, marginLeft: Spacing.sm, color: colors.onSurface, fontSize: 13, fontWeight: "600" }}>
                {paymentStatus.text}
              </Text>
            </View>
          ) : null}

          <Pressable
            testID="wallet-refresh-btn"
            onPress={refreshWalletBalance}
            disabled={refreshingWallet}
            style={[
              styles.refreshBtn,
              { backgroundColor: colors.surfaceSecondary, borderColor: colors.border, opacity: refreshingWallet ? 0.6 : 1 },
            ]}
          >
            {refreshingWallet ? (
              <ActivityIndicator size="small" color={colors.brandPrimary} />
            ) : (
              <Ionicons name="refresh-outline" size={18} color={colors.brandPrimary} />
            )}
            <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 14, marginLeft: 8 }}>
              {refreshingWallet ? ui("Refreshing Balance...", "બેલેન્સ રિફ્રેશ થાય છે...") : ui("Refresh Credit Balance", "ક્રેડિટ બેલેન્સ રિફ્રેશ કરો")}
            </Text>
          </Pressable>

          {/* Non-clickable Credit Purchase Information */}
          <View
            testID="credit-purchase-info"
            style={[styles.infoCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.brandPrimary + "55" }]}
          >
            <View style={{ flexDirection: "row", alignItems: "center", marginBottom: Spacing.sm }}>
              <Ionicons name="information-circle-outline" size={20} color={colors.brandPrimary} />
              <Text style={{ color: colors.onSurface, fontWeight: "800", fontSize: 15, marginLeft: 8 }}>
                {ui(CREDIT_PURCHASE_INFO_TITLE.en, CREDIT_PURCHASE_INFO_TITLE.gu)}
              </Text>
            </View>
            <Text style={{ color: colors.onSurfaceSecondary, fontSize: 13, lineHeight: 20 }}>
              {ui(CREDIT_PURCHASE_INFO_MESSAGE.en, CREDIT_PURCHASE_INFO_MESSAGE.gu)}
            </Text>
          </View>

          <Pressable
            testID="txn-link"
            onPress={() => router.push("/transactions" as any)}
            style={[styles.txnRow, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
          >
            <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
              <Ionicons name="receipt-outline" size={18} color={colors.brandPrimary} />
              <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 14 }}>
                {ui("Transaction History", "વ્યવહાર ઇતિહાસ")}
              </Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={colors.muted} />
          </Pressable>
        </View>
      </>
    );

    if (isDesktop) {
      return (
        <DesktopPage
          title={ui("Credit Wallet", "ક્રેડિટ વૉલેટ")}
          subtitle={ui("Account credit balance and usage", "એકાઉન્ટ ક્રેડિટ બેલેન્સ અને વપરાશ")}
          onBack={() => safeBack("/(tabs)/home")}
        >
          {body}
        </DesktopPage>
      );
    }

    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top"]}>
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "space-between",
            paddingHorizontal: Spacing.md,
            paddingVertical: 12,
            borderBottomWidth: 1,
            borderBottomColor: colors.border,
          }}
        >
          <Pressable testID="sub-back" onPress={() => safeBack("/(tabs)/home")} hitSlop={12}>
            <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
          </Pressable>
          <Text style={{ fontSize: 17, fontWeight: "700", color: colors.onSurface }}>{ui("Credit Wallet", "ક્રેડિટ વૉલેટ")}</Text>
          <View style={{ width: 24 }} />
        </View>
        <ScrollView
          style={{ flex: 1 }}
          contentContainerStyle={{ paddingBottom: Math.max(90, 60 + insets.bottom + Spacing.xl) }}
        >
          {body}
        </ScrollView>
      </SafeAreaView>
    );
  }

  // ------------------------- WEBSITE (RAZORPAY CHECKOUT) -------------------------
  const singlePlan = plans.find((x) => x.id === "single");
  const singleBaselinePrice = typeof singlePlan?.price === "number" && singlePlan.price > 0 ? singlePlan.price : 9;

  const renderPlanCard = (p: any, wide: boolean) => {
    const isSingle = p.id === "single";
    const isPopular = p.popular;
    const disabled = buying !== null;
    const isProcessing = buying === p.id;
    const priceText = `₹${p.price}`;
    const savingsPct = Math.max(0, Math.round((1 - p.per_template / singleBaselinePrice) * 100));

    return (
      <View
        key={p.id}
        style={[
          wide ? styles.dPlanCard : styles.planCard,
          {
            backgroundColor: colors.surfaceSecondary,
            borderColor: isPopular ? colors.brandPrimary : colors.border,
            borderWidth: isPopular ? 2 : 1,
          },
        ]}
      >
        {isPopular ? (
          <View style={[styles.popularBadge, { backgroundColor: colors.brandPrimary }]}>
            <Text style={{ color: colors.onBrandPrimary, fontWeight: "800", fontSize: 10, letterSpacing: 1 }}>
              {ui("MOST POPULAR", "સૌથી લોકપ્રિય")}
            </Text>
          </View>
        ) : null}
        <View style={styles.planTop}>
          <View style={{ flex: 1 }}>
            <Text style={{ color: colors.onSurface, fontSize: 16, fontWeight: "700" }}>{p.name}</Text>
            <Text style={{ color: colors.muted, fontSize: 12, marginTop: 2 }}>
              {isSingle
                ? ui("1 template credit • One-time", "૧ અરજી ક્રેડિટ • એક વખતની ચુકવણી")
                : ui(`${p.credits} template credits`, `${p.credits} અરજી ક્રેડિટ્સ`)}
            </Text>
          </View>
          <View style={{ alignItems: "flex-end" }}>
            <Text style={{ color: colors.brandPrimary, fontSize: 26, fontWeight: "800", fontFamily: "serif" }}>
              {priceText}
            </Text>
            {!isSingle && (
              <Text style={{ color: colors.muted, fontSize: 11 }}>{ui(`≈ ₹${p.per_template}/template`, `≈ ₹${p.per_template}/અરજી`)}</Text>
            )}
          </View>
        </View>
        {!isSingle && savingsPct > 0 && (
          <View style={[styles.savingRow, { backgroundColor: colors.brandTertiary }]}>
            <Ionicons name="trending-down" size={14} color={colors.onBrandTertiary} />
            <Text style={{ color: colors.onBrandTertiary, fontSize: 12, fontWeight: "700", marginLeft: 4 }}>
              {ui(`Save ${savingsPct}% vs ₹${singleBaselinePrice}/template`, `₹${singleBaselinePrice}/અરજીની સામે ${savingsPct}% બચત`)}
            </Text>
          </View>
        )}
        <Pressable
          testID={`buy-${p.id}`}
          onPress={() => buy(p.id)}
          disabled={disabled}
          style={[styles.buyBtn, { backgroundColor: colors.brand, opacity: disabled ? 0.5 : 1 }]}
        >
          <Text style={{ color: "#FFF", fontWeight: "700", fontSize: 14 }}>
            {isProcessing
              ? ui("Processing...", "પ્રક્રિયા ચાલુ છે...")
              : isSingle
                ? ui("Buy 1 Template", "૧ અરજી ખરીદો")
                : ui("Purchase", "ખરીદો")}
          </Text>
        </Pressable>
      </View>
    );
  };

  const renderStatusBanner = () =>
    paymentStatus ? (
      <View
        testID="payment-status-banner"
        style={[
          styles.statusBanner,
          {
            marginHorizontal: isDesktop ? 0 : Spacing.lg,
            marginBottom: Spacing.md,
            backgroundColor: paymentStatus.type === "success" ? "rgba(16,185,129,0.12)" : "rgba(239,68,68,0.12)",
            borderColor: paymentStatus.type === "success" ? "#10B981" : "#EF4444",
          },
        ]}
      >
        <Ionicons
          name={paymentStatus.type === "success" ? "checkmark-circle" : "alert-circle"}
          size={18}
          color={paymentStatus.type === "success" ? "#10B981" : "#EF4444"}
        />
        <Text style={{ flex: 1, marginLeft: Spacing.sm, color: colors.onSurface, fontSize: 13, fontWeight: "600" }}>
          {paymentStatus.text}
        </Text>
      </View>
    ) : null;

  // ------------------------- DESKTOP WEB -------------------------
  if (isDesktop) {
    return (
      <DesktopPage
        title={t("tabPlansWallet")}
        subtitle={ui("Credit packs — valid until consumed", "ક્રેડિટ પેક — વપરાય ત્યાં સુધી માન્ય")}
        onBack={() => safeBack("/(tabs)/home")}
      >
        <LinearGradient
          colors={isDark ? ["#0B1B3D", "#061024"] : ["#0B1B3D", "#112240"]}
          style={styles.dHero}
        >
          <View style={{ flex: 1 }}>
            <Text style={styles.heroLabel}>
              {isUnlimited
                ? (user?.is_owner ? ui("OWNER UNLIMITED ACCESS", "માલિક અમર્યાદિત ઍક્સેસ") : ui("PARTNER UNLIMITED ACCESS", "પાર્ટનર અમર્યાદિત ઍક્સેસ"))
                : ui("YOUR WALLET", "તમારું વૉલેટ")}
            </Text>
            <View style={{ flexDirection: "row", alignItems: "baseline", marginTop: 8 }}>
              <Text style={styles.heroBalance}>{isUnlimited ? t("unlimited") : wallet.balance}</Text>
              <Text style={styles.heroSub}>
                {isUnlimited ? ui(" Templates Access Active", " અરજીઓનો ઍક્સેસ સક્રિય") : ui(" Templates Remaining", " અરજીઓ બાકી")}
              </Text>
            </View>
            <Text style={{ color: "#A6B1C2", fontSize: 13, marginTop: 8 }}>
              {isUnlimited
                ? ui("You have permanent unlimited access to all templates. No credits are ever deducted.", "તમારી પાસે બધી અરજીઓનો કાયમી અમર્યાદિત ઍક્સેસ છે. કોઈ ક્રેડિટ કપાશે નહીં.")
                : ui("Each generated document consumes 1 template credit. Credits never expire.", "દરેક તૈયાર થતા દસ્તાવેજ માટે ૧ ક્રેડિટ વપરાય છે. ક્રેડિટ્સ ક્યારેય એક્સપાયર થતી નથી.")}
            </Text>
          </View>
          <View style={styles.dHeroStats}>
            <View style={styles.heroStat}>
              <Text style={styles.heroStatVal}>{wallet.total_used}</Text>
              <Text style={styles.heroStatLbl}>{ui("Used", "વપરાયેલ")}</Text>
            </View>
            <View style={styles.heroDivider} />
            <View style={styles.heroStat}>
              <Text style={styles.heroStatVal}>₹{singleBaselinePrice}</Text>
              <Text style={styles.heroStatLbl}>{ui("Per Template", "પ્રતિ અરજી")}</Text>
            </View>
            <View style={styles.heroDivider} />
            <View style={styles.heroStat}>
              <Text style={styles.heroStatVal}>₹0</Text>
              <Text style={styles.heroStatLbl}>{ui("Expiry", "અવધિ સમાપ્તિ")}</Text>
            </View>
          </View>
        </LinearGradient>

        {renderStatusBanner()}

        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: Spacing.lg }}>
          {plans.map((p) => renderPlanCard(p, true))}
        </View>

        <View style={[styles.info, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
          <Ionicons name="shield-checkmark" size={20} color={colors.brandPrimary} />
          <View style={{ flex: 1, marginLeft: Spacing.sm }}>
            <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 13 }}>{ui("Secure Payment", "સુરક્ષિત ચુકવણી")}</Text>
            <Text style={{ color: colors.muted, fontSize: 12, marginTop: 2 }}>
              {ui(
                "Payments powered by Razorpay. Credits added after successful verification.",
                "Razorpay દ્વારા સુરક્ષિત ચુકવણી. ચકાસણી બાદ તરત જ ક્રેડિટ ઉમેરાય છે."
              )}
            </Text>
          </View>
          <Pressable testID="txn-link" onPress={() => router.push("/transactions" as any)}>
            <Text style={{ color: colors.brandPrimary, fontWeight: "700", fontSize: 13 }}>{ui("Transaction History →", "વ્યવહાર ઇતિહાસ →")}</Text>
          </Pressable>
        </View>
      </DesktopPage>
    );
  }

  // ------------------------- MOBILE WEB -------------------------
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top"]}>
      <View
        style={{
          flexDirection: "row",
          alignItems: "center",
          justifyContent: "space-between",
          paddingHorizontal: Spacing.md,
          paddingVertical: 12,
          borderBottomWidth: 1,
          borderBottomColor: colors.border,
        }}
      >
        <Pressable testID="sub-back" onPress={() => safeBack("/(tabs)/home")} hitSlop={12}>
          <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={{ fontSize: 17, fontWeight: "700", color: colors.onSurface }}>{t("tabPlansWallet")}</Text>
        <View style={{ width: 24 }} />
      </View>
      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={{ paddingBottom: Math.max(90, 60 + insets.bottom + Spacing.xl) }}
      >
        <LinearGradient
          colors={isDark ? ["#0B1B3D", "#061024"] : ["#0B1B3D", "#112240"]}
          style={styles.hero}
        >
          <Text style={styles.heroLabel}>
            {isUnlimited
              ? (user?.is_owner ? ui("OWNER UNLIMITED ACCESS", "માલિક અમર્યાદિત ઍક્સેસ") : ui("PARTNER UNLIMITED ACCESS", "પાર્ટનર અમર્યાદિત ઍક્સેસ"))
              : ui("YOUR WALLET", "તમારું વૉલેટ")}
          </Text>
          <Text style={styles.heroBalance}>{isUnlimited ? t("unlimited") : wallet.balance}</Text>
          <Text style={styles.heroSub}>{isUnlimited ? ui("Templates Access Active", "અરજીઓનો ઍક્સેસ સક્રિય") : ui("Templates Remaining", "અરજીઓ બાકી")}</Text>
          <View style={styles.heroStats}>
            <View style={styles.heroStat}>
              <Text style={styles.heroStatVal}>{wallet.total_used}</Text>
              <Text style={styles.heroStatLbl}>{ui("Used", "વપરાયેલ")}</Text>
            </View>
            <View style={styles.heroDivider} />
            <View style={styles.heroStat}>
              <Text style={styles.heroStatVal}>₹{singleBaselinePrice}</Text>
              <Text style={styles.heroStatLbl}>{ui("Per Template", "પ્રતિ અરજી")}</Text>
            </View>
          </View>
        </LinearGradient>

        {renderStatusBanner()}

        <Text style={[styles.sectionTitle, { color: colors.onSurface }]}>{ui("Choose your plan", "તમારો પ્લાન પસંદ કરો")}</Text>
        <Text style={[styles.sectionSub, { color: colors.muted }]}>
          {ui("Credit packs — valid until consumed", "ક્રેડિટ પેક — વપરાય ત્યાં સુધી માન્ય")}
        </Text>

        <View style={{ paddingHorizontal: Spacing.lg, gap: Spacing.md }}>
          {plans.map((p) => renderPlanCard(p, false))}
        </View>

        <View style={[styles.info, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
          <Ionicons name="shield-checkmark" size={20} color={colors.brandPrimary} />
          <View style={{ flex: 1, marginLeft: Spacing.sm }}>
            <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 13 }}>{ui("Secure Payment", "સુરક્ષિત ચુકવણી")}</Text>
            <Text style={{ color: colors.muted, fontSize: 11, marginTop: 2 }}>
              {ui(
                "Payments powered by Razorpay. Credits added after successful verification.",
                "Razorpay દ્વારા સુરક્ષિત ચુકવણી. ચકાસણી બાદ તરત જ ક્રેડિટ ઉમેરાય છે."
              )}
            </Text>
          </View>
          <Pressable testID="txn-link" onPress={() => router.push("/transactions" as any)} style={{ marginLeft: Spacing.sm }}>
            <Text style={{ color: colors.brandPrimary, fontWeight: "700", fontSize: 12 }}>{ui("History →", "ઇતિહાસ →")}</Text>
          </Pressable>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  hero: {
    margin: Spacing.lg,
    borderRadius: Radius.lg,
    padding: Spacing.xl,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "rgba(197,160,89,0.2)",
  },
  heroLabel: { color: "#C5A059", fontSize: 11, letterSpacing: 2, fontWeight: "700" },
  heroBalance: { color: "#FFF", fontSize: 56, fontWeight: "800", fontFamily: "serif" },
  heroSub: { color: "#A6B1C2", fontSize: 13 },
  heroStats: { flexDirection: "row", marginTop: Spacing.lg, alignItems: "center" },
  heroStat: { paddingHorizontal: Spacing.lg, alignItems: "center" },
  heroStatVal: { color: "#FFF", fontSize: 18, fontWeight: "700" },
  heroStatLbl: { color: "#A6B1C2", fontSize: 11 },
  heroDivider: { width: 1, height: 30, backgroundColor: "rgba(255,255,255,0.15)" },
  sectionTitle: { fontSize: 18, fontWeight: "700", marginTop: Spacing.md, paddingHorizontal: Spacing.lg, fontFamily: "serif" },
  sectionSub: { fontSize: 12, paddingHorizontal: Spacing.lg, marginBottom: Spacing.md },
  planCard: { padding: Spacing.lg, borderRadius: Radius.lg, position: "relative" },
  popularBadge: { position: "absolute", top: -10, right: Spacing.lg, paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999 },
  planTop: { flexDirection: "row", alignItems: "flex-start" },
  savingRow: { flexDirection: "row", alignItems: "center", paddingHorizontal: Spacing.md, paddingVertical: 6, borderRadius: 8, marginTop: Spacing.md, alignSelf: "flex-start" },
  buyBtn: { marginTop: Spacing.md, paddingVertical: Spacing.md, borderRadius: Radius.md, alignItems: "center" },
  info: { flexDirection: "row", alignItems: "center", margin: Spacing.lg, padding: Spacing.md, borderRadius: Radius.md, borderWidth: 1 },
  statusBanner: {
    flexDirection: "row",
    alignItems: "center",
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  refreshBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: Spacing.md,
    paddingHorizontal: Spacing.lg,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  infoCard: {
    padding: Spacing.lg,
    borderRadius: Radius.lg,
    borderWidth: 1,
  },
  txnRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  // Desktop
  dHero: {
    flexDirection: "row", alignItems: "center",
    padding: Spacing.xl, borderRadius: 16, borderWidth: 1,
    borderColor: "rgba(197,160,89,0.2)",
  },
  dHeroStats: { flexDirection: "row", alignItems: "center", flexShrink: 0 },
  dPlanCard: {
    width: "31%", minWidth: 280, flexGrow: 1,
    padding: Spacing.xl, borderRadius: 16, position: "relative",
  },
});
