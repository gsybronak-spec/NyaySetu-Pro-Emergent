import React, { useMemo, useRef, useState } from "react";
import { Alert, Linking, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router, useLocalSearchParams } from "expo-router";

import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { useAuth } from "@/src/context/AuthContext";
import { useResponsive } from "@/src/hooks/useResponsive";
import { Radius, Spacing } from "@/src/theme/tokens";
import { safeBack } from "@/src/utils/navigation";
import {
  LEGAL_DOCS,
  LEGAL_LAST_UPDATED_EN,
  LEGAL_LAST_UPDATED_GU,
  LegalActionLink,
  LegalDocKey,
  OFFICIAL_SITE_URL,
  OFFICIAL_SUPPORT_EMAIL,
} from "@/src/data/legalDocs";

const DOC_ORDER: LegalDocKey[] = ["privacy", "terms", "refund"];

function normalizeDocKey(raw: string | string[] | undefined): LegalDocKey {
  const val = Array.isArray(raw) ? raw[0] : raw;
  const key = String(val || "").trim().toLowerCase();
  if (key === "terms" || key === "refund" || key === "privacy") return key;
  return "privacy";
}

export default function LegalDocScreen() {
  const { colors } = useTheme();
  const { appLang, setAppLang, ui } = useAppLanguage();
  const { user } = useAuth();
  const { isDesktop, isTablet } = useResponsive();
  const { doc } = useLocalSearchParams<{ doc: string }>();

  const activeKey = normalizeDocKey(doc);
  const bundle = LEGAL_DOCS[activeKey];
  const content = appLang === "gu" ? bundle.gu : bundle.en;
  const lastUpdated = appLang === "gu" ? LEGAL_LAST_UPDATED_GU : LEGAL_LAST_UPDATED_EN;

  const scrollRef = useRef<ScrollView>(null);
  const [sectionsTopY, setSectionsTopY] = useState(0);
  const sectionOffsets = useRef<Record<string, number>>({});

  const useReadableColumn = isDesktop || isTablet;

  const openEmail = (mailtoUrl?: string) => {
    const url = mailtoUrl || `mailto:${OFFICIAL_SUPPORT_EMAIL}?subject=NyaySetu%20Pro%20Inquiry`;
    Linking.openURL(url).catch(() => {
      Alert.alert(
        ui("Official Contact Email", "સત્તાવાર સંપર્ક ઈમેલ"),
        ui(
          `Please write to us at: ${OFFICIAL_SUPPORT_EMAIL}`,
          `કૃપા કરીને અમને આ ઈમેલ પર લખો: ${OFFICIAL_SUPPORT_EMAIL}`
        )
      );
    });
  };

  const handleAction = (action: LegalActionLink) => {
    if (action.type === "email") {
      openEmail(action.target);
      return;
    }
    router.push(action.target as any);
  };

  const scrollToSection = (sectionId: string) => {
    const relY = sectionOffsets.current[sectionId];
    if (typeof relY !== "number") return;
    scrollRef.current?.scrollTo({ y: Math.max(0, sectionsTopY + relY - 14), animated: true });
  };

  const docTabs = useMemo(
    () =>
      DOC_ORDER.map((k) => {
        const b = LEGAL_DOCS[k];
        return {
          key: k,
          label: appLang === "gu" ? b.gu.shortTitle : b.en.shortTitle,
        };
      }),
    [appLang]
  );

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
      {/* Sticky Top Header */}
      <View style={[styles.header, { borderBottomColor: colors.border, backgroundColor: colors.surface }]}>
        <Pressable
          testID="legal-back"
          onPress={() => safeBack(user ? "/(tabs)/profile" : "/(auth)/login")}
          hitSlop={12}
          accessibilityRole="button"
          accessibilityLabel={ui("Go back", "પાછા જાઓ")}
          style={styles.backBtn}
        >
          <Ionicons name="chevron-back" size={22} color={colors.onSurface} />
        </Pressable>

        <Text numberOfLines={1} style={[styles.headerTitle, { color: colors.onSurface }]}>
          {content.shortTitle}
        </Text>

        {/* Bilingual EN / GU Switcher */}
        <View
          testID="legal-lang-toggle"
          style={[styles.langToggle, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
        >
          <Pressable
            testID="legal-lang-en"
            onPress={() => setAppLang("en")}
            accessibilityRole="button"
            accessibilityState={{ selected: appLang === "en" }}
            style={[
              styles.langOption,
              appLang === "en" && { backgroundColor: colors.brandPrimary },
            ]}
          >
            <Text
              style={[
                styles.langOptionText,
                { color: appLang === "en" ? colors.onBrandPrimary : colors.muted },
              ]}
            >
              EN
            </Text>
          </Pressable>
          <Pressable
            testID="legal-lang-gu"
            onPress={() => setAppLang("gu")}
            accessibilityRole="button"
            accessibilityState={{ selected: appLang === "gu" }}
            style={[
              styles.langOption,
              appLang === "gu" && { backgroundColor: colors.brandPrimary },
            ]}
          >
            <Text
              style={[
                styles.langOptionText,
                { color: appLang === "gu" ? colors.onBrandPrimary : colors.muted },
              ]}
            >
              ગુજરાતી
            </Text>
          </Pressable>
        </View>
      </View>

      <ScrollView
        ref={scrollRef}
        contentContainerStyle={[
          styles.scrollContent,
          useReadableColumn && styles.desktopContentContainer,
        ]}
      >
        {/* Document Type Switcher */}
        <View
          accessibilityRole="tablist"
          style={[styles.docTabsWrap, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
        >
          {docTabs.map((tab) => {
            const active = tab.key === activeKey;
            return (
              <Pressable
                key={tab.key}
                testID={`legal-tab-${tab.key}`}
                onPress={() => {
                  if (!active) router.replace(`/legal/${tab.key}` as any);
                }}
                accessibilityRole="tab"
                accessibilityState={{ selected: active }}
                style={[
                  styles.docTab,
                  active && { backgroundColor: colors.brand },
                ]}
              >
                <Text
                  style={[
                    styles.docTabText,
                    { color: active ? "#FFFFFF" : colors.onSurfaceSecondary },
                  ]}
                >
                  {tab.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {/* Hero Document Card */}
        <View style={[styles.heroCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
          <View style={styles.heroBadgeRow}>
            <View style={[styles.eyebrowPill, { backgroundColor: colors.brandPrimary + "22" }]}>
              <Ionicons name="shield-checkmark-outline" size={14} color={colors.brandPrimary} />
              <Text style={[styles.eyebrowText, { color: colors.onBrandTertiary }]}>NYAYSETU PRO</Text>
            </View>
            <View style={[styles.jurisdictionPill, { borderColor: colors.border, backgroundColor: colors.surface }]}>
              <Text style={[styles.jurisdictionText, { color: colors.onSurfaceSecondary }]}>
                {content.jurisdictionBadge}
              </Text>
            </View>
          </View>

          <Text accessibilityRole="header" style={[styles.docH1, { color: colors.onSurface }, isDesktop && styles.docH1Desktop]}>
            {content.title}
          </Text>
          <Text style={[styles.docSubtitle, { color: colors.onSurfaceSecondary }]}>
            {content.subtitle}
          </Text>

          <View style={[styles.metaRow, { borderTopColor: colors.border }]}>
            <View style={styles.metaItem}>
              <Ionicons name="calendar-outline" size={15} color={colors.brandPrimary} />
              <Text style={[styles.metaText, { color: colors.onSurfaceSecondary }]}>
                {ui("Last Updated:", "છેલ્લો સુધારો:")}{" "}
                <Text style={{ fontWeight: "700", color: colors.onSurface }}>{lastUpdated}</Text>
              </Text>
            </View>

            <Pressable
              testID="legal-hero-email"
              onPress={() => openEmail()}
              accessibilityRole="link"
              style={styles.metaEmailBtn}
            >
              <Ionicons name="mail-outline" size={15} color={colors.brandPrimary} />
              <Text style={[styles.metaEmailText, { color: colors.brandPrimary }]}>
                {OFFICIAL_SUPPORT_EMAIL}
              </Text>
            </Pressable>
          </View>
        </View>

        {/* Quick Contents / Section Jump Navigation */}
        <View style={[styles.tocCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
          <Text style={[styles.tocHeading, { color: colors.onSurface }]}>
            {content.tocTitle}
          </Text>
          <View style={styles.tocGrid}>
            {content.sections.map((sec) => (
              <Pressable
                key={sec.id}
                testID={`legal-toc-${sec.id}`}
                onPress={() => scrollToSection(sec.id)}
                accessibilityRole="button"
                style={({ pressed }) => [
                  styles.tocLinkPill,
                  { borderColor: colors.border, backgroundColor: colors.surface },
                  pressed && { opacity: 0.75 },
                ]}
              >
                <Text style={[styles.tocLinkText, { color: colors.onSurfaceSecondary }]}>
                  {sec.heading}
                </Text>
              </Pressable>
            ))}
          </View>
        </View>

        {/* Numbered Legal Sections */}
        <View
          onLayout={(e) => setSectionsTopY(e.nativeEvent.layout.y)}
          style={styles.sectionsWrap}
        >
          {content.sections.map((section) => (
            <View
              key={section.id}
              onLayout={(e) => {
                sectionOffsets.current[section.id] = e.nativeEvent.layout.y;
              }}
              style={[styles.sectionCard, { backgroundColor: colors.surface, borderColor: colors.border }]}
            >
              <Text accessibilityRole="header" style={[styles.sectionH2, { color: colors.onSurface }]}>
                {section.heading}
              </Text>

              {section.paragraphs?.map((para, idx) => (
                <Text key={`p-${idx}`} style={[styles.bodyPara, { color: colors.onSurfaceSecondary }]}>
                  {para}
                </Text>
              ))}

              {section.bullets?.map((bullet, idx) => (
                <View key={`b-${idx}`} style={styles.bulletRow}>
                  <Text style={[styles.bulletDot, { color: colors.brandPrimary }]}>•</Text>
                  <Text style={[styles.bulletText, { color: colors.onSurfaceSecondary }]}>
                    {bullet}
                  </Text>
                </View>
              ))}

              {section.subsections?.map((sub, sIdx) => (
                <View
                  key={`sub-${sIdx}`}
                  style={[styles.subsectionBox, { borderLeftColor: colors.brandPrimary, backgroundColor: colors.surfaceSecondary }]}
                >
                  <Text style={[styles.subsectionH3, { color: colors.onSurface }]}>
                    {sub.title}
                  </Text>
                  {sub.paragraphs?.map((sp, pIdx) => (
                    <Text key={`sp-${pIdx}`} style={[styles.subPara, { color: colors.onSurfaceSecondary }]}>
                      {sp}
                    </Text>
                  ))}
                  {sub.bullets?.map((sb, bIdx) => (
                    <View key={`sb-${bIdx}`} style={styles.bulletRow}>
                      <Text style={[styles.bulletDot, { color: colors.brandPrimary }]}>•</Text>
                      <Text style={[styles.bulletText, { color: colors.onSurfaceSecondary }]}>
                        {sb}
                      </Text>
                    </View>
                  ))}
                </View>
              ))}

              {section.actions && section.actions.length > 0 ? (
                <View style={styles.actionRow}>
                  {section.actions.map((act, aIdx) => (
                    <Pressable
                      key={`act-${aIdx}`}
                      onPress={() => handleAction(act)}
                      accessibilityRole={act.type === "email" ? "link" : "button"}
                      style={({ pressed }) => [
                        styles.actionBtn,
                        { borderColor: colors.brandPrimary, backgroundColor: colors.brandPrimary + "14" },
                        pressed && { opacity: 0.75 },
                      ]}
                    >
                      <Ionicons
                        name={act.type === "email" ? "mail-outline" : "arrow-forward-outline"}
                        size={15}
                        color={colors.onBrandTertiary}
                      />
                      <Text style={[styles.actionBtnText, { color: colors.onSurface }]}>
                        {act.label}
                      </Text>
                    </Pressable>
                  ))}
                </View>
              ) : null}
            </View>
          ))}
        </View>

        {/* Official Contact & Footer */}
        <View style={[styles.footerCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
          <Text style={[styles.footerHeading, { color: colors.onSurface }]}>
            {ui("Official Support & Grievance Contact", "સત્તાવાર સપોર્ટ અને ફરિયાદ સંપર્ક")}
          </Text>
          <Pressable
            testID="legal-footer-email"
            onPress={() => openEmail()}
            accessibilityRole="link"
            style={styles.footerEmailPill}
          >
            <Ionicons name="mail" size={16} color={colors.brandPrimary} />
            <Text style={[styles.footerEmailText, { color: colors.brandPrimary }]}>
              {OFFICIAL_SUPPORT_EMAIL}
            </Text>
          </Pressable>

          <View style={styles.footerLinksRow}>
            {docTabs.map((tab) => (
              <Pressable
                key={`ft-${tab.key}`}
                onPress={() => router.replace(`/legal/${tab.key}` as any)}
                style={styles.footerLinkBtn}
              >
                <Text style={[styles.footerLinkTxt, { color: colors.onSurfaceSecondary }]}>{tab.label}</Text>
              </Pressable>
            ))}
            <Pressable onPress={() => router.push("/support" as any)} style={styles.footerLinkBtn}>
              <Text style={[styles.footerLinkTxt, { color: colors.onSurfaceSecondary }]}>
                {ui("Support", "સપોર્ટ")}
              </Text>
            </Pressable>
            <Pressable onPress={() => router.push("/delete-account" as any)} style={styles.footerLinkBtn}>
              <Text style={[styles.footerLinkTxt, { color: colors.onSurfaceSecondary }]}>
                {ui("Delete Account", "એકાઉન્ટ ડિલીટ")}
              </Text>
            </Pressable>
          </View>

          <Text style={[styles.copyrightText, { color: colors.muted }]}>
            {`© ${new Date().getFullYear()} NyaySetu Pro · ${OFFICIAL_SITE_URL}`}
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    borderBottomWidth: StyleSheet.hairlineWidth,
    minHeight: 54,
  },
  backBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: "center",
    justifyContent: "center",
  },
  headerTitle: {
    flex: 1,
    fontSize: 16,
    fontWeight: "700",
    fontFamily: "serif",
    marginHorizontal: Spacing.sm,
  },
  langToggle: {
    flexDirection: "row",
    borderRadius: Radius.pill,
    borderWidth: 1,
    padding: 2,
  },
  langOption: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: Radius.pill,
    minHeight: 28,
    justifyContent: "center",
  },
  langOptionText: {
    fontSize: 12,
    fontWeight: "700",
  },
  scrollContent: {
    width: "100%",
    padding: Spacing.lg,
    paddingBottom: 96,
    gap: Spacing.md,
  },
  desktopContentContainer: {
    maxWidth: 820,
    alignSelf: "center",
    width: "100%",
    paddingVertical: Spacing.xl,
  },
  docTabsWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    borderRadius: Radius.md,
    borderWidth: 1,
    padding: 4,
    gap: 4,
  },
  docTab: {
    flexGrow: 1,
    minHeight: 40,
    paddingHorizontal: Spacing.md,
    paddingVertical: 8,
    borderRadius: Radius.sm,
    alignItems: "center",
    justifyContent: "center",
  },
  docTabText: {
    fontSize: 13,
    fontWeight: "700",
    textAlign: "center",
  },
  heroCard: {
    borderRadius: Radius.lg,
    borderWidth: 1,
    padding: Spacing.xl,
    gap: Spacing.sm,
  },
  heroBadgeRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: Spacing.sm,
    marginBottom: 2,
  },
  eyebrowPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radius.pill,
  },
  eyebrowText: {
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.8,
  },
  jurisdictionPill: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radius.pill,
    borderWidth: 1,
  },
  jurisdictionText: {
    fontSize: 11.5,
    fontWeight: "600",
  },
  docH1: {
    fontSize: 23,
    lineHeight: 31,
    fontWeight: "700",
    fontFamily: "serif",
  },
  docH1Desktop: {
    fontSize: 28,
    lineHeight: 36,
  },
  docSubtitle: {
    fontSize: 14.5,
    lineHeight: 22,
  },
  metaRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: Spacing.sm,
    paddingTop: Spacing.md,
    marginTop: Spacing.xs,
    borderTopWidth: StyleSheet.hairlineWidth,
  },
  metaItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  metaText: {
    fontSize: 13,
  },
  metaEmailBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    minHeight: 32,
  },
  metaEmailText: {
    fontSize: 13.5,
    fontWeight: "700",
    textDecorationLine: "underline",
  },
  tocCard: {
    width: "100%",
    minWidth: 0,
    borderRadius: Radius.md,
    borderWidth: 1,
    padding: Spacing.lg,
    gap: Spacing.sm,
  },
  tocHeading: {
    fontSize: 14,
    fontWeight: "700",
    letterSpacing: 0.3,
  },
  tocGrid: {
    width: "100%",
    minWidth: 0,
    flexDirection: "row",
    flexWrap: "wrap",
    gap: Spacing.xs,
  },
  tocLinkPill: {
    maxWidth: "100%",
    flexShrink: 1,
    borderRadius: Radius.sm,
    borderWidth: 1,
    paddingHorizontal: Spacing.sm,
    paddingVertical: 6,
    minHeight: 32,
    justifyContent: "center",
  },
  tocLinkText: {
    flexShrink: 1,
    fontSize: 12.5,
    lineHeight: 18,
    fontWeight: "600",
  },
  sectionsWrap: {
    width: "100%",
    minWidth: 0,
    gap: Spacing.md,
  },
  sectionCard: {
    width: "100%",
    minWidth: 0,
    borderRadius: Radius.md,
    borderWidth: 1,
    padding: Spacing.xl,
    gap: Spacing.sm,
  },
  sectionH2: {
    flexShrink: 1,
    fontSize: 17,
    lineHeight: 24,
    fontWeight: "700",
    marginBottom: 2,
  },
  bodyPara: {
    flexShrink: 1,
    fontSize: 14.5,
    lineHeight: 23,
  },
  bulletRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: Spacing.sm,
    paddingLeft: 4,
  },
  bulletDot: {
    fontSize: 16,
    lineHeight: 22,
    fontWeight: "700",
  },
  bulletText: {
    flex: 1,
    fontSize: 14,
    lineHeight: 22,
  },
  subsectionBox: {
    width: "100%",
    minWidth: 0,
    borderLeftWidth: 3,
    borderRadius: Radius.sm,
    padding: Spacing.md,
    marginTop: Spacing.xs,
    gap: Spacing.xs,
  },
  subsectionH3: {
    flexShrink: 1,
    fontSize: 15,
    lineHeight: 22,
    fontWeight: "700",
  },
  subPara: {
    flexShrink: 1,
    fontSize: 14,
    lineHeight: 22,
  },
  actionRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: Spacing.sm,
    marginTop: Spacing.xs,
  },
  actionBtn: {
    maxWidth: "100%",
    flexShrink: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: Spacing.md,
    paddingVertical: 8,
    minHeight: 38,
    borderRadius: Radius.pill,
    borderWidth: 1,
  },
  actionBtnText: {
    flexShrink: 1,
    fontSize: 13,
    fontWeight: "700",
  },
  footerCard: {
    borderRadius: Radius.md,
    borderWidth: 1,
    padding: Spacing.xl,
    alignItems: "center",
    gap: Spacing.sm,
  },
  footerHeading: {
    fontSize: 14,
    fontWeight: "700",
    textAlign: "center",
  },
  footerEmailPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    minHeight: 36,
    paddingHorizontal: Spacing.md,
  },
  footerEmailText: {
    fontSize: 14.5,
    fontWeight: "700",
    textDecorationLine: "underline",
  },
  footerLinksRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: Spacing.md,
    marginTop: Spacing.xs,
  },
  footerLinkBtn: {
    minHeight: 32,
    justifyContent: "center",
    paddingHorizontal: 4,
  },
  footerLinkTxt: {
    fontSize: 12.5,
    fontWeight: "600",
    textDecorationLine: "underline",
  },
  copyrightText: {
    fontSize: 12,
    textAlign: "center",
    marginTop: Spacing.xs,
  },
});
