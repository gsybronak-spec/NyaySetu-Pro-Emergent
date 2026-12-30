import React, { memo, useCallback, useEffect, useMemo, useState } from "react";
import { FlatList, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router, useFocusEffect, useLocalSearchParams } from "expo-router";

import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { api } from "@/src/api/client";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { useKeyboardHeight } from "@/src/hooks/useKeyboardHeight";
import { DesktopPage } from "@/src/components/DesktopPage";
import { searchTemplatePairs, SearchMatchedPair } from "@/src/utils/templateSearch";
import { TemplateLogicalPair, getActiveTemplatePairs, getTemplateCardHeadingGu, PERMANENTLY_DELETED_BASE_KEYS } from "@/src/data/templateCatalogPairs";
import { catalogCache } from "@/src/services/catalogCache";
import { LanguageSelectModal } from "@/src/components/LanguageSelectModal";

export default function Templates() {
  const { colors } = useTheme();
  const { appLang, t, ui } = useAppLanguage();
  const { isDesktop } = useResponsive();
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ cat?: string }>();

  const [q, setQ] = useState("");
  const { keyboardHeight } = useKeyboardHeight();
  const [debouncedQ, setDebouncedQ] = useState("");
  const [cat, setCat] = useState<string | null>(params.cat || null);
  const [favoriteIds, setFavoriteIds] = useState<Set<string>>(new Set());
  const [orderedBasePairs, setOrderedBasePairs] = useState<TemplateLogicalPair[]>(() =>
    catalogCache.peekActiveTemplatePairs()
  );
  const [selectedPair, setSelectedPair] = useState<TemplateLogicalPair | null>(null);

  const PAGE_SIZE = 10;
  const [visibleCount, setVisibleCount] = useState<number>(PAGE_SIZE);

  // Reset pagination when search query or category filter changes
  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [debouncedQ, cat]);

  // Debounce search query by 150ms to prevent expensive re-renders while typing
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQ(q);
    }, 150);
    return () => clearTimeout(timer);
  }, [q]);

  // Fetch authoritative published templates and template order atomically via SWR
  const refreshTemplates = useCallback(async () => {
    try {
      const fresh = await catalogCache.getActiveTemplatePairs(false);
      if (Array.isArray(fresh) && fresh.length > 0) {
        setOrderedBasePairs(fresh);
      }
    } catch {}
  }, []);

  useFocusEffect(
    useCallback(() => {
      const immediate = catalogCache.peekActiveTemplatePairs();
      if (immediate.length > 0) {
        setOrderedBasePairs(immediate);
      }
      refreshTemplates();
    }, [refreshTemplates])
  );

  useEffect(() => {
    let active = true;
    const unsub = catalogCache.subscribe("active_template_pairs", (pairs) => {
      if (active && Array.isArray(pairs) && pairs.length > 0) {
        setOrderedBasePairs(pairs);
      }
    });

    return () => {
      active = false;
      unsub();
    };
  }, []);

  // Load user favorites on mount
  useEffect(() => {
    api.favTemplates()
      .then((res: any) => {
        if (Array.isArray(res)) {
          setFavoriteIds(new Set(res.map((f: any) => (typeof f === "string" ? f : f?.id))));
        }
      })
      .catch(() => {});
  }, []);

  const toggleFavorite = async (pair: TemplateLogicalPair, e?: any) => {
    if (e && typeof e.stopPropagation === "function") {
      e.stopPropagation();
    }
    const isFav = favoriteIds.has(pair.guId) || favoriteIds.has(pair.enId) || favoriteIds.has(pair.baseKey);
    const nextSet = new Set(favoriteIds);
    if (isFav) {
      nextSet.delete(pair.guId);
      nextSet.delete(pair.enId);
      nextSet.delete(pair.baseKey);
      setFavoriteIds(nextSet);
      try {
        await Promise.all([
          api.removeFavTemplate(pair.guId).catch(() => {}),
          api.removeFavTemplate(pair.enId).catch(() => {}),
        ]);
      } catch {
      }
    } else {
      nextSet.add(pair.guId);
      nextSet.add(pair.enId);
      nextSet.add(pair.baseKey);
      setFavoriteIds(nextSet);
      try {
        await Promise.all([
          api.addFavTemplate(pair.guId).catch(() => {}),
          api.addFavTemplate(pair.enId).catch(() => {}),
        ]);
      } catch {
      }
    }
  };

  // Perform deterministic bilingual search & category filter over authoritative ordered pairs
  const matchedPairs: SearchMatchedPair[] = useMemo(() => {
    return searchTemplatePairs(debouncedQ, cat, favoriteIds, orderedBasePairs);
  }, [debouncedQ, cat, favoriteIds, orderedBasePairs]);

  const displayedPairs = useMemo(() => {
    return matchedPairs.slice(0, visibleCount);
  }, [matchedPairs, visibleCount]);

  const hasMore = visibleCount < matchedPairs.length;
  const remainingCount = Math.max(0, matchedPairs.length - visibleCount);
  const nextBatchSize = Math.min(PAGE_SIZE, remainingCount);

  const handleSeeMore = () => {
    setVisibleCount((prev) => prev + PAGE_SIZE);
  };

  const cats = ["All", "Favorites", "Civil", "Criminal", "General", "Bail"];
  const catLabel = (c: string) => {
    const guMap: Record<string, string> = {
      All: "બધા",
      Favorites: "મનપસંદ",
      Civil: "સિવિલ",
      Criminal: "ક્રિમિનલ",
      General: "સામાન્ય",
      Bail: "જામીન",
    };
    return appLang === "gu" ? guMap[c] || c : c;
  };

  const openTemplate = (id: string, e?: any) => {
    if (e && typeof e.stopPropagation === "function") {
      e.stopPropagation();
    }
    router.push({ pathname: "/template/[id]", params: { id } });
  };

  // ------------------------- DESKTOP -------------------------
  if (isDesktop) {
    return (
      <DesktopPage
        title={t("legalTemplates")}
        subtitle={
          orderedBasePairs.length === 0
            ? ui("0 Authoritative Court Applications", "0 અધિકૃત કોર્ટ અરજીઓ")
            : ui(
                `Showing ${displayedPairs.length} of ${matchedPairs.length} Authoritative Court Applications`,
                `કુલ ${matchedPairs.length} માંથી ${displayedPairs.length} અધિકૃત કોર્ટ અરજીઓ`
              )
        }
        actions={
          <View style={[styles.dSearch, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
            <Ionicons name="search" size={16} color={colors.muted} />
            <TextInput
              testID="tpl-search"
              placeholder={ui("Search templates (mudat, warrant, jamin...)", "અરજી શોધો (મુદત, વોરંટ, જામીન...)")}
              placeholderTextColor={colors.muted}
              value={q}
              onChangeText={setQ}
              style={{ flex: 1, color: colors.onSurface, marginLeft: Spacing.sm, minWidth: 260 }}
            />
            {q ? (
              <Pressable onPress={() => setQ("")} hitSlop={8}>
                <Ionicons name="close-circle" size={16} color={colors.muted} />
              </Pressable>
            ) : null}
          </View>
        }
      >
        <View style={{ flexDirection: "row", gap: Spacing.sm, flexWrap: "wrap", marginBottom: Spacing.md }}>
          {cats.map((c) => {
            const active = (c === "All" && !cat) || cat === c;
            return (
              <Pressable
                key={c}
                testID={`chip-${c.toLowerCase()}`}
                onPress={() => setCat(c === "All" ? null : c)}
                style={[
                  styles.dChip,
                  {
                    backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary,
                    borderColor: active ? colors.brandPrimary : colors.border,
                  },
                ]}
              >
                <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontSize: 13, fontWeight: "700" }}>
                  {c === "Favorites" ? "⭐ " : ""}
                  {catLabel(c)}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {matchedPairs.length === 0 ? (
          <View style={styles.emptyContainer}>
            <Ionicons
              name={orderedBasePairs.length === 0 ? "document-text-outline" : "search-outline"}
              size={48}
              color={colors.muted}
            />
            <Text style={[styles.emptyTitle, { color: colors.onSurface }]}>
              {orderedBasePairs.length === 0
                ? t("noTemplatesAvailable")
                : ui("No related application found", "કોઈ સંબંધિત અરજી મળી નથી")}
            </Text>
            {orderedBasePairs.length === 0 ? (
              <Text style={[styles.emptyHint, { color: colors.muted }]}>
                {ui("No applications published currently.", "સંચાલક દ્વારા હાલમાં કોઈ અરજી પ્રકાશિત કરવામાં આવી નથી.")}
              </Text>
            ) : (
              <>
                <Text style={[styles.emptyHint, { color: colors.muted }]}>
                  {ui("Try searching with different keywords.", "કૃપા કરીને બીજો શબ્દ શોધો.")}
                </Text>
                <Pressable
                  testID="tpl-empty-reset"
                  onPress={() => {
                    setQ("");
                    setCat(null);
                  }}
                  style={[styles.clearBtn, { backgroundColor: colors.brandPrimary }]}
                >
                  <Text style={{ color: colors.onBrandPrimary, fontWeight: "700" }}>{ui("View All Templates", "બધી અરજીઓ જુઓ")}</Text>
                </Pressable>
              </>
            )}
          </View>
        ) : (
          <>
            <View style={styles.dGrid}>
              {displayedPairs.map(({ pair, is_favorite }) => (
                <Pressable
                  key={pair.baseKey}
                  testID={`tpl-pair-${pair.baseKey}`}
                  onPress={() => setSelectedPair(pair)}
                  style={({ pressed }) => [
                    styles.dCard,
                    { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
                    pressed && { opacity: 0.9 },
                  ]}
                >
                  <View style={{ flex: 1 }}>
                    <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                      <View style={[styles.catPill, { backgroundColor: colors.surface, borderColor: colors.border }]}>
                        <Text style={{ color: colors.brandPrimary, fontSize: 11, fontWeight: "700" }}>{pair.category}</Text>
                      </View>
                      <Pressable
                        testID={`tpl-fav-${pair.baseKey}`}
                        hitSlop={8}
                        onPress={(e) => toggleFavorite(pair, e)}
                        style={styles.favBtn}
                      >
                        <Ionicons
                          name={is_favorite ? "star" : "star-outline"}
                          size={20}
                          color={is_favorite ? "#E5A93C" : colors.muted}
                        />
                      </Pressable>
                    </View>

                    {/* Clean Legal Titles */}
                    <Text style={{ color: colors.onSurface, fontWeight: "700", marginTop: Spacing.sm, fontSize: 15, lineHeight: 22 }} numberOfLines={2}>
                      {getTemplateCardHeadingGu(pair)}
                    </Text>
                    <Text style={{ color: colors.muted, fontSize: 12, marginTop: 4, fontWeight: "600" }} numberOfLines={2}>
                      {pair.name_en}
                    </Text>
                    <Text style={{ color: colors.muted, fontSize: 11, marginTop: 6, opacity: 0.85 }} numberOfLines={2}>
                      {pair.description_gu}
                    </Text>
                  </View>

                  {/* Subtle Action Cue */}
                  <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: Spacing.md, paddingTop: Spacing.xs, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border }}>
                    <Text style={{ color: colors.brandPrimary, fontSize: 12, fontWeight: "600" }}>{t("draftActionCue")}</Text>
                    <Ionicons name="chevron-forward" size={16} color={colors.brandPrimary} />
                  </View>
                </Pressable>
              ))}
            </View>

            {hasMore ? (
              <View style={styles.seeMoreContainer}>
                <Pressable
                  testID="see-more-templates"
                  onPress={handleSeeMore}
                  style={({ pressed }) => [
                    styles.seeMoreBtn,
                    { backgroundColor: colors.brandPrimary },
                    pressed && { opacity: 0.9 },
                  ]}
                >
                  <Text style={styles.seeMoreBtnText}>
                    {t("seeMoreCount", { batch: nextBatchSize })}
                  </Text>
                  <Ionicons name="chevron-down" size={18} color="#FFF" />
                </Pressable>
                <Text style={[styles.paginationHint, { color: colors.muted }]}>
                  {ui(`Showing ${displayedPairs.length} of ${matchedPairs.length} applications`, `${matchedPairs.length} માંથી ${displayedPairs.length} અરજીઓ`)}
                </Text>
              </View>
            ) : null}
          </>
        )}
        <LanguageSelectModal
          visible={selectedPair !== null}
          onClose={() => setSelectedPair(null)}
          templateNameGu={selectedPair?.name_gu}
          templateNameEn={selectedPair?.name_en}
          category={selectedPair?.category}
          onSelect={(lang) => {
            if (selectedPair) {
              const id = lang === "gu" ? selectedPair.guId : selectedPair.enId;
              router.push({ pathname: "/template/[id]", params: { id, lang } });
              setSelectedPair(null);
            }
          }}
        />
      </DesktopPage>
    );
  }

  // ------------------------- MOBILE -------------------------
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top"]}>
      <View style={[styles.header, { borderBottomColor: colors.border }]}>
        <Text style={[styles.h1, { color: colors.onSurface }]}>{t("legalTemplates")}</Text>
        <Text style={{ color: colors.muted, fontSize: 12 }}>
          {orderedBasePairs.length === 0
            ? ui("0 applications", "0 અરજીઓ")
            : ui(`${displayedPairs.length} of ${matchedPairs.length} applications`, `${matchedPairs.length} માંથી ${displayedPairs.length} અરજીઓ`)}
        </Text>
      </View>

      {/* Search Input Bar */}
      <View style={[styles.searchBar, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
        <Ionicons name="search" size={18} color={colors.muted} />
        <TextInput
          testID="tpl-search"
          placeholder={ui("Search templates (mudat, warrant, jamin...)", "અરજી શોધો (મુદત, વોરંટ, જામીન...)")}
          placeholderTextColor={colors.muted}
          value={q}
          onChangeText={setQ}
          style={{ flex: 1, color: colors.onSurface, marginLeft: Spacing.sm, fontSize: 14 }}
        />
        {q ? (
          <Pressable onPress={() => setQ("")} hitSlop={8}>
            <Ionicons name="close-circle" size={18} color={colors.muted} />
          </Pressable>
        ) : null}
      </View>

      {/* Category Filter Chips */}
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        style={{ height: 46, marginBottom: Spacing.xs, flexGrow: 0 }}
        contentContainerStyle={{ paddingHorizontal: Spacing.lg, gap: Spacing.sm, alignItems: "center" }}
      >
        {cats.map((c) => {
          const active = (c === "All" && !cat) || cat === c;
          return (
            <Pressable
              key={c}
              testID={`chip-${c.toLowerCase()}`}
              onPress={() => setCat(c === "All" ? null : c)}
              style={[
                styles.chip,
                {
                  backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary,
                  borderColor: active ? colors.brandPrimary : colors.border,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontSize: 12, fontWeight: "700" }}>
                {c === "Favorites" ? "⭐ " : ""}
                {catLabel(c)}
              </Text>
            </Pressable>
          );
        })}
      </ScrollView>

      {/* Results List */}
      {matchedPairs.length === 0 ? (
        <View style={styles.emptyContainer}>
          <Ionicons
            name={orderedBasePairs.length === 0 ? "document-text-outline" : "search-outline"}
            size={44}
            color={colors.muted}
          />
          <Text style={[styles.emptyTitle, { color: colors.onSurface }]}>
            {orderedBasePairs.length === 0
              ? t("noTemplatesAvailable")
              : ui("No related application found", "કોઈ સંબંધિત અરજી મળી નથી")}
          </Text>
          {orderedBasePairs.length === 0 ? (
            <Text style={[styles.emptyHint, { color: colors.muted }]}>
              {ui("No applications published currently.", "સંચાલક દ્વારા હાલમાં કોઈ અરજી પ્રકાશિત કરવામાં આવી નથી.")}
            </Text>
          ) : (
            <>
              <Text style={[styles.emptyHint, { color: colors.muted }]}>
                {ui("Try searching with different keywords.", "કૃપા કરીને બીજો શબ્દ શોધો.")}
              </Text>
              <Pressable
                testID="tpl-empty-reset"
                onPress={() => {
                  setQ("");
                  setCat(null);
                }}
                style={[styles.clearBtn, { backgroundColor: colors.brandPrimary }]}
              >
                <Text style={{ color: colors.onBrandPrimary, fontWeight: "700" }}>{ui("View All Templates", "બધી અરજીઓ જુઓ")}</Text>
              </Pressable>
            </>
          )}
        </View>
      ) : (
        <FlatList
          style={{ flex: 1 }}
          data={displayedPairs}
          keyExtractor={(item) => item.pair.baseKey}
          numColumns={2}
          initialNumToRender={10}
          maxToRenderPerBatch={10}
          windowSize={5}
          removeClippedSubviews={Platform.OS !== "web"}
          columnWrapperStyle={styles.mobileColWrapper}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{
            paddingHorizontal: Spacing.md,
            paddingTop: Spacing.xs,
            paddingBottom: Math.max(90, 60 + insets.bottom + Spacing.xl) + (keyboardHeight > 0 ? keyboardHeight : 0),
            gap: Spacing.sm,
          }}
          renderItem={({ item }) => (
            <MobileTemplateCard
              item={item}
              colors={colors}
              draftLabel={t("draftActionCue")}
              onSelect={setSelectedPair}
              onToggleFav={toggleFavorite}
            />
          )}
          ListFooterComponent={
            hasMore ? (
              <View style={styles.seeMoreContainerMobile}>
                <Pressable
                  testID="see-more-templates"
                  onPress={handleSeeMore}
                  style={({ pressed }) => [
                    styles.seeMoreBtnMobile,
                    { backgroundColor: colors.brandPrimary },
                    pressed && { opacity: 0.9 },
                  ]}
                >
                  <Text style={styles.seeMoreBtnText}>
                    {t("seeMoreCount", { batch: nextBatchSize })}
                  </Text>
                  <Ionicons name="chevron-down" size={16} color="#FFF" />
                </Pressable>
                <Text style={[styles.paginationHint, { color: colors.muted }]}>
                  {ui(`Showing ${displayedPairs.length} of ${matchedPairs.length} applications`, `${matchedPairs.length} માંથી ${displayedPairs.length} અરજીઓ`)}
                </Text>
              </View>
            ) : null
          }
        />
      )}
      <LanguageSelectModal
        visible={selectedPair !== null}
        onClose={() => setSelectedPair(null)}
        templateNameGu={selectedPair?.name_gu}
        templateNameEn={selectedPair?.name_en}
        category={selectedPair?.category}
        onSelect={(lang) => {
          const pair = selectedPair;
          setSelectedPair(null);
          if (pair) {
            const id = lang === "gu" ? pair.guId : pair.enId;
            router.push({ pathname: "/template/[id]", params: { id, lang } });
          }
        }}
      />
    </SafeAreaView>
  );
}

const MobileTemplateCard = memo(function MobileTemplateCard({
  item,
  colors,
  draftLabel,
  onSelect,
  onToggleFav,
}: {
  item: SearchMatchedPair;
  colors: any;
  draftLabel: string;
  onSelect: (pair: TemplateLogicalPair) => void;
  onToggleFav: (pair: TemplateLogicalPair, e?: any) => void;
}) {
  const { pair, is_favorite } = item;
  return (
    <Pressable
      testID={`tpl-pair-${pair.baseKey}`}
      onPress={() => onSelect(pair)}
      style={[
        styles.card,
        { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
      ]}
    >
      <View style={{ flex: 1 }}>
        <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
          <View style={[styles.catPill, { backgroundColor: colors.surface, borderColor: colors.border }]}>
            <Text style={{ color: colors.brandPrimary, fontSize: 10, fontWeight: "700" }}>{pair.category}</Text>
          </View>
          <Pressable
            testID={`tpl-fav-${pair.baseKey}`}
            hitSlop={8}
            onPress={(e) => onToggleFav(pair, e)}
            style={styles.favBtn}
          >
            <Ionicons
              name={is_favorite ? "star" : "star-outline"}
              size={20}
              color={is_favorite ? "#E5A93C" : colors.muted}
            />
          </Pressable>
        </View>

        <Text style={{ color: colors.onSurface, fontWeight: "700", marginTop: Spacing.xs, fontSize: 15, lineHeight: 21 }}>
          {getTemplateCardHeadingGu(pair)}
        </Text>
        <Text style={{ color: colors.muted, fontSize: 12, marginTop: 2, fontWeight: "600" }}>
          {pair.name_en}
        </Text>
        <Text style={{ color: colors.muted, fontSize: 11, marginTop: 4, opacity: 0.85 }} numberOfLines={2}>
          {pair.description_gu}
        </Text>
      </View>

      <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: Spacing.sm, paddingTop: Spacing.xs, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border }}>
        <Text style={{ color: colors.brandPrimary, fontSize: 11, fontWeight: "600" }}>{draftLabel}</Text>
        <Ionicons name="chevron-forward" size={14} color={colors.brandPrimary} />
      </View>
    </Pressable>
  );
});

const styles = StyleSheet.create({
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  h1: { fontSize: 22, fontWeight: "700", fontFamily: "serif" },
  searchBar: {
    flexDirection: "row",
    alignItems: "center",
    marginHorizontal: Spacing.lg,
    marginVertical: Spacing.sm,
    paddingHorizontal: Spacing.md,
    height: 44,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  chip: {
    height: 34,
    paddingHorizontal: Spacing.md,
    borderRadius: 999,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  mobileColWrapper: {
    justifyContent: "space-between",
  },
  card: {
    width: "48.5%",
    padding: Spacing.sm,
    borderRadius: Radius.md,
    borderWidth: 1,
    justifyContent: "space-between",
    minHeight: 165,
    marginBottom: Spacing.xs,
  },
  catPill: {
    alignSelf: "flex-start",
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 6,
    borderWidth: 1,
  },
  favBtn: { padding: 4 },
  actionButtonRow: {
    flexDirection: "row",
    gap: Spacing.sm,
    marginTop: Spacing.sm,
    paddingTop: Spacing.xs,
  },
  langBtn: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: Radius.sm,
    alignItems: "center",
    justifyContent: "center",
  },
  langBtnText: {
    fontSize: 12,
    fontWeight: "700",
  },
  emptyContainer: {
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: Spacing.xxxl,
    paddingHorizontal: Spacing.xl,
    gap: 6,
  },
  emptyTitle: {
    fontSize: 16,
    fontWeight: "700",
    marginTop: Spacing.sm,
    textAlign: "center",
  },
  emptySubtitle: {
    fontSize: 13,
    fontWeight: "600",
    textAlign: "center",
  },
  emptyHint: {
    fontSize: 12,
    marginTop: 4,
    textAlign: "center",
  },
  clearBtn: {
    marginTop: Spacing.lg,
    paddingHorizontal: Spacing.xl,
    paddingVertical: Spacing.md,
    borderRadius: 999,
  },
  // Desktop
  dSearch: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: Spacing.md,
    height: 42,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  dChip: {
    height: 34,
    paddingHorizontal: Spacing.lg,
    borderRadius: 999,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  dGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    gap: Spacing.md,
  },
  dCard: {
    width: "48.5%",
    padding: Spacing.lg,
    borderRadius: 14,
    borderWidth: 1,
    minHeight: 180,
    justifyContent: "space-between",
  },
  seeMoreContainer: {
    alignItems: "center",
    justifyContent: "center",
    marginTop: Spacing.xl,
    marginBottom: Spacing.xxl,
    gap: Spacing.xs,
  },
  seeMoreBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: Spacing.xl,
    paddingVertical: 12,
    borderRadius: Radius.md,
    gap: Spacing.xs,
    minWidth: 260,
  },
  seeMoreBtnText: {
    color: "#FFFFFF",
    fontSize: 14,
    fontWeight: "700",
  },
  paginationHint: {
    fontSize: 12,
    marginTop: 4,
    fontWeight: "500",
  },
  seeMoreContainerMobile: {
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: Spacing.md,
    gap: Spacing.xs,
  },
  seeMoreBtnMobile: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: Spacing.lg,
    paddingVertical: 12,
    borderRadius: Radius.md,
    gap: Spacing.xs,
    width: "100%",
  },
});
