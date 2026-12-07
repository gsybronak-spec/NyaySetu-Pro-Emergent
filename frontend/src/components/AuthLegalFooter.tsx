import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { router } from "expo-router";
import { Spacing } from "@/src/theme/tokens";

interface AuthLegalFooterProps {
  prefix?: string;
}

export function AuthLegalFooter({ prefix = "By continuing, you agree to our" }: AuthLegalFooterProps) {
  return (
    <View style={styles.wrap}>
      <Text style={styles.prefix}>{prefix} </Text>
      <Pressable
        testID="auth-link-terms"
        onPress={() => router.push("/legal/terms" as any)}
        accessibilityRole="link"
        hitSlop={6}
      >
        <Text style={styles.link}>Terms &amp; Conditions</Text>
      </Pressable>
      <Text style={styles.prefix}> and </Text>
      <Pressable
        testID="auth-link-privacy"
        onPress={() => router.push("/legal/privacy" as any)}
        accessibilityRole="link"
        hitSlop={6}
      >
        <Text style={styles.link}>Privacy Policy</Text>
      </Pressable>
      <Text style={styles.prefix}>.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "center",
    marginTop: Spacing.lg,
  },
  prefix: {
    color: "#A6B1C2",
    fontSize: 11.5,
    lineHeight: 18,
  },
  link: {
    color: "#C5A059",
    fontSize: 11.5,
    lineHeight: 18,
    fontWeight: "700",
    textDecorationLine: "underline",
  },
});
