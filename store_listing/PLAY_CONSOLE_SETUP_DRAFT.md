# NyaySetu Pro — Google Play Console App Setup Draft (Do Not Auto-Submit)

> **Important:** Payment work (Razorpay vs Google Play Billing) is **ON HOLD**. No Play Console policy declarations or releases have been modified or submitted. Use this draft after reviewing the unresolved approvals below.

---

## 1. Set Privacy Policy
- **Privacy Policy URL:** `https://www.nyaysetupro.in/legal/privacy` *(Verified HTTP `200`)*
- **Terms & Conditions URL:** `https://www.nyaysetupro.in/legal/terms` *(Verified HTTP `200`)*
- **Codebase Alignment Status (`frontend/src/data/legalDocs.ts`):**
  - Updated **December 12, 2026** (bilingual EN + GU, 15 Privacy sections).
  - Updated Section 8 to accurately reflect that `GET /api/clients/lookup` searches strictly within the signed-in user's own saved cases/own mobile, and routine OTP/password-reset logs mask phone numbers and email addresses.
  - Updated `backend/server.py` deletion logic (`_delete_collection_by_user`, `_anonymize_coupon_claims`) to paginate in 500-document batches instead of stopping at 500/50 docs.
  - Corrected unsupported About/User Guide claims (`Bank-Grade`, `21 Authoritative`, `Version 2.5`, `Court-Compliant`, `કોર્ટ-માન્ય`).

## 2. App Access / Sign-in Details
- **Access Status:** *"All or some functionality in my app is restricted"* (login required for Home, Cases, Templates, Vault, Wallet).
- **Recommended Reviewer Setup (Requires Owner Action Before Submission):**
  - Provide **1 dedicated Email + Password demo account** created in production Firebase/backend with `profile_completed: true` and credit balance (`>= 10`) so the reviewer enters Home directly **without requiring an SMS OTP**.
  - Recommended reviewer instructions text:
    > Use the provided Email and Password on the default Password Login screen to sign in directly without SMS OTP. Phone OTP and Google Sign-In are optional alternative methods. Previewing documents and saving drafts are free; sample credits are preloaded on this demo account so PDF/Word export and Document Vault can be tested end-to-end.
  - *(Optional)* Add a Firebase Console **Test Phone Number + verification code** if you also want Phone OTP flows tested by reviewers.

## 3. Ads
- **Recommended Answer:** **"No, my app does not contain ads."**
- **Evidence:** Zero AdMob/ad SDKs in `frontend/package.json` or `backend/requirements.txt`; zero `AD_ID` / `ACCESS_AD_ID` permissions in `frontend/app.json`.

## 4. Content Rating (IARC)
- **Category:** `Utility, Productivity, Communication, or Other`
- **Recommended Questionnaire Answers:**
  - Violence / Sexual Content / Profanity / Controlled Substances / Gambling / Horror / Crude Humor: **No**
  - User-generated public feeds / Chat / Location sharing: **No**
  - Digital Purchases (In-app purchases): **Yes** (credit packs ₹9–₹999)
  - Contact Email: `nyaysetupro@gmail.com`

## 5. Target Audience & Content
- **Target Age Group:** **`18 and over`** ONLY.
- **Appeal to Children:** **No**.
- **Evidence:** Privacy Policy Section 12 & Terms Section 3 restrict use to adult advocates, legal professionals, and law students (`18+`).

## 6. Data Safety
- **Does your app collect or share any of the required user data types?** **Yes (Collects user data)**
- **Is all of the user data collected by your app encrypted in transit?** **Yes** (`HTTPS/TLS` across client, Vercel API, Firebase, Razorpay, Twilio).
- **Can users request that their data be deleted?**
  - **In-app deletion:** **Yes** (`Profile → Delete Account`, `/delete-account`, `DELETE /api/profile/me`).
  - **Web Account Deletion URL:** `https://www.nyaysetupro.in/delete-account` *(Verified HTTP `200`)*.
  - **Partial Retention Disclosure:** Account profile (`users`), Firebase Auth account, `cases`, `drafts`, `applications`, `notifications`, `feedbacks`, `user_sessions`, `wallets`, and `otps` are deleted immediately and `coupon_claims` are anonymized; one-way SHA-256 anti-abuse hashes (`deleted_account_markers`), `payment_orders`, `transactions`, `referrals`, and pre-existing `audit_logs` are retained for fraud prevention and statutory/tax accounting.
