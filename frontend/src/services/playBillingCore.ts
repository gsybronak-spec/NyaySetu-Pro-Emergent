import {
  extractPlayErrorMessage,
  getEnabledAndroidSkus,
  getObfuscatedAccountId,
  getPlanIdForPlaySku,
  getPlaySkuForPlan,
  GOOGLE_PLAY_PACKAGE_NAME,
  isPlayCancelledError,
  isPlayPurchasePending,
  isPlayPurchasePurchased,
  type PlayStoreProductLike,
} from "../constants/playProducts";

export interface PlayPurchaseLike {
  productId: string;
  purchaseToken?: string | null;
  purchaseState?: string | null;
  transactionId?: string | null;
  isAcknowledgedAndroid?: boolean | null;
}

export interface PlayIapAdapter {
  initConnection(): Promise<boolean>;
  endConnection?: () => Promise<boolean>;
  fetchProducts(req: { skus: string[]; type: "in-app" }): Promise<any[]>;
  requestPurchase(req: {
    type: "in-app";
    request: { google: { skus: string[]; obfuscatedAccountId?: string } };
  }): Promise<any>;
  getAvailablePurchases(): Promise<PlayPurchaseLike[]>;
  finishTransaction(req: { purchase: PlayPurchaseLike; isConsumable: boolean }): Promise<any>;
  purchaseUpdatedListener(cb: (purchase: PlayPurchaseLike) => void): { remove: () => void };
  purchaseErrorListener(cb: (error: any) => void): { remove: () => void };
}

export interface PlayBillingState {
  ready: boolean;
  loadingProducts: boolean;
  storeProducts: Record<string, PlayStoreProductLike>;
  storeError: string | null;
  buyingPlanId: string | null;
  pendingMessage: string | null;
  lastVerifiedBalance: number | null;
}

export interface PlayPurchaseOutcome {
  success: boolean;
  cancelled: boolean;
  pending: boolean;
  alreadyProcessed?: boolean;
  balance?: number;
  transactionId?: string;
}

export interface PlayBillingDeps {
  isAndroid: () => boolean;
  isAuthenticated: () => Promise<boolean>;
  getAdapter: () => PlayIapAdapter | null;
  verifyPurchase: (payload: {
    product_id: string;
    purchase_token: string;
    package_name: string;
    order_id?: string | null;
    plan_id?: string;
  }) => Promise<any>;
  onBalanceUpdated?: (balance: number, details: any) => void;
}

