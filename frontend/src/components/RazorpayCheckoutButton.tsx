import React, { useEffect, useState } from "react";
import { Platform, ActivityIndicator, Alert, Pressable, StyleProp, StyleSheet, Text, TextStyle, ViewStyle } from "react-native";
import { preloadWebRazorpay, runWebRazorpayOrderCheckout } from "@/src/utils/razorpayCheckout";

const RAZORPAY_BTN_COLOR = "#B8862D";

export interface RazorpayCheckoutButtonProps {
  /** Amount in paise (e.g. 50000 for ₹500) or specify amountInRupees */
  amount?: number;
  /** Amount in rupees (e.g. 500 for ₹500) */
  amountInRupees?: number;
  currency?: string;
  receipt?: string;
  planId?: string;
  notes?: Record<string, string>;
  title?: string;
  description?: string;
  prefill?: {
    name?: string;
    email?: string;
    contact?: string;
  };
  style?: StyleProp<ViewStyle>;
  textStyle?: StyleProp<TextStyle>;
  disabled?: boolean;
  testID?: string;
  onSuccess?: (data: {
    razorpay_payment_id: string;
    razorpay_order_id: string;
    razorpay_signature: string;
    result: any;
  }) => void;
  onError?: (error: Error) => void;
  onCancel?: () => void;
}

export const RazorpayCheckoutButton: React.FC<RazorpayCheckoutButtonProps> = ({
  amount,
  amountInRupees,
  currency = "INR",
  receipt,
  planId,
  notes,
  title = "Pay with Razorpay",
  description = "Legal Services",
  prefill,
  style,
  textStyle,
  disabled = false,
  testID = "razorpay-checkout-button",
  onSuccess,
  onError,
  onCancel,
}) => {
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (Platform.OS === "web") {
      preloadWebRazorpay();
    }
  }, []);

  const calculateAmountPaise = (): number => {
    if (amount !== undefined && amount > 0) return Math.round(amount);
    if (amountInRupees !== undefined && amountInRupees > 0) return Math.round(amountInRupees * 100);
    return 50000;
  };

  if (Platform.OS !== "web") {
    return null;
  }

  const handleCheckout = async () => {
    if (loading || disabled || Platform.OS !== "web") return;
    setLoading(true);

    try {
      const amountPaise = calculateAmountPaise();
      if (amountPaise < 100) {
        throw new Error("Minimum payment amount is 100 paise (1 INR).");
      }

      const { paymentResult, verified: verifyRes } = await runWebRazorpayOrderCheckout({
        amountPaise,
        currency,
        receipt,
        planId,
        notes,
        description,
        prefill,
        onCancel,
      });

      if (verifyRes?.success) {
        const successMsg = "Payment verified successfully!";
        if (Platform.OS === "web" && typeof window !== "undefined") {
          window.alert(successMsg);
        } else {
          Alert.alert("Success", successMsg);
        }
        onSuccess?.({
          ...paymentResult,
          result: verifyRes,
        });
      } else {
        throw new Error(verifyRes?.message || "Payment verification failed");
      }
    } catch (err: any) {
      if (err.message !== "Payment cancelled by user") {
        const errMsg = err?.message || "Payment failed. Please try again.";
        if (Platform.OS === "web" && typeof window !== "undefined") {
          window.alert(errMsg);
        } else {
          Alert.alert("Payment Error", errMsg);
        }
        onError?.(err);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Pressable
      testID={testID}
      onPress={handleCheckout}
      disabled={disabled || loading}
      style={[styles.button, style, (disabled || loading) && styles.disabled]}
    >
      {loading ? (
        <ActivityIndicator color="#FFFFFF" size="small" />
      ) : (
        <Text style={[styles.buttonText, textStyle]}>{title}</Text>
      )}
    </Pressable>
  );
};

const styles = StyleSheet.create({
  button: {
    backgroundColor: RAZORPAY_BTN_COLOR,
    paddingVertical: 12,
    paddingHorizontal: 24,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
  },
  buttonText: {
    color: "#FFFFFF",
    fontWeight: "700",
    fontSize: 15,
  },
  disabled: {
    opacity: 0.6,
  },
});
