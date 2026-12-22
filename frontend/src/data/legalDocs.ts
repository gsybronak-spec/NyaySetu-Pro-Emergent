export const OFFICIAL_SUPPORT_EMAIL = "nyaysetupro@gmail.com";
export const OFFICIAL_SITE_URL = "https://nyaysetupro.in";
export const LEGAL_LAST_UPDATED_EN = "December 12, 2026";
export const LEGAL_LAST_UPDATED_GU = "૧૨ ડિસેમ્બર, ૨૦૨૬";

export type LegalDocKey = "privacy" | "terms" | "refund";

export interface LegalActionLink {
  label: string;
  type: "route" | "email";
  target: string;
}

export interface LegalSubsection {
  title: string;
  paragraphs?: string[];
  bullets?: string[];
}

export interface LegalSection {
  id: string;
  heading: string;
  paragraphs?: string[];
  bullets?: string[];
  subsections?: LegalSubsection[];
  actions?: LegalActionLink[];
}

export interface LegalDocumentLocalized {
  title: string;
  shortTitle: string;
  subtitle: string;
  jurisdictionBadge: string;
  tocTitle: string;
  sections: LegalSection[];
}

export interface LegalDocumentBundle {
  key: LegalDocKey;
  en: LegalDocumentLocalized;
  gu: LegalDocumentLocalized;
}

