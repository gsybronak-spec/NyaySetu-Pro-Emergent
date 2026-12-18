import { api } from "@/src/api/client";
import {
  loadRazorpayScript,
  preloadRazorpayScript,
  prepareRazorpayModal,
  RAZORPAY_BACKDROP_COLOR,
  RAZORPAY_LOGO_URL,
  RAZORPAY_THEME_COLOR,
} from "@/src/utils/razorpay";

export function isWebRazorpayEnabled(): boolean {
  return process.env.EXPO_PUBLIC_RAZORPAY_ENABLED === "1";
}

export function preloadWebRazorpay(): void {
  try {
    preloadRazorpayScript();
  } catch {
    // Non-blocking
  }
}

export async function buyPlanWithWebRazorpay(
  planId: string,
  user: any
): Promise<{ balance: number; transaction_id?: string }> {
  const [order] = await Promise.all([
    api.razorpayCreateOrder(planId),
    loadRazorpayScript(),
  ]);

  if (!order?.order_id) {
    throw new Error("Could not create payment order.");
  }

  const keyId = order.key_id || process.env.EXPO_PUBLIC_RAZORPAY_KEY_ID;
  if (!keyId) {
    throw new Error("Payment gateway is not configured on this build.");
  }

  prepareRazorpayModal();

  const Razorpay = (window as any).Razorpay;
  if (!Razorpay) {
    throw new Error("Razorpay checkout script failed to load. Refresh and try again.");
  }

  const amountValue = order.amount_paise || order.amount;
  const descText =
    order.plan?.name
      ? `${order.plan.name}${order.plan?.credits ? ` (${order.plan.credits} Credits)` : ""}`
      : `${order.plan_name || "Credit Pack"}${order.credits ? ` (${order.credits} Credits)` : ""}`;

  const result: {
    razorpay_payment_id: string;
    razorpay_order_id: string;
    razorpay_signature: string;
  } = await new Promise((resolve, reject) => {
    const rz = new Razorpay({
      key: keyId,
      amount: amountValue,
      currency: order.currency || "INR",
      order_id: order.order_id,
      name: "NyaySetu Pro",
      description: descText,
      image: RAZORPAY_LOGO_URL,
      prefill: {
        name: user?.name || user?.name_en || user?.advocate_name_en || "",
        email: user?.email || "",
        contact: user?.mobile ? `+91${String(user.mobile).slice(-10)}` : "",
      },
      theme: { color: RAZORPAY_THEME_COLOR, backdrop_color: RAZORPAY_BACKDROP_COLOR },
      modal: {
        backdropclose: false,
        escape: true,
        handleback: true,
        confirm_close: true,
        animation: true,
        ondismiss: () => reject(new Error("Payment cancelled")),
      },
      handler: (resp: any) => resolve(resp),
    });
    rz.on("payment.failed", (resp: any) => {
      reject(new Error(resp?.error?.description || resp?.error?.reason || "Payment failed"));
    });
    rz.open();
  });

  return api.razorpayVerify({
    plan_id: planId,
    order_id: result.razorpay_order_id || order.order_id,
    payment_id: result.razorpay_payment_id,
    signature: result.razorpay_signature,
  });
}

export async function runWebRazorpayOrderCheckout(params: {
  amountPaise: number;
  currency: string;
  receipt?: string;
  planId?: string;
  notes?: Record<string, string>;
  description: string;
  prefill?: { name?: string; email?: string; contact?: string };
  onCancel?: () => void;
}) {
  const [order] = await Promise.all([
    api.createOrder({
      amount: params.amountPaise,
      currency: params.currency,
      receipt: params.receipt,
      plan_id: params.planId,
      notes: params.notes,
    }),
    loadRazorpayScript(),
  ]);

  if (!order?.order_id) {
    throw new Error("Could not initiate payment order with server.");
  }
  const keyId = order.key_id || process.env.EXPO_PUBLIC_RAZORPAY_KEY_ID;
  if (!keyId) {
    throw new Error(
      "Razorpay Key ID is not configured. Please set EXPO_PUBLIC_RAZORPAY_KEY_ID or provide key_id in order response."
    );
  }
  prepareRazorpayModal();

  const Razorpay = (window as any).Razorpay;
  if (!Razorpay) {
    throw new Error("Razorpay checkout script failed to initialize");
  }

  const paymentResult: {
    razorpay_payment_id: string;
    razorpay_order_id: string;
    razorpay_signature: string;
  } = await new Promise((resolve, reject) => {
    const rz = new Razorpay({
      key: keyId,
      amount: order.amount || params.amountPaise,
      currency: order.currency || params.currency,
      order_id: order.order_id,
      name: "NyaySetu Pro",
      description: params.description,
      image: RAZORPAY_LOGO_URL,
      prefill: {
        name: params.prefill?.name || "",
        email: params.prefill?.email || "",
        contact: params.prefill?.contact || "",
      },
      theme: {
        color: RAZORPAY_THEME_COLOR,
        backdrop_color: RAZORPAY_BACKDROP_COLOR,
      },
      modal: {
        backdropclose: false,
        escape: true,
        handleback: true,
        confirm_close: true,
        animation: true,
        ondismiss: () => {
          params.onCancel?.();
          reject(new Error("Payment cancelled by user"));
        },
      },
      handler: (response: any) => resolve(response),
    });
    rz.on("payment.failed", (response: any) => {
      const reason =
        response?.error?.description ||
        response?.error?.reason ||
        "Payment transaction failed";
      reject(new Error(reason));
    });
    rz.open();
  });

  const verified = await api.verifyPayment({
    razorpay_order_id: paymentResult.razorpay_order_id || order.order_id,
    razorpay_payment_id: paymentResult.razorpay_payment_id,
    razorpay_signature: paymentResult.razorpay_signature,
    plan_id: params.planId,
  });

  return { paymentResult, order, verified };
}
