// Native (Android/iOS) stub for web Razorpay helpers.
// Mobile builds are strictly consumption-only and never load payment SDKs or checkout URLs.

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
  throw new Error("In-app credit purchases are not available in the mobile app.");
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
  throw new Error("In-app credit purchases are not available in the mobile app.");
}
