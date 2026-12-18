import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { AppState, Platform } from "react-native";
import { onAuthStateChanged } from "firebase/auth";
import { api, getRefreshToken, getToken, invalidateApiCache, setOnUnauthorized, setTokens } from "@/src/api/client";
import { setCachedWallet } from "@/src/constants/plans";
import { firebaseSignOutClient } from "@/src/hooks/useFirebaseAuth";
import { getFirebaseAuth } from "@/src/firebase/config";
import { storage } from "@/src/utils/storage";
import { catalogCache } from "@/src/services/catalogCache";
import { reconcileAndroidPlayPurchases } from "@/src/services/playBilling";

interface User {
  id: string;
  mobile?: string | null;
  name?: string | null;
  first_name?: string | null;
  middle_name?: string | null;
  last_name?: string | null;
  gender?: string | null;
  dob?: string | null;
  email?: string | null;
  picture?: string | null;
  bar_council_no?: string | null;
  advocate_name_en?: string | null;
  advocate_name_gu?: string | null;
  qualification?: string | null;
  advocate_qualification?: string | null;
  qualification_en?: string | null;
  qualification_gu?: string | null;
  office_address?: string | null;
  advocate_address?: string | null;
  office_address_en?: string | null;
  office_address_gu?: string | null;
  permanent_address?: string | null;
  signature_url?: string | null;
  court?: string | null;
  state?: string | null;
  district?: string | null;
  user_type?: string | null;
  provider?: string | null;
  has_password?: boolean;
  is_profile_complete?: boolean;
  profile_completed?: boolean;
  wallet_balance?: number;
  total_credits_used?: number;
  unlimited_access?: boolean;
  is_owner?: boolean;
  is_partner?: boolean;
}

interface AuthResult {
  is_new: boolean;
  is_profile_complete?: boolean;
  profile_completed?: boolean;
  signup_bonus_awarded?: boolean;
  credits_awarded?: number;
  welcome_message?: string | null;
}

export interface WelcomeBonus {
  credits: number;
  message: string;
}

interface AuthCtx {
  user: User | null;
  ready: boolean;
  loading: boolean;
  welcomeBonus: WelcomeBonus | null;
  dismissWelcomeBonus: () => Promise<void>;
  signInOtp: (mobile: string) => Promise<void>;
  verifyOtp: (mobile: string, otp: string, referralCode?: string) => Promise<AuthResult>;
  signInPassword: (identifier: string, password: string, referralCode?: string) => Promise<AuthResult>;
  registerAccount: (data: { mobile: string; otp: string; password: string; name?: string; email?: string; referralCode?: string }) => Promise<AuthResult>;
  completeGoogleCode: (code: string, redirectUri: string, referralCode?: string) => Promise<AuthResult>;
  firebaseExchange: (idToken: string, referralCode?: string) => Promise<AuthResult>;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
  deleteAccount: () => Promise<void>;
  setUser: (u: User | null) => void;
  profileSkipped: boolean;
  skipProfileCompletion: () => Promise<void>;
}

