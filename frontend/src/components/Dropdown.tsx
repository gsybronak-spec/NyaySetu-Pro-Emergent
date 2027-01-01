import React, { useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Modal, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";
import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { useKeyboardHeight } from "@/src/hooks/useKeyboardHeight";
import {
  DropdownOption,
  buildDropdownOptions,
  canClearDropdown,
  findSelectedDropdownOption,
  getDropdownClearAccessibilityLabel,
  getDropdownClearLabel,
  getDropdownSelectOptionLabel,
  hasDropdownValue,
  resolveDropdownSelectionValue,
} from "@/src/utils/dropdown";

export type Option = DropdownOption;

interface Props {
  label?: string;
  placeholder?: string;
  value?: string | null;
  options: Option[];
  onChange: (id: string) => void;
  testID?: string;
  disabled?: boolean;
  searchable?: boolean;
  favouriteIds?: string[];
  onToggleFavourite?: (id: string) => void;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  emptyMessage?: string;
  allowClear?: boolean;
  required?: boolean;
  clearLabel?: string;
  onClear?: () => void;
  validationError?: string | null;
  language?: "en" | "gu";
  labelColor?: string;
}

export function Dropdown({
  label,
  placeholder,
  value,
  options = [],
  onChange,
  testID,
  disabled,
  searchable,
  favouriteIds,
  onToggleFavourite,
  loading = false,
  error = null,
  onRetry,
  emptyMessage,
  allowClear,
  required = false,
  clearLabel,
  onClear,
  validationError = null,
  language,
  labelColor,
}: Props) {
  const { colors } = useTheme();
  const { t, appLang } = useAppLanguage();
  const activeLang: "en" | "gu" = (language || appLang || "en") === "gu" ? "gu" : "en";
  const resolvedPlaceholder = placeholder?.trim()
    ? placeholder
    : getDropdownSelectOptionLabel(activeLang);
  const uiLocal = (en: string, gu: string) => (activeLang === "gu" ? gu : en);
  const { isDesktop } = useResponsive();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const { keyboardHeight } = useKeyboardHeight();
  const hasValue = hasDropdownValue(value);
  const canClear = canClearDropdown({ value, disabled, required, allowClear });
  const clearText = getDropdownClearLabel(activeLang, clearLabel);
  const clearA11yLabel = getDropdownClearAccessibilityLabel(label, activeLang, clearLabel);
  const showSearch = searchable ?? (Array.isArray(options) && options.length > 8);
  const selected = useMemo(
    () => findSelectedDropdownOption(Array.isArray(options) ? options : [], value),
    [options, value]
  );

  const favSet = useMemo(() => new Set(favouriteIds || []), [favouriteIds]);

  const filtered = useMemo(
    () =>
      buildDropdownOptions(options, {
        language: activeLang,
        query,
        showSearch,
        favouriteIds,
        currentValue: value,
        allowClear: allowClear !== false,
      }),
    [options, activeLang, query, showSearch, favouriteIds, value, allowClear]
  );

  const close = () => {
    setOpen(false);
    setQuery("");
  };

  const handleClear = () => {
    if (!canClear) return;
    close();
    onClear?.();
    onChange("");
  };

  const displayLabel = selected
    ? selected.label
    : hasValue && typeof value === "string"
    ? value
    : resolvedPlaceholder;

  const triggerA11yLabel = label
    ? `${label}${selected ? `, ${selected.label}` : hasValue && typeof value === "string" ? `, ${value}` : ""}`
    : displayLabel;

  return (
    <View style={{ marginBottom: Spacing.md }}>
      {label ? (
        <Text style={[styles.label, { color: labelColor || colors.onSurfaceSecondary }]}>{label}</Text>
      ) : null}
      <View
        style={[
          styles.field,
          {
            backgroundColor: colors.surfaceSecondary,
            borderColor: validationError ? colors.error : colors.border,
          },
          disabled && { opacity: 0.5 },
        ]}
      >
        <Pressable
          testID={testID}
          disabled={disabled}
          accessibilityRole="button"
          accessibilityLabel={triggerA11yLabel}
          accessibilityState={{ disabled: Boolean(disabled), expanded: open }}
          onPress={() => !disabled && setOpen(true)}
          style={styles.fieldTrigger}
        >
          <Text style={{ color: hasValue ? colors.onSurface : colors.muted, flex: 1 }} numberOfLines={1}>
            {displayLabel}
          </Text>
          {!canClear &&
            (loading ? (
              <ActivityIndicator size="small" color={colors.brandPrimary} />
            ) : (
              <Ionicons name="chevron-down" size={18} color={colors.muted} />
            ))}
        </Pressable>

        {canClear ? (
          <View style={styles.fieldActions}>
            <Pressable
              testID={testID ? `${testID}-clear-btn` : undefined}
              accessibilityRole="button"
              accessibilityLabel={clearA11yLabel}
              hitSlop={8}
              onPress={handleClear}
              style={({ pressed }) => [styles.clearIconBtn, pressed && { opacity: 0.65 }]}
            >
              <Ionicons name="close-circle" size={18} color={colors.muted} />
            </Pressable>
            <Pressable
              disabled={disabled}
              accessible={false}
              hitSlop={{ top: 10, bottom: 10, right: 8, left: 2 }}
              onPress={() => !disabled && setOpen(true)}
              style={styles.chevronBtn}
            >
              {loading ? (
                <ActivityIndicator size="small" color={colors.brandPrimary} />
              ) : (
                <Ionicons name="chevron-down" size={18} color={colors.muted} />
              )}
            </Pressable>
          </View>
        ) : null}
      </View>
      {validationError ? (
        <Text
          testID={testID ? `${testID}-validation-error` : undefined}
          style={[styles.validationErrorText, { color: colors.error }]}
        >
          {validationError}
        </Text>
      ) : null}

      <Modal visible={open} transparent animationType="fade" onRequestClose={close}>
        <Pressable
          style={[
            styles.backdrop,
            isDesktop && { justifyContent: "center", alignItems: "center", padding: Spacing.xl },
            !isDesktop && keyboardHeight > 0 && { paddingBottom: keyboardHeight },
          ]}
          onPress={close}
        >
          <Pressable
            style={[
              styles.sheet,
              { backgroundColor: colors.surface, borderColor: colors.border },
              isDesktop && {
                width: "100%",
                maxWidth: 540,
                borderRadius: Radius.lg,
                maxHeight: "85%",
              },
            ]}
            onPress={(e) => e.stopPropagation()}
          >
            <View style={styles.sheetHead}>
              <Text style={[styles.sheetTitle, { color: colors.onSurface }]}>{label || getDropdownSelectOptionLabel(activeLang)}</Text>
              <Pressable
                onPress={close}
                hitSlop={12}
                testID={testID ? `${testID}-close-btn` : undefined}
                accessibilityRole="button"
                accessibilityLabel={activeLang === "gu" ? "બંધ કરો" : "Close"}
              >
                <Ionicons name="close" size={22} color={colors.onSurface} />
              </Pressable>
            </View>

            {showSearch ? (
              <View
                style={[
                  styles.searchRow,
                  { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
                ]}
              >
                <Ionicons name="search" size={16} color={colors.muted} />
                <TextInput
                  testID={testID ? `${testID}-search` : undefined}
                  placeholder={uiLocal("Search options...", "વિકલ્પ શોધો...")}
                  placeholderTextColor={colors.muted}
                  value={query}
                  onChangeText={setQuery}
                  autoFocus={Platform.OS !== "web"}
                  style={{ flex: 1, color: colors.onSurface, marginLeft: Spacing.sm, height: "100%" }}
                />
                {query.length > 0 ? (
                  <Pressable
                    testID={testID ? `${testID}-search-clear-btn` : undefined}
                    accessibilityRole="button"
                    accessibilityLabel={activeLang === "gu" ? "શોધ શબ્દ દૂર કરો" : "Clear search"}
                    onPress={() => setQuery("")}
                    hitSlop={8}
                  >
                    <Ionicons name="close-circle" size={16} color={colors.muted} />
                  </Pressable>
                ) : null}
              </View>
            ) : null}

            {canClear ? (
              <Pressable
                testID={testID ? `${testID}-clear-opt` : undefined}
                accessibilityRole="button"
                accessibilityLabel={clearA11yLabel}
                onPress={handleClear}
                style={({ pressed }) => [
                  styles.clearRow,
                  {
                    borderBottomColor: colors.divider,
                    backgroundColor: pressed ? colors.surfaceSecondary : "transparent",
                  },
                ]}
              >
                <Ionicons name="close-circle-outline" size={18} color={colors.error} />
                <Text style={[styles.clearRowText, { color: colors.error }]}>
                  {clearText}
                </Text>
              </Pressable>
            ) : null}

            {loading ? (
              <View style={styles.centerBox}>
                <ActivityIndicator size="small" color={colors.brandPrimary} />
                <Text style={{ color: colors.muted, marginTop: Spacing.sm, fontSize: 13 }}>
                  {uiLocal("Loading options...", "માહિતી લોડ થઈ રહી છે...")}
                </Text>
              </View>
            ) : error ? (
              <View style={styles.centerBox}>
                <Ionicons name="alert-circle-outline" size={28} color={colors.error} />
                <Text style={{ color: colors.error, fontSize: 13, marginTop: Spacing.xs, textAlign: "center" }}>
                  {error}
                </Text>
                {onRetry ? (
                  <Pressable
                    onPress={onRetry}
                    style={[styles.retryBtn, { backgroundColor: colors.brandPrimary }]}
                    testID={testID ? `${testID}-retry-btn` : undefined}
                  >
                    <Text style={{ color: colors.onBrandPrimary, fontWeight: "700", fontSize: 13 }}>
                      {t("retry")}
                    </Text>
                  </Pressable>
                ) : null}
              </View>
            ) : filtered.length === 0 ? (
              <View style={styles.centerBox}>
                <Text
                  testID={testID ? `${testID}-empty-text` : undefined}
                  style={{ color: colors.muted, textAlign: "center", fontSize: 14 }}
                >
                  {query.trim() ? uiLocal("No matches found", "કોઈ પરિણામ મળ્યું નથી") : (emptyMessage || uiLocal("No options available", "કોઈ વિકલ્પ ઉપલબ્ધ નથી"))}
                </Text>
              </View>
            ) : (
              <FlatList
                data={filtered}
                keyExtractor={(o, idx) => `${o.id}-${idx}`}
                style={{ maxHeight: isDesktop ? 420 : (keyboardHeight > 0 ? 200 : 420) }}
                keyboardShouldPersistTaps="handled"
                initialNumToRender={16}
                maxToRenderPerBatch={20}
                windowSize={5}
                renderItem={({ item: o }) => {
                  const isClear = Boolean(o.isClearOption);
                  const isFav = !isClear && favSet.has(o.id);
                  const showStar = !isClear && onToggleFavourite && o.pinnable !== false && o.id !== "other";
                  return (
                    <Pressable
                      testID={isClear ? (testID ? `${testID}-opt-clear` : undefined) : (testID ? `${testID}-opt-${o.id}` : undefined)}
                      onPress={() => {
                        const resolved = resolveDropdownSelectionValue(o.id);
                        if (isClear || resolved === "") {
                          close();
                          onClear?.();
                          onChange("");
                          return;
                        }
                        onChange(resolved);
                        close();
                      }}
                      style={({ pressed }) => [
                        styles.opt,
                        {
                          borderBottomColor: colors.divider,
                          backgroundColor: pressed ? colors.surfaceSecondary : "transparent",
                        },
                      ]}
                    >
                      {showStar ? (
                        <Pressable
                          testID={`${testID}-fav-${o.id}`}
                          hitSlop={10}
                          onPress={(e) => {
                            e.stopPropagation();
                            onToggleFavourite!(o.id);
                          }}
                          style={{ marginRight: Spacing.sm }}
                        >
                          <Ionicons
                            name={isFav ? "star" : "star-outline"}
                            size={18}
                            color={isFav ? colors.brandPrimary : colors.muted}
                          />
                        </Pressable>
                      ) : null}
                      <View style={{ flex: 1 }}>
                        <Text
                          style={{
                            color: isClear && !value ? colors.muted : colors.onSurface,
                            fontSize: 15,
                            fontWeight: !isClear && value === o.id ? "700" : isClear ? "500" : "400",
                          }}
                        >
                          {o.label}
                        </Text>
                        {o.sublabel ? (
                          <Text style={{ color: colors.muted, fontSize: 12, marginTop: 2 }}>{o.sublabel}</Text>
                        ) : null}
                      </View>
                      {!isClear && value === o.id ? <Ionicons name="checkmark-circle" size={20} color={colors.brandPrimary} /> : null}
                    </Pressable>
                  );
                }}
              />
            )}
          </Pressable>
        </Pressable>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  label: { fontSize: 13, fontWeight: "600", marginBottom: Spacing.xs },
  field: {
    minHeight: 50,
    borderRadius: Radius.md,
    borderWidth: 1,
    paddingHorizontal: Spacing.md,
    flexDirection: "row",
    alignItems: "center",
  },
  fieldTrigger: {
    flex: 1,
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
  },
  fieldActions: {
    flexDirection: "row",
    alignItems: "center",
    marginLeft: Spacing.xs,
    gap: Spacing.xs,
  },
  clearIconBtn: {
    padding: 4,
    alignItems: "center",
    justifyContent: "center",
  },
  chevronBtn: {
    paddingLeft: 2,
    minHeight: 48,
    justifyContent: "center",
  },
  validationErrorText: {
    fontSize: 12,
    marginTop: 4,
    fontWeight: "500",
  },
  clearRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.sm + 2,
    borderBottomWidth: StyleSheet.hairlineWidth,
    gap: Spacing.sm,
  },
  clearRowText: {
    fontSize: 14,
    fontWeight: "600",
  },
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.5)",
    justifyContent: "flex-end",
  },
  sheet: {
    borderTopLeftRadius: Radius.lg,
    borderTopRightRadius: Radius.lg,
    borderWidth: 1,
    paddingBottom: 24,
  },
  sheetHead: {
    flexDirection: "row",
    alignItems: "center",
    padding: Spacing.lg,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  sheetTitle: { flex: 1, fontSize: 17, fontWeight: "700" },
  searchRow: {
    flexDirection: "row",
    alignItems: "center",
    marginHorizontal: Spacing.lg,
    marginTop: Spacing.md,
    marginBottom: Spacing.xs,
    paddingHorizontal: Spacing.md,
    height: 44,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  opt: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  centerBox: {
    padding: Spacing.xxl,
    alignItems: "center",
    justifyContent: "center",
  },
  retryBtn: {
    marginTop: Spacing.md,
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.md,
  },
});