export function createPlayBillingController(deps: PlayBillingDeps) {
  let state: PlayBillingState = {
    ready: false,
    loadingProducts: false,
    storeProducts: {},
    storeError: null,
    buyingPlanId: null,
    pendingMessage: null,
    lastVerifiedBalance: null,
  };

  const subscribers = new Set<(s: PlayBillingState) => void>();
  const finishedTokens = new Set<string>();
  const inFlightTokenPromises = new Map<string, Promise<any>>();

  let connectPromise: Promise<boolean> | null = null;
  let reconcilePromise: Promise<void> | null = null;
  let listenersAttached = false;
  let purchaseSub: { remove: () => void } | null = null;
  let errorSub: { remove: () => void } | null = null;

  let activeCheckout: {
    productId: string;
    resolve: (res: PlayPurchaseOutcome) => void;
    reject: (err: Error) => void;
  } | null = null;

  const emit = (patch: Partial<PlayBillingState>) => {
    state = { ...state, ...patch };
    for (const fn of subscribers) {
      try {
        fn(state);
      } catch {
        // Ignore subscriber UI cleanup races
      }
    }
  };

  const attachListeners = (adapter: PlayIapAdapter) => {
    if (listenersAttached) return;
    listenersAttached = true;
    purchaseSub = adapter.purchaseUpdatedListener((purchase) => {
      void processPurchase(purchase, "listener").catch(() => {});
    });
    errorSub = adapter.purchaseErrorListener((error) => {
      const pendingCheckout = activeCheckout;
      if (!pendingCheckout) return;
      activeCheckout = null;
      emit({ buyingPlanId: null });
      if (isPlayCancelledError(error)) {
        pendingCheckout.resolve({ success: false, cancelled: true, pending: false });
        return;
      }
      pendingCheckout.reject(new Error(extractPlayErrorMessage(error, "en")));
    });
  };

  const ensureConnected = async (): Promise<PlayIapAdapter | null> => {
    if (!deps.isAndroid()) return null;
    const adapter = deps.getAdapter();
    if (!adapter) return null;

    if (connectPromise) {
      const ok = await connectPromise;
      return ok ? adapter : null;
    }

    connectPromise = (async () => {
      try {
        const ok = await adapter.initConnection();
        if (ok !== false) {
          attachListeners(adapter);
          emit({ ready: true });
          return true;
        }
        return false;
      } catch (err: any) {
        emit({ ready: false, storeError: extractPlayErrorMessage(err, "en") });
        return false;
      } finally {
        connectPromise = null;
      }
    })();

    const ok = await connectPromise;
    return ok ? adapter : null;
  };

  const takeActiveCheckout = (productId?: string) => {
    if (!activeCheckout) return null;
    if (productId && activeCheckout.productId !== productId) return null;
    const cb = activeCheckout;
    activeCheckout = null;
    return cb;
  };

  const processPurchase = async (purchase: PlayPurchaseLike, source: "listener" | "reconcile") => {
    const productId = String(purchase?.productId || "").trim();
    const purchaseToken = String(purchase?.purchaseToken || "").trim();

    if (!purchaseToken || !productId) {
      const cb = takeActiveCheckout(productId || undefined);
      if (cb) {
        emit({ buyingPlanId: null });
        cb.reject(new Error("Invalid Google Play purchase payload (missing token or product ID)."));
      }
      return { status: "invalid" };
    }

    if (isPlayPurchasePending(purchase)) {
      const pendingMsg =
        "Payment is pending confirmation on Google Play. Credits will be added automatically once payment settles.";
      emit({ buyingPlanId: null, pendingMessage: pendingMsg });
      const cb = takeActiveCheckout(productId);
      if (cb) {
        cb.resolve({ success: false, cancelled: false, pending: true });
      }
      return { status: "pending" };
    }

    if (!isPlayPurchasePurchased(purchase)) {
      return { status: "ignored" };
    }

    if (finishedTokens.has(purchaseToken)) {
      const cb = takeActiveCheckout(productId);
      if (cb) {
        emit({ buyingPlanId: null });
        cb.resolve({
          success: true,
          cancelled: false,
          pending: false,
          alreadyProcessed: true,
          balance: state.lastVerifiedBalance ?? undefined,
        });
      }
      return { status: "already_finished" };
    }

    const existingPromise = inFlightTokenPromises.get(purchaseToken);
    if (existingPromise) {
      const res = await existingPromise;
      const cb = takeActiveCheckout(productId);
      if (cb && res?.status === "error") {
        emit({ buyingPlanId: null });
        cb.reject(res.error instanceof Error ? res.error : new Error(String(res.error || "Verification failed")));
      }
      return res;
    }

    const work = (async () => {
      try {
        const planId = getPlanIdForPlaySku(productId) || undefined;
        const verifyRes = await deps.verifyPurchase({
          product_id: productId,
          purchase_token: purchaseToken,
          package_name: GOOGLE_PLAY_PACKAGE_NAME,
          order_id: purchase.transactionId ?? null,
          plan_id: planId,
        });

        if (verifyRes?.pending === true) {
          const pendingMsg =
            verifyRes?.message ||
            "Payment is pending confirmation on Google Play. Credits will be added once payment settles.";
          emit({ buyingPlanId: null, pendingMessage: pendingMsg });
          const cb = takeActiveCheckout(productId);
          if (cb) {
            cb.resolve({
              success: false,
              cancelled: false,
              pending: true,
              balance: typeof verifyRes?.balance === "number" ? verifyRes.balance : undefined,
            });
          }
          return { status: "pending", verifyRes };
        }

        const canConsume =
          verifyRes?.verified === true &&
          (verifyRes?.success === true || verifyRes?.already_processed === true);

        if (!canConsume) {
          throw new Error(verifyRes?.message || "Google Play verification did not approve credit grant.");
        }

        const adapter = deps.getAdapter();
        if (adapter) {
          // Consume only AFTER server verified purchase & granted credits atomically
          await adapter.finishTransaction({ purchase, isConsumable: true });
        }
        finishedTokens.add(purchaseToken);

        const nextBalance = typeof verifyRes?.balance === "number" ? verifyRes.balance : state.lastVerifiedBalance;
        emit({
          buyingPlanId: null,
          pendingMessage: null,
          lastVerifiedBalance: typeof nextBalance === "number" ? nextBalance : state.lastVerifiedBalance,
        });
        if (typeof nextBalance === "number") {
          deps.onBalanceUpdated?.(nextBalance, verifyRes);
        }

        const cb = takeActiveCheckout(productId);
        if (cb) {
          cb.resolve({
            success: true,
            cancelled: false,
            pending: false,
            alreadyProcessed: Boolean(verifyRes?.already_processed),
            balance: typeof nextBalance === "number" ? nextBalance : undefined,
            transactionId: verifyRes?.transaction_id,
          });
        }
        return { status: "verified", verifyRes };
      } catch (err: any) {
        // Never call finishTransaction when backend verification fails
        const cb = takeActiveCheckout(productId);
        if (cb) {
          emit({ buyingPlanId: null });
          cb.reject(err instanceof Error ? err : new Error(String(err || "Verification failed")));
        } else if (source === "reconcile") {
          // Silent retry on next app resume
        }
        return { status: "error", error: err };
      } finally {
        inFlightTokenPromises.delete(purchaseToken);
      }
    })();

    inFlightTokenPromises.set(purchaseToken, work);
    return work;
  };

  const reconcileAvailablePurchases = async (): Promise<void> => {
    if (!deps.isAndroid()) return;
    if (!(await deps.isAuthenticated())) return;
    if (reconcilePromise) return reconcilePromise;

    reconcilePromise = (async () => {
      try {
        const adapter = await ensureConnected();
        if (!adapter) return;
        const purchases = await adapter.getAvailablePurchases();
        if (!Array.isArray(purchases)) return;
        for (const p of purchases) {
          if (!p?.purchaseToken || finishedTokens.has(p.purchaseToken)) continue;
          await processPurchase(p, "reconcile");
        }
      } catch {
        // Non-blocking background recovery; retried on next resume
      } finally {
        reconcilePromise = null;
      }
    })();

    return reconcilePromise;
  };

  const connectAndLoadProducts = async (forceRefresh = false): Promise<PlayBillingState> => {
    if (!deps.isAndroid()) return state;
    if (!forceRefresh && Object.keys(state.storeProducts).length > 0 && state.ready) {
      return state;
    }

    emit({ loadingProducts: true, storeError: null });
    const adapter = await ensureConnected();
    if (!adapter) {
      emit({
        loadingProducts: false,
        storeError: "Google Play Billing is unavailable on this device.",
      });
      return state;
    }

    try {
      const skus = getEnabledAndroidSkus();
      const fetched = await adapter.fetchProducts({ skus, type: "in-app" });
      const mapped: Record<string, PlayStoreProductLike> = {};
      if (Array.isArray(fetched)) {
        for (const item of fetched) {
          if (item && typeof item.id === "string" && item.id) {
            mapped[item.id] = item;
          }
        }
      }
      const storeError =
        Object.keys(mapped).length === 0
          ? "Products are currently unavailable from Google Play Store. Ensure the app is installed via Google Play and retry."
          : null;
      emit({ loadingProducts: false, storeProducts: mapped, storeError });
      // Non-blocking recovery of any unconsumed purchases
      void reconcileAvailablePurchases();
      return state;
    } catch (err: any) {
      emit({ loadingProducts: false, storeError: extractPlayErrorMessage(err, "en") });
      return state;
    }
  };

  const purchasePlan = async (planId: string, userId: string): Promise<PlayPurchaseOutcome> => {
    if (!deps.isAndroid()) {
      throw new Error("Google Play Billing is only available on Android.");
    }
    if (activeCheckout || state.buyingPlanId) {
      throw new Error("Another purchase is currently in progress. Please wait.");
    }
    const meta = getPlaySkuForPlan(planId);
    if (!meta) {
      throw new Error("Unsupported credit plan.");
    }
    if (!meta.enabledOnAndroid) {
      throw new Error(meta.unavailableReasonEn || "This credit pack is currently unavailable on Android.");
    }

    if (!state.storeProducts[meta.productId]) {
      await connectAndLoadProducts(true);
    }
    const storeProduct = state.storeProducts[meta.productId];
    if (!storeProduct || !storeProduct.displayPrice) {
      throw new Error(
        state.storeError || "This product is currently unavailable on Google Play Store."
      );
    }

    const adapter = await ensureConnected();
    if (!adapter) {
      throw new Error("Could not connect to Google Play Billing.");
    }

    emit({ buyingPlanId: planId, pendingMessage: null });

    return new Promise<PlayPurchaseOutcome>((resolve, reject) => {
      activeCheckout = {
        productId: meta.productId,
        resolve,
        reject,
      };

      adapter
        .requestPurchase({
          type: "in-app",
          request: {
            google: {
              skus: [meta.productId],
              obfuscatedAccountId: getObfuscatedAccountId(userId),
            },
          },
        })
        .catch((err: any) => {
          const pendingCheckout = activeCheckout;
          if (!pendingCheckout || pendingCheckout.productId !== meta.productId) return;
          activeCheckout = null;
          emit({ buyingPlanId: null });
          if (isPlayCancelledError(err)) {
            pendingCheckout.resolve({ success: false, cancelled: true, pending: false });
          } else {
            pendingCheckout.reject(new Error(extractPlayErrorMessage(err, "en")));
          }
        });
    });
  };

  const subscribe = (listener: (s: PlayBillingState) => void) => {
    subscribers.add(listener);
    listener(state);
    return () => {
      subscribers.delete(listener);
    };
  };

  const dispose = () => {
    purchaseSub?.remove();
    errorSub?.remove();
    purchaseSub = null;
    errorSub = null;
    listenersAttached = false;
  };

  return {
    getState: () => state,
    subscribe,
    connectAndLoadProducts,
    reconcileAvailablePurchases,
    purchasePlan,
    processPurchase,
    clearPendingMessage: () => emit({ pendingMessage: null }),
    dispose,
  };
}