export const LEGAL_DOCS: Record<LegalDocKey, LegalDocumentBundle> = {
  privacy: {
    key: "privacy",
    en: {
      title: "Privacy Policy",
      shortTitle: "Privacy Policy",
      subtitle:
        "How NyaySetu Pro collects, processes, stores, protects, and deletes your account, case, and legal drafting information.",
      jurisdictionBadge: "India (DPDP & IT Rules Aligned)",
      tocTitle: "Contents",
      sections: [
        {
          id: "intro",
          heading: "1. Introduction and Scope",
          paragraphs: [
            "Welcome to NyaySetu Pro (accessible via https://nyaysetupro.in and the NyaySetu Pro mobile application). NyaySetu Pro is a legal drafting and practice-productivity software platform built for practicing advocates, legal professionals, and law students in India.",
            "This Privacy Policy explains how personal data, professional profile details, case records, and document drafting inputs are handled when you register, sign in, manage cases, draft or download applications, purchase credits, or contact support.",
            "By creating an account or using NyaySetu Pro, you acknowledge the data practices described in this Privacy Policy alongside our Terms & Conditions.",
          ],
          actions: [
            { label: "Read Terms & Conditions", type: "route", target: "/legal/terms" },
          ],
        },
        {
          id: "collect",
          heading: "2. Information We Collect",
          paragraphs: [
            "We collect only the information you provide directly or that is technically necessary to authenticate your session, render documents, and process payments.",
          ],
          subsections: [
            {
              title: "2.1 Personal and Professional Information Provided by Users",
              bullets: [
                "Registration and Login Credentials: 10-digit Indian mobile number, email address (optional on mobile signup; required in email or Google sign-in and profile completion), password (stored as a one-way cryptographic bcrypt hash — never stored in plaintext), OTP verification status, and optional referral or coupon code.",
                "Google Sign-In Details (Optional): If you choose 'Sign in with Google', Google shares basic OAuth profile fields consisting of your name, verified email address, and profile image URL.",
                "Profile Management Details: First name, middle name, last name, mobile number, email address, optional gender, optional date of birth, user role (Advocate, Legal Professional, Law Student, or Other), State, District/City, and optional Permanent Address.",
                "Advocate Practice Details (when User Role is Advocate): Bar Council / Enrollment (Sanad) Number, English Advocate Full Name, Gujarati Advocate Full Name, Educational Qualification, and Office Address used to populate your court filings.",
                "User Uploads Note: NyaySetu Pro currently does not provide a photo, letterhead logo, or handwritten signature file-upload tool in the app; profile avatars are linked only when supplied via Google Sign-In.",
                "In-App Feedback & Suggestions: If you submit feedback via Profile → Feedback & Suggestions, your selected category, optional subject, message, account identifiers, and any administrator reply (`feedbacks`) are stored strictly as private support correspondence visible only to authorized administrators and yourself, with replies delivered to your app notifications.",
              ],
            },
            {
              title: "2.2 Legal Documents, Cases, and Sensitive Case Information",
              bullets: [
                "Case Master Data: Case nickname, case number, court name (predefined or custom), court source, district, taluka, police station, case type, complaint type, applicable laws and sections, party roles and names (Party 1 and Party 2), advocate details, optional client contact details (client name, mobile number, email address, address, and district), and case notes.",
                "Application Drafting & Vault Inputs: Template-specific case facts, dates, absence/exemption reasons, exhibit serial numbers, witnesses/hearing details, Vakalatnama party-signing names, and editable form values entered during preview, server-synced auto-save drafts, or final document download.",
              ],
            },
            {
              title: "2.3 Payment, Credits, and Transaction Records",
              bullets: [
                "Credit Wallet & Usage: Current credit balance, lifetime credits used, and unlimited-access or promotional credit grant flags where applicable.",
                "Order & Transaction Records: Credit pack plan ID and name, INR amount, currency, payment status, Razorpay Order ID, Razorpay Payment ID, internal credit-refund records on failed document generation, and referral or coupon claim records.",
              ],
            },
            {
              title: "2.4 Technical, Session, and Diagnostic Information",
              bullets: [
                "Session Security Metadata: Active authentication sessions record your IP address, HTTP User-Agent string (browser or app client header), session creation/last-used timestamps, expiration timestamp, and a SHA-256 hash of the refresh token.",
                "Operational Server Logs: Our backend hosting environment maintains standard operational and error diagnostic logs (such as request method/path and tracebacks during unexpected errors) to preserve service reliability and troubleshoot issues.",
                "No Hidden Analytics or Hardware Fingerprinting: NyaySetu Pro does not integrate third-party behavioral analytics SDKs, ad networks, or separate hardware-ID fingerprinting libraries (such as expo-device).",
              ],
            },
          ],
        },
        {
          id: "use",
          heading: "3. How We Use User Information",
          paragraphs: [
            "We use the information described above strictly for legitimate operational purposes required to run NyaySetu Pro:",
          ],
          bullets: [
            "Creating, authenticating, and securing user accounts, verifying OTPs, resetting passwords, and maintaining login sessions.",
            "Auto-filling advocate details, case details, court names, and party roles into your selected Gujarati and English legal templates.",
            "Rendering PDF, Microsoft Word (.docx), LibreOffice (.odt), and PNG/ZIP outputs upon your request and saving active drafts and Vault history for convenient re-editing or re-downloading.",
            "Maintaining credit balances, validating Razorpay payments, automatically rolling back a deducted credit if document generation fails on our server, and preventing referral or promotional abuse.",
            "Providing user support, resolving billing or technical complaints sent to nyaysetupro@gmail.com, enforcing our Terms & Conditions, and complying with applicable legal obligations.",
          ],
        },
        {
          id: "confidentiality",
          heading: "4. User Data Confidentiality and Privacy Commitments",
          paragraphs: [
            "Legal drafting tools carry heightened professional trust. NyaySetu Pro adheres to the following strict commitments:",
          ],
          bullets: [
            "No Sale or Commercial Trading of Personal Data: We do NOT sell, rent, lease, or trade users' personal information to any third party.",
            "No Sale of Legal Documents or Case Details: We do NOT sell, license, publish, or commercially trade users' legal documents, case records, or client details.",
            "No Use of Legal Documents for Advertising: Your private legal applications, drafts, client names, and case details are NEVER used for targeted advertising, ad personalization, or commercial profiling.",
            "No Unrelated Third-Party Marketing: We do NOT disclose personal data to unrelated third parties for their independent marketing or promotional purposes.",
            "Confidential Handling & No External AI Transmission: Legal documents and case records are treated as confidential user information used solely to deliver the drafting service you initiated. In-app drafting helpers execute deterministically on our own backend and do not transmit your case details to external generative AI services.",
          ],
        },
        {
          id: "third-party",
          heading: "5. Data Sharing and Third-Party Service Providers",
          paragraphs: [
            "We do not share personal information except with essential infrastructure and service providers who process limited data strictly as needed to operate NyaySetu Pro, or when legally required:",
          ],
          subsections: [
            {
              title: "5.1 Google Firebase (Authentication & Cloud Firestore)",
              paragraphs: [
                "We use Google Firebase Authentication (for phone OTP / web invisible reCAPTCHA verification, email password recovery, and Google-linked auth verification) and Google Cloud Firestore as our primary cloud database storing accounts, cases, drafts, Vault metadata, wallets, and transactions.",
                "Direct client-side reads or writes to Firestore are completely disabled by our Firestore Security Rules (`allow read, write: if false`). All client requests are authenticated and routed through our backend API using the Firebase Admin SDK.",
              ],
            },
            {
              title: "5.2 Google OAuth (Optional Sign in with Google)",
              paragraphs: [
                "Only when you explicitly select 'Sign in with Google', Google verifies your identity and returns your OpenID name, verified email address, and Google profile image URL to create or sign into your account.",
              ],
            },
            {
              title: "5.3 Vercel (Application and Backend API Hosting)",
              paragraphs: [
                "Both the NyaySetu Pro web frontend and Python FastAPI backend are hosted on Vercel. API payloads transit over HTTPS through Vercel serverless functions, which may produce transient operational and error logs needed for uptime and debugging.",
              ],
            },
            {
              title: "5.4 Payment Processing (Website Razorpay Checkout)",
              paragraphs: [
                "Digital credit pack purchases are processed exclusively on our website (nyaysetupro.in) through Razorpay Checkout JS, where sensitive card, banking, or UPI credentials are entered directly into Razorpay's checkout. The NyaySetu Pro Android mobile application is consumption-only and does not include in-app payment checkout or payment gateways.",
                "NyaySetu Pro NEVER collects, inspects, or stores your card numbers, CVV, bank login credentials, or UPI PINs. For accounting, wallet reconciliation, and support, we receive and store only payment confirmation identifiers (such as Razorpay Order ID and Payment ID, alongside historical transaction references), plan ID, amount, credits granted, and verification status.",
              ],
            },
            {
              title: "5.5 SMS / OTP Delivery Providers",
              paragraphs: [
                "Mobile numbers used during OTP verification are transmitted to Firebase Phone Authentication (and, where enabled in production server settings, an authorized SMS gateway such as Twilio) solely to deliver your one-time verification code.",
              ],
            },
          ],
        },
        {
          id: "storage-locations",
          heading: "6. Where Documents and Data Are Stored",
          subsections: [
            {
              title: "6.1 Cloud Server & Firestore Database",
              bullets: [
                "Structured account profiles, cases, active drafts (`drafts`), notifications, credit wallets, and payment records are stored in Google Cloud Firestore.",
                "Vault History (`applications`): When you download a final application, Cloud Firestore stores the document metadata (template name, format, filename, size, SHA-256 hash, timestamps) together with the form field values you entered so you can edit or re-download the document later from Vault.",
                "No Permanent Binary Document Storage: Final generated PDF, DOCX, ODT, and PNG files are compiled transiently in server memory (and any temporary Gujarati font subset files are deleted immediately after rendering). NyaySetu Pro does NOT permanently store final generated document files in Firebase Storage or on server disk.",
              ],
            },
            {
              title: "6.2 User Device Storage (Web and Mobile)",
              bullets: [
                "Mobile App (Android / iOS): Authentication tokens are stored using OS-protected SecureStore. Profile cache, app language, dark/light theme preference, and cached court/template catalog lists are stored in AsyncStorage. Downloaded files are saved to your device Downloads folder (`Download/NyaySetu Pro`) or shared via your system share sheet, while temporary preview images may reside in app cache.",
                "Web App (nyaysetupro.in): Session refresh tokens use an HttpOnly, Secure, SameSite=Lax cookie, paired with browser localStorage/AsyncStorage (for profile cache, preferences, token fallback, and offline catalog cache), Firebase Auth IndexedDB session persistence, and a Service Worker static cache (`nyaysetu-static-v5`) covering static app assets only (never private API responses). Downloaded documents save directly to your browser Downloads folder.",
              ],
            },
          ],
        },
        {
          id: "security",
          heading: "7. Data Storage and Security Measures",
          paragraphs: [
            "We apply layered technical and organizational safeguards appropriate to the sensitivity of legal workflows:",
          ],
          bullets: [
            "Transport Encryption: Communications between your device, Vercel backend APIs, Google Firebase, and Razorpay occur over HTTPS/TLS.",
            "Credential & Token Protection: Account passwords are hashed using bcrypt; session refresh tokens are stored only as SHA-256 hashes; Razorpay callbacks and webhooks are verified using HMAC-SHA256 signatures.",
            "Isolated Database Access: Client applications cannot connect directly to Cloud Firestore (`firestore.rules` blocks direct client access); all data mutations pass authenticated user checks on the FastAPI backend.",
            "Security Reality: While we maintain reasonable technical safeguards, no internet service or cloud infrastructure can be guaranteed 100% immune from security threats. Preview protection uses Android FLAG_SECURE where supported, iOS active recording/mirroring/app-switcher obscuring where supported (without claiming guaranteed OS screenshot blocking on iOS), and best-effort web visibility/print deterrents plus a subtle user watermark (which cannot reliably stop external OS/camera capture). You are responsible for safeguarding your password, OTP codes, logged-in devices, and any documents downloaded locally to your computer or phone.",
          ],
        },
        {
          id: "admin-access",
          heading: "8. Access Controls and Administrative Permissions",
          paragraphs: [
            "Normal user data is isolated by authenticated user ownership checks so other users cannot access your cases, drafts, or Vault records. Client mobile autofill in Case Creation searches strictly within your own saved cases (and your own profile mobile), without exposing other users' account records.",
            "Authorized Administrative Access: Designated NyaySetu Pro administrators (`admin` and `super_admin` roles authenticated through separate administrative credentials and dedicated admin sessions) have controlled operational access to inspect user profiles, account status, cases, Vault metadata/form inputs, credit balances, and payment transactions strictly for legitimate operational purposes — including technical support, resolving failed or uncredited payments, manual credit adjustments, preventing abuse or spam, and maintaining service integrity.",
            "Administrative state-changing actions are recorded in administrative audit logs (`audit_logs`). Routine OTP and password-reset logs mask mobile numbers and email addresses rather than printing raw contact identifiers. We do not make false promises that no administrator can ever view stored platform records.",
          ],
        },
        {
          id: "cookies",
          heading: "9. Cookies, Local Storage, and Technical Mechanisms",
          paragraphs: [
            "NyaySetu Pro does not place third-party advertising cookies or cross-site marketing trackers.",
          ],
          bullets: [
            "Essential Authentication Cookie: Web sessions set an `HttpOnly`, `Secure`, `SameSite=Lax` refresh cookie (`nyaysetu_refresh_token`) alongside JWT Bearer headers so you remain securely signed in.",
            "Essential Local Preferences: Browser localStorage / mobile AsyncStorage / Firebase IndexedDB retain language preference (`EN`/`GU`), theme mode, offline court/district/template catalogs, and sign-in state.",
            "Web Anti-Abuse Security: When requesting phone OTPs on web, Google Firebase invisible reCAPTCHA uses essential security tokens to prevent automated OTP abuse.",
            "Android Authentication & Integrity Security: On Android, Firebase Authentication SDK automatically processes IP address, Firebase User Agent (device metadata such as OS version, device name, model, brand, and form factor, installation source, and SDK/FirebaseUI version details — which Firebase documentation states is not linked to individual user or device identifiers), and Firebase Android App ID for authentication security and abuse prevention. Where applicable, Google Play Integrity attestation may be invoked indirectly through Firebase Phone Authentication; during such checks, Google Play processes request/attestation data (such as a request hash or nonce), app metadata (package name, version, signing certificate), Google Play license status, and device attestation tokens/certificates strictly for app/device integrity and licensing checks (encrypted in transit, not transferred to third parties, and deleted by Google after a fixed retention period). NyaySetu Pro does not directly invoke the Play Integrity API or manually generate these request values. In fallback scenarios where Play Integrity is unavailable or fails (not necessarily on every device), Firebase Phone Authentication may invoke Google's bundled reCAPTCHA Android SDK (`com.google.android.recaptcha:recaptcha:18.6.1`); according to Google Cloud documentation, that SDK may process IP address, SDK version, application package name, user action string, device integrity response, app interactions, a subset of installed apps (used for malicious-software detection), and device identifiers (Device ID). Those reCAPTCHA values are processed by Google's SDK/services and are not directly read, stored, or transmitted by NyaySetu Pro itself.",
          ],
        },
        {
          id: "retention-deletion",
          heading: "10. Data Retention and Deletion",
          paragraphs: [
            "We retain information only for as long as needed to deliver the service or satisfy financial, security, and legal obligations:",
          ],
          bullets: [
            "Short-Lived Authentication Data: Verification OTP records expire automatically after 5 minutes (300 seconds) and are deleted upon verification or failure limits. Active user refresh sessions expire after 90 days of inactivity or immediately upon logout or password reset.",
            "Active Account & Document Records: Profiles, cases, drafts, and Vault records remain available while your account stays active or until you delete individual records or your entire account. NyaySetu Pro does not run an automated purge schedule on inactive accounts.",
          ],
        },
        {
          id: "rights",
          heading: "11. User Rights and Account Deletion",
          paragraphs: [
            "You maintain control over your personal and case information inside NyaySetu Pro:",
          ],
          bullets: [
            "Access & Correction: You may view and update your personal and advocate profile fields, cases, drafts, and Vault entries anytime through the app.",
            "Document Portability Note: You can download individual court documents (PDF, DOCX, ODT, or PNG) anytime from Vault while your account is active. A single-click raw full-account JSON export tool is not currently built into the app.",
            "Self-Serve Account Deletion: You can permanently delete your account inside the app under Profile → Delete Account (`/delete-account`) or by emailing nyaysetupro@gmail.com from your registered email address (or with registered mobile verification).",
            "What Is Deleted Upon Account Deletion: Your user profile (`users`, including `favourite_courts`, `favourite_templates`, and `template_order`), active sessions, `cases`, `drafts`, Vault entries (`applications`), `notifications`, private `feedbacks` submissions, credit `wallets`, pending `otps`, and `signup_identity_claims` are deleted; deletion of the linked Firebase Auth account is requested immediately, while backend and backup cleanup may occur asynchronously without a guaranteed instant purge timeline. Promotional coupon claims (`coupon_claims`) are pseudonymized (not fully anonymized) by clearing name, mobile, and email while retaining the internal `user_id` reference for claim counting.",
            "What Is Retained After Deletion: One-way cryptographic SHA-256 hashes of your deleted mobile, email, and `firebase_uid` (`deleted_account_markers`) are retained solely to prevent repeated promotional free-credit abuse; `payment_orders` and `transactions` (including website Razorpay purchases, credit usage, refunds, signup bonuses, and legacy Google Play records), `referrals`, and pre-existing administrative `audit_logs` are retained where necessary for tax/accounting reconciliation, fraud prevention, and legal compliance. Because internal `user_id` and payment gateway IDs may remain in these retained records, we do not claim complete irreversible anonymization of every historical record. Files already downloaded to your phone or computer remain on your device until you delete them.",
          ],
          actions: [
            { label: "Open Account Deletion Page", type: "route", target: "/delete-account" },
          ],
        },
        {
          id: "children",
          heading: "12. Children's Privacy and Age Restrictions",
          paragraphs: [
            "NyaySetu Pro is designed strictly for practicing advocates, legal professionals, law students, and adult users aged 18 years or older. We do not knowingly collect personal information from children under 18. If you believe a minor has registered or submitted personal data, please notify us at nyaysetupro@gmail.com so we can remove the account promptly.",
          ],
        },
        {
          id: "legal-disclosure",
          heading: "13. Legal Disclosure Requirements",
          paragraphs: [
            "We may preserve and disclose personal data, account logs, or records if required to do so by applicable Indian law, court order, judicial warrant, statutory notice, or lawful request from government, police, tax, or regulatory authorities, or when reasonably necessary in good faith to investigate fraud, enforce our Terms & Conditions, or protect the safety and legal rights of NyaySetu Pro, its users, or the public.",
          ],
        },
        {
          id: "changes",
          heading: "14. Changes to This Privacy Policy",
          paragraphs: [
            "We may update this Privacy Policy from time to time as platform features, infrastructure providers, or legal requirements evolve. Any revisions will be posted on this page with an updated 'Last Updated' date. Continued use of NyaySetu Pro after an update becomes effective indicates your acceptance of the revised Privacy Policy.",
          ],
        },
        {
          id: "contact",
          heading: "15. Contact and Grievance Redressal",
          paragraphs: [
            "For any questions regarding this Privacy Policy, requests to correct or delete personal data, data security concerns, or statutory grievances, please contact NyaySetu Pro support and grievance desk at:",
            "Official Support & Grievance Email: nyaysetupro@gmail.com",
            "Please email from your registered email address (or include your registered mobile number / order ID where applicable) so we can verify account ownership before acting on account-specific requests.",
          ],
          actions: [
            { label: "Email nyaysetupro@gmail.com", type: "email", target: "mailto:nyaysetupro@gmail.com?subject=NyaySetu%20Pro%20Privacy%20%26%20Grievance%20Inquiry" },
            { label: "Open Support Page", type: "route", target: "/support" },
          ],
        },
      ],
    },
    gu: {
      title: "ગોપનીયતા નીતિ (Privacy Policy)",
      shortTitle: "ગોપનીયતા નીતિ",
      subtitle:
        "NyaySetu Pro તમારા એકાઉન્ટ, કેસ વિગતો અને કાનૂની ડ્રાફ્ટિંગ ડેટાને કેવી રીતે એકત્રિત, પ્રોસેસ, સુરક્ષિત અને ડિલીટ કરે છે તેની સંપૂર્ણ માહિતી.",
      jurisdictionBadge: "ભારત (DPDP અને IT નિયમો અનુરૂપ)",
      tocTitle: "વિષય સૂચિ",
      sections: [
        {
          id: "intro",
          heading: "૧. પરિચય અને કાર્યક્ષેત્ર",
          paragraphs: [
            "NyaySetu Pro (https://nyaysetupro.in અને NyaySetu Pro મોબાઇલ એપ) માં આપનું સ્વાગત છે. NyaySetu Pro એ ભારત અને ગુજરાતના પ્રેક્ટિસિંગ એડવોકેટ્સ, કાનૂની વ્યવસાયિકો અને લૉ વિદ્યાર્થીઓ માટે બનાવેલું ડિજિટલ કાનૂની ડ્રાફ્ટિંગ અને કેસ મેનેજમેન્ટ પ્લેટફોર્મ છે.",
            "આ ગોપનીયતા નીતિ સ્પષ્ટ કરે છે કે જ્યારે તમે રજિસ્ટ્રેશન કરો છો, લૉગિન કરો છો, કેસ મેનેજ કરો છો, કોર્ટ અરજીઓ તૈયાર કે ડાઉનલોડ કરો છો, ક્રેડિટ્સ ખરીદો છો અથવા સપોર્ટનો સંપર્ક કરો છો, ત્યારે તમારી વ્યક્તિગત અને કેસ માહિતી કેવી રીતે સંભાળવામાં આવે છે.",
            "NyaySetu Pro નો ઉપયોગ કરીને, તમે અમારી શરતો (Terms & Conditions) સાથે આ ગોપનીયતા નીતિની પ્રક્રિયાઓને સ્વીકારો છો.",
          ],
          actions: [
            { label: "નિયમો અને શરતો વાંચો", type: "route", target: "/legal/terms" },
          ],
        },
        {
          id: "collect",
          heading: "૨. અમે કઈ માહિતી એકત્રિત કરીએ છીએ",
          paragraphs: [
            "અમે ફક્ત તે જ માહિતી એકત્રિત કરીએ છીએ જે તમે પોતે આપો છો અથવા જે તમારા લૉગિન, દસ્તાવેજ જનરેશન અને પેમેન્ટ માટે ટેકનિકલ રીતે જરૂરી છે.",
          ],
          subsections: [
            {
              title: "૨.૧ વપરાશકર્તા દ્વારા આપવામાં આવતી વ્યક્તિગત અને વ્યાવસાયિક માહિતી",
              bullets: [
                "રજિસ્ટ્રેશન અને લૉગિન વિગતો: ૧૦-અંકનો ભારતીય મોબાઇલ નંબર, ઈમેલ એડ્રેસ (મોબાઇલ સાઇનઅપ વખતે વૈકલ્પિક; ઈમેલ/Google લૉગિન અને પ્રોફાઇલ પૂર્ણ કરતી વખતે જરૂરી), પાસવર્ડ (ફક્ત એક-માર્ગી bcrypt cryptographic hash તરીકે સાચવવામાં આવે છે — ક્યારેય plaintext માં નહીં), OTP ચકાસણી સ્થિતિ અને વૈકલ્પિક રેફરલ/કૂપન કોડ.",
                "Google Sign-In વિગતો (વૈકલ્પિક): જો તમે 'Sign in with Google' પસંદ કરો છો, તો Google તમારા નામ, વેરિફાઇડ ઈમેલ અને પ્રોફાઇલ ફોટો URL ની મૂળભૂત વિગતો આપે છે.",
                "પ્રોફાઇલ વિગતો: પ્રથમ નામ, મધ્યમ નામ, અટક, મોબાઇલ નંબર, ઈમેલ, વૈકલ્પિક જાતિ (Gender), વૈકલ્પિક જન્મતારીખ, વપરાશકર્તાનો પ્રકાર (Advocate, Legal Professional, Law Student, Other), રાજ્ય, જિલ્લો/શહેર અને વૈકલ્પિક કાયમી સરનામું.",
                "એડવોકેટ પ્રેક્ટિસ વિગતો (જ્યારે ભૂમિકા Advocate હોય): બાર કાઉન્સિલ / સનદ નંબર, અંગ્રેજી અને ગુજરાતીમાં એડવોકેટનું પૂરું નામ, શૈક્ષણિક લાયકાત અને ઓફિસ સરનામું.",
                "ફાઇલ અપલોડ અંગે નોંધ: હાલમાં એપમાં ફોટો, લોગો કે સહીની ઈમેજ અપલોડ કરવાની સુવિધા નથી; માત્ર Google Sign-In દ્વારા આવેલ પ્રોફાઇલ ફોટો URL લિંક થઈ શકે છે.",
                "એપમાં ફીડબેક અને સૂચનો: જો તમે Profile → Feedback & Suggestions દ્વારા ફીડબેક મોકલો, તો તમારી શ્રેણી, વિષય, સંદેશ અને એડમિનનો જવાબ (`feedbacks`) ખાનગી રીતે માત્ર અધિકૃત એડમિન અને તમને જ દેખાશે તથા એડમિનનો જવાબ તમારા નોટિફિકેશનમાં મોકલાશે.",
              ],
            },
            {
              title: "૨.૨ કાનૂની દસ્તાવેજો, કેસો અને સંવેદનશીલ કેસ માહિતી",
              bullets: [
                "કેસ માસ્ટર ડેટા: કેસનું નામ/નિકનેમ, કેસ નંબર, કોર્ટનું નામ (નિયત અથવા અન્ય કસ્ટમ કોર્ટ), જિલ્લો, તાલુકો, પોલીસ સ્ટેશન, કેસનો પ્રકાર, ફરિયાદનો પ્રકાર, કાયદા અને કલમો, પક્ષકાર-૧ અને પક્ષકાર-૨ ના નામ તથા ભૂમિકા, એડવોકેટની વિગતો, ક્લાયન્ટની સંપર્ક વિગતો (નામ, મોબાઇલ, ઈમેલ, સરનામું, જિલ્લો) અને કેસ નોંધો.",
                "અરજી ડ્રાફ્ટિંગ અને Vault ઇનપુટ્સ: ટેમ્પલેટ મુજબની તારીખો, ગેરહાજરી/મુદતના કારણો, આંક અને અનુક્રમ નંબરો, વકીલાતનામામાં સહી કરનાર પક્ષકારનું નામ અને ડ્રાફ્ટ અથવા ડાઉનલોડ વખતે ભરેલી તમામ ફોર્મ વિગતો.",
              ],
            },
            {
              title: "૨.૩ પેમેન્ટ, ક્રેડિટ્સ અને ટ્રાન્ઝેક્શન રેકોર્ડ્સ",
              bullets: [
                "ક્રેડિટ વૉલેટ: હાલની ક્રેડિટ બેલેન્સ, કુલ વપરાયેલી ક્રેડિટ્સ અને અનલિમિટેડ એક્સેસ કે પ્રમોશનલ ક્રેડિટની સ્થિતિ.",
                "ઓર્ડર અને ટ્રાન્ઝેક્શન રેકોર્ડ્સ: પ્લાન ID અને નામ, INR રકમ, પેમેન્ટ સ્ટેટસ, Razorpay Order ID, Razorpay Payment ID, દસ્તાવેજ જનરેશન નિષ્ફળ જવા પર થયેલા ક્રેડિટ રિફંડ રેકોર્ડ્સ અને રેફરલ/કૂપન ક્લેમ રેકોર્ડ્સ.",
              ],
            },
            {
              title: "૨.૪ ટેકનિકલ, સેશન અને ડાયગ્નોસ્ટિક માહિતી",
              bullets: [
                "સેશન સુરક્ષા મેટાડેટા: સક્રિય લૉગિન સેશનમાં સુરક્ષા અને Refresh Token ચકાસણી માટે IP એડ્રેસ, HTTP User-Agent, સેશન સમય અને SHA-256 token hash સંગ્રહિત થાય છે.",
                "સર્વર ઓપરેશનલ લૉગ્સ: હોસ્ટિંગ સર્વર પર તકનીકી ખામીઓ સુધારવા માટે સામાન્ય request/error diagnostic લૉગ્સ બની શકે છે.",
                "કોઈ જાહેરાત ટ્રેકર કે હાર્ડવેર ફિંગરપ્રિન્ટિંગ નહીં: એપમાં કોઈ તૃતીય-પક્ષ જાહેરાત SDK, બિહેવિયરલ એનાલિટિક્સ કે અલગ device-hardware fingerprinting (expo-device) નો ઉપયોગ થતો નથી.",
              ],
            },
          ],
        },
        {
          id: "use",
          heading: "૩. અમે વપરાશકર્તાની માહિતીનો ઉપયોગ કેવી રીતે કરીએ છીએ",
          paragraphs: [
            "તમારી માહિતીનો ઉપયોગ ફક્ત NyaySetu Pro ની સેવાઓ ચલાવવા અને સુધારવા માટે જ થાય છે:",
          ],
          bullets: [
            "એકાઉન્ટ બનાવવા, OTP વેરિફિકેશન, પાસવર્ડ રીસેટ અને સુરક્ષિત લૉગિન સેશન જાળવવા.",
            "તમારી એડવોકેટ પ્રોફાઇલ અને કેસની વિગતોને ગુજરાતી અને અંગ્રેજી કોર્ટ ટેમ્પલેટ્સમાં આપોઆપ ભરવા.",
            "PDF, Word (.docx), LibreOffice (.odt) અને PNG દસ્તાવેજો તૈયાર કરવા તથા Vault અને ડ્રાફ્ટ ઇતિહાસ સાચવવા.",
            "ક્રેડિટ વૉલેટ જાળવવા, Razorpay પેમેન્ટ વેરિફાઇ કરવા અને દસ્તાવેજ બનવામાં ખામી આવે તો ક્રેડિટ આપોઆપ પરત કરવા.",
            "nyaysetupro@gmail.com પર આવતી સપોર્ટ કે બિલિંગ વિનંતીઓ ઉકેલવા અને છેતરપિંડી/દુરુપયોગ અટકાવવા.",
          ],
        },
        {
          id: "confidentiality",
          heading: "૪. વપરાશકર્તાના ડેટાની ગોપનીયતા અને કડક પ્રતિબદ્ધતાઓ",
          paragraphs: [
            "કાનૂની વ્યવસાયમાં ગોપનીયતા સર્વોપરી છે. NyaySetu Pro નીચે મુજબની કડક પ્રતિબદ્ધતાઓનું પાલન કરે છે:",
          ],
          bullets: [
            "વ્યક્તિગત ડેટાનું વેચાણ કે વેપાર નહીં: અમે વપરાશકર્તાઓની વ્યક્તિગત માહિતી ક્યારેય વેચતા, ભાડે આપતા કે વેપાર કરતા નથી.",
            "કાનૂની દસ્તાવેજો કે કેસ વિગતોનું વેચાણ નહીં: વપરાશકર્તાઓના કેસો, અરજીઓ કે ક્લાયન્ટની વિગતો કોઈ તૃતીય પક્ષને વેચવામાં આવતી નથી.",
            "જાહેરાત માટે કેસ ડેટાનો ઉપયોગ નહીં: તમારા ખાનગી કાનૂની દસ્તાવેજો કે કેસની વિગતોનો ઉપયોગ ક્યારેય જાહેરાત (Ads) કે માર્કેટિંગ માટે થતો નથી.",
            "અસંબંધિત તૃતીય-પક્ષ માર્કેટિંગ નહીં: અમે અન્ય કંપનીઓને તેમના સ્વતંત્ર માર્કેટિંગ માટે તમારો ડેટા આપતા નથી.",
            "ગોપનીયતા અને બાહ્ય AI નો અભાવ: તમારા દસ્તાવેજો અને કેસ વિગતોને સંપૂર્ણ ગોપનીય ગણવામાં આવે છે. એપમાં રહેલા ડ્રાફ્ટિંગ ટૂલ્સ અમારા સર્વર પર જ નિયત નિયમોથી ચાલે છે અને તમારો કેસ ડેટા કોઈ બાહ્ય જનરેટિવ AI API ને મોકલતા નથી.",
          ],
        },
        {
          id: "third-party",
          heading: "૫. ડેટા શેરિંગ અને આવશ્યક તૃતીય-પક્ષ સેવા પ્રદાતાઓ",
          paragraphs: [
            "NyaySetu Pro ચલાવવા માટે જરૂરી વિશ્વસનીય ટેકનિકલ સેવા પ્રદાતાઓ દ્વારા જ મર્યાદિત ડેટા પ્રોસેસ થાય છે:",
          ],
          subsections: [
            {
              title: "૫.૧ Google Firebase (Authentication અને Cloud Firestore)",
              paragraphs: [
                "ઓથેન્ટિકેશન (Phone OTP / web invisible reCAPTCHA / ઈમેલ પાસવર્ડ રીસેટ) અને એકાઉન્ટ્સ, કેસો, ડ્રાફ્ટ્સ, Vault મેટાડેટા, વૉલેટ તથા ટ્રાન્ઝેક્શન્સ સાચવવા માટે Google Cloud Firestore નો ઉપયોગ થાય છે.",
                "અમારા `firestore.rules` મુજબ કોઈપણ ઉપકરણ સીધો Firestore ડેટાબેઝ વાંચી કે લખી શકતું નથી; તમામ વિનંતીઓ સુરક્ષિત FastAPI બેકએન્ડ દ્વારા જ થાય છે.",
              ],
            },
            {
              title: "૫.૨ Google OAuth (વૈકલ્પિક Google Sign-In)",
              paragraphs: [
                "જો તમે 'Sign in with Google' પસંદ કરો, તો જ Google તમારું નામ, વેરિફાઇડ ઈમેલ અને પ્રોફાઇલ ફોટો URL શેર કરે છે.",
              ],
            },
            {
              title: "૫.૩ Vercel (વેબ અને API હોસ્ટિંગ)",
              paragraphs: [
                "અમારી વેબસાઇટ અને FastAPI બેકએન્ડ Vercel પર હોસ્ટ થયેલ છે, જે HTTPS દ્વારા API વિનંતીઓ પ્રોસેસ કરે છે અને તકનીકી ખામી નિવારણ માટે જરૂરી સર્વર લૉગ્સ જાળવી શકે છે.",
              ],
            },
            {
              title: "૫.૪ પેમેન્ટ પ્રોસેસિંગ (વેબસાઇટ Razorpay Checkout)",
              paragraphs: [
                "ડિજિટલ ક્રેડિટ પેકની ખરીદી ફક્ત અમારી વેબસાઇટ (nyaysetupro.in) પર જ Razorpay Checkout દ્વારા થાય છે. NyaySetu Pro Android એપ માત્ર વપરાશ (consumption-only) માટે છે અને તેમાં કોઈ ઇન-એપ પેમેન્ટ કે બિલિંગ ગેટવે સામેલ નથી. કાર્ડ નંબર, CVV, નેટબેન્કિંગ કે UPI PIN જેવી સંવેદનશીલ વિગતો સીધી Razorpay પર જ દાખલ થાય છે અને NyaySetu Pro ક્યારેય આવી વિગતો સંગ્રહિત કરતું નથી. અમારા ડેટાબેઝમાં માત્ર Razorpay Order ID / Payment ID (અને જૂના ઇતિહાસના સંદર્ભો), પ્લાન, ક્રેડિટ્સ અને વેરિફિકેશન સ્ટેટસની નોંધ રહે છે.",
              ],
            },
            {
              title: "૫.૫ SMS / OTP સેવા પ્રદાતાઓ",
              paragraphs: [
                "OTP મોકલવા માટે મોબાઇલ નંબર Firebase Phone Auth (અને સર્વર પર સક્રિય હોય તો Twilio જેવા અધિકૃત SMS ગેટવે) દ્વારા માત્ર કોડ મોકલવા પૂરતો પ્રોસેસ થાય છે.",
              ],
            },
          ],
        },
        {
          id: "storage-locations",
          heading: "૬. દસ્તાવેજો અને ડેટા ક્યાં સંગ્રહિત થાય છે",
          subsections: [
            {
              title: "૬.૧ ક્લાઉડ ડેટાબેઝ (Cloud Firestore) અને સર્વર",
              bullets: [
                "વપરાશકર્તા પ્રોફાઇલ, કેસો, સક્રિય ડ્રાફ્ટ્સ, નોટિફિકેશન્સ, વૉલેટ અને પેમેન્ટ રેકોર્ડ્સ Google Cloud Firestore માં સંગ્રહિત થાય છે.",
                "Vault ઇતિહાસ (`applications`): Vault માં માત્ર દસ્તાવેજનો મેટાડેટા (ટેમ્પલેટ, ફોર્મેટ, ફાઇલનું નામ, SHA-256 હેશ, સમય) અને દસ્તાવેજ ફરી બનાવવા માટેના ફોર્મના મૂલ્યો સાચવવામાં આવે છે.",
                "ફાઇનલ PDF/DOCX ફાઇલો સર્વર પર કાયમી સંગ્રહાતી નથી: દસ્તાવેજો સર્વરની મેમરીમાં તરત જ તૈયાર થઈને તમારા ઉપકરણ પર મોકલવામાં આવે છે (અને ગુજરાતી ફોન્ટની અસ્થાયી ફાઇલ તરત જ ડિલીટ થાય છે). Firebase Storage માં કોઈ ફાઇનલ PDF કે Word ફાઇલ કાયમી સંગ્રહાતી નથી.",
              ],
            },
            {
              title: "૬.૨ તમારા ઉપકરણ (Device) પર સ્ટોરેજ",
              bullets: [
                "મોબાઇલ એપ (Android/iOS): લૉગિન ટોકન્સ OS-સુરક્ષિત SecureStore માં, પ્રોફાઇલ/ભાષા/થીમ અને ઓફલાઇન કોર્ટ-ટેમ્પલેટ કેટલોગ AsyncStorage માં સંગ્રહિત થાય છે. ડાઉનલોડ કરેલા દસ્તાવેજો ઉપકરણના Downloads ફોલ્ડર (`Download/NyaySetu Pro`) માં સાચવાય છે.",
                "વેબ એપ (nyaysetupro.in): Refresh ટોકન HttpOnly, Secure કૂકીમાં તથા પસંદગીઓ અને કેશ browser localStorage, Firebase IndexedDB અને Service Worker static cache (`nyaysetu-static-v5` — માત્ર સ્ટેટિક એપ ફાઇલો માટે) માં રહે છે.",
              ],
            },
          ],
        },
        {
          id: "security",
          heading: "૭. ડેટા સ્ટોરેજ અને સુરક્ષા પગલાં",
          paragraphs: [
            "ડેટાની સુરક્ષા માટે અમે યોગ્ય ટેકનિકલ પગલાં અપનાવીએ છીએ:",
          ],
          bullets: [
            "HTTPS/TLS દ્વારા તમામ ડેટા ટ્રાન્સફર સુરક્ષિત રહે છે; પાસવર્ડ bcrypt થી અને refresh ટોકન SHA-256 થી hash કરવામાં આવે છે.",
            "Razorpay વેરિફિકેશન HMAC-SHA256 સિગ્નેચરથી થાય છે અને સીધો ક્લાયન્ટ Firestore એક્સેસ સંપૂર્ણ બંધ છે.",
            "મહત્વપૂર્ણ નોંધ: કોઈ પણ ઓનલાઇન સિસ્ટમ ૧૦૦% જોખમ-મુક્ત હોવાનો દાવો કરી શકાતો નથી. દસ્તાવેજ પ્રીવ્યૂ દરમિયાન Android માં `FLAG_SECURE`, iOS માં સપોર્ટેડ રેકોર્ડિંગ/એપ-સ્વિચર સુરક્ષા (જ્યાં સામાન્ય iOS સ્ક્રીનશોટ રોકવાની સાર્વત્રિક ખાતરી અપાતી નથી), અને વેબ પર best-effort વિઝિબિલિટી/પ્રિન્ટ નિયંત્રણો તથા વપરાશકર્તા-ઓળખ વોટરમાર્ક લાગુ કરવામાં આવે છે (જે બાહ્ય OS કે કેમેરા કેપ્ચરને સંપૂર્ણ રોકી શકતા નથી). તમારા પાસવર્ડ, OTP અને તમારા ઉપકરણમાં ડાઉનલોડ કરેલી ફાઇલોની સુરક્ષાની જવાબદારી તમારી રહેશે.",
          ],
        },
        {
          id: "admin-access",
          heading: "૮. એક્સેસ કંટ્રોલ અને વહીવટી (Admin) પરવાનગીઓ",
          paragraphs: [
            "સામાન્ય વપરાશકર્તાઓ માત્ર પોતાના જ કેસ, ડ્રાફ્ટ અને Vault રેકોર્ડ્સ જોઈ કે બદલી શકે છે. કેસ બનાવતી વખતે મોબાઇલ નંબર દ્વારા અસીલની શોધ માત્ર તમારા પોતાના સેવ કરેલા કેસો (અને તમારા પોતાના પ્રોફાઇલ નંબર) પૂરતી મર્યાદિત છે — અન્ય વપરાશકર્તાઓની પ્રોફાઇલ કે વ્યક્તિગત વિગતો ક્યારેય દેખાતી નથી.",
            "અધિકૃત એડમિન એક્સેસ અંગે પારદર્શિતા: NyaySetu Pro ના અધિકૃત સિસ્ટમ એડમિનિસ્ટ્રેટર્સ (`admin` / `super_admin` અલગ સુરક્ષિત લૉગિન સાથે) માત્ર ટેકનિકલ સપોર્ટ, અટકેલા પેમેન્ટ્સ ઉકેલવા, ક્રેડિટ એડજસ્ટમેન્ટ, છેતરપિંડી/દુરુપયોગ રોકવા અને કાયદેસરના સંચાલન માટે જ વપરાશકર્તા વિગતો, કેસ અને Vault ફોર્મ વિગતો જોઈ શકે છે. એડમિન ફેરફારોની નોંધ `audit_logs` માં રાખવામાં આવે છે અને સામાન્ય OTP/પાસવર્ડ રીસેટ લૉગ્સમાં મોબાઇલ નંબર અને ઈમેલ માસ્ક (mask) રાખવામાં આવે છે. અમે એવો ખોટો દાવો કરતા નથી કે કોઈ એડમિન ક્યારેય ડેટા જોઈ શકતો નથી.",
          ],
        },
        {
          id: "cookies",
          heading: "૯. કૂકીઝ, લોકલ સ્ટોરેજ અને સેશન ટોકન્સ",
          paragraphs: [
            "અમે કોઈ જાહેરાત કે તૃતીય-પક્ષ ટ્રેકિંગ કૂકીઝનો ઉપયોગ કરતા નથી. ફક્ત લૉગિન જાળવવા માટે આવશ્યક HttpOnly `nyaysetu_refresh_token` કૂકી, localStorage/AsyncStorage પસંદગીઓ, Firebase IndexedDB અને વેબ OTP સુરક્ષા માટે Google reCAPTCHA નો ઉપયોગ થાય છે. Android પર Firebase Authentication SDK સુરક્ષા અને દુરુપયોગ નિવારણ માટે આપમેળે IP એડ્રેસ, Firebase User Agent (ડિવાઇસ મેટાડેટા જેમ કે OS વર્ઝન, ડિવાઇસનું નામ/મોડેલ/બ્રાન્ડ/ફોર્મ ફેક્ટર, ઇન્સ્ટોલેશન સ્રોત અને SDK/FirebaseUI વર્ઝન વિગતો — જે Firebase દસ્તાવેજીકરણ મુજબ વ્યક્તિગત વપરાશકર્તા કે ડિવાઇસ ઓળખકર્તાઓ સાથે લિંક થતું નથી) અને Firebase Android App ID પ્રોસેસ કરે છે; જ્યાં લાગુ પડે ત્યાં Firebase Phone Authentication દ્વારા આડકતરી રીતે Google Play Integrity attestation ચાલી શકે છે, જેમાં Google Play એપ/ડિવાઇસ integrity અને licensing ચકાસણી માટે request/attestation ડેટા (જેમ કે request hash અથવા nonce), એપ મેટાડેટા (package name, version, signing certificate), license status અને device attestation tokens/certificates પ્રોસેસ કરે છે (encrypted in transit, તૃતીય પક્ષને મોકલાતા નથી અને Google દ્વારા નિશ્ચિત સમયગાળા પછી ડિલીટ થાય છે). NyaySetu Pro સીધી રીતે Play Integrity API કૉલ કરતું નથી કે આ વિનંતી મૂલ્યો મેન્યુઅલી બનાવતું નથી. જ્યારે Play Integrity ઉપલબ્ધ ન હોય અથવા નિષ્ફળ જાય તેવી ફૉલબૅક પરિસ્થિતિઓમાં (જરૂરી નથી કે દરેક ડિવાઇસ પર), Firebase Phone Authentication Google ના બંડલ્ડ reCAPTCHA Android SDK (`com.google.android.recaptcha:recaptcha:18.6.1`) નો ઉપયોગ કરી શકે છે; Google Cloud દસ્તાવેજીકરણ મુજબ તે SDK IP એડ્રેસ, SDK વર્ઝન, એપ્લિકેશન package name, user action string, device integrity response, app interactions, installed apps નો subset (malicious software ચકાસવા માટે) અને device identifiers (Device ID) પ્રોસેસ કરી શકે છે. આ reCAPTCHA મૂલ્યો Google ના SDK/સેવાઓ દ્વારા પ્રોસેસ થાય છે અને NyaySetu Pro પોતે તેમને સીધા વાંચતું, સંગ્રહિત કરતું કે મોકલતું નથી.",
          ],
        },
        {
          id: "retention-deletion",
          heading: "૧૦. ડેટા જાળવણી (Retention) અને ડિલીટ કરવું",
          bullets: [
            "OTP કોડ ૫ મિનિટ (૩૦૦ સેકન્ડ) માં આપોઆપ સમાપ્ત થાય છે અને ઉપયોગ પછી ડિલીટ થાય છે. સેશન ૯૦ દિવસ સુધી માન્ય રહે છે અથવા લૉગઆઉટ/પાસવર્ડ બદલવા પર તરત રદ થાય છે.",
            "તમારું એકાઉન્ટ સક્રિય હોય ત્યાં સુધી પ્રોફાઇલ, કેસ, ડ્રાફ્ટ અને Vault રેકોર્ડ્સ સંગ્રહિત રહે છે (નિષ્ક્રિય એકાઉન્ટ્સ આપોઆપ ડિલીટ થવાની કોઈ સ્વચાલિત પ્રક્રિયા નથી).",
          ],
        },
        {
          id: "rights",
          heading: "૧૧. વપરાશકર્તાના અધિકારો અને એકાઉન્ટ ડિલીટ કરવું",
          bullets: [
            "તમે એપની અંદરથી પ્રોફાઇલ, કેસો, ડ્રાફ્ટ્સ અને Vault રેકોર્ડ્સ ગમે ત્યારે સુધારી કે ડિલીટ કરી શકો છો.",
            "ડેટા પોર્ટેબિલિટી: સક્રિય એકાઉન્ટ દરમિયાન તમે Vault માંથી તમારા દસ્તાવેજો PDF/DOCX/ODT/PNG માં ડાઉનલોડ કરી શકો છો (હાલમાં સંપૂર્ણ એકાઉન્ટનો એક-ક્લિક JSON એક્સપોર્ટ વિકલ્પ ઉપલબ્ધ નથી).",
            "એકાઉન્ટ ડિલીટ કરવાની સુવિધા: Profile → Delete Account (`/delete-account`) પરથી અથવા nyaysetupro@gmail.com પર ઈમેલ કરીને કાયમી એકાઉન્ટ ડિલીટ કરી શકાય છે.",
            "એકાઉન્ટ ડિલીટ કરવા પર શું ડિલીટ થાય છે: તમારી પ્રોફાઇલ (`users`, જેમાં `favourite_courts`, `favourite_templates` અને `template_order` સામેલ છે), સેશન્સ, કેસો, ડ્રાફ્ટ્સ, Vault રેકોર્ડ્સ (`applications`), નોટિફિકેશન્સ, ખાનગી ફીડબેક (`feedbacks`), વૉલેટ, OTP અને `signup_identity_claims` ડિલીટ થાય છે; લિંક થયેલા Firebase Auth એકાઉન્ટનું ડિલીશન તરત જ વિનંતી કરવામાં આવે છે, જ્યારે બેકએન્ડ અને બેકઅપ ક્લિનઅપ asynchronous રીતે થઈ શકે છે (કોઈ ચોક્કસ ત્વરિત સમયમર્યાદાની ખાતરી આપવામાં આવતી નથી). પ્રમોશનલ કૂપન રેકોર્ડ્સ (`coupon_claims`) માંથી નામ, મોબાઇલ અને ઈમેલ દૂર કરીને pseudonymize કરવામાં આવે છે (સંપૂર્ણ anonymize નથી થતા, કારણ કે આંતરિક `user_id` ગણતરી માટે રહે છે).",
            "કયો ડેટા સાચવવો જરૂરી રહે છે: ફ્રી-ક્રેડિટ દુરુપયોગ રોકવા માટે ડિલીટ કરેલા મોબાઇલ, ઈમેલ અને `firebase_uid` નો એક-માર્ગી SHA-256 હેશ (`deleted_account_markers`), તેમજ હિસાબી/ટેક્સ/છેતરપિંડી નિવારણ અને કાયદેસરની જરૂરિયાતો માટે `payment_orders` અને `transactions` (જેમાં વેબસાઇટ Razorpay ખરીદી, ક્રેડિટ વપરાશ, રિફંડ, સાઇનઅપ બોનસ અને જૂના Google Play રેકોર્ડ્સ સામેલ છે), `referrals` અને જૂના એડમિન `audit_logs` સચવાયેલા રહે છે. આ જાળવી રાખેલા રેકોર્ડ્સમાં આંતરિક `user_id` અને પેમેન્ટ ગેટવે IDs રહી શકે છે, તેથી દરેક ઐતિહાસિક રેકોર્ડ સંપૂર્ણપણે anonymize થઈ જવાનો દાવો કરવામાં આવતો નથી.",
          ],
          actions: [
            { label: "એકાઉન્ટ ડિલીટ પેજ ખોલો", type: "route", target: "/delete-account" },
          ],
        },
        {
          id: "children",
          heading: "૧૨. બાળકોની ગોપનીયતા અને વય મર્યાદા",
          paragraphs: [
            "NyaySetu Pro માત્ર ૧૮ વર્ષ કે તેથી વધુ વયના વકીલો, કાનૂની વ્યવસાયિકો અને પુખ્ત વપરાશકર્તાઓ માટે જ છે. અમે જાણીજોઈને ૧૮ વર્ષથી ઓછી વયના સગીરોનો ડેટા એકત્રિત કરતા નથી. જો કોઈ સગીર દ્વારા માહિતી અપાઈ હોય તો nyaysetupro@gmail.com પર સંપર્ક કરો.",
          ],
        },
        {
          id: "legal-disclosure",
          heading: "૧૩. કાયદેસરની જાહેરાતની આવશ્યકતાઓ",
          paragraphs: [
            "ભારતના પ્રવર્તમાન કાયદા, નામદાર કોર્ટના આદેશ, સરકારી કે પોલીસ/નિયમનકારી સત્તાધિકારીની કાયદેસરની વિનંતી મુજબ, અથવા છેતરપિંડી રોકવા અને પ્લેટફોર્મ તથા વપરાશકર્તાઓના અધિકારોની રક્ષા માટે જરૂરી હોય ત્યારે માહિતી જાહેર કરવી પડી શકે છે.",
          ],
        },
        {
          id: "changes",
          heading: "૧૪. આ ગોપનીયતા નીતિમાં ફેરફારો",
          paragraphs: [
            "સેવા કે કાયદાકીય જરૂરિયાતો મુજબ આ નીતિમાં સમયાંતરે સુધારા થઈ શકે છે. સુધારા સાથેની નવી તારીખ અહીં પ્રસિદ્ધ થશે. સુધારા પછી પણ એપનો ઉપયોગ ચાલુ રાખવો એ અપડેટ કરેલી નીતિની સ્વીકૃતિ ગણાશે.",
          ],
        },
        {
          id: "contact",
          heading: "૧૫. સંપર્ક અને ફરિયાદ નિવારણ (Grievance Redressal)",
          paragraphs: [
            "ગોપનીયતા સંબંધિત કોઈપણ પ્રશ્ન, ડેટા સુધારણા, એકાઉન્ટ ડિલીટ સહાય અથવા ફરિયાદ માટે અમારા સત્તાવાર ઈમેલ પર સંપર્ક કરો:",
            "સત્તાવાર સપોર્ટ અને ફરિયાદ ઈમેલ: nyaysetupro@gmail.com",
            "ઝડપી ચકાસણી માટે કૃપા કરીને તમારા રજિસ્ટર્ડ ઈમેલ પરથી લખો અથવા રજિસ્ટર્ડ મોબાઇલ નંબર / ટ્રાન્ઝેક્શન ID જણાવો.",
          ],
          actions: [
            { label: "nyaysetupro@gmail.com પર ઈમેલ કરો", type: "email", target: "mailto:nyaysetupro@gmail.com?subject=NyaySetu%20Pro%20Privacy%20%26%20Grievance%20Inquiry" },
            { label: "સપોર્ટ પેજ ખોલો", type: "route", target: "/support" },
          ],
        },
      ],
    },
  },

  terms: {
    key: "terms",
    en: {
      title: "Terms & Conditions",
      shortTitle: "Terms & Conditions",
      subtitle:
        "Rules, user responsibilities, legal-drafting disclaimers, credit terms, and governing law for using NyaySetu Pro.",
      jurisdictionBadge: "Governing Law: India",
      tocTitle: "Contents",
      sections: [
        {
          id: "acceptance",
          heading: "1. Acceptance of Terms",
          paragraphs: [
            "These Terms & Conditions ('Terms') govern your access to and use of NyaySetu Pro (https://nyaysetupro.in and our mobile applications). By registering, signing in, drafting documents, purchasing credits, or otherwise using the platform, you agree to be bound by these Terms and our Privacy Policy.",
            "If you do not agree with any part of these Terms, please discontinue using NyaySetu Pro.",
          ],
          actions: [
            { label: "Read Privacy Policy", type: "route", target: "/legal/privacy" },
          ],
        },
        {
          id: "about",
          heading: "2. About NyaySetu Pro",
          paragraphs: [
            "NyaySetu Pro is a digital software productivity and legal document-formatting tool created primarily for practicing advocates, legal practitioners, and law students in Gujarat and across India. It helps streamline repetitive template drafting, bilingual (English and Gujarati) document formatting, case record organization, and export to PDF, Word (.docx), LibreOffice (.odt), and PNG formats.",
          ],
        },
        {
          id: "eligibility",
          heading: "3. Eligibility and User Responsibilities",
          bullets: [
            "You must be at least 18 years of age and legally capable of entering into a binding agreement under Indian law.",
            "You confirm that all registration, professional (Bar Council/Sanad), and billing details you provide are truthful and belong to you or your authorized practice.",
            "You are solely responsible for obtaining necessary authorization from your clients or chambers before entering any client or third-party details into the platform.",
          ],
        },
        {
          id: "account-otp",
          heading: "4. Account Registration, OTP, Authentication, and Account Security",
          bullets: [
            "Authentication Methods: You may register and sign in via 10-digit Indian mobile number + OTP, password login, or supported Google Sign-In.",
            "OTP Verification: One-Time Passwords expire after 5 minutes (300 seconds) and are rate-limited to protect account security. You must never share OTP codes or login links with unauthorized persons.",
            "Account Security: Keep your password confidential and secure the devices on which your session remains active. Notify us immediately at nyaysetupro@gmail.com if you suspect unauthorized access.",
          ],
        },
        {
          id: "drafting-service",
          heading: "5. Legal Document Drafting Services and Template Limitations",
          subsections: [
            {
              title: "5.1 Software Drafting Assistance (Not Legal Counsel)",
              paragraphs: [
                "NyaySetu Pro provides structured template drafting tools, court/district catalogs, deterministic form auto-fill, and document layout formatting. The platform acts strictly as a clerical/drafting software utility.",
              ],
            },
            {
              title: "5.2 Document Templates and Their Limitations",
              bullets: [
                "Judicial formats, local court rules, administrative circulars, limitation periods, statutory amendments, stamp duty, court fee requirements, and case-specific facts vary across courts and jurisdictions.",
                "Standard templates in NyaySetu Pro may not address unusual facts, special statutory requirements, or localized High Court / District Court directives without manual editing.",
                "Exported Word (.docx) and LibreOffice (.odt) files can and should be edited further wherever your case demands tailored legal pleadings.",
              ],
            },
          ],
        },
        {
          id: "court-submissions",
          heading: "6. User Responsibility for Court Submissions and Official Filings",
          paragraphs: [
            "Every application, petition, affidavit, vakalatnama, draft, or legal document generated using NyaySetu Pro is prepared solely on the basis of the facts, selections, and instructions entered by the user.",
          ],
          bullets: [
            "Sole User Responsibility for Verification: Before filing, submitting, presenting, or relying upon any generated document before any court, tribunal, magistrate, police authority, government office, or other institution, the user is solely responsible for verifying its factual accuracy, completeness, legality, formatting, annexures/attachments, signatures, court fee/stamps, and suitability for the specific matter.",
            "Responsibility for Filing & Reliance: Any act of signing, filing, presenting, serving, or relying upon a generated document is entirely the user's own responsibility.",
            "No Court Acceptance or Outcome Guarantee: NyaySetu Pro, its owner, operator, developers, and service providers do not warrant or guarantee that any court, tribunal, or authority will accept, admit, approve, or act upon any generated document.",
            "Drafting Assistance — Not Legal Advice or Representation: NyaySetu Pro is a software document-preparation and drafting-assistance platform, not a law firm and not a substitute for independent legal advice or professional legal representation. Users should consult a qualified, enrolled Advocate whenever legally necessary.",
            "Statutory Carve-Out: Nothing in these Terms purports to exempt NyaySetu Pro from, or exclude or limit, any liability or statutory obligation that cannot legally be excluded or limited under applicable Indian law.",
          ],
        },
        {
          id: "no-advice",
          heading: "7. No Attorney-Client Relationship and Independent Legal Advice",
          bullets: [
            "No Attorney-Client Relationship: Using NyaySetu Pro, submitting case details into templates, or contacting nyaysetupro@gmail.com for software support does NOT create an attorney-client relationship between you and NyaySetu Pro or its operators.",
            "No Replacement for an Advocate: NyaySetu Pro does NOT provide legal advice, legal opinions, representation, or advocacy, and does NOT replace a qualified, enrolled Advocate.",
            "Independent Legal Advice: Non-advocate users must consult an enrolled Advocate or qualified legal professional for legal advice, statutory applicability, and courtroom representation before initiating or responding to legal proceedings.",
          ],
        },
        {
          id: "advocate-identity-misuse",
          heading: "8. Advocate Name, Identity, Credentials, and Signature Misuse",
          paragraphs: [
            "NyaySetu Pro enforces strict integrity standards regarding professional legal identities and credentials:",
          ],
          bullets: [
            "Strict Prohibition Without Authorization: Users must NOT enter, display, reproduce, impersonate, or use any advocate's name, Bar Council enrolment / Sanad number, signature, seal/stamp, professional identity, or credentials without proper lawful authorization.",
            "No False Attribution: Users must NOT create, format, or circulate documents that falsely suggest an advocate has drafted, approved, signed, represented, or authorized a document when that is not true.",
            "Legal Consequences Under Applicable Law: Any unauthorized or fraudulent use of an advocate's identity, enrolment number, or credentials is strictly prohibited and may attract civil, disciplinary, or penal consequences under applicable Indian law.",
            "User Responsibility for Authority & Accuracy: Any user who enters advocate names, enrolment numbers, signatures, or identity details is solely responsible for ensuring they hold valid lawful authority and permission, and bears full responsibility for all consequences arising from false, misleading, unauthorized, or fraudulent information supplied by them.",
            "No Liability for Independent User Misuse: NyaySetu Pro and its owner/operator are not responsible for unauthorized identity, credential, or signature information independently entered by users, subject always to obligations and liabilities that cannot legally be excluded under applicable law.",
            "Account Restriction & Lawful Cooperation: NyaySetu Pro reserves the right to restrict, suspend, or terminate accounts involved in suspected identity misuse and to cooperate with lawful orders or requests from courts, Bar Councils, or investigative authorities where appropriate.",
          ],
        },
        {
          id: "preview-protection",
          heading: "9. Document Preview Screen Protection and Platform Limitations",
          bullets: [
            "Android Devices: While sensitive document previews are actively displayed, NyaySetu Pro applies Android's native `FLAG_SECURE` window flag where supported to block OS screenshots, screen recordings, and Recent Apps preview thumbnails, removing protection when you leave the preview screen.",
            "iOS Devices: Where supported by Apple's operating system, active screen recording/mirroring capture state (`UIScreen.isCaptured` / `capturedDidChangeNotification`) and app-switcher protections are used to obscure sensitive preview content. However, ordinary system screenshots on iOS cannot be universally prevented by third-party apps, and NyaySetu Pro does not guarantee screenshot blocking on iOS.",
            "Web & Desktop Browsers: Document previews apply best-effort tab-visibility hiding, print deterrents, selection guards, and a subtle user watermark (containing masked user identifier and timestamp, never secrets). Client-side JavaScript, CSS, or UI controls cannot reliably prevent operating-system screenshots, external capture tools, or physical cameras.",
          ],
        },
        {
          id: "payments-credits",
          heading: "10. Credits, Plans, Payments, and Razorpay Processing",
          subsections: [
            {
              title: "10.1 Credit System and Website One-Time Plans",
              bullets: [
                "Credit Consumption: Each final document generation/download (PDF, DOCX, ODT, or PNG/ZIP) deducts 1 credit from your wallet (unless your account holds an active unlimited-access flag). Previewing applications or saving drafts consumes zero credits.",
                "Website Credit Packs & Consumption-Only Android App: Credit packs are offered strictly on our website (nyaysetupro.in) as one-time purchases in Indian Rupees (INR), with no automated recurring subscription auto-debits. The NyaySetu Pro Android app is consumption-only and does not offer in-app purchases or payment gateways; unused credits purchased on our website stay in your shared account wallet without a forced expiration date for consumption across the website and Android app.",
              ],
            },
            {
              title: "10.2 Website Razorpay Payment Processing",
              paragraphs: [
                "All credit pack purchases are processed online exclusively on our website (nyaysetupro.in) through Razorpay. You agree to pay the applicable displayed plan price in INR on the website. NyaySetu Pro never stores your card, netbanking, or UPI PIN details, and credits are issued after server-side Razorpay signature or webhook confirmation.",
              ],
            },
          ],
        },
        {
          id: "refunds",
          heading: "11. Refunds, Cancellations, and Failed Transactions",
          bullets: [
            "Automatic Credit Rollback on Generation Failure: If a technical error occurs on our server while generating your downloaded file after deducting 1 credit, that credit is automatically refunded to your NyaySetu Pro wallet.",
            "Consumed Credits: Credits already used to successfully generate and deliver a final document are non-refundable.",
            "Failed or Uncredited Razorpay Transactions: If money is debited from your bank/UPI during checkout without crediting your wallet, please do not initiate duplicate payments unnecessarily; contact nyaysetupro@gmail.com with your Razorpay Order ID / Payment ID and registered mobile/email so we can verify settlement status with Razorpay and either credit the wallet or assist with monetary refund processing.",
            "Cancellation & Monetary Refunds: Because credits are delivered digitally on our website on a pay-as-you-go basis and self-serve online monetary refunds are not automated, eligible duplicate or failed-payment refund requests reviewed through nyaysetupro@gmail.com are handled fairly in line with Razorpay and RBI settlement rules.",
          ],
          actions: [
            { label: "View Detailed Refund Policy", type: "route", target: "/legal/refund" },
          ],
        },
        {
          id: "prohibited",
          heading: "12. Prohibited Uses and Misuse",
          paragraphs: [
            "You agree NOT to use NyaySetu Pro to:",
          ],
          bullets: [
            "Draft, forge, impersonate, fabricate, or distribute unlawful, fraudulent, defamatory, or forged legal instruments.",
            "Impersonate an enrolled Advocate, fabricate a Bar Council / Sanad number, or mislead courts or clients.",
            "Attempt to bypass credit deductions, abuse OTP/referral/coupon promotions using fake accounts or multiple re-registrations, scrape templates, reverse-engineer APIs, or bypass authentication and Firestore security controls.",
            "Upload malicious payloads, overload servers with automated bots, or interfere with other users' access.",
          ],
        },
        {
          id: "ip-confidentiality",
          heading: "13. Intellectual Property Rights and User Content Confidentiality",
          bullets: [
            "Platform Intellectual Property: All software source code, UI design, branding ('NyaySetu Pro'), layout engines, template structures, and proprietary catalogs remain the intellectual property of NyaySetu Pro. You receive a limited, non-exclusive, revocable license to use them for legitimate drafting.",
            "User Ownership & Confidentiality: You retain all rights to the factual case details, party names, notes, and custom content you enter. We treat your case records and Vault inputs as confidential in accordance with our Privacy Policy.",
          ],
        },
        {
          id: "availability-thirdparty",
          heading: "14. Service Availability, Maintenance, and Third-Party Services",
          paragraphs: [
            "We strive for dependable uptime on NyaySetu Pro, but temporary interruptions may occur during maintenance, updates, hosting outages, or telecom disruptions. NyaySetu Pro relies on third-party infrastructure providers (Google Firebase, Vercel, Razorpay, and SMS/Google sign-in providers) and is not responsible for independent downtime or terms changes caused solely by external providers.",
          ],
        },
        {
          id: "suspension",
          heading: "15. Suspension and Termination of Accounts",
          bullets: [
            "By You: You may stop using the service or permanently delete your account anytime from Profile → Delete Account (`/delete-account`).",
            "By NyaySetu Pro: We reserve the right to temporarily suspend, disable, or ban accounts where we reasonably detect payment fraud, promo/referral abuse, illegal filings, advocate identity impersonation, security attacks, or serious violation of these Terms.",
          ],
        },
        {
          id: "liability-indemnity",
          heading: "16. Limitation of Liability and Indemnification",
          bullets: [
            "Limitation of Liability: To the extent permitted by applicable Indian law — and expressly excluding any liability that cannot legally be excluded or limited under applicable law — NyaySetu Pro and its operators shall not be liable for any indirect, incidental, consequential, punitive, or special damages, loss of briefs, missed limitation deadlines, rejected court filings, or professional disputes arising out of unreviewed drafts or user data errors. Where monetary liability cannot be excluded by law, our maximum aggregate liability for any claim related to the service shall not exceed the total INR amount paid by you to NyaySetu Pro in the preceding 12 months.",
            "Indemnification: To the extent permitted by law, you agree to indemnify and hold harmless NyaySetu Pro from third-party claims, regulatory penalties, or losses directly arising from your unlawful use of the platform, unauthorized entry of third-party personal data or advocate credentials, impersonation, or filing unverified documents.",
          ],
        },
        {
          id: "privacy-amendments",
          heading: "17. Privacy Policy Reference and Amendments to Terms",
          paragraphs: [
            "Your use of NyaySetu Pro is also governed by our Privacy Policy, which explains how data is collected and protected. We may update these Terms periodically by publishing the revised version with an updated 'Last Updated' date. Continued use of the platform after updated Terms take effect constitutes acceptance of the changes.",
          ],
        },
        {
          id: "governing-law",
          heading: "18. Governing Law and Jurisdiction in India",
          paragraphs: [
            "These Terms & Conditions and any dispute arising from or relating to NyaySetu Pro shall be governed by and construed in accordance with the laws of India, without regard to conflict-of-law principles. Subject to applicable consumer or statutory provisions, the competent courts in Gujarat, India shall have jurisdiction over disputes.",
          ],
        },
        {
          id: "contact-terms",
          heading: "19. Grievance Redressal and Contact Details",
          paragraphs: [
            "For questions regarding these Terms, billing disputes, failed transactions, identity misuse reports, or legal/grievance notices, contact our official support and grievance address:",
            "Official Email: nyaysetupro@gmail.com",
          ],
          actions: [
            { label: "Email nyaysetupro@gmail.com", type: "email", target: "mailto:nyaysetupro@gmail.com?subject=NyaySetu%20Pro%20Terms%20%26%20Billing%20Inquiry" },
            { label: "Open Support Page", type: "route", target: "/support" },
          ],
        },
      ],
    },
    gu: {
      title: "નિયમો અને શરતો (Terms & Conditions)",
      shortTitle: "નિયમો અને શરતો",
      subtitle:
        "NyaySetu Pro ના ઉપયોગ, વપરાશકર્તાની જવાબદારીઓ, દસ્તાવેજ ડ્રાફ્ટિંગ મર્યાદાઓ, ક્રેડિટ્સ અને ભારતીય કાયદાકીય નિયમો.",
      jurisdictionBadge: "લાગુ કાયદો: ભારત",
      tocTitle: "વિષય સૂચિ",
      sections: [
        {
          id: "acceptance",
          heading: "૧. શરતોની સ્વીકૃતિ",
          paragraphs: [
            "આ નિયમો અને શરતો ('શરતો') NyaySetu Pro (https://nyaysetupro.in અને મોબાઇલ એપ્સ) ના તમારા ઉપયોગને નિયંત્રિત કરે છે. એકાઉન્ટ બનાવીને, લૉગિન કરીને, દસ્તાવેજ બનાવીને કે ક્રેડિટ ખરીદીને તમે આ શરતો અને અમારી ગોપનીયતા નીતિ (Privacy Policy) સાથે સંમત થાઓ છો.",
            "જો તમે કોઈપણ શરત સાથે સંમત ન હો, તો કૃપા કરીને પ્લેટફોર્મનો ઉપયોગ બંધ કરો.",
          ],
          actions: [
            { label: "ગોપનીયતા નીતિ વાંચો", type: "route", target: "/legal/privacy" },
          ],
        },
        {
          id: "about",
          heading: "૨. NyaySetu Pro વિશે",
          paragraphs: [
            "NyaySetu Pro એ ગુજરાત અને ભારતના પ્રેક્ટિસિંગ એડવોકેટ્સ, કાનૂની વ્યવસાયિકો અને લૉ વિદ્યાર્થીઓ માટેનું સોફ્ટવેર ડ્રાફ્ટિંગ પ્લેટફોર્મ છે, જે ગુજરાતી અને અંગ્રેજી કોર્ટ અરજીઓના ઝડપી ટાઇપિંગ, ફોર્મેટિંગ, કેસ મેનેજમેન્ટ અને PDF/DOCX/ODT/PNG નિકાસમાં મદદ કરે છે.",
          ],
        },
        {
          id: "eligibility",
          heading: "૩. પાત્રતા અને વપરાશકર્તાની જવાબદારીઓ",
          bullets: [
            "આ સેવાનો ઉપયોગ કરવા માટે તમારી ઉંમર ઓછામાં ઓછી ૧૮ વર્ષ હોવી જરૂરી છે અને તમે ભારતીય કરાર કાયદા મુજબ સક્ષમ હોવા જોઈએ.",
            "રજિસ્ટ્રેશન, સનદ નંબર અને પ્રોફાઇલમાં આપેલી તમામ માહિતી સાચી હોવાની ખાતરી તમારી રહેશે.",
            "અસીલો કે તૃતીય પક્ષકારોની વિગતો દાખલ કરતા પહેલા તેમની યોગ્ય સંમતિ કે અધિકાર હોવાની જવાબદારી વપરાશકર્તાની રહેશે.",
          ],
        },
        {
          id: "account-otp",
          heading: "૪. એકાઉન્ટ નોંધણી, OTP, પ્રમાણીકરણ અને સુરક્ષા",
          bullets: [
            "તમે મોબાઇલ OTP, પાસવર્ડ અથવા Google Sign-In દ્વારા નોંધણી અને લૉગિન કરી શકો છો.",
            "OTP કોડ ૫ મિનિટમાં સમાપ્ત થાય છે; તમારો OTP કે પાસવર્ડ ક્યારેય અન્ય સાથે શેર કરવો નહીં.",
            "જો તમારા એકાઉન્ટના અનધિકૃત ઉપયોગની શંકા હોય, તો તરત જ nyaysetupro@gmail.com પર જાણ કરો.",
          ],
        },
        {
          id: "drafting-service",
          heading: "૫. કાનૂની દસ્તાવેજ ડ્રાફ્ટિંગ સેવાઓ અને ટેમ્પલેટની મર્યાદાઓ",
          subsections: [
            {
              title: "૫.૧ સોફ્ટવેર ડ્રાફ્ટિંગ સહાય (કાનૂની સલાહ નહીં)",
              paragraphs: [
                "NyaySetu Pro માત્ર કોર્ટ અરજીઓ અને ફોર્મ્સના ફોર્મેટિંગ અને ટાઇપિંગ માટેનું સોફ્ટવેર ટૂલ છે. તે કોઈ વકીલાત કે કાનૂની સલાહકાર સેવા નથી.",
              ],
            },
            {
              title: "૫.૨ ટેમ્પલેટની મર્યાદાઓ",
              bullets: [
                "દરેક કોર્ટની કાર્યપદ્ધતિ, સ્થાનિક નિયમો, સમયમર્યાદા (Limitation), સ્ટેમ્પ ડ્યુટી, કોર્ટ ફી અને કેસના તથ્યો અલગ હોય છે.",
                "તૈયાર ટેમ્પલેટ્સમાં દરેક વિશિષ્ટ કેસની પરિસ્થિતિ આપોઆપ સમાવિષ્ટ ન પણ હોય, તેથી જરૂર મુજબ Word/ODT માં સુધારા કરવાની જવાબદારી વપરાશકર્તાની છે.",
              ],
            },
          ],
        },
        {
          id: "court-submissions",
          heading: "૬. કોર્ટમાં રજૂઆત અને અધિકૃત ફાઇલિંગ માટે વપરાશકર્તાની જવાબદારી",
          paragraphs: [
            "NyaySetu Pro નો ઉપયોગ કરીને તૈયાર કરવામાં આવેલી દરેક અરજી, પિટિશન, સોગંદનામું, વકીલાતનામું, ડ્રાફ્ટ કે અન્ય કોઈપણ કાનૂની દસ્તાવેજ સંપૂર્ણપણે વપરાશકર્તા દ્વારા દાખલ કરવામાં આવેલી માહિતી અને સૂચનાઓના આધારે તૈયાર થાય છે.",
          ],
          bullets: [
            "ફાઇલ કરતા પહેલા સંપૂર્ણ ચકાસણીની જવાબદારી: કોઈપણ કોર્ટ, ટ્રિબ્યુનલ, મેજિસ્ટ્રેટ, પોલીસ અધિકારી, સરકારી કચેરી અથવા અન્ય સંસ્થા સમક્ષ દસ્તાવેજ રજૂ કરતા, ફાઇલ કરતા કે તેના પર આધાર રાખતા પહેલા તે દસ્તાવેજની હકીકતલક્ષી ચોકસાઈ, પૂર્ણતા, કાયદેસરતા, ફોર્મેટિંગ, જોડાણો (Attachments), સહીઓ, કોર્ટ ફી/સ્ટેમ્પ અને યોગ્યતા ચકાસવાની સંપૂર્ણ જવાબદારી વપરાશકર્તાની રહેશે.",
            "રજૂઆત અને આધારની જવાબદારી: કોઈપણ તૈયાર દસ્તાવેજ પર સહી કરવા, તેને રજૂ કરવા, ફાઇલ કરવા કે તેનો ઉપયોગ કરવાનું કાર્ય સંપૂર્ણપણે વપરાશકર્તાની પોતાની જવાબદારી છે.",
            "કોર્ટ સ્વીકૃતિ કે હુકમની કોઈ ખાતરી નહીં: NyaySetu Pro, તેના માલિક, સંચાલક, ડેવલપર્સ અથવા સેવા પ્રદાતાઓ કોઈ ખાતરી કે ગેરંટી આપતા નથી કે તૈયાર કરેલો દસ્તાવેજ કોઈ કોર્ટ કે સત્તાધિકારી દ્વારા સ્વીકારાશે, મંજૂર થશે કે તેના પર કાર્યવાહી થશે.",
            "ડ્રાફ્ટિંગ સહાયક પ્લેટફોર્મ — કાનૂની સલાહ નહીં: NyaySetu Pro એ માત્ર દસ્તાવેજ તૈયાર કરવા અને ડ્રાફ્ટિંગમાં સહાય કરતું સોફ્ટવેર પ્લેટફોર્મ છે, તે સ્વતંત્ર કાનૂની સલાહ કે વ્યાવસાયિક પ્રતિનિધિત્વનો વિકલ્પ નથી. કાયદેસર રીતે જરૂરી હોય ત્યારે વપરાશકર્તાઓએ લાયકાત ધરાવતા એડવોકેટની સલાહ લેવી જોઈએ.",
            "કાયદેસર જવાબદારી અંગે સ્પષ્ટતા: આ શરતોની કોઈપણ જોગવાઈ ભારતના લાગુ કાયદા હેઠળ જે જવાબદારી કાયદેસર રીતે બાકાત કે મર્યાદિત કરી શકાય તેમ ન હોય તેને દૂર કરતી નથી.",
          ],
        },
        {
          id: "no-advice",
          heading: "૭. કોઈ એડવોકેટ-ક્લાયન્ટ સંબંધ નહીં અને સ્વતંત્ર કાનૂની સલાહ",
          bullets: [
            "કોઈ એડવોકેટ-ક્લાયન્ટ સંબંધ નહીં: NyaySetu Pro નો ઉપયોગ કરવાથી, ટેમ્પલેટમાં કેસ વિગતો ભરવાથી અથવા સોફ્ટવેર સપોર્ટ માટે nyaysetupro@gmail.com પર સંપર્ક કરવાથી તમારી અને NyaySetu Pro અથવા તેના સંચાલકો વચ્ચે વકીલ-અસીલ (Attorney-Client) સંબંધ બનતો નથી.",
            "એડવોકેટનો વિકલ્પ નહીં: NyaySetu Pro કોઈ કાનૂની સલાહ, કાનૂની અભિપ્રાય કે કોર્ટ પ્રતિનિધિત્વ આપતું નથી અને લાયકાત ધરાવતા એડવોકેટનું સ્થાન લેતું નથી.",
            "સ્વતંત્ર કાનૂની સલાહ: વકીલ ન હોય તેવા વપરાશકર્તાઓએ કોઈપણ કાનૂની કાર્યવાહી કરતા પહેલા નોંધાયેલા એડવોકેટ પાસેથી સ્વતંત્ર કાનૂની સલાહ અવશ્ય લેવી.",
          ],
        },
        {
          id: "advocate-identity-misuse",
          heading: "૮. એડવોકેટનું નામ, ઓળખ, સનદ અને સહીના દુરુપયોગ પર પ્રતિબંધ",
          paragraphs: [
            "કાનૂની વ્યવસાયિકોની ઓળખ અને સનદની પવિત્રતા જાળવવા માટે NyaySetu Pro કડક નિયમોનું પાલન કરે છે:",
          ],
          bullets: [
            "અધિકૃત મંજૂરી વગર ઉપયોગ પર સખત પ્રતિબંધ: વપરાશકર્તાઓએ યોગ્ય કાયદેસરની મંજૂરી કે અધિકાર વગર કોઈપણ એડવોકેટનું નામ, બાર કાઉન્સિલ / સનદ નંબર, સહી, સિક્કો/મોહર, વ્યાવસાયિક ઓળખ અથવા પ્રમાણપત્રો દાખલ કરવા, દર્શાવવા, નકલ કરવા કે તેનો ઉપયોગ કરવો નહીં.",
            "ખોટી રજૂઆત પર પ્રતિબંધ: જ્યાં હકીકતમાં એડવોકેટ દ્વારા દસ્તાવેજ તૈયાર, મંજૂર, સહી કે અધિકૃત ન થયો હોય, ત્યાં તેમનું નામ બતાવતો ખોટો દસ્તાવેજ બનાવવો કે રજૂ કરવો સખત પ્રતિબંધિત છે.",
            "લાગુ ભારતીય કાયદા હેઠળ પરિણામો: એડવોકેટની ઓળખ કે credentials નો કોઈપણ અનધિકૃત અથવા છેતરપિંડીયુક્ત ઉપયોગ સખત પ્રતિબંધિત છે અને તે લાગુ ભારતીય કાયદા હેઠળ દીવાની, શિસ્તભંગના અથવા દંડનીય કાયદેસર પરિણામોને આકર્ષી શકે છે.",
            "કાયદેસર અધિકારની ખાતરીની જવાબદારી: આવી વિગતો દાખલ કરનાર વપરાશકર્તા પોતે એ ખાતરી કરવા માટે જવાબદારી ધરાવે છે કે તેમની પાસે યોગ્ય કાયદેસર અધિકાર અને પરવાનગી છે; ખોટી, ગેરમાર્ગે દોરનારી કે અનધિકૃત માહિતી આપવાથી ઉદ્ભવતા તમામ પરિણામોની જવાબદારી વપરાશકર્તાની રહેશે.",
            "સ્વતંત્ર દુરુપયોગ માટે પ્લેટફોર્મની જવાબદારી નહીં: વપરાશકર્તા દ્વારા સ્વતંત્ર રીતે દાખલ કરાયેલી અનધિકૃત ઓળખ કે સનદ વિગતો માટે NyaySetu Pro અને તેના માલિક જવાબદાર રહેશે નહીં (લાગુ કાયદા હેઠળ બાકાત ન કરી શકાય તેવી જવાબદારીઓને આધીન).",
            "એકાઉન્ટ પ્રતિબંધ અને તપાસમાં સહકાર: NyaySetu Pro શંકાસ્પદ ઓળખ દુરુપયોગના કિસ્સામાં એકાઉન્ટ પ્રતિબંધિત કે બંધ કરવાનો અને યોગ્ય હોય ત્યાં કોર્ટ, બાર કાઉન્સિલ કે કાયદેસરની તપાસમાં સહકાર આપવાનો અધિકાર અનામત રાખે છે.",
          ],
        },
        {
          id: "preview-protection",
          heading: "૯. દસ્તાવેજ પ્રીવ્યૂ સ્ક્રીન સુરક્ષા અને પ્લેટફોર્મની મર્યાદાઓ",
          bullets: [
            "Android ઉપકરણો: સંવેદનશીલ દસ્તાવેજ પ્રીવ્યૂ ખુલ્લો હોય ત્યારે Android ની `FLAG_SECURE` સુવિધા દ્વારા સ્ક્રીનશોટ, સ્ક્રીન રેકોર્ડિંગ અને Recent Apps થંબનેલ પર અવરોધ લાગુ કરવામાં આવે છે, અને પ્રીવ્યૂ છોડતા તે દૂર થાય છે.",
            "iOS ઉપકરણો: જ્યાં Apple ઓપરેટિંગ સિસ્ટમ સપોર્ટ કરે છે ત્યાં સક્રિય સ્ક્રીન રેકોર્ડિંગ/મિરરિંગ (`UIScreen.isCaptured`) અને એપ-સ્વિચર દરમિયાન દસ્તાવેજ ઢાંકવામાં આવે છે. જોકે iOS પર સામાન્ય સિસ્ટમ સ્ક્રીનશોટ્સ તૃતીય-પક્ષ એપ્સ દ્વારા સાર્વત્રિક રીતે રોકી શકાતા નથી, અને NyaySetu Pro iOS પર સ્ક્રીનશોટ બ્લોકિંગની સંપૂર્ણ ગેરંટી આપતું નથી.",
            "વેબ અને ડેસ્કટોપ બ્રાઉઝર્સ: ટેબ છુપાવવા, પ્રિન્ટ નિયંત્રણો, ટેક્સ્ટ પસંદગી અટકાવવા અને વપરાશકર્તા-ઓળખ વોટરમાર્ક (માસ્ક્ડ નંબર/ઈમેલ અને સમય — કોઈ પાસવર્ડ કે ટોકન નહીં) જેવા શ્રેષ્ઠ પ્રયાસો લાગુ થાય છે. બ્રાઉઝર JavaScript કે CSS દ્વારા OS-સ્તરના સ્ક્રીનશોટ્સ કે બાહ્ય કેમેરા રેકોર્ડિંગને વિશ્વસનીય રીતે રોકી શકાતા નથી.",
          ],
        },
        {
          id: "payments-credits",
          heading: "૧૦. ક્રેડિટ્સ, પ્લાન્સ, વેબસાઇટ પેમેન્ટ્સ અને Razorpay પ્રોસેસિંગ",
          bullets: [
            "ક્રેડિટ વપરાશ: જ્યારે તમે વેબસાઇટ કે Android એપ દ્વારા ફાઇનલ દસ્તાવેજ (PDF/DOCX/ODT/PNG) જનરેટ અને ડાઉનલોડ કરો ત્યારે જ ૧ ક્રેડિટ કપાય છે (અનલિમિટેડ એક્સેસ સિવાય). પ્રિવ્યુ જોવામાં કે ડ્રાફ્ટ સેવ કરવામાં ક્રેડિટ કપાતી નથી.",
            "વેબસાઇટ પર ખરીદી અને Android વપરાશ-માત્ર મોડેલ: ક્રેડિટ પેક્સ ફક્ત અમારી વેબસાઇટ (nyaysetupro.in) પર INR માં એક-વખતના (One-time) પેક્સ તરીકે ઉપલબ્ધ છે; કોઈ આપોઆપ કપાતું રિકરિંગ સબ્સ્ક્રિપ્શન ચાલુ નથી. NyaySetu Pro Android એપ માત્ર વપરાશ (consumption-only) માટે છે જેમાં કોઈ ઇન-એપ ખરીદી કે પેમેન્ટ ગેટવે નથી; વેબસાઇટ પર ખરીદેલી વણવપરાયેલી ક્રેડિટ્સ તમારા વૉલેટમાં જમા રહે છે અને તે જ એકાઉન્ટથી Android એપ અને વેબસાઇટ પર વાપરી શકાય છે.",
            "Razorpay પ્રોસેસિંગ (માત્ર વેબસાઇટ): તમામ ઓનલાઇન પેમેન્ટ વેબસાઇટ (nyaysetupro.in) પર Razorpay દ્વારા પ્રોસેસ થાય છે. અમે ક્યારેય તમારા કાર્ડ, નેટબેન્કિંગ કે UPI PIN સાચવતા નથી.",
          ],
        },
        {
          id: "refunds",
          heading: "૧૧. રિફંડ, રદ કરવું (Cancellation) અને નિષ્ફળ ટ્રાન્ઝેક્શન્સ",
          bullets: [
            "ટેકનિકલ ખામીમાં ઓટો-રોલબેક: જો ક્રેડિટ કપાયા પછી સર્વરની ટેકનિકલ ખામીથી દસ્તાવેજ ડાઉનલોડ ન થાય, તો તે ક્રેડિટ આપોઆપ વૉલેટમાં પરત આવે છે.",
            "વપરાયેલી ક્રેડિટ્સ: સફળતાપૂર્વક દસ્તાવેજ ડાઉનલોડ થયા બાદ વપરાયેલી ક્રેડિટ રિફંડપાત્ર નથી.",
            "નિષ્ફળ કે અટકેલું પેમેન્ટ: જો બેંક/UPI માંથી પૈસા કપાયા હોય અને ક્રેડિટ જમા ન થઈ હોય, તો Order ID / Payment ID સાથે nyaysetupro@gmail.com પર સંપર્ક કરો જેથી Razorpay સાથે વેરિફાય કરીને ક્રેડિટ કે યોગ્ય રિફંડની કાર્યવાહી થઈ શકે.",
          ],
          actions: [
            { label: "રિફંડ નીતિ વિગતે જુઓ", type: "route", target: "/legal/refund" },
          ],
        },
        {
          id: "prohibited",
          heading: "૧૨. પ્રતિબંધિત ઉપયોગો અને દુરુપયોગ",
          bullets: [
            "બનાવટી દસ્તાવેજો બનાવવા, ખોટા વકીલ બની ઓળખ આપવી કે છેતરપિંડી માટે પ્લેટફોર્મનો ઉપયોગ કરવો પ્રતિબંધિત છે.",
            "નકલી એકાઉન્ટ બનાવી ફ્રી ક્રેડિટ્સ કે રેફરલ લાભો લેવા, OTP દુરુપયોગ, બોટ્સ ચલાવવા કે API/સુરક્ષા નિયમો તોડવા સખત મનાઈ છે.",
          ],
        },
        {
          id: "ip-confidentiality",
          heading: "૧૩. બૌદ્ધિક સંપદા અને વપરાશકર્તાના દસ્તાવેજોની ગોપનીયતા",
          bullets: [
            "NyaySetu Pro નો સોફ્ટવેર કોડ, ડિઝાઇન, બ્રાન્ડિંગ અને ટેમ્પલેટ સ્ટ્રક્ચર NyaySetu Pro ની બૌદ્ધિક સંપદા છે.",
            "તમે દાખલ કરેલા કેસની હકીકતો અને કન્ટેન્ટ પર તમારો અધિકાર રહે છે અને અમારી ગોપનીયતા નીતિ મુજબ તે ગોપનીય રાખવામાં આવે છે.",
          ],
        },
        {
          id: "availability-thirdparty",
          heading: "૧૪. સેવાની ઉપલબ્ધતા, જાળવણી અને તૃતીય-પક્ષ સેવાઓ",
          paragraphs: [
            "મેન્ટેનન્સ, અપડેટ્સ કે બાહ્ય સર્વર/ટેલિકોમ ખામી દરમિયાન સેવામાં અસ્થાયી વિક્ષેપ આવી શકે છે. Firebase, Vercel, Razorpay કે SMS/Google જેવી બાહ્ય સેવાઓના વિક્ષેપ માટે પ્લેટફોર્મ જવાબદાર રહેશે નહીં.",
          ],
        },
        {
          id: "suspension",
          heading: "૧૫. એકાઉન્ટનું સસ્પેન્શન અને સમાપ્તિ",
          bullets: [
            "તમે ગમે ત્યારે Profile → Delete Account (`/delete-account`) પરથી તમારું એકાઉન્ટ બંધ કરી શકો છો.",
            "પેમેન્ટ છેતરપિંડી, નિયમ ભંગ, ગેરકાયદેસર પ્રવૃત્તિ, એડવોકેટ ઓળખ દુરુપયોગ કે સુરક્ષા જોખમ જણાતા NyaySetu Pro કોઈ એકાઉન્ટને સસ્પેન્ડ કે બ્લોક કરી શકે છે.",
          ],
        },
        {
          id: "liability-indemnity",
          heading: "૧૬. જવાબદારીની મર્યાદા અને ક્ષતિપૂર્તિ (Indemnification)",
          bullets: [
            "લાગુ ભારતીય કાયદા હેઠળ માન્ય મર્યાદા સુધી — અને કાયદેસર રીતે બાકાત ન કરી શકાય તેવી જવાબદારીઓને સ્પષ્ટપણે જાળવી રાખીને — ચકાસણી વગર ફાઇલ કરેલા દસ્તાવેજો, સમયમર્યાદા ચૂકી જવી કે વપરાશકર્તાની ડેટા ભૂલોથી થતા આડકતરા કે પરિણામલક્ષી નુકસાન માટે NyaySetu Pro જવાબદાર રહેશે નહીં. જ્યાં કાયદેસર રીતે મર્યાદા શક્ય હોય ત્યાં કુલ જવાબદારી છેલ્લા ૧૨ મહિનામાં તમે ચૂકવેલી રકમ સુધી મર્યાદિત રહેશે.",
            "પ્લેટફોર્મના ગેરકાયદેસર ઉપયોગ, અનધિકૃત ડેટા/સનદ એન્ટ્રી કે ખોટી ઓળખથી થતા કોઈપણ દાવા કે નુકસાન સામે NyaySetu Pro ને ક્ષતિપૂર્તિ આપવા વપરાશકર્તા બંધાયેલા રહેશે.",
          ],
        },
        {
          id: "privacy-amendments",
          heading: "૧૭. ગોપનીયતા નીતિનો સંદર્ભ અને શરતોમાં સુધારા",
          paragraphs: [
            "ડેટા સુરક્ષા માટે અમારી ગોપનીયતા નીતિ લાગુ પડે છે. અમે આ શરતોમાં સમયાંતરે સુધારા કરી શકીએ છીએ; અપડેટ પછી ઉપયોગ ચાલુ રાખવાથી નવી શરતો સ્વીકારાયેલી ગણાશે.",
          ],
        },
        {
          id: "governing-law",
          heading: "૧૮. ભારતમાં લાગુ કાયદો અને ન્યાયક્ષેત્ર",
          paragraphs: [
            "આ નિયમો અને શરતો ભારતના કાયદા હેઠળ સંચાલિત રહેશે અને કોઈપણ વિવાદ ભારતનાં ગુજરાત રાજ્યની સક્ષમ અદાલતોના ન્યાયક્ષેત્રને આધીન રહેશે.",
          ],
        },
        {
          id: "contact-terms",
          heading: "૧૯. ફરિયાદ નિવારણ અને સંપર્ક વિગતો",
          paragraphs: [
            "શરતો, બિલિંગ, નિષ્ફળ પેમેન્ટ, ઓળખ દુરુપયોગની ફરિયાદ અથવા કાયદેસર સંપર્ક માટે સત્તાવાર ઈમેલ:",
            "સત્તાવાર ઈમેલ: nyaysetupro@gmail.com",
          ],
          actions: [
            { label: "nyaysetupro@gmail.com પર ઈમેલ કરો", type: "email", target: "mailto:nyaysetupro@gmail.com?subject=NyaySetu%20Pro%20Terms%20%26%20Billing%20Inquiry" },
            { label: "સપોર્ટ પેજ ખોલો", type: "route", target: "/support" },
          ],
        },
      ],
    },
  },

  refund: {
    key: "refund",
    en: {
      title: "Refund & Credit Policy",
      shortTitle: "Refund Policy",
      subtitle:
        "Clear rules for credit consumption, automatic rollback on generation errors, failed Razorpay transactions, and refund requests.",
      jurisdictionBadge: "INR Billing & Razorpay",
      tocTitle: "Contents",
      sections: [
        {
          id: "credit-usage",
          heading: "1. Credit Consumption Policy",
          bullets: [
            "1 credit is deducted only when you generate and download a final output document (PDF, Word DOCX, LibreOffice ODT, or PNG/ZIP), unless your account carries unlimited access.",
            "Opening templates, editing inputs, saving server drafts, and previewing your application consume 0 credits.",
          ],
        },
        {
          id: "auto-rollback",
          heading: "2. Automatic Credit Rollback on Technical Failures",
          paragraphs: [
            "If our server encounters an error while generating your document file after deducting 1 credit, that 1 credit is automatically rolled back to your wallet balance along with a refund entry in your transaction log.",
          ],
        },
        {
          id: "failed-tx",
          heading: "3. Failed or Uncredited Razorpay Transactions",
          paragraphs: [
            "All credit pack purchases are processed in INR exclusively on our website (nyaysetupro.in) via Razorpay, and purchased wallet credits are consumed inside the Android app and website with the same account. Occasionally, bank or UPI network delays can cause an amount to be debited before instant confirmation reaches your account.",
            "Verified Razorpay `payment.captured` webhooks reconcile delayed confirmations automatically. If credits still do not reflect in your wallet, email nyaysetupro@gmail.com with your registered mobile number, email, Razorpay Order ID, and Payment ID so we can verify settlement status and reconcile or process a refund.",
          ],
        },
        {
          id: "unused-refunds",
          heading: "4. Unused Credits, Cancellations, and Monetary Refunds",
          bullets: [
            "Unused Purchased Credits: Remaining credit balances in active wallets do not carry an automated expiration cutoff and stay ready for future document downloads.",
            "Consumed Credits: Credits consumed for a successfully generated and delivered document are non-refundable.",
            "Monetary Refunds & Cancellations: NyaySetu Pro currently sells one-time credit packs exclusively on our website (nyaysetupro.in) rather than recurring auto-debit subscriptions. Self-serve monetary cancellations are not automated; duplicate debits or verified failed-payment claims reported to nyaysetupro@gmail.com are reviewed promptly for settlement reversal via Razorpay.",
          ],
          actions: [
            { label: "Email nyaysetupro@gmail.com", type: "email", target: "mailto:nyaysetupro@gmail.com?subject=NyaySetu%20Pro%20Payment%20or%20Refund%20Inquiry" },
            { label: "Read Terms & Conditions", type: "route", target: "/legal/terms" },
          ],
        },
      ],
    },
    gu: {
      title: "રિફંડ અને ક્રેડિટ નીતિ (Refund Policy)",
      shortTitle: "રિફંડ નીતિ",
      subtitle:
        "ક્રેડિટ વપરાશ, નિષ્ફળ જનરેશન પર ઓટોમેટિક રિફંડ, અટકેલા Razorpay પેમેન્ટ અને સહાય અંગે સ્પષ્ટ નિયમો.",
      jurisdictionBadge: "INR બિલિંગ અને Razorpay",
      tocTitle: "વિષય સૂચિ",
      sections: [
        {
          id: "credit-usage",
          heading: "૧. ક્રેડિટ વપરાશ નીતિ",
          bullets: [
            "અનલિમિટેડ એક્સેસ સિવાય, જ્યારે તમે ફાઇનલ દસ્તાવેજ (PDF, DOCX, ODT કે PNG/ZIP) ડાઉનલોડ કરો ત્યારે જ ૧ ક્રેડિટ વપરાય છે.",
            "ટેમ્પલેટ ખોલવા, વિગતો સુધારવા, ડ્રાફ્ટ સેવ કરવા કે પ્રિવ્યુ જોવામાં કોઈ ક્રેડિટ કપાતી નથી.",
          ],
        },
        {
          id: "auto-rollback",
          heading: "૨. ટેકનિકલ ખામીમાં ઓટોમેટિક ક્રેડિટ રિફંડ",
          paragraphs: [
            "જો ક્રેડિટ કપાયા પછી સર્વરની ટેકનિકલ ખામીને કારણે દસ્તાવેજ ન બને, તો તે ૧ ક્રેડિટ તરત જ તમારા વૉલેટમાં આપોઆપ પરત જમા કરી દેવામાં આવે છે.",
          ],
        },
        {
          id: "failed-tx",
          heading: "૩. નિષ્ફળ અથવા અટકેલા Razorpay ટ્રાન્ઝેક્શન્સ",
          paragraphs: [
            "તમામ ક્રેડિટ પેક ખરીદી ફક્ત અમારી વેબસાઇટ (nyaysetupro.in) પર INR માં Razorpay દ્વારા થાય છે; Android એપ માત્ર વપરાશ (consumption-only) માટે છે જ્યાં વેબસાઇટ પર ખરીદેલા ક્રેડિટ્સ તે જ એકાઉન્ટથી લૉગિન કરીને વાપરી શકાય છે. જો બેંક કે UPI નેટવર્ક વિલંબને કારણે રકમ કપાઈ હોય અને ક્રેડિટ ન દેખાય, તો Razorpay Order ID, Payment ID અને તમારા રજિસ્ટર્ડ મોબાઇલ/ઈમેલ સાથે nyaysetupro@gmail.com પર ઈમેલ કરો.",
          ],
        },
        {
          id: "unused-refunds",
          heading: "૪. વણવપરાયેલી ક્રેડિટ્સ અને નાણાકીય રિફંડ",
          bullets: [
            "વૉલેટમાં બાકી રહેલી વણવપરાયેલી ક્રેડિટ્સ સમયમર્યાદા વગર ઉપયોગ માટે ઉપલબ્ધ રહે છે.",
            "સફળતાપૂર્વક ડાઉનલોડ થયેલા દસ્તાવેજ માટે વપરાયેલી ક્રેડિટ રિફંડપાત્ર નથી.",
            "ડુપ્લિકેટ કે નિષ્ફળ પેમેન્ટના માન્ય દાવાઓ nyaysetupro@gmail.com પર ચકાસણી બાદ Razorpay નિયમો મુજબ ઉકેલવામાં આવે છે.",
          ],
          actions: [
            { label: "nyaysetupro@gmail.com પર ઈમેલ કરો", type: "email", target: "mailto:nyaysetupro@gmail.com?subject=NyaySetu%20Pro%20Payment%20or%20Refund%20Inquiry" },
            { label: "નિયમો અને શરતો વાંચો", type: "route", target: "/legal/terms" },
          ],
        },
      ],
    },
  },
};
