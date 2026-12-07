import { useEffect, useId, useRef, useState } from "react";
import { AppState, AppStateStatus, Platform } from "react-native";

export interface WatermarkUserInput {
  id?: string | null;
  mobile?: string | null;
  email?: string | null;
  name?: string | null;
}

type ScreenCaptureApi = {
  preventScreenCaptureAsync?: (key?: string) => Promise<void>;
  allowScreenCaptureAsync?: (key?: string) => Promise<void>;
  enableAppSwitcherProtectionAsync?: (blurIntensity?: number) => Promise<void>;
  disableAppSwitcherProtectionAsync?: () => Promise<void>;
  addScreenshotListener?: (listener: () => void) => { remove: () => void };
};

const PRINT_STYLE_ID = "nyaysetu-preview-print-guard";

// Ref counts prevent overlapping mounts/navigations from clearing FLAG_SECURE prematurely
// or removing the shared web @media print stylesheet while another preview is still active.
const activeNativeTags = new Set<string>();
let activePrintStyleCount = 0;

function loadScreenCaptureModule(): ScreenCaptureApi | null {
  if (Platform.OS === "web") return null;
  try {
    // Lazy require avoids crashing Node/Jest tests or unsupported runtimes.
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require("expo-screen-capture");
    return mod || null;
  } catch {
    return null;
  }
}

/**
 * Formats a non-sensitive user identifier for visible preview watermarks.
 * Deliberately ignores passwords, tokens, and case data.
 */
export function formatWatermarkIdentity(user: WatermarkUserInput | null | undefined): string {
  const mobileDigits = String(user?.mobile || "").replace(/\D/g, "");
  if (mobileDigits.length >= 6) {
    const first = mobileDigits.slice(0, 2);
    const last = mobileDigits.slice(-4);
    const maskLen = Math.max(2, mobileDigits.length - 6);
    return `${first}${"*".repeat(maskLen)}${last}`;
  }

  const email = String(user?.email || "").trim();
  const atIdx = email.indexOf("@");
  if (atIdx > 0) {
    const local = email.slice(0, atIdx);
    const domain = email.slice(atIdx);
    const prefix = local.slice(0, Math.min(2, local.length));
    return `${prefix}***${domain}`;
  }

  const cleanName = String(user?.name || "").trim();
  if (cleanName) {
    return cleanName.slice(0, 18);
  }

  const id = String(user?.id || "").trim();
  if (id) {
    return `ID-${id.slice(-4)}`;
  }

  return "Verified User";
}

