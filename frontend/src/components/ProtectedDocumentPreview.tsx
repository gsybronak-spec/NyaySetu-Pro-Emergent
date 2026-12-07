import React, { useMemo } from "react";
import { Platform, Pressable, StyleSheet, Text, View } from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";

import {
  buildWatermarkText,
  usePreviewScreenProtection,
  WatermarkUserInput,
} from "@/src/utils/screenProtection";
import { Radius, Spacing } from "@/src/theme/tokens";

interface ProtectedDocumentPreviewProps {
  active: boolean;
  language: "gu" | "en" | string;
  user: WatermarkUserInput | null | undefined;
  children: React.ReactNode;
}

const WATERMARK_ROWS = [0, 1, 2, 3, 4];

/**
 * Wraps sensitive document previews (Vakalatnama EN/GU, applications, drafts, Vault re-edits, PDFs):
 * - Enforces OS-level Android FLAG_SECURE & iOS UIScreen capture protections while visible/focused.
 * - Obscures document contents during inactive/background/hidden/PrintScreen states.
 * - Renders a subtle, non-interactive dynamic watermark without touching document PDF binaries.
 */
export const ProtectedDocumentPreview: React.FC<ProtectedDocumentPreviewProps> = ({
  active,
  language,
  user,
  children,
}) => {
  const {
    isProtected,
    isCaptureObscured,
    iosScreenshotDetected,
    dismissIosScreenshotNotice,
  } = usePreviewScreenProtection(active);

  const isGu = language === "gu";

  // Freeze timestamp per preview activation so the watermark stays calm and legible while reading.
  const watermarkText = useMemo(
    () => buildWatermarkText(user, new Date()),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [active, user?.id, user?.mobile, user?.email]
  );

  const webContainerProps: any =
    Platform.OS === "web"
      ? {
          "data-nyaysetu-protected": "true",
          onContextMenu: (e: any) => e?.preventDefault?.(),
        }
      : {};

  const webPrintNoticeProps: any =
    Platform.OS === "web" ? { "data-nyaysetu-print-notice": "true" } : {};

  return (
    <View style={styles.outerWrap}>
      {iosScreenshotDetected ? (
        <View testID="ios-screenshot-warning" style={styles.iosWarningBanner}>
          <Ionicons name="shield-half" size={16} color="#92400E" />
          <Text style={styles.iosWarningText}>
            {isGu
              ? "સ્ક્રીનશોટ નોંધાયો — કૃપા કરીને ગોપનીય દસ્તાવેજો અને અસીલની વિગતો સુરક્ષિત રાખો."
              : "Screenshot detected — please safeguard confidential client and case document previews."}
          </Text>
          <Pressable
            onPress={dismissIosScreenshotNotice}
            hitSlop={8}
            accessibilityLabel={isGu ? "બંધ કરો" : "Dismiss"}
          >
            <Ionicons name="close" size={16} color="#92400E" />
          </Pressable>
        </View>
      ) : null}

      {Platform.OS === "web" && (
        <View style={styles.hiddenPrintFallback} {...webPrintNoticeProps}>
          <Text style={styles.printNoticeText}>
            {isGu
              ? "સુરક્ષિત દસ્તાવેજ — પ્રીવ્યૂમાંથી પ્રિન્ટિંગ પ્રતિબંધિત છે. અધિકૃત ફાઇલ માટે 'Confirm & Save to Phone' થી PDF ડાઉનલોડ કરો."
              : "Protected Document — Printing from preview is restricted. Use Confirm & Save to Phone to download your official PDF."}
          </Text>
        </View>
      )}

      <View
        testID="protected-preview-surface"
        style={[
          styles.surface,
          Platform.OS === "web" && ({ userSelect: "none", WebkitUserSelect: "none" } as any),
        ]}
        {...webContainerProps}
      >
        <View
          pointerEvents={isCaptureObscured ? "none" : "auto"}
          style={[
            isCaptureObscured ? styles.hiddenContent : styles.visibleContent,
            Platform.OS === "web" && isCaptureObscured && ({ visibility: "hidden" } as any),
          ]}
        >
          {children}
        </View>

        {isProtected && !isCaptureObscured ? (
          <View
            testID="preview-watermark-overlay"
            pointerEvents="none"
            accessibilityElementsHidden
            importantForAccessibility="no-hide-descendants"
            style={[
              styles.watermarkLayer,
              Platform.OS === "web" && ({ userSelect: "none", WebkitUserSelect: "none" } as any),
            ]}
          >
            {WATERMARK_ROWS.map((row) => (
              <View key={row} style={styles.watermarkRow}>
                <Text numberOfLines={1} style={styles.watermarkLabel}>
                  {`${watermarkText}     •     ${watermarkText}`}
                </Text>
              </View>
            ))}
          </View>
        ) : null}

        {isCaptureObscured ? (
          <View testID="preview-capture-restricted-shield" style={styles.captureShield}>
            <View style={styles.shieldIconCircle}>
              <Ionicons name="lock-closed" size={28} color="#C5A059" />
            </View>
            <Text style={styles.shieldTitle}>
              {isGu
                ? "સુરક્ષિત દસ્તાવેજ — સ્ક્રીન કેપ્ચર પ્રતિબંધિત છે"
                : "Protected Document — Screen Capture Restricted"}
            </Text>
            <Text style={styles.shieldSub}>
              {isGu
                ? "અસીલ અને કેસની ગોપનીયતા જાળવવા માટે એપ બેકગ્રાઉન્ડ કે કેપ્ચર સ્થિતિમાં પ્રીવ્યૂ છુપાવવામાં આવ્યો છે."
                : "Preview content is temporarily hidden while capture or inactive window state is detected."}
            </Text>
          </View>
        ) : null}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  outerWrap: {
    width: "100%",
  },
  iosWarningBanner: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: "#FEF3C7",
    borderColor: "#F59E0B",
    borderWidth: 1,
    borderRadius: Radius.sm,
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    marginBottom: Spacing.sm,
  },
  iosWarningText: {
    flex: 1,
    color: "#92400E",
    fontSize: 12,
    lineHeight: 17,
    fontWeight: "600",
  },
  hiddenPrintFallback: {
    display: "none",
  },
  printNoticeText: {
    fontSize: 14,
    fontWeight: "700",
    color: "#0B1B3D",
  },
  surface: {
    width: "100%",
    position: "relative",
    overflow: "hidden",
  },
  visibleContent: {
    width: "100%",
  },
  hiddenContent: {
    width: "100%",
    opacity: 0,
  },
  watermarkLayer: {
    position: "absolute",
    top: 0,
    left: -60,
    right: -60,
    bottom: 0,
    justifyContent: "space-around",
    alignItems: "center",
    paddingVertical: 32,
  },
  watermarkRow: {
    transform: [{ rotate: "-26deg" }],
    opacity: 0.11,
  },
  watermarkLabel: {
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 1.2,
    color: "#0F172A",
  },
  captureShield: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    minHeight: 280,
    backgroundColor: "#0B1B3D",
    borderRadius: Radius.md,
    padding: Spacing.xl,
    alignItems: "center",
    justifyContent: "center",
    gap: Spacing.sm,
  },
  shieldIconCircle: {
    width: 60,
    height: 60,
    borderRadius: 30,
    backgroundColor: "rgba(197, 160, 89, 0.16)",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 4,
  },
  shieldTitle: {
    color: "#FDFDFD",
    fontSize: 16,
    fontWeight: "700",
    textAlign: "center",
  },
  shieldSub: {
    color: "#D1D8E5",
    fontSize: 13,
    lineHeight: 19,
    textAlign: "center",
    maxWidth: 420,
  },
});
