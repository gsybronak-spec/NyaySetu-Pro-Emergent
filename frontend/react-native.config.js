// Exclude react-native-razorpay from Android native autolinking:
// Android builds are strictly consumption-only (no in-app purchases or payment SDKs).
// Website (nyaysetupro.in) continues using Razorpay Standard Checkout via checkout.razorpay.com.
module.exports = {
  dependencies: {
    "react-native-razorpay": {
      platforms: {
        android: null,
      },
    },
  },
};
