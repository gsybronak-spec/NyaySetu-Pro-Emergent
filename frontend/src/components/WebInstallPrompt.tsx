import React, { useEffect, useState } from "react";
import { Image, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import Ionicons from "@expo/vector-icons/Ionicons";

import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { Radius, Spacing } from "@/src/theme/tokens";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const DISMISS_KEY = "nyaysetu_pwa_install_dismissed_at";
const DISMISS_TTL_MS = 24 * 60 * 60 * 1000; // 24 hours

function isStandaloneMode(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean(
    window.matchMedia?.("(display-mode: standalone)").matches ||
      (window.navigator as any)?.standalone === true
  );
}

function wasRecentlyDismissed(): boolean {
  try {
    const raw = window.localStorage?.getItem(DISMISS_KEY);
    if (!raw) return false;
    const ts = Number(raw);
    return Number.isFinite(ts) && Date.now() - ts < DISMISS_TTL_MS;
  } catch {
    return false;
  }
}

export function WebInstallPrompt() {
  const { ui } = useAppLanguage();
  const [visible, setVisible] = useState(false);
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [platformKind, setPlatformKind] = useState<"ios" | "android" | "desktop">("desktop");
  const [installing, setInstalling] = useState(false);

  useEffect(() => {
    if (Platform.OS !== "web" || typeof window === "undefined") return;
    if (isStandaloneMode() || wasRecentlyDismissed()) return;

    const ua = window.navigator.userAgent || "";
    const isIOS = /iPhone|iPad|iPod/i.test(ua);
    const isAndroid = /Android/i.test(ua);
    const kind: "ios" | "android" | "desktop" = isIOS ? "ios" : isAndroid ? "android" : "desktop";
    setPlatformKind(kind);

    // Show immediately on mobile browsers with platform-specific install guide;
    // desktop waits for beforeinstallprompt so we only offer direct install.
    if (kind === "ios" || kind === "android") {
      setVisible(true);
    }

    const onBeforeInstall = (e: Event) => {
      e.preventDefault();
      if (isStandaloneMode() || wasRecentlyDismissed()) return;
      setDeferredPrompt(e as BeforeInstallPromptEvent);
      setVisible(true);
    };

    const onInstalled = () => {
      setDeferredPrompt(null);
      setVisible(false);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstall);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  if (Platform.OS !== "web" || !visible) return null;

  const dismiss = () => {
    setVisible(false);
    try {
      window.localStorage?.setItem(DISMISS_KEY, String(Date.now()));
    } catch {
      // ignore storage errors in restricted browsing modes
    }
  };

  const handleInstall = async () => {
    if (!deferredPrompt || installing) return;
    setInstalling(true);
    try {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice?.outcome === "accepted") {
        setVisible(false);
      }
      setDeferredPrompt(null);
    } catch {
      // ignore prompt cancellation errors
    } finally {
      setInstalling(false);
    }
  };

  const guideText = deferredPrompt
    ? ui(
        "Install NyaySetu Pro on your phone for quick, app-like access.",
        "ઝડપી અને એપ જેવા અનુભવ માટે NyaySetu Pro ફોનમાં ઇન્સ્ટોલ કરો."
      )
    : platformKind === "ios"
    ? ui(
        'Tap Share (↑) below, then choose "Add to Home Screen".',
        'નીચે Share (↑) બટન દબાવો અને "Add to Home Screen" પસંદ કરો.'
      )
    : ui(
        'Open browser menu (⋮), then tap "Install app" or "Add to Home screen".',
        'બ્રાઉઝર મેનૂ (⋮) ખોલો અને "Install app" / "Add to Home screen" પસંદ કરો.'
      );

  return (
    <View style={styles.overlay} pointerEvents="box-none" testID="pwa-install-banner">
      <View style={styles.card}>
        <View style={styles.topRow}>
          <Image
            source={{ uri: "/icons/pwa-192x192.v3.png" }}
            style={styles.icon}
            accessibilityLabel="NyaySetu Pro"
          />
          <View style={styles.textWrap}>
            <Text style={styles.title}>
              {ui("Install NyaySetu Pro App", "NyaySetu Pro એપ ઇન્સ્ટોલ કરો")}
            </Text>
            <Text style={styles.desc}>{guideText}</Text>
          </View>
          <Pressable
            testID="pwa-install-dismiss"
            onPress={dismiss}
            hitSlop={10}
            accessibilityRole="button"
            accessibilityLabel={ui("Close install prompt", "બંધ કરો")}
            style={styles.closeBtn}
          >
            <Ionicons name="close" size={18} color="#94A3B8" />
          </Pressable>
        </View>

        {deferredPrompt ? (
          <View style={styles.actionsRow}>
            <Pressable
              testID="pwa-install-button"
              onPress={handleInstall}
              disabled={installing}
              style={[styles.installBtn, installing && { opacity: 0.7 }]}
              accessibilityRole="button"
            >
              <Ionicons name="download-outline" size={17} color="#061024" />
              <Text style={styles.installBtnText}>
                {installing
                  ? ui("Opening...", "ખુલી રહ્યું છે...")
                  : ui("Install App", "એપ ઇન્સ્ટોલ કરો")}
              </Text>
            </Pressable>
            <Pressable onPress={dismiss} style={styles.laterBtn}>
              <Text style={styles.laterText}>{ui("Later", "પછી")}</Text>
            </Pressable>
          </View>
        ) : (
          <View style={styles.guideChip}>
            <Ionicons
              name={platformKind === "ios" ? "share-outline" : "ellipsis-vertical"}
              size={15}
              color="#C5A059"
            />
            <Text style={styles.guideChipText}>
              {platformKind === "ios"
                ? ui("Safari Share → Add to Home Screen", "Share → Add to Home Screen")
                : ui("Browser Menu → Install app", "મેનૂ (⋮) → Install app")}
            </Text>
          </View>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  overlay: {
    position: "fixed" as any,
    left: 12,
    right: 12,
    bottom: 16,
    alignItems: "center",
    zIndex: 9999,
  },
  card: {
    width: "100%",
    maxWidth: 440,
    backgroundColor: "#0B1B3D",
    borderRadius: Radius.lg,
    borderWidth: 1.5,
    borderColor: "rgba(197, 160, 89, 0.55)",
    padding: Spacing.md,
    shadowColor: "#000",
    shadowOpacity: 0.45,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 8 },
    elevation: 10,
  },
  topRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: Spacing.sm,
  },
  icon: {
    width: 44,
    height: 44,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "rgba(197, 160, 89, 0.4)",
  },
  textWrap: {
    flex: 1,
  },
  title: {
    color: "#FDFDFD",
    fontSize: 15,
    fontWeight: "700",
  },
  desc: {
    color: "#CBD5E1",
    fontSize: 12.5,
    lineHeight: 18,
    marginTop: 2,
  },
  closeBtn: {
    padding: 4,
  },
  actionsRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: Spacing.sm,
    marginTop: Spacing.sm + 2,
  },
  installBtn: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: "#C5A059",
    paddingVertical: 10,
    borderRadius: Radius.md,
  },
  installBtnText: {
    color: "#061024",
    fontSize: 14,
    fontWeight: "800",
  },
  laterBtn: {
    paddingVertical: 10,
    paddingHorizontal: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.18)",
  },
  laterText: {
    color: "#CBD5E1",
    fontSize: 13,
    fontWeight: "600",
  },
  guideChip: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    marginTop: Spacing.sm + 2,
    paddingVertical: 8,
    paddingHorizontal: Spacing.md,
    borderRadius: Radius.md,
    backgroundColor: "rgba(197, 160, 89, 0.14)",
    borderWidth: 1,
    borderColor: "rgba(197, 160, 89, 0.35)",
  },
  guideChipText: {
    color: "#EED085",
    fontSize: 12.5,
    fontWeight: "700",
  },
});
