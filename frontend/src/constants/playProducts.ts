// Authoritative Google Play SKU configuration and display helpers for Android credit packs.
// Note: Website continues using Razorpay INR pricing (₹9, ₹299, ₹499, ₹999).
// Android uses Google Play Billing exclusively; ₹9 (`single`) remains disabled on Android
// until Play Console India INR pricing eligibility (>= ₹10 floor) is confirmed.

export const GOOGLE_PLAY_PACKAGE_NAME = "com.emergent.nyaysetupro.l2myp0";

export interface PlayProductMeta {
  planId: string;
  productId: string;
  credits: number;
  enabledOnAndroid: boolean;
  unavailableReasonEn?: string;
  unavailableReasonGu?: string;
}

export interface PlayStoreProductLike {
  id: string;
  displayPrice?: string | null;
  price?: number | null;
  currency?: string | null;
  title?: string | null;
  description?: string | null;
}

export const GOOGLE_PLAY_PRODUCTS: Record<string, PlayProductMeta> = {
  single: {
    planId: "single",
    productId: "nyaysetu_credits_9",
    credits: 1,
    enabledOnAndroid: false,
    unavailableReasonEn:
      "₹9 Single Pack is unavailable on Android until Google Play pricing is confirmed.",
    unavailableReasonGu:
      "Google Play પ્રાઇસ કન્ફર્મ થાય ત્યાં સુધી Android પર ₹9 સિંગલ પેક ઉપલબ્ધ નથી.",
  },
  plan_299: {
    planId: "plan_299",
    productId: "nyaysetu_credits_299",
    credits: 51,
    enabledOnAndroid: true,
  },
  plan_499: {
    planId: "plan_499",
    productId: "nyaysetu_credits_499",
    credits: 251,
    enabledOnAndroid: true,
  },
  plan_999: {
    planId: "plan_999",
    productId: "nyaysetu_credits_999",
    credits: 1111,
    enabledOnAndroid: true,
  },
};

export const GOOGLE_PLAY_SKU_TO_PLAN: Record<string, PlayProductMeta> = Object.fromEntries(
  Object.values(GOOGLE_PLAY_PRODUCTS).map((m) => [m.productId, m])
);

export function getPlaySkuForPlan(planId: string): PlayProductMeta | null {
  return GOOGLE_PLAY_PRODUCTS[planId] || null;
}

export function getPlanIdForPlaySku(productId: string): string | null {
  return GOOGLE_PLAY_SKU_TO_PLAN[productId]?.planId || null;
}

export function getEnabledAndroidSkus(): string[] {
  return Object.values(GOOGLE_PLAY_PRODUCTS)
    .filter((m) => m.enabledOnAndroid)
    .map((m) => m.productId);
}

export interface AndroidPlanDisplayState {
  productId: string | null;
  enabled: boolean;
  priceLabel: string;
  statusText: string | null;
  isSingleDisabled: boolean;
}

export function resolveAndroidPlanDisplay(
  plan: { id: string; credits?: number },
  storeProducts: Record<string, PlayStoreProductLike>,
  loadingProducts: boolean,
  storeError: string | null,
  appLang: "en" | "gu" | string
): AndroidPlanDisplayState {
  const isGu = appLang === "gu";
  const meta = getPlaySkuForPlan(plan.id);
  if (!meta) {
    return {
      productId: null,
      enabled: false,
      priceLabel: isGu ? "હાલ ઉપલબ્ધ નથી" : "Unavailable",
      statusText: isGu
        ? "આ પેક Android Google Play પર ઉપલબ્ધ નથી."
        : "This pack is not available on Android Google Play.",
      isSingleDisabled: false,
    };
  }
  if (!meta.enabledOnAndroid) {
    return {
      productId: meta.productId,
      enabled: false,
      priceLabel: isGu ? "હાલ ઉપલબ્ધ નથી" : "Unavailable",
      statusText: isGu
        ? meta.unavailableReasonGu || "Android પર હાલ ઉપલબ્ધ નથી."
        : meta.unavailableReasonEn || "Unavailable on Android until confirmed.",
      isSingleDisabled: true,
    };
  }

  const product = storeProducts?.[meta.productId];
  if (product && typeof product.displayPrice === "string" && product.displayPrice.trim()) {
    return {
      productId: meta.productId,
      enabled: true,
      priceLabel: product.displayPrice.trim(),
      statusText: null,
      isSingleDisabled: false,
    };
  }

  if (loadingProducts) {
    return {
      productId: meta.productId,
      enabled: false,
      priceLabel: "...",
      statusText: isGu
        ? "Google Play Store પ્રાઇસ લોડ થઈ રહી છે..."
        : "Loading price from Google Play...",
      isSingleDisabled: false,
    };
  }

  return {
    productId: meta.productId,
    enabled: false,
    priceLabel: isGu ? "હાલ ઉપલબ્ધ નથી" : "Unavailable",
    statusText:
      storeError ||
      (isGu
        ? "Google Play Store પરથી પ્રોડક્ટ ઉપલબ્ધ નથી. કૃપા કરીને Play Store એપ અપડેટ કરો અથવા થોડી વાર પછી પ્રયાસ કરો."
        : "Product unavailable from Google Play Store. Please ensure Play Store is active and retry."),
    isSingleDisabled: false,
  };
}

