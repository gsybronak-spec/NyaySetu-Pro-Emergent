export interface CatalogPlan {
  id: string;
  name: string;
  price: number;
  credits: number;
  popular: boolean;
  per_template: number;
  description?: string;
  active?: boolean;
}

/**
 * Standard NyaySetu Pro Catalog Plans (matches backend seed data).
 * Used for instantaneous rendering so users never encounter a 2-second blank screen on navigation.
 */
export const DEFAULT_PLANS: CatalogPlan[] = [
  {
    id: "single",
    name: "Pay Per Template",
    price: 9,
    credits: 1,
    popular: false,
    per_template: 9.0,
    description: "One-time payment for single template generation",
    active: true,
  },
  {
    id: "plan_299",
    name: "Starter Pack",
    price: 299,
    credits: 51,
    popular: false,
    per_template: 5.86,
    description: "51 template credits — valid until consumed",
    active: true,
  },
  {
    id: "plan_499",
    name: "Professional Pack",
    price: 499,
    credits: 251,
    popular: true,
    per_template: 1.99,
    description: "251 template credits — most popular among advocates",
    active: true,
  },
];

export const REMOVED_PLAN_IDS = new Set(["plan_999"]);

export const CREDIT_PURCHASE_INFO_TITLE = {
  en: "Credit Purchase Information",
  gu: "ક્રેડિટ ખરીદીની માહિતી",
} as const;

export const CREDIT_PURCHASE_INFO_MESSAGE = {
  en: "To purchase credits, visit our website at nyaysetupro.in. Log in using your existing account ID and password, purchase credits on the website, and then use those credits in the Nyaay Setu Pro app by logging in with the same account.",
  gu: "ક્રેડિટ ખરીદવા માટે અમારી વેબસાઇટ nyaysetupro.in ની મુલાકાત લો. તમારા હાલના ID અને Password વડે Login કરો અને વેબસાઇટ પર ક્રેડિટ ખરીદો. ત્યારબાદ એ જ એકાઉન્ટથી Nyaay Setu Pro એપમાં Login કરીને તમારા ક્રેડિટનો ઉપયોગ કરી શકો છો.",
} as const;

export function filterAllowedPlans<T extends { id?: string; active?: boolean }>(plans: T[]): T[] {
  return (Array.isArray(plans) ? plans : []).filter(
    (p) => p && !REMOVED_PLAN_IDS.has(String(p.id || ""))
  );
}

let inMemoryPlans: CatalogPlan[] = DEFAULT_PLANS;
let inMemoryWallet: { balance: number; total_used: number } | null = null;

export function getCachedPlans(): CatalogPlan[] {
  return inMemoryPlans;
}

export function setCachedPlans(plans: CatalogPlan[]): void {
  const clean = filterAllowedPlans(plans);
  if (clean.length > 0) {
    inMemoryPlans = clean;
  }
}

export function getCachedWallet(): { balance: number; total_used: number } | null {
  return inMemoryWallet;
}

export function setCachedWallet(w: { balance: number; total_used: number }): void {
  if (w && typeof w === "object") {
    inMemoryWallet = w;
  }
}
