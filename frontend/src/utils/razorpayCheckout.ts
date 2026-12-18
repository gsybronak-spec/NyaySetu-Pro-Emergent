// Native (Android/iOS) stub for web Razorpay helpers.
// Android builds use Google Play Billing exclusively and never load Razorpay SDKs or URLs.

export function isWebRazorpayEnabled(): boolean {
  return false;
}

export function preloadWebRazorpay(): void {
  // No-op on native platforms
}

export async function buyPlanWithWebRazorpay(
  _planId: string,
  _user: any
): Promise<{ balance: number; transaction_id?: string }> {
  throw new Error("Web Razorpay checkout is unavailable on mobile. Please use Google Play Billing.");
}

export async function runWebRazorpayOrderCheckout(_params: any): Promise<{
  paymentResult: {
    razorpay_payment_id: string;
    razorpay_order_id: string;
    razorpay_signature: string;
  };
  order: any;
  verified: any;
}> {
  throw new Error("Web Razorpay checkout is unavailable on mobile.");
}