export function isPlayPurchasePending(purchase: { purchaseState?: string | null } | null | undefined): boolean {
  return String(purchase?.purchaseState || "").toLowerCase() === "pending";
}

export function isPlayPurchasePurchased(purchase: { purchaseState?: string | null } | null | undefined): boolean {
  return String(purchase?.purchaseState || "").toLowerCase() === "purchased";
}

export function isPlayCancelledError(err: any): boolean {
  const code = String(err?.code || "").toLowerCase();
  if (code === "user-cancelled" || code === "e_user_cancelled" || code === "usercancelled") {
    return true;
  }
  const msg = String(err?.message || "").toLowerCase();
  return msg.includes("user cancelled") || msg.includes("user canceled");
}

export function extractPlayErrorMessage(err: any, appLang: "en" | "gu" | string): string {
  const isGu = appLang === "gu";
  if (isPlayCancelledError(err)) {
    return isGu ? "પેમેન્ટ રદ કરવામાં આવ્યું છે." : "Purchase cancelled.";
  }
  const code = String(err?.code || "").toLowerCase();
  if (code === "network-error" || code === "service-disconnected" || code === "service-timeout") {
    return isGu
      ? "Google Play Store સાથે કનેક્શન થઈ શક્યું નથી. ઇન્ટરનેટ તપાસો અને ફરી પ્રયાસ કરો."
      : "Unable to reach Google Play Store. Check your connection and try again.";
  }
  if (code === "item-unavailable" || code === "sku-not-found" || code === "billing-unavailable") {
    return isGu
      ? "Google Play Billing હાલમાં ઉપલબ્ધ નથી અથવા આ પ્રોડક્ટ Play Store માં સક્રિય નથી."
      : "Google Play Billing is currently unavailable for this item on this device.";
  }
  const raw = String(err?.message || "").trim();
  return raw || (isGu ? "Google Play ખરીદી પૂર્ણ થઈ શકી નથી." : "Google Play purchase could not be completed.");
}

// Pure JS/TS RFC-4634 SHA-256 hex digest (deterministic across Node, Web, and Hermes without native crypto deps).
const SHA256_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

function utf8ToBytes(str: string): number[] {
  const bytes: number[] = [];
  for (let i = 0; i < str.length; i++) {
    let code = str.charCodeAt(i);
    if (code < 0x80) {
      bytes.push(code);
    } else if (code < 0x800) {
      bytes.push(0xc0 | (code >> 6), 0x80 | (code & 0x3f));
    } else if (code >= 0xd800 && code <= 0xdbff && i + 1 < str.length) {
      const next = str.charCodeAt(++i);
      code = 0x10000 + (((code & 0x3ff) << 10) | (next & 0x3ff));
      bytes.push(0xf0 | (code >> 18), 0x80 | ((code >> 12) & 0x3f), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f));
    } else {
      bytes.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f));
    }
  }
  return bytes;
}

export function sha256Hex(input: string): string {
  const msg = utf8ToBytes(input);
  const bitLen = msg.length * 8;
  msg.push(0x80);
  while ((msg.length % 64) !== 56) msg.push(0);
  const hi = Math.floor(bitLen / 0x100000000);
  const lo = bitLen >>> 0;
  msg.push((hi >>> 24) & 0xff, (hi >>> 16) & 0xff, (hi >>> 8) & 0xff, hi & 0xff);
  msg.push((lo >>> 24) & 0xff, (lo >>> 16) & 0xff, (lo >>> 8) & 0xff, lo & 0xff);

  const H = new Uint32Array([
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ]);
  const W = new Uint32Array(64);
  const rotr = (x: number, n: number) => (x >>> n) | (x << (32 - n));

  for (let offset = 0; offset < msg.length; offset += 64) {
    for (let i = 0; i < 16; i++) {
      const j = offset + i * 4;
      W[i] = ((msg[j] << 24) | (msg[j + 1] << 16) | (msg[j + 2] << 8) | msg[j + 3]) >>> 0;
    }
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(W[i - 15], 7) ^ rotr(W[i - 15], 18) ^ (W[i - 15] >>> 3);
      const s1 = rotr(W[i - 2], 17) ^ rotr(W[i - 2], 19) ^ (W[i - 2] >>> 10);
      W[i] = (W[i - 16] + s0 + W[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const temp1 = (h + S1 + ch + SHA256_K[i] + W[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (S0 + maj) >>> 0;
      h = g; g = f; f = e; e = (d + temp1) >>> 0;
      d = c; c = b; b = a; a = (temp1 + temp2) >>> 0;
    }
    H[0] = (H[0] + a) >>> 0; H[1] = (H[1] + b) >>> 0;
    H[2] = (H[2] + c) >>> 0; H[3] = (H[3] + d) >>> 0;
    H[4] = (H[4] + e) >>> 0; H[5] = (H[5] + f) >>> 0;
    H[6] = (H[6] + g) >>> 0; H[7] = (H[7] + h) >>> 0;
  }

  let out = "";
  for (let i = 0; i < 8; i++) out += H[i].toString(16).padStart(8, "0");
  return out;
}

export function getObfuscatedAccountId(userId?: string | null): string | undefined {
  const clean = String(userId || "").trim();
  if (!clean) return undefined;
  return sha256Hex(clean);
}
