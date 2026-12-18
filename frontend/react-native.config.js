// Exclude react-native-razorpay from Android native autolinking:
// Android builds use Google Play Billing (expo-iap) exclusively for digital credit purchases.
// Web continues using Razorpay Standard Checkout via checkout.razorpay.com.
module.exports = {
  dependencies: {
    "react-native-razorpay": {
      platforms: {
        android: null,
      },
    },
  },
};