const Ctx = createContext<AuthCtx>(null as any);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [loading, setLoading] = useState(false);
  const [profileSkipped, setProfileSkipped] = useState(false);
  const [welcomeBonus, setWelcomeBonus] = useState<WelcomeBonus | null>(null);

  const syncSkippedState = useCallback(async (uid?: string | null) => {
    if (!uid) {
      setProfileSkipped(false);
      return;
    }
    try {
      const skipped = await storage.get<boolean>(`nyaysetu_profile_skipped_${uid}`, false);
      setProfileSkipped(Boolean(skipped));
    } catch {
      setProfileSkipped(false);
    }
  }, []);

  const syncUserState = useCallback((u: User | null) => {
    if (u && typeof u.wallet_balance === "number") {
      setCachedWallet({ balance: u.wallet_balance, total_used: u.total_credits_used ?? 0 });
    }
  }, []);

  const syncWelcomeBonusState = useCallback(async (uid?: string | null) => {
    if (!uid) {
      setWelcomeBonus(null);
      return;
    }
    try {
      const saved = await storage.get<WelcomeBonus | null>(`nyaysetu_welcome_bonus_${uid}`, null);
      setWelcomeBonus(saved && typeof saved === "object" && typeof saved.message === "string" ? saved : null);
    } catch {
      setWelcomeBonus(null);
    }
  }, []);

  const dismissWelcomeBonus = useCallback(async () => {
    setWelcomeBonus(null);
    if (user?.id) {
      await storage.remove(`nyaysetu_welcome_bonus_${user.id}`).catch(() => {});
    }
  }, [user?.id]);

  const applyAuthResponse = useCallback(async (res: any): Promise<AuthResult> => {
    await setTokens(res.token, res.refresh_token);
    setUser(res.user);
    syncUserState(res.user);
    if (res.user) await storage.set("nyaysetu_user_profile", res.user);
    if (res.is_new && res.signup_bonus_awarded && res.user?.id) {
      const credits = Number(res.credits_awarded ?? res.user?.wallet_balance ?? 50);
      const bonus: WelcomeBonus = {
        credits,
        message: res.welcome_message || "Welcome to NyaySetu Pro! You have received 50 FREE Credits.",
      };
      setWelcomeBonus(bonus);
      await storage.set(`nyaysetu_welcome_bonus_${res.user.id}`, bonus).catch(() => {});
    } else if (res.user?.id && !res.is_new) {
      setWelcomeBonus(null);
      await storage.remove(`nyaysetu_welcome_bonus_${res.user.id}`).catch(() => {});
    }
    return {
      is_new: Boolean(res.is_new),
      is_profile_complete: res.user?.is_profile_complete ?? res.user?.profile_completed,
      profile_completed: res.user?.profile_completed ?? res.user?.is_profile_complete,
      signup_bonus_awarded: Boolean(res.signup_bonus_awarded),
      credits_awarded: res.credits_awarded,
      welcome_message: res.welcome_message ?? null,
    };
  }, [syncUserState, syncWelcomeBonusState]);

  const skipProfileCompletion = useCallback(async () => {
    setProfileSkipped(true);
    if (user?.id) {
      await storage.set(`nyaysetu_profile_skipped_${user.id}`, true).catch(() => {});
    }
  }, [user?.id]);

  const refresh = useCallback(async () => {
    // Load cached profile immediately for instant UI render
    let cachedUser: any = null;
    try {
      cachedUser = await storage.get("nyaysetu_user_profile", null as any);
      if (cachedUser && typeof cachedUser === "object" && cachedUser.id) {
        setUser(cachedUser);
        syncUserState(cachedUser);
        await syncSkippedState(cachedUser.id);
        await syncWelcomeBonusState(cachedUser.id);
        // Stale-While-Revalidate: allow immediate paint with cached profile
        setReady(true);
      }
    } catch {
      // Ignore cache read error
    }

    const [token, refreshToken] = await Promise.all([getToken(), getRefreshToken()]);

    if (!token && !refreshToken) {
      // If local tokens are absent, check if Firebase has an active authenticated user
      // Note: On web, getFirebaseAuth() instantiates the auth iframe/network worker which hurts TBT.
      // Firebase web auth restores session asynchronously via onAuthStateChanged (deferred below),
      // so currentUser is always null on cold boot anyway.
      if (Platform.OS !== "web") {
        const fbAuth = getFirebaseAuth();
        if (fbAuth?.currentUser) {
          try {
            console.info("[AuthContext] Active Firebase session detected, establishing backend session...");
            const idToken = await fbAuth.currentUser.getIdToken(true);
            const res = await api.firebaseAuth(idToken);
            await applyAuthResponse(res);
            setReady(true);
            return;
          } catch (fbErr) {
            console.warn("[AuthContext] Firebase startup session restoration failed", fbErr);
          }
        }
      }
      setUser(null);
      await storage.remove("nyaysetu_user_profile");
      setReady(true);
      return;
    }

    try {
      const u = await api.me();
      if (u && typeof u === "object") {
        setUser(u);
        syncUserState(u);
        await syncSkippedState(u.id);
        await syncWelcomeBonusState(u.id);
        await storage.set("nyaysetu_user_profile", u);
      }
    } catch (err: any) {
      console.warn("[AuthContext] Background user validation failed, preserving session", err);
      // On network errors, 5xx, timeouts, or cold starts: KEEP existing session and token!
      if (cachedUser && typeof cachedUser === "object" && cachedUser.id) {
        setUser(cachedUser);
      }
    } finally {
      setReady(true);
    }
  }, [applyAuthResponse, syncSkippedState, syncUserState, syncWelcomeBonusState]);

  useEffect(() => {
    refresh().finally(() => setReady(true));
  }, [refresh]);

  // Listen to Firebase Auth state transitions (handles asynchronous Web IndexedDB restore)
  // Defer initialization on web so it doesn't block critical startup path or initial render
  useEffect(() => {
    if (Platform.OS !== "web") return;
    let unsubscribe: (() => void) | undefined;
    const timer = setTimeout(() => {
      const fbAuth = getFirebaseAuth();
      if (!fbAuth) return;
      unsubscribe = onAuthStateChanged(fbAuth, async (fbUser) => {
        if (fbUser) {
          const [token, refreshToken] = await Promise.all([getToken(), getRefreshToken()]);
          if (!token && !refreshToken) {
            try {
              console.info("[AuthContext] onAuthStateChanged restored user, syncing backend session...");
              const idToken = await fbUser.getIdToken();
              const res = await api.firebaseAuth(idToken);
              await applyAuthResponse(res);
            } catch (e) {
              console.warn("[AuthContext] onAuthStateChanged silent exchange failed", e);
            }
          }
        }
      });
    }, Platform.OS === "web" ? 1500 : 0);

    return () => {
      clearTimeout(timer);
      if (unsubscribe) unsubscribe();
    };
  }, []);

  // Live profile & wallet sync: periodically sync latest credits/profile from backend (throttled)
  useEffect(() => {
    if (!user?.id) return;
    let inFlight = false;
    let lastSyncAt = Date.now();

    const syncWallet = async (force = false) => {
      const now = Date.now();
      if (!force && (now - lastSyncAt < 30000 || inFlight)) return;
      if (typeof document !== "undefined" && document.hidden) return;
      inFlight = true;
      try {
        const u = await api.me();
        if (u && typeof u === "object") {
          lastSyncAt = Date.now();
          setUser((prev) => (prev ? { ...prev, ...u } : u));
          syncUserState(u);
          storage.set("nyaysetu_user_profile", u);
        }
      } catch {
        // Silently ignore background sync failures
      } finally {
        inFlight = false;
      }
    };

    const interval = setInterval(() => syncWallet(true), 60000);
    const onFocus = () => { syncWallet(false); };

    if (Platform.OS === "web") {
      if (typeof window !== "undefined" && window.addEventListener) {
        window.addEventListener("focus", onFocus);
      }
      if (typeof document !== "undefined" && document.addEventListener) {
        document.addEventListener("visibilitychange", onFocus);
      }
      return () => {
        clearInterval(interval);
        if (typeof window !== "undefined" && window.removeEventListener) {
          window.removeEventListener("focus", onFocus);
        }
        if (typeof document !== "undefined" && document.removeEventListener) {
          document.removeEventListener("visibilitychange", onFocus);
        }
      };
    } else {
      const onNativeActive = () => {
        if (Platform.OS === "android") {
          void reconcileAndroidPlayPurchases().then(() => syncWallet(true)).catch(() => {});
        } else {
          onFocus();
        }
      };
      if (Platform.OS === "android") {
        void reconcileAndroidPlayPurchases().then(() => syncWallet(true)).catch(() => {});
      }
      const sub = AppState.addEventListener("change", (state) => {
        if (state === "active") onNativeActive();
      });
      return () => {
        clearInterval(interval);
        sub.remove();
      };
    }
  }, [user?.id]);

  // C4: definitive unauthorized callback with Firebase recovery attempt before logout
  useEffect(() => {
    setOnUnauthorized(async () => {
      const fbAuth = getFirebaseAuth();
      if (fbAuth?.currentUser) {
        try {
          console.info("[AuthContext] Backend session rejected, attempting silent Firebase recovery...");
          const idToken = await fbAuth.currentUser.getIdToken(true);
          const res = await api.firebaseAuth(idToken);
          await setTokens(res.token, res.refresh_token);
          setUser(res.user);
          if (res.user) await storage.set("nyaysetu_user_profile", res.user);
          return;
        } catch (fbErr) {
          console.warn("[AuthContext] Firebase re-authentication recovery failed", fbErr);
        }
      }
      setUser(null);
      await storage.remove("nyaysetu_user_profile");
    });
    return () => setOnUnauthorized(null);
  }, []);

  // Multi-tab synchronization (web): listen for storage events to sync login/logout
  useEffect(() => {
    if (Platform.OS !== "web" || typeof window === "undefined" || !window.addEventListener) return;
    const handleStorage = (e: StorageEvent) => {
      if (e.key === "nyaysetu_token" || e.key === "nyaysetu_refresh_token") {
        if (!e.newValue) {
          setUser(null);
          storage.remove("nyaysetu_user_profile").catch(() => {});
          catalogCache.clearCache();
        } else {
          refresh();
        }
      }
    };
    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, [refresh]);

  const signInOtp = async (mobile: string) => {
    setLoading(true);
    try {
      await api.sendOtp(mobile);
    } finally {
      setLoading(false);
    }
  };

  const verifyOtp = async (mobile: string, otp: string, referralCode?: string): Promise<AuthResult> => {
    setLoading(true);
    try {
      const res = await api.verifyOtp(mobile, otp, referralCode);
      return await applyAuthResponse(res);
    } finally {
      setLoading(false);
    }
  };

  const signInPassword = async (identifier: string, password: string, referralCode?: string): Promise<AuthResult> => {
    setLoading(true);
    try {
      const res = await api.login(identifier, password, referralCode);
      return await applyAuthResponse(res);
    } finally {
      setLoading(false);
    }
  };

  const registerAccount = async (data: { mobile: string; otp: string; password: string; name?: string; email?: string; referralCode?: string }): Promise<AuthResult> => {
    setLoading(true);
    try {
      const res = await api.register({
        mobile: data.mobile,
        otp: data.otp,
        password: data.password,
        name: data.name,
        email: data.email,
        referral_code: data.referralCode,
      });
      return await applyAuthResponse(res);
    } finally {
      setLoading(false);
    }
  };

  const completeGoogleCode = async (code: string, redirectUri: string, referralCode?: string): Promise<AuthResult> => {
    setLoading(true);
    try {
      const res = await api.googleExchange(code, redirectUri, referralCode);
      return await applyAuthResponse(res);
    } finally {
      setLoading(false);
    }
  };

  const firebaseExchange = async (idToken: string, referralCode?: string): Promise<AuthResult> => {
    setLoading(true);
    try {
      const res = await api.firebaseAuth(idToken, referralCode);
      return await applyAuthResponse(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    syncSkippedState(user?.id);
  }, [user?.id, syncSkippedState]);

  const clearLocalSession = async () => {
    invalidateApiCache();
    await setTokens(null, null);
    setUser(null);
    setProfileSkipped(false);
    setWelcomeBonus(null);
    setCachedWallet({ balance: 0, total_used: 0 });
    await storage.remove("nyaysetu_user_profile");
    await catalogCache.clearCache();
    // Clear the Firebase client session too (no-op when Firebase is not
    // configured). The NyaySetu JWT removal is authoritative either way.
    await firebaseSignOutClient();
  };

  const signOut = async () => {
    try {
      const refreshToken = await getRefreshToken();
      await api.logout(refreshToken || undefined);
    } catch (e) {
      console.warn("[AuthContext] Logout API call error (proceeding with local cleanup)", e);
    }
    await clearLocalSession();
  };

  const deleteAccount = async () => {
    await api.deleteAccount();
    await clearLocalSession();
  };

  return (
    <Ctx.Provider value={{ user, ready, loading, welcomeBonus, dismissWelcomeBonus, signInOtp, verifyOtp, signInPassword, registerAccount, completeGoogleCode, firebaseExchange, refresh, signOut, deleteAccount, setUser, profileSkipped, skipProfileCompletion }}>
      {children}
    </Ctx.Provider>
  );
}

export const useAuth = () => useContext(Ctx);
