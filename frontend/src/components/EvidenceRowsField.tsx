import React from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";

import { HybridDateInput } from "@/src/components/HybridDateInput";
import { useTheme } from "@/src/theme/ThemeContext";
import { Radius, Spacing } from "@/src/theme/tokens";
import {
  EvidenceItemRow,
  createEmptyEvidenceRow,
  formatEvidenceSerial,
} from "@/src/utils/documentaryEvidence";

interface Props {
  label?: string;
  language: "en" | "gu";
  value: EvidenceItemRow[];
  onChange: (rows: EvidenceItemRow[]) => void;
  error?: string;
}

export function EvidenceRowsField({
  label,
  language,
  value,
  onChange,
  error,
}: Props) {
  const { colors } = useTheme();
  const rows: EvidenceItemRow[] =
    Array.isArray(value) && value.length > 0 ? value : [createEmptyEvidenceRow()];

  const handleUpdateRow = (index: number, patch: Partial<EvidenceItemRow>) => {
    const next = rows.map((row, idx) => (idx === index ? { ...row, ...patch } : row));
    onChange(next);
  };

  const handleAddRow = () => {
    onChange([...rows, createEmptyEvidenceRow()]);
  };

  const handleRemoveRow = (index: number) => {
    if (rows.length <= 1) {
      onChange([createEmptyEvidenceRow()]);
      return;
    }
    onChange(rows.filter((_, idx) => idx !== index));
  };

  return (
    <View testID="field-evidence_items" style={{ marginBottom: Spacing.lg }}>
      <View style={styles.headerRow}>
        <Text style={{ color: colors.onSurfaceSecondary, fontSize: 13, fontWeight: "700", flex: 1 }}>
          {label || (language === "gu" ? "દસ્તાવેજી પુરાવાની યાદી *" : "Documentary Evidence List *")}
        </Text>
        <Text style={{ color: colors.muted, fontSize: 12 }}>
          {language === "gu"
            ? `કુલ દસ્તાવેજો: ${formatEvidenceSerial(rows.length, "gu")}`
            : `Total: ${rows.length}`}
        </Text>
      </View>

      {rows.map((row, idx) => {
        const srNo = formatEvidenceSerial(idx + 1, language);
        return (
          <View
            key={idx}
            testID={`evidence-row-${idx}`}
            style={[
              styles.card,
              {
                backgroundColor: colors.surface,
                borderColor: colors.border,
              },
            ]}
          >
            <View style={styles.cardTop}>
              <View style={[styles.srBadge, { backgroundColor: colors.brandPrimary + "18" }]}>
                <Text style={{ color: colors.brandPrimary, fontSize: 12, fontWeight: "800" }}>
                  {language === "gu" ? `ક્રમ : ${srNo}` : `Sr. No. ${srNo}`}
                </Text>
              </View>

              {rows.length > 1 ? (
                <Pressable
                  testID={`evidence-remove-${idx}`}
                  onPress={() => handleRemoveRow(idx)}
                  style={[styles.removeBtn, { borderColor: colors.border }]}
                >
                  <Ionicons name="trash-outline" size={14} color={colors.error || "#DC2626"} />
                  <Text style={{ color: colors.error || "#DC2626", fontSize: 12, fontWeight: "600", marginLeft: 4 }}>
                    {language === "gu" ? "દૂર કરો" : "Remove"}
                  </Text>
                </Pressable>
              ) : null}
            </View>

            <Text style={{ color: colors.onSurfaceSecondary, fontSize: 12, fontWeight: "600", marginBottom: 4 }}>
              {language === "gu" ? "દસ્તાવેજની વિગત *" : "Document Description *"}
            </Text>
            <TextInput
              testID={`evidence-desc-${idx}`}
              style={[
                styles.descInput,
                {
                  backgroundColor: colors.surfaceSecondary,
                  borderColor: colors.border,
                  color: colors.onSurface,
                },
              ]}
              multiline
              value={row.description}
              onChangeText={(txt) => handleUpdateRow(idx, { description: txt })}
              placeholder={
                language === "gu"
                  ? "દા.ત. આધાર કાર્ડની સ્વપ્રમાણિત નકલ / કરારનામું"
                  : "e.g. Copy of Agreement / Bank Statement / Notice"
              }
              placeholderTextColor={colors.muted}
            />

            <View style={{ marginTop: Spacing.sm }}>
              <HybridDateInput
                compact
                testID={`evidence-date-${idx}`}
                label={language === "gu" ? "દસ્તાવેજની તારીખ *" : "Document Date *"}
                placeholder={language === "gu" ? "DD/MM/YYYY લખો અથવા કેલેન્ડર પસંદ કરો" : "Type DD/MM/YYYY or pick calendar"}
                value={row.date}
                onChange={(dt) => handleUpdateRow(idx, { date: dt })}
              />
            </View>
          </View>
        );
      })}

      {error ? (
        <Text testID="evidence-rows-error" style={{ color: colors.error || "#DC2626", fontSize: 12, fontWeight: "600", marginBottom: Spacing.sm }}>
          {error}
        </Text>
      ) : null}

      <Pressable
        testID="evidence-add-btn"
        onPress={handleAddRow}
        style={[
          styles.addBtn,
          {
            borderColor: colors.brandPrimary,
            backgroundColor: colors.brandPrimary + "12",
          },
        ]}
      >
        <Ionicons name="add-circle-outline" size={18} color={colors.brandPrimary} />
        <Text style={{ color: colors.brandPrimary, fontSize: 14, fontWeight: "700", marginLeft: 6 }}>
          {language === "gu" ? "+ દસ્તાવેજ ઉમેરો" : "+ Add Document"}
        </Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: Spacing.sm,
  },
  card: {
    borderWidth: 1,
    borderRadius: Radius.lg,
    padding: Spacing.md,
    marginBottom: Spacing.md,
  },
  cardTop: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: Spacing.sm,
  },
  srBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: Radius.full,
  },
  removeBtn: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  descInput: {
    borderWidth: 1,
    borderRadius: Radius.md,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    minHeight: 54,
    textAlignVertical: "top",
  },
  addBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1.5,
    borderStyle: "dashed",
    borderRadius: Radius.md,
    paddingVertical: 12,
    paddingHorizontal: 16,
  },
});
