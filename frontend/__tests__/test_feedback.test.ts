import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

export function runFeedbackFrontendTests() {
  const root = path.resolve(__dirname, "..");
  const profileSrc = fs.readFileSync(path.join(root, "app/(tabs)/profile.tsx"), "utf8");
  const clientSrc = fs.readFileSync(path.join(root, "src/api/client.ts"), "utf8");
  const feedbackSrc = fs.readFileSync(path.join(root, "app/feedback.tsx"), "utf8");
  const notifSrc = fs.readFileSync(path.join(root, "src/components/NotificationCenter.tsx"), "utf8");

  // 1. Profile includes navigation row to Feedback in EN & GU
  assert.ok(
    profileSrc.includes('"/feedback"') && profileSrc.includes("Feedback & Suggestions") && profileSrc.includes("ફીડબેક અને સૂચનો"),
    "Profile must provide bilingual Feedback & Suggestions entry linking to /feedback"
  );

  // 2. Frontend API client exposes private submission & personal list only
  assert.ok(
    clientSrc.includes("submitFeedback") &&
      clientSrc.includes('"/feedback"') &&
      clientSrc.includes("myFeedbacks") &&
      clientSrc.includes('"/feedback/me"'),
    "API client must expose submitFeedback and myFeedbacks"
  );
  assert.ok(
    !clientSrc.includes('"/feedback/all"') && !clientSrc.includes('"/feedbacks"'),
    "Client must never expose public cross-user feedback feeds"
  );

  // 3. Feedback screen contains privacy notice, required controls, and clean bilingual UI
  assert.ok(
    feedbackSrc.includes('testID="feedback-message-input"') &&
      feedbackSrc.includes('testID="feedback-submit-btn"') &&
      feedbackSrc.includes('testID="feedback-success-banner"'),
    "Feedback screen must expose message input, submit button, and confirmation banner"
  );
  assert.ok(
    feedbackSrc.includes("Admin") || feedbackSrc.includes("એડમિન"),
    "Feedback screen must clearly communicate admin-only visibility and notification replies"
  );
  const mixedSlashRegex = /([A-Za-z][A-Za-z0-9\s]*\s+\/\s+[^\n]*[\u0A80-\u0AFF])|([\u0A80-\u0AFF][^\n]*\s+\/\s+[A-Za-z])/;
  assert.equal(
    mixedSlashRegex.test(feedbackSrc),
    false,
    "Feedback screen must keep English and Gujarati text separated inside ui(...)"
  );

  // 4. NotificationCenter recognizes admin feedback replies and navigates to /feedback
  assert.ok(
    notifSrc.includes('n.type === "feedback_reply"') &&
      notifSrc.includes('router.push(n.link') &&
      notifSrc.includes("chatbubble-ellipses-outline"),
    "NotificationCenter must render feedback_reply items and support tapping through to /feedback"
  );

  console.log("test_feedback.test.ts: ALL 4 TESTS PASSED");
}
