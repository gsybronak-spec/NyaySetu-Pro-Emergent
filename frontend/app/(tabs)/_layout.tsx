import { Redirect, Tabs } from "expo-router";
import { BottomTabBar } from "@react-navigation/bottom-tabs";
import Ionicons from "@expo/vector-icons/Ionicons";
import { useEffect } from "react";
import { ActivityIndicator, Platform, StyleSheet, Text } from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useTheme } from "@/src/theme/ThemeContext";
import { useAuth } from "@/src/context/AuthContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { useResponsive } from "@/src/hooks/useResponsive";
import { DesktopSidebar } from "@/src/components/DesktopSidebar";
import { catalogCache, setupAppReturnRevalidation } from "@/src/services/catalogCache";
import { Spacing } from "@/src/theme/tokens";

export default function TabsLayout() {
  const { colors } = useTheme();
  const { ready, user, profileSkipped } = useAuth();
  const { t } = useAppLanguage();
  const { isDesktop } = useResponsive();
  const insets = useSafeAreaInsets();

  useEffect(() => {
    // Setup automatic revalidation when returning to app (focus, visibilitychange, AppState)
    setupAppReturnRevalidation();

    // Load cached templates & order immediately via SWR (background revalidation respects cooldown)
    catalogCache.getActiveTemplatePairs(false).catch(() => {});

    // Pre-warm core master catalogs silently via SWR
    catalogCache.getDistricts().catch(() => {});
    catalogCache.getCaseTypes().catch(() => {});
    const warmTimer = setTimeout(() => {
      catalogCache.getLaws().catch(() => {});
      catalogCache.getCourts().catch(() => {});
    }, 600);
    return () => clearTimeout(warmTimer);
  }, []);

  // Route guard (C4): while auth initializes, render branded splash to avoid premature renders/401s
  if (!ready) {
    return (
      <LinearGradient colors={["#061024", "#0B1B3D", "#112240"]} style={splashStyles.container}>
        <Image
          source={Platform.OS === "web" ? "/logo.webp" : require("../../assets/images/logo.png")}
          style={splashStyles.logo}
          contentFit="contain"
          priority="high"
          accessibilityLabel="NyaySetu Pro Logo"
        />
        <Text style={splashStyles.title}>NyaySetu Pro</Text>
        <Text style={splashStyles.tagline}>{t("tagline")}</Text>
        <ActivityIndicator color="#C5A059" style={{ marginTop: Spacing.xl }} />
      </LinearGradient>
    );
  }

  // Once ready: redirect to login if no session, or profile completion if incomplete
  if (!user) return <Redirect href="/(auth)/login" />;
  const isComplete = (user?.profile_completed ?? user?.is_profile_complete ?? false) || profileSkipped;
  if (!isComplete) return <Redirect href={"/profile-completion" as any} />;

  const bottomInset = insets.bottom;
  const tabHeight = 70 + (bottomInset > 0 ? bottomInset : 10);

  return (
    <Tabs
      backBehavior="history"
      tabBar={(props) =>
        isDesktop ? <DesktopSidebar {...props} /> : <BottomTabBar {...props} />
      }
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.brandPrimary,
        tabBarInactiveTintColor: colors.muted,
        tabBarStyle: {
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          borderTopWidth: 1,
          height: tabHeight,
          paddingTop: 5,
          paddingBottom: bottomInset > 0 ? bottomInset : 10,
        },
        tabBarItemStyle: {
          paddingVertical: 1,
          justifyContent: "center",
          alignItems: "center",
        },
        tabBarLabelStyle: {
          fontSize: 11,
          lineHeight: 14,
          fontWeight: "600",
          marginTop: 1,
          marginBottom: 0,
        },
      }}
    >
      <Tabs.Screen
        name="home"
        options={{
          title: t("tabHome"),
          tabBarLabel: t("tabHome"),
          tabBarIcon: ({ color, size }) => <Ionicons name="home" size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="cases"
        options={{
          title: t("tabMyCases"),
          tabBarLabel: t("tabMyCases"),
          tabBarIcon: ({ color, size }) => <Ionicons name="folder-open" size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="templates"
        options={{
          title: t("tabTemplates"),
          tabBarLabel: t("tabTemplates"),
          tabBarIcon: ({ color, size }) => <Ionicons name="document-text" size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="subscription"
        options={{
          href: null,
          title: t("tabPlans"),
          tabBarLabel: t("tabPlans"),
          tabBarIcon: ({ color, size }) => <Ionicons name="diamond" size={size} color={color} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: t("tabProfile"),
          tabBarLabel: t("tabProfile"),
          tabBarIcon: ({ color, size }) => <Ionicons name="person-circle" size={size} color={color} />,
        }}
      />
    </Tabs>
  );
}

const splashStyles = StyleSheet.create({
  container: { flex: 1, alignItems: "center", justifyContent: "center" },
  logo: {
    width: 120,
    height: 129,
  },
  title: {
    color: "#FDFDFD",
    fontSize: 32,
    fontWeight: "700",
    marginTop: Spacing.xl,
    letterSpacing: 0.5,
    fontFamily: "serif",
  },
  tagline: {
    color: "#C5A059",
    fontSize: 14,
    marginTop: Spacing.sm,
    letterSpacing: 1.5,
    textTransform: "uppercase",
    fontWeight: "600",
  },
});
