import { Pressable, StyleSheet, Text, View } from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";

import { Spacing } from "@/src/theme/tokens";

interface ResendOtpRowProps {
  cooldown: number;
  busy?: boolean;
  sentMessage?: string;
  onResend: () => void;
  onChangeNumber?: () => void;
  testIdPrefix: string;
}

export function ResendOtpRow({
  cooldown,
  busy = false,
  sentMessage,
  onResend,
  onChangeNumber,
  testIdPrefix,
}: ResendOtpRowProps) {
  return (
    <View style={styles.resendBlock}>
      {sentMessage ? (
        <Text testID={`${testIdPrefix}-resend-success`} style={styles.resendSuccess}>
          {sentMessage}
        </Text>
      ) : null}

      <Text style={styles.resendPrompt}>Didn't receive the OTP?</Text>

      {cooldown > 0 ? (
        <View
          testID={`${testIdPrefix}-resend-otp-disabled`}
          style={[styles.resendBtn, styles.resendBtnDisabled]}
        >
          <Ionicons name="time-outline" size={15} color="#8A9BB3" />
          <Text style={styles.resendTextDisabled}>Resend OTP in {cooldown}s</Text>
        </View>
      ) : (
        <Pressable
          testID={`${testIdPrefix}-resend-otp-button`}
          onPress={onResend}
          disabled={busy}
          style={({ pressed }) => [styles.resendBtn, (pressed || busy) && { opacity: 0.7 }]}
        >
          <Ionicons name="refresh-outline" size={15} color="#C5A059" />
          <Text style={styles.resendTextActive}>{busy ? "Sending..." : "Resend OTP"}</Text>
        </Pressable>
      )}

      {onChangeNumber ? (
        <Pressable
          testID={`${testIdPrefix}-change-number`}
          onPress={onChangeNumber}
          hitSlop={8}
          style={{ marginTop: Spacing.sm }}
        >
          <Text style={styles.changeNumberText}>Change mobile number</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  resendBlock: {
    marginTop: Spacing.lg,
    paddingTop: Spacing.md,
    borderTopWidth: 1,
    borderTopColor: "rgba(255,255,255,0.08)",
    alignItems: "center",
  },
  resendSuccess: {
    color: "#6EE7B7",
    fontSize: 12,
    fontWeight: "600",
    marginBottom: Spacing.sm,
    textAlign: "center",
  },
  resendPrompt: {
    color: "#D1D8E5",
    fontSize: 13,
    fontWeight: "600",
    marginBottom: 6,
  },
  resendBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 8,
  },
  resendBtnDisabled: {
    backgroundColor: "rgba(255,255,255,0.04)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.08)",
  },
  resendTextDisabled: {
    color: "#8A9BB3",
    fontSize: 13,
    fontWeight: "600",
  },
  resendTextActive: {
    color: "#C5A059",
    fontSize: 13,
    fontWeight: "700",
  },
  changeNumberText: {
    color: "#8A9BB3",
    fontSize: 12,
    textDecorationLine: "underline",
  },
});
