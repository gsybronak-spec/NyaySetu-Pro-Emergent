import assert from "assert";
import fs from "fs";
import path from "path";

const FRONTEND = path.resolve(__dirname, "..");

function read(relPath: string): string {
  return fs.readFileSync(path.join(FRONTEND, relPath), "utf8");
}

export function runSignupBonusFrontendTests() {
  console.log("=== EXECUTING SIGNUP BONUS (50 FREE CREDITS) FRONTEND TESTS ===");

  const authCtx = read("src/context/AuthContext.tsx");
  assert.ok(authCtx.includes("applyAuthResponse"), "AuthContext must centralize auth payload handling");
  assert.ok(authCtx.includes("welcomeBonus"), "AuthContext must expose welcomeBonus state");
  assert.ok(authCtx.includes("dismissWelcomeBonus"), "AuthContext must expose dismissWelcomeBonus action");
  assert.ok(authCtx.includes("setCachedWallet"), "AuthContext must sync cached wallet immediately on auth");
  assert.ok(
    authCtx.includes("Welcome to NyaySetu Pro! You have received 50 FREE Credits."),
    "AuthContext must include exact welcome bonus message"
  );
  assert.ok(
    authCtx.includes("res.is_new && res.signup_bonus_awarded"),
    "Welcome bonus must only trigger on new user signup awards"
  );
  assert.ok(
    authCtx.includes("} else if (res.user?.id && !res.is_new) {"),
    "Existing user logins must clear welcome bonus state instead of showing it again"
  );
  for (const method of ["verifyOtp", "signInPassword", "registerAccount", "completeGoogleCode", "firebaseExchange"]) {
    const start = authCtx.indexOf(`const ${method}`);
    assert.ok(start !== -1, `Missing ${method} in AuthContext`);
    const slice = authCtx.slice(start, start + 500);
    assert.ok(
      slice.includes("applyAuthResponse"),
      `${method} must delegate response handling to applyAuthResponse`
    );
  }

  const profileForm = read("src/components/ProfileForm.tsx");
  assert.ok(profileForm.includes("onboarding-welcome-bonus"), "ProfileForm onboarding must show welcome bonus card");
  assert.ok(profileForm.includes("welcomeBonus.message"), "ProfileForm must display welcomeBonus.message");
  assert.ok(
    profileForm.includes("user?.wallet_balance ?? welcomeBonus.credits"),
    "ProfileForm must display immediate updated balance"
  );

  const home = read("app/(tabs)/home.tsx");
  assert.ok(home.includes("renderWelcomeBonusBanner"), "Home screen must render welcome bonus banner");
  assert.ok(home.includes("home-welcome-bonus"), "Home banner testID missing");
  assert.ok(home.includes("dismiss-welcome-bonus"), "Home banner dismiss action missing");
  assert.ok(home.includes("user?.wallet_balance"), "Home must sync wallet immediately when user.wallet_balance updates");

  const congrats = read("app/(auth)/congrats.tsx");
  assert.ok(congrats.includes("50 FREE"), "Congrats screen must show 50 FREE credits");
  assert.ok(congrats.includes('value="50"'), "Congrats screen stat must show 50");
  assert.ok(
    congrats.includes("Welcome to NyaySetu Pro! You have received 50 FREE Credits."),
    "Congrats screen must contain welcome bonus message"
  );
  assert.ok(!congrats.includes("5 FREE"), "Congrats screen must not hardcode legacy 5 FREE credits");

  const txns = read("app/transactions.tsx");
  assert.ok(txns.includes('item.type === "signup_bonus"'), "Transactions UI must support signup_bonus icon/type");
  assert.ok(txns.includes("item.description || item.plan_name"), "Transactions UI must display item.description");

  console.log("ALL 50-CREDIT SIGNUP BONUS FRONTEND TESTS PASSED.");
}