- **Collected Data Types:**
  - **Personal info:** Name, Email address, Phone number, Address (`office_address`, `permanent_address`, `state`, `district`, client address/district), Other personal info (`user_type`, Bar Council No., optional gender/DOB) — *App functionality, Account management, Fraud prevention*.
  - **Financial info:** Purchase history (`payment_orders`, `transactions` — Razorpay Order/Payment IDs, plan, INR amount, credit ledger). *(Zero card/bank/UPI credentials collected by NyaySetu Pro; verify Razorpay Checkout Android AAR `1.6.41` SDK Data Safety doc separately before declaring SDK-level data).*
  - **App activity / Other user-generated content:** Case records, saved drafts, Vault metadata/form inputs, private user feedback submissions (`feedbacks`), notifications — *App functionality & Support*.
  - **App/technical metadata:** Session `ip_address` and HTTP `user_agent` in `user_sessions`, internal account/order IDs — *Security, Account management, Fraud prevention*.
  - **Explicitly NOT collected:** Precise/approximate location, Photos/Videos/Files/Audio uploads, Contacts, Health/Fitness, Advertising ID.

## 7. Government Apps
- **Recommended Answer:** **No** (NyaySetu Pro is an independent software productivity utility; zero eCourts/judiciary API integration, zero official affiliation).

## 8. Financial Features
- **Play Console Financial Features Questionnaire:** **"My app doesn't provide any financial features"** (no banking, loans, crypto/NFT, P2P transfers, remittance, investments, insurance, or cash-out).
- **CRITICAL BLOCKER (ON HOLD PER INSTRUCTION):** The Android build currently integrates `react-native-razorpay` (`com.razorpay:checkout:1.6.41`) to sell in-app digital template credits (`₹9`, `₹299`, `₹499`, `₹999`) without Google Play Billing. Before submitting Closed Testing/Production to Google Play Review, resolve Google Play Payments Policy compliance (either Google Play Billing or India User Choice / Alternative Billing enrollment).

## 9. Health
- **Recommended Answer:** **"My app doesn't have any health features."**

## 10. App Category & Contact Details
- **App or Game:** App
- **Category:** `Productivity` *(Alternative: `Business`)*
- **Email:** `nyaysetupro@gmail.com`
- **Website:** `https://www.nyaysetupro.in`
- **Phone Number:** *(Unresolved — optional or provide owner's real phone number)*

## 11. Store Listing & Graphic Assets (Ready in `store_listing/`)
- **Copy File:** `store_listing/STORE_LISTING_COPY.md` (`Short Description`: 63/80 chars; factual `Full Description` <= 4000 chars)
- **App Icon (`512 × 512` PNG):** `store_listing/icon_512x512.png`
- **Feature Graphic (`1024 × 500` PNG):** `store_listing/feature_graphic_1024x500.png`
- **Genuine App Screenshots (`1080 × 1920`, `9:16` PNG):**
  1. `store_listing/screenshots/01_home_dashboard.png`
  2. `store_listing/screenshots/02_court_applications.png`
  3. `store_listing/screenshots/03_case_management.png`
  4. `store_listing/screenshots/04_drafting_gujarati.png`
  5. `store_listing/screenshots/05_document_preview.png`
  6. `store_listing/screenshots/06_document_export.png`
  7. `store_listing/screenshots/07_drafting_english.png`
  8. `store_listing/screenshots/08_document_vault.png`