export function formatWatermarkTimestamp(date: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()} ${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

export function buildWatermarkText(
  user: WatermarkUserInput | null | undefined,
  date: Date = new Date()
): string {
  return `NyaySetu Pro • ${formatWatermarkIdentity(user)} • ${formatWatermarkTimestamp(date)}`;
}

function attachWebPrintGuard(): void {
  if (typeof document === "undefined") return;
  activePrintStyleCount += 1;
  if (document.getElementById(PRINT_STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = PRINT_STYLE_ID;
  style.textContent = `
    @media print {
      [data-nyaysetu-protected="true"] {
        display: none !important;
      }
      [data-nyaysetu-print-notice="true"] {
        display: flex !important;
        padding: 32px !important;
        text-align: center !important;
        font-family: system-ui, sans-serif !important;
        color: #0B1B3D !important;
      }
    }
  `;
  document.head?.appendChild(style);
}

function detachWebPrintGuard(): void {
  if (typeof document === "undefined") return;
  activePrintStyleCount = Math.max(0, activePrintStyleCount - 1);
  if (activePrintStyleCount === 0) {
    const existing = document.getElementById(PRINT_STYLE_ID);
    existing?.parentNode?.removeChild(existing);
  }
}

export function useOptionalNavigationFocus(): boolean {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const nav = require("@react-navigation/native");
    if (nav && typeof nav.useIsFocused === "function") {
      return nav.useIsFocused();
    }
  } catch {
    // Standalone / test environments render without NavigationContainer.
  }
  return true;
}

export interface ScreenProtectionState {
  isProtected: boolean;
  isCaptureObscured: boolean;
  iosScreenshotDetected: boolean;
  dismissIosScreenshotNotice: () => void;
}

/**
 * Enables native screen-capture protection (Android FLAG_SECURE + iOS UIScreen capture & app-switcher guards)
 * and best-effort web/visibility protection ONLY while `active` AND screen-focused.
 * Never logs or transmits document content when capture occurs.
 */
export function usePreviewScreenProtection(active: boolean): ScreenProtectionState {
  const isFocused = useOptionalNavigationFocus();
  const shouldProtect = Boolean(active && isFocused);

  const uniqueId = useId();
  const tagRef = useRef(`nyaysetu-preview-${uniqueId}`);

  const [appInactive, setAppInactive] = useState<boolean>(() => {
    const cur = AppState.currentState;
    return cur === "inactive" || cur === "background";
  });
  const [webHidden, setWebHidden] = useState<boolean>(() => {
    if (Platform.OS === "web" && typeof document !== "undefined") {
      return Boolean(document.hidden);
    }
    return false;
  });
  const [transientKeyGuard, setTransientKeyGuard] = useState<boolean>(false);
  const [iosScreenshotDetected, setIosScreenshotDetected] = useState<boolean>(false);
  const keyGuardTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!shouldProtect) {
      setTransientKeyGuard(false);
      setIosScreenshotDetected(false);
      return;
    }

    const tag = tagRef.current;
    const mod = loadScreenCaptureModule();
    let iosShotSub: { remove: () => void } | null = null;
    let cancelled = false;

    const enableNativeProtection = async () => {
      if (!mod || cancelled) return;
      activeNativeTags.add(tag);
      try {
        await mod.preventScreenCaptureAsync?.(tag);
      } catch {
        // Activity may not be ready yet; AppState active retry covers recovery.
      }
      if (Platform.OS === "ios") {
        try {
          await mod.enableAppSwitcherProtectionAsync?.(0.85);
        } catch {
          // Safe no-op if unsupported on older iOS versions.
        }
      }
    };

    enableNativeProtection();

    // Register screenshot listener on iOS only (avoids Android <14 external storage permission requirements;
    // Android blocks screenshots directly via FLAG_SECURE).
    if (Platform.OS === "ios" && mod?.addScreenshotListener) {
      try {
        iosShotSub = mod.addScreenshotListener(() => {
          if (!cancelled) {
            setIosScreenshotDetected(true);
          }
        });
      } catch {
        iosShotSub = null;
      }
    }

    const handleAppState = (nextState: AppStateStatus) => {
      const obscured = nextState === "inactive" || nextState === "background";
      setAppInactive(obscured);
      if (nextState === "active" && !cancelled && mod) {
        mod.preventScreenCaptureAsync?.(tag).catch(() => {});
      }
    };
    const appSub = AppState.addEventListener("change", handleAppState);

    let cleanupWeb = () => {};
    if (Platform.OS === "web" && typeof document !== "undefined" && typeof window !== "undefined") {
      attachWebPrintGuard();

      const onVisibility = () => {
        setWebHidden(Boolean(document.hidden));
      };

      const onKeyDown = (e: KeyboardEvent) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "p") {
          e.preventDefault();
          return;
        }
        if (e.key === "PrintScreen") {
          setTransientKeyGuard(true);
          if (keyGuardTimerRef.current) clearTimeout(keyGuardTimerRef.current);
          keyGuardTimerRef.current = setTimeout(() => {
            setTransientKeyGuard(false);
          }, 1500);
        }
      };

      document.addEventListener("visibilitychange", onVisibility);
      window.addEventListener("keydown", onKeyDown, true);

      cleanupWeb = () => {
        detachWebPrintGuard();
        document.removeEventListener("visibilitychange", onVisibility);
        window.removeEventListener("keydown", onKeyDown, true);
      };
    }

    return () => {
      cancelled = true;
      appSub.remove();
      cleanupWeb();
      if (keyGuardTimerRef.current) {
        clearTimeout(keyGuardTimerRef.current);
        keyGuardTimerRef.current = null;
      }
      if (iosShotSub) {
        try {
          iosShotSub.remove();
        } catch {}
      }
      activeNativeTags.delete(tag);
      if (mod) {
        mod.allowScreenCaptureAsync?.(tag).catch(() => {});
        if (Platform.OS === "ios" && activeNativeTags.size === 0) {
          mod.disableAppSwitcherProtectionAsync?.().catch(() => {});
        }
      }
    };
  }, [shouldProtect]);

  const isCaptureObscured =
    shouldProtect && (appInactive || webHidden || transientKeyGuard);

  return {
    isProtected: shouldProtect,
    isCaptureObscured,
    iosScreenshotDetected,
    dismissIosScreenshotNotice: () => setIosScreenshotDetected(false),
  };
}
