import { useEffect, useState } from "react";
import { Platform } from "react-native";
import { api, getToken } from "@/src/api/client";
import { getCachedWallet, setCachedWallet } from "@/src/constants/plans";
import {
  createPlayBillingController,
  type PlayBillingState,
  type PlayIapAdapter,
} from "@/src/services/playBillingCore";

function getExpoIapAdapter(): PlayIapAdapter | null {
  if (Platform.OS !== "android") return null;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    return require("expo-iap") as PlayIapAdapter;
  } catch {
    return null;
  }
}

export const playBilling = createPlayBillingController({
  isAndroid: () => Platform.OS === "android",
  isAuthenticated: async () => Boolean(await getToken()),
  getAdapter: getExpoIapAdapter,
  verifyPurchase: (payload) => api.googlePlayVerify(payload),
  onBalanceUpdated: (balance) => {
    const prev = getCachedWallet();
    setCachedWallet({
      balance,
      total_used: prev?.total_used ?? 0,
    });
  },
});

export async function reconcileAndroidPlayPurchases(): Promise<void> {
  if (Platform.OS !== "android") return;
  await playBilling.reconcileAvailablePurchases();
}

export function usePlayBilling(autoLoad = true) {
  const [state, setState] = useState<PlayBillingState>(() => playBilling.getState());

  useEffect(() => {
    const unsub = playBilling.subscribe(setState);
    if (autoLoad && Platform.OS === "android") {
      void playBilling.connectAndLoadProducts(false);
    }
    return unsub;
  }, [autoLoad]);

  return {
    ...state,
    reloadProducts: () => playBilling.connectAndLoadProducts(true),
    reconcile: () => playBilling.reconcileAvailablePurchases(),
    purchasePlan: (planId: string, userId: string) => playBilling.purchasePlan(planId, userId),
    clearPendingMessage: () => playBilling.clearPendingMessage(),
  };
}
