import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect } from "react";
import { LogBox, Platform, View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { useIconFonts } from "@/src/hooks/use-icon-fonts";
import { ThemeProvider } from "@/src/theme/ThemeContext";
import { AuthProvider } from "@/src/context/AuthContext";
import { AppLanguageProvider } from "@/src/context/AppLanguageContext";
import { initWebKeyboardManager } from "@/src/utils/webKeyboardManager";
import { WebInstallPrompt } from "@/src/components/WebInstallPrompt";

LogBox.ignoreAllLogs(true);

SplashScreen.preventAutoHideAsync();

const GestureContainer = Platform.OS === "web"
  ? View
  : require("react-native-gesture-handler").GestureHandlerRootView;

export default function RootLayout() {
  const [loaded, error] = useIconFonts();

  useEffect(() => {
    if (loaded || error) {
      SplashScreen.hideAsync();
    }
    if (Platform.OS === "web") {
      initWebKeyboardManager();
    }
  }, [loaded, error]);

  // On native, wait for fonts / splash hide; on web, allow immediate paint with font-display: swap
  if (Platform.OS !== "web" && !loaded && !error) return null;

  return (
    <GestureContainer style={{ flex: 1 }}>
      <SafeAreaProvider>
        <ThemeProvider>
          <AppLanguageProvider>
            <AuthProvider>
              <Stack screenOptions={{ headerShown: false, animation: "fade" }} />
              {Platform.OS === "web" ? <WebInstallPrompt /> : null}
            </AuthProvider>
          </AppLanguageProvider>
        </ThemeProvider>
      </SafeAreaProvider>
    </GestureContainer>
  );
}
