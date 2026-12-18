import { useRef, useState } from "react";
import { Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import DateTimePicker from "@react-native-community/datetimepicker";
import Ionicons from "@expo/vector-icons/Ionicons";

import { useTheme } from "@/src/theme/ThemeContext";
import { Radius, Spacing } from "@/src/theme/tokens";
import { formatDateDisplay, isISODate, parseDateValue, toISODate } from "@/src/utils/date";

interface Props {
  label?: string;
  value: string | null | undefined;
  onChange: (value: string) => void;
  testID?: string;
  placeholder?: string;
  compact?: boolean;
}

/**
 * Dual-mode date field: allows both direct manual text entry (e.g. DD/MM/YYYY)
 * AND picking a date via calendar/native date picker.
 */
export function HybridDateInput({
  label,
  value,
  onChange,
  testID,
  placeholder,
  compact = false,
}: Props) {
  const { colors } = useTheme();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Date | null>(null);
  const webDateInputRef = useRef<any>(null);

  const rawVal = value ?? "";
  // Show DD/MM/YYYY when value is canonical YYYY-MM-DD from calendar; preserve manual typing as-is
  const displayText = isISODate(rawVal) ? formatDateDisplay(rawVal) : rawVal;
  const parsedDate = parseDateValue(rawVal) || new Date();
  const isoValue = parseDateValue(rawVal) ? toISODate(parseDateValue(rawVal)!) : "";

  const openPicker = () => {
    if (Platform.OS === "web") {
      const el = webDateInputRef.current;
      if (el) {
        try {
          if (typeof el.showPicker === "function") {
            el.showPicker();
            return;
          }
          el.focus?.();
          el.click?.();
        } catch {
          el.click?.();
        }
      }
      return;
    }
    setDraft(parsedDate);
    setOpen(true);
  };

  return (
    <View style={compact ? undefined : { marginBottom: Spacing.md }}>
      {label ? (
        <Text
          style={{
            color: colors.onSurfaceSecondary,
            fontSize: 13,
            fontWeight: "600",
            marginBottom: Spacing.xs,
          }}
        >
          {label}
        </Text>
      ) : null}

      <View
        style={[
          styles.row,
          {
            backgroundColor: colors.surfaceSecondary,
            borderColor: colors.border,
            minHeight: compact ? 42 : 48,
          },
        ]}
      >
        <TextInput
          testID={testID ? `${testID}-input` : undefined}
          style={[
            styles.input,
            { color: colors.onSurface, fontSize: compact ? 13 : 14 },
          ]}
          value={displayText}
          onChangeText={onChange}
          placeholder={placeholder || "DD/MM/YYYY"}
          placeholderTextColor={colors.muted}
        />

        <Pressable
          testID={testID ? `${testID}-calendar` : undefined}
          onPress={openPicker}
          accessibilityRole="button"
          accessibilityLabel="Pick date from calendar"
          style={[styles.calBtn, { borderLeftColor: colors.border }]}
        >
          <Ionicons name="calendar-outline" size={18} color={colors.brandPrimary} />
        </Pressable>

        {Platform.OS === "web" ? (
          <input
            ref={webDateInputRef}
            type="date"
            aria-label={label || "Pick date"}
            value={isoValue}
            onChange={(e) => {
              const iso = e.target.value;
              if (iso) {
                onChange(formatDateDisplay(iso));
              }
            }}
            style={{
              position: "absolute",
              right: 0,
              top: 0,
              width: 42,
              height: "100%",
              opacity: 0,
              cursor: "pointer",
              border: 0,
              padding: 0,
            }}
          />
        ) : null}
      </View>

      {Platform.OS !== "web" && open ? (
        <View style={styles.pickerWrap}>
          <DateTimePicker
            value={draft || parsedDate}
            mode="date"
            display={Platform.OS === "ios" ? "spinner" : "default"}
            onChange={(event, selected) => {
              if (Platform.OS === "android") {
                setOpen(false);
                if (event.type === "set" && selected) {
                  onChange(formatDateDisplay(toISODate(selected)));
                }
              } else if (selected) {
                setDraft(selected);
              }
            }}
          />
          {Platform.OS === "ios" ? (
            <View style={styles.iosBar}>
              <Pressable
                onPress={() => {
                  setDraft(null);
                  setOpen(false);
                }}
              >
                <Text style={{ color: colors.muted, fontWeight: "600", fontSize: 15 }}>Cancel</Text>
              </Pressable>
              <Pressable
                onPress={() => {
                  if (draft) onChange(formatDateDisplay(toISODate(draft)));
                  setOpen(false);
                }}
              >
                <Text style={{ color: colors.brandPrimary, fontWeight: "700", fontSize: 15 }}>Done</Text>
              </Pressable>
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: "row",
    alignItems: "center",
    borderRadius: Radius.md,
    borderWidth: 1,
    paddingLeft: 12,
    position: "relative",
    overflow: "hidden",
  },
  input: {
    flex: 1,
    paddingVertical: 10,
    paddingRight: 8,
  },
  calBtn: {
    width: 42,
    alignSelf: "stretch",
    alignItems: "center",
    justifyContent: "center",
    borderLeftWidth: 1,
  },
  pickerWrap: {
    marginTop: 6,
  },
  iosBar: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
  },
});
