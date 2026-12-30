import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router, useLocalSearchParams } from "expo-router";

import { Button } from "@/src/components/Button";
import { Field } from "@/src/components/Field";
import { Dropdown } from "@/src/components/Dropdown";
import { DateField } from "@/src/components/DateField";
import { formatDateDisplay, isISODate } from "@/src/utils/date";
import { formatAdvocateName } from "@/src/utils/advocate";
import {
  applyVakalatnamaFieldUpdate,
  initVakalatnamaSigningState,
  resolveVakalatnamaDefaultSigningName,
  resolveVakalatnamaPartySide,
} from "@/src/utils/vakalatnama";
import {
  applyCourtDocValues,
  getMissingCustomCourtField,
  isOtherCourtSelected,
  resolveCustomCourtLabel,
} from "@/src/utils/customCourt";
import {
  applyCaseTypeDocValues,
  getCustomCaseTypeFieldMeta,
  getCustomCaseTypeValidationMessage,
  getMissingCustomCaseTypeField,
  isOtherCaseTypeSelected,
  normalizeRestoredCaseTypeValues,
  sanitizeCaseTypeFormValuesForSave,
} from "@/src/utils/customCaseType";
import { openSavedDocument, saveDocumentDetailed, shareDocumentFile } from "@/src/utils/download";
import { useTheme } from "@/src/theme/ThemeContext";
import { useAuth } from "@/src/context/AuthContext";
import { KeyboardAwareScrollView } from "@/src/components/KeyboardAwareScrollView";
import { api } from "@/src/api/client";
import { catalogCache } from "@/src/services/catalogCache";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { ErrorBoundary } from "@/src/components/ErrorBoundary";
import { resolveTemplateId } from "@/src/data/templateCatalogPairs";
import { PlanPurchaseModal } from "@/src/components/PlanPurchaseModal";
import { LanguageSelectModal } from "@/src/components/LanguageSelectModal";
import { ActualPdfViewer, BlocksPaperPreview } from "@/src/components/ActualPdfViewer";
import { ProtectedDocumentPreview } from "@/src/components/ProtectedDocumentPreview";
import { HybridDateInput } from "@/src/components/HybridDateInput";
import { EvidenceRowsField } from "@/src/components/EvidenceRowsField";
import {
  createEmptyEvidenceRow,
  isCertifiedUncertifiedCopyTemplate,
  isDastavejiPuravaListTemplate,
  isSogandnamuNakalMateTemplate,
  isWithdrawPurshisTemplate,
  parsePositiveCopyCount,
  resolveCertUncertDateTypeLabel,
  resolveCertUncertReasonText,
  resolveCopyPurposeText,
  resolveCopyTypeLabel,
  resolveEvidenceAdvocateRole,
  resolveEvidenceSignatureText,
  resolveLocalizedPlaceFromMaster,
  resolveWithdrawPurshisSignatureText,
  sanitizeEvidenceRows,
  validateEvidenceRows,
} from "@/src/utils/documentaryEvidence";
import { safeBack } from "@/src/utils/navigation";
import { applyTemplateDropdownDependencies } from "@/src/utils/dropdown";

type Step = "fields" | "preview" | "output";

const BASE_FIELD_KEYS = new Set([
  "district",
  "taluka",
  "court",
  "court_name",
  "case_type",
  "case_number",
  "party_name",
  "party_role",
  "opposite_party",
  "opposite_party_role",
  "party_1_name",
  "party_1_role",
  "party_2_name",
  "party_2_role",
  "place",
  "advocate_name",
  "advocate_qualification",
  "advocate_address",
  "advocate_mobile",
  "advocate_enrollment_number",
  "advocate_enrollment_no",
  "advocate_sanad_no",
  "sanad_number",
  "bar_council_no",
  "advocate_email",
  "party_signature_name",
]);

const PARTY_1_ROLES = [
  { value: "complainant", label_en: "Complainant", label_gu: "ફરીયાદી" },
  { value: "applicant", label_en: "Applicant", label_gu: "અરજદાર" },
  { value: "plaintiff", label_en: "Plaintiff", label_gu: "વાદી" },
];

const PARTY_2_ROLES = [
  { value: "accused", label_en: "Accused", label_gu: "આરોપી" },
  { value: "opponent", label_en: "Opponent / Respondent", label_gu: "સામાવાળા" },
  { value: "defendant", label_en: "Defendant", label_gu: "પ્રતિવાદી" },
];

const NORMALIZE_ROLE_MAP: Record<string, string> = {
  plaintiff: "plaintiff",
  defendant: "defendant",
  applicant: "applicant",
  opponent: "opponent",
  complainant: "complainant",
  accused: "accused",
  "વાદી": "plaintiff",
  "પ્રતિવાદી": "defendant",
  "અરજદાર": "applicant",
  "સામાવાળા": "opponent",
  "સામેવાળા": "opponent",
  "ફરિયાદી": "complainant",
  "ફરીયાદી": "complainant",
  "આરોપી": "accused",
  Plaintiff: "plaintiff",
  Defendant: "defendant",
  Applicant: "applicant",
  Opponent: "opponent",
  Respondent: "opponent",
  Complainant: "complainant",
  Accused: "accused",
};

function getAdvocateDesignation(roleStr: string, lang: "gu" | "en", templateId?: string): string {
  const r = String(roleStr || "").trim();
  if (!r) return "";
  let roleGu = r;
  let roleEn = r;
  if (r === "complainant" || r === "ફરીયાદી") { roleGu = "ફરીયાદી"; roleEn = "Complainant"; }
  else if (r === "applicant" || r === "અરજદાર") { roleGu = "અરજદાર"; roleEn = "Applicant"; }
  else if (r === "plaintiff" || r === "વાદી") { roleGu = "વાદી"; roleEn = "Plaintiff"; }
  else if (r === "accused" || r === "આરોપી") { roleGu = "આરોપી"; roleEn = "Accused"; }
  else if (r === "opponent" || r === "respondent" || r === "સામાવાળા") { roleGu = "સામાવાળા"; roleEn = "Opponent"; }
  else if (r === "defendant" || r === "પ્રતિવાદી") { roleGu = "પ્રતિવાદી"; roleEn = "Defendant"; }
  if (lang === "gu") {
    if (templateId === "fs_right_reopen_application" && roleGu === "આરોપી") {
      return "આરોપીના";
    }
    return `${roleGu} ના એડવોકેટ`;
  }
  return `Advocate for ${roleEn}`;
}

function RoleChips({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: string; label: string }[];
  value: string;
  onChange: (v: string) => void;
}) {
  const { colors } = useTheme();
  return (
    <View style={{ marginBottom: Spacing.md }}>
      <Text style={[styles.fieldLbl, { color: colors.onSurfaceSecondary }]}>{label}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: Spacing.sm }}>
        {options.map((o) => {
          const active = value === o.value;
          return (
            <Pressable
              key={o.value}
              testID={`role-chip-${o.value}`}
              onPress={() => onChange(o.value)}
              style={[
                styles.langChip,
                {
                  backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary,
                  borderColor: active ? colors.brandPrimary : colors.border,
                  minHeight: 40,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontWeight: "700" }}>{o.label}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

export default function TemplateApplication() {
  const { colors } = useTheme();
  const { user } = useAuth();
  const { isDesktop } = useResponsive();
  const params = useLocalSearchParams<{ id: string; case_id?: string; lang?: string; draft?: string; application_id?: string }>();
  const templateId = String(params.id);
  const caseId = params.case_id && params.case_id !== "" ? String(params.case_id) : undefined;
  const initialApplicationId =
    params.application_id && params.application_id !== "" ? String(params.application_id) : undefined;
  const [activeApplicationId, setActiveApplicationId] = useState<string | undefined>(initialApplicationId);
  const [savingApplication, setSavingApplication] = useState(false);

  const initialLang: "en" | "gu" =
    params.lang === "gu" || params.lang === "en"
      ? (params.lang as "en" | "gu")
      : templateId.endsWith("_gu")
      ? "gu"
      : templateId.endsWith("_en")
      ? "en"
      : "gu";
  const initialEffectiveId = resolveTemplateId(templateId, initialLang) || templateId;
  const initialBaseId = templateId.replace(/_(gu|en)$/, "");
  const syncCachedTemplate = useMemo(() => {
    return catalogCache.peekPublishedTemplates().find(
      (x: any) =>
        (x?.id === initialEffectiveId || x?.id === initialBaseId || x?.id === templateId) &&
        Array.isArray(x?.fields) &&
        x.fields.length > 0
    ) || null;
  }, [initialEffectiveId, initialBaseId, templateId]);

  const canRenderImmediately = Boolean(
    syncCachedTemplate && !caseId && params.draft !== "1" && !initialApplicationId
  );

  const [template, setTemplate] = useState<any>(syncCachedTemplate);
  const [caseData, setCaseData] = useState<any>(null);
  const [language, setLanguage] = useState<"en" | "gu">(initialLang);

  // If language was not explicitly specified via query param or template suffix, require user to pick
  const hasExplicitLang = Boolean(
    params.lang === "gu" ||
    params.lang === "en" ||
    templateId.endsWith("_gu") ||
    templateId.endsWith("_en") ||
    params.draft === "1" ||
    initialApplicationId
  );
  const [showLanguageModal, setShowLanguageModal] = useState<boolean>(!hasExplicitLang);
  const [values, setValues] = useState<Record<string, any>>({});
  const [step, setStep] = useState<Step>("fields");
  const [preview, setPreview] = useState("");
  const [blocks, setBlocks] = useState<any[]>([]);
  const [loading, setLoading] = useState(!canRenderImmediately);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState<"pdf" | "docx" | "odt" | "png" | null>(null);
  const [filename, setFilename] = useState("");
  const [notice, setNotice] = useState<{ tone: "ok" | "err"; text: string } | null>(null);
  const [pdfBase64, setPdfBase64] = useState<string>("");
  const [previewLoading, setPreviewLoading] = useState<boolean>(false);
  const [customCaseTypeError, setCustomCaseTypeError] = useState<string | undefined>(undefined);
  const [evidenceRowsError, setEvidenceRowsError] = useState<string | undefined>(undefined);

  const valuesRef = useRef(values);
  valuesRef.current = values;
  const languageRef = useRef(language);
  languageRef.current = language;
  const debounceTimerRef = useRef<any>(null);
  const fetchPreviewPdfRef = useRef<any>(null);
  const toDocValuesRef = useRef<any>(null);
  const lastPreviewKeyRef = useRef<string | null>(null);
  const partySignManualRef = useRef<boolean>(false);

  // Catalog datasets for No-Case mode
  const [districts, setDistricts] = useState<any[]>(() => catalogCache.peekDistricts());
  const [talukas, setTalukas] = useState<any[]>([]);
  const [courts, setCourts] = useState<any[]>([]);
  const courtsRef = useRef(courts);
  courtsRef.current = courts;
  const [caseTypes, setCaseTypes] = useState<any[]>(() => catalogCache.peekCaseTypes());
  const [walletBalance, setWalletBalance] = useState<number>(() => user?.wallet_balance ?? 0);
  const [showPurchaseModal, setShowPurchaseModal] = useState(false);

  useEffect(() => {
    if (typeof user?.wallet_balance === "number") {
      setWalletBalance(user.wallet_balance);
    }
  }, [user?.wallet_balance]);
  const [userProfile, setUserProfile] = useState<any>(user);
  const [autosaveStatus, setAutosaveStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [lastSavedAt, setLastSavedAt] = useState<string | null>(null);

  const isUnlimited = Boolean(userProfile?.unlimited_access || userProfile?.is_owner || userProfile?.is_partner);

  const isVakalatnama = useMemo(() => {
    return (
      templateId === "vakilatnama_criminal" ||
      templateId === "vakilatnama_civil" ||
      templateId?.startsWith("vakilatnama") ||
      template?.id === "vakilatnama_criminal" ||
      template?.id === "vakilatnama_civil" ||
      Boolean(template?.settings?.is_vakalatnama)
    );
  }, [templateId, template]);

  const isDastavejiPurava = useMemo(
    () => isDastavejiPuravaListTemplate(templateId) || isDastavejiPuravaListTemplate(template?.id),
    [templateId, template?.id]
  );

  const isWithdrawPurshis = useMemo(
    () => isWithdrawPurshisTemplate(templateId) || isWithdrawPurshisTemplate(template?.id),
    [templateId, template?.id]
  );

  const isCopyAffidavit = useMemo(
    () => isSogandnamuNakalMateTemplate(templateId) || isSogandnamuNakalMateTemplate(template?.id),
    [templateId, template?.id]
  );

  const isCertUncertCopy = useMemo(
    () => isCertifiedUncertifiedCopyTemplate(templateId) || isCertifiedUncertifiedCopyTemplate(template?.id),
    [templateId, template?.id]
  );

  const isPuravaOrWithdraw = isDastavejiPurava || isWithdrawPurshis;

  const draftTimer = useRef<any>(null);
  const initialLoadDone = useRef<boolean>(false);

  const loadData = useCallback(async () => {
    const effectiveId = resolveTemplateId(templateId, language) || templateId;
    const baseId = templateId.replace(/_(gu|en)$/, "");

    // Reuse already-fetched full template from catalogCache (has fields) to open instantaneously
    const cachedTpl = catalogCache.peekPublishedTemplates().find(
      (x: any) =>
        (x?.id === effectiveId || x?.id === baseId || x?.id === templateId) &&
        Array.isArray(x?.fields) &&
        x.fields.length > 0
    );
    const immediateMode = Boolean(cachedTpl && !caseId && params.draft !== "1" && !initialApplicationId);
    if (!immediateMode) {
      setLoading(true);
    }
    setError(null);
    try {
      const cachedWalletOk = typeof user?.wallet_balance === "number";
      const peekedDists = catalogCache.peekDistricts();
      const peekedCts = catalogCache.peekCaseTypes();

      // Background refresh for cached catalogs instead of blocking form mount
      if (peekedDists.length > 0) {
        catalogCache.getDistricts().then((d) => Array.isArray(d) && setDistricts(d)).catch(() => {});
      }
      if (peekedCts.length > 0) {
        catalogCache.getCaseTypes().then((c) => Array.isArray(c) && setCaseTypes(c)).catch(() => {});
      }

      // Parallelize remaining data fetching concurrently for sub-second load times
      const [t, me, dists, cts, cs, w, drafts, savedApp] = await Promise.all([
        cachedTpl
          ? Promise.resolve(cachedTpl)
          : api.template(effectiveId, true).catch(() => api.template(baseId, true)).catch(() => api.template(templateId, true)),
        user ? Promise.resolve(user) : api.me().catch(() => null),
        peekedDists.length > 0 ? Promise.resolve(peekedDists) : catalogCache.getDistricts(),
        peekedCts.length > 0 ? Promise.resolve(peekedCts) : catalogCache.getCaseTypes(),
        caseId ? api.getCase(caseId).catch(() => null) : Promise.resolve(null),
        cachedWalletOk
          ? Promise.resolve({
              balance: user!.wallet_balance,
              unlimited: Boolean(user?.unlimited_access || user?.is_owner || user?.is_partner),
            })
          : api.wallet().catch(() => ({ balance: user?.wallet_balance ?? 0 })),
        params.draft === "1" ? api.drafts().catch(() => []) : Promise.resolve([]),
        initialApplicationId ? api.getApplication(initialApplicationId).catch(() => null) : Promise.resolve(null),
      ]);

      if (cachedWalletOk) {
        api.wallet()
          .then((freshW: any) => {
            if (typeof freshW?.balance === "number") setWalletBalance(freshW.balance);
          })
          .catch(() => {});
      }

      if (!t) {
        throw new Error("Template data not found");
      }

      setTemplate(t);
      const isUnl = Boolean(me?.unlimited_access || me?.is_owner || me?.is_partner || w?.unlimited || w?.unlimited_access);
      setUserProfile(me ? { ...me, unlimited_access: isUnl } : (isUnl ? { unlimited_access: true } : null));
      setDistricts(Array.isArray(dists) ? dists : []);
      setCaseTypes(Array.isArray(cts) ? cts : []);
      if (w && typeof w.balance === "number") {
        setWalletBalance(w.balance);
      }
      const enName = t.name_en || t.name_gu || "Document";
      const restoredFilename = savedApp?.filename
        ? String(savedApp.filename).replace(/\.(pdf|docx|odt|png|zip)$/i, "")
        : "";
      setFilename(restoredFilename || `${enName.replace(/\s+/g, "_")}_${Date.now().toString().slice(-5)}`);

      const initialValues: Record<string, any> = {};

      if (cs) {
        setCaseData(cs);
        // Case data NEVER overrides the explicitly selected document language!
        if (cs.party_name) {
          initialValues["party_name"] = cs.party_name;
          initialValues["party_1_name"] = cs.party_name;
        }
        if (cs.client_name || cs.party_name) initialValues["client_name"] = cs.client_name || cs.party_name;
        if (cs.opposite_party) {
          initialValues["opposite_party"] = cs.opposite_party;
          initialValues["party_2_name"] = cs.opposite_party;
        }
        if (cs.case_number) initialValues["case_number"] = cs.case_number;
        if (cs.district_id) initialValues["district"] = cs.district_id;
        if (cs.taluka_id) initialValues["taluka"] = cs.taluka_id;
        if (cs.court_source === "custom" || (!cs.court_id && (cs.custom_court_name_gu || cs.custom_court_name_en || cs.court_custom))) {
          initialValues["court_source"] = "custom";
          initialValues["court_id"] = null;
          initialValues["custom_court_name_gu"] = cs.custom_court_name_gu || "";
          initialValues["custom_court_name_en"] = cs.custom_court_name_en || cs.court_custom || "";
          const resolved = (language === "gu" ? cs.custom_court_name_gu : cs.custom_court_name_en) || cs.court_label || cs.court || cs.court_custom || "";
          initialValues["court"] = resolved;
          initialValues["court_name"] = resolved;
        } else if (cs.court_id || cs.court || cs.court_label) {
          const courtVal = cs.court_id || cs.court || cs.court_label;
          initialValues["court"] = courtVal;
          initialValues["court_name"] = cs.court_id || cs.court_label || cs.court;
          initialValues["court_source"] = "catalog";
        }
        if (cs.case_type_id) initialValues["case_type"] = cs.case_type_id;
        if (cs.case_type_id === "other" && cs.case_type_custom) {
          initialValues["case_type_custom"] = cs.case_type_custom;
        }
        const ps = cs.police_station_label || cs.police_station || cs.police_station_custom || (cs.custom_fields && cs.custom_fields["police_station"]);
        if (ps) initialValues["police_station"] = ps;
        const fir = cs.fir_number || (cs.custom_fields && cs.custom_fields["fir_number"]);
        if (fir) initialValues["fir_number"] = fir;
        if (cs.client_mobile) initialValues["client_mobile"] = cs.client_mobile;
        if (cs.client_email) initialValues["client_email"] = cs.client_email;
        if (cs.client_address) initialValues["client_address"] = cs.client_address;
        if (cs.law_label) initialValues["law"] = cs.law_label;
        const secVal = cs.section_label || cs.section || cs.sections || (cs.custom_fields && cs.custom_fields["sections"]);
        if (secVal) initialValues["section"] = secVal;
        const ioVal = cs.investigating_officer || (cs.custom_fields && cs.custom_fields["investigating_officer"]);
        if (ioVal) initialValues["investigating_officer"] = ioVal;
        initialValues["party_role"] = NORMALIZE_ROLE_MAP[cs.party_role || ""] || "plaintiff";
        initialValues["party_1_role"] = initialValues["party_role"];
        initialValues["opposite_party_role"] = NORMALIZE_ROLE_MAP[cs.opposite_party_role || ""] || "defendant";
        initialValues["party_2_role"] = initialValues["opposite_party_role"];

        if (cs.custom_fields) {
          for (const [k, v] of Object.entries(cs.custom_fields)) {
            if (v !== null && v !== undefined && v !== "") initialValues[k] = v;
          }
        }
      } else {
        // No-case default party roles
        initialValues["party_role"] = "complainant";
        initialValues["party_1_role"] = "complainant";
        initialValues["opposite_party_role"] = "accused";
        initialValues["party_2_role"] = "accused";
        if (me?.district) initialValues["district"] = me.district;
        if (me?.court) {
          initialValues["court"] = me.court;
          initialValues["court_name"] = me.court;
        }
      }

      // Advocate profile from user (language-aware default)
      const advName = formatAdvocateName(
        (language === "gu" ? me?.advocate_name_gu : me?.advocate_name_en) || me?.name,
        language
      );
      if (templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") {
        const rawAdvFor = initialValues["advocate_for"];
        const effectiveRole = rawAdvFor === "party_1" ? initialValues["party_1_role"] : rawAdvFor === "party_2" ? initialValues["party_2_role"] : rawAdvFor;
        initialValues["advocate_name"] = effectiveRole ? getAdvocateDesignation(effectiveRole, language, templateId) : "";
      } else {
        initialValues["advocate_name"] = advName;
      }
      initialValues["advocate_qualification"] =
        (language === "gu" ? me?.qualification_gu : me?.qualification_en) ||
        me?.qualification ||
        me?.advocate_qualification ||
        "";
      initialValues["qualification"] = initialValues["advocate_qualification"];
      initialValues["advocate_address"] =
        (language === "gu" ? me?.office_address_gu : me?.office_address_en) ||
        me?.office_address ||
        me?.address ||
        me?.advocate_address ||
        "";
      initialValues["office_address"] = initialValues["advocate_address"];
      initialValues["advocate_mobile"] =
        me?.mobile || me?.phone || me?.advocate_mobile || "";
      initialValues["mobile_number"] = initialValues["advocate_mobile"];
      initialValues["advocate_enrollment_no"] =
        me?.bar_council_no ||
        me?.sanad_no ||
        me?.sanad_number ||
        me?.enrollment_no ||
        me?.advocate_enrollment_number ||
        "";
      initialValues["advocate_enrollment_number"] = initialValues["advocate_enrollment_no"];
      initialValues["sanad_number"] = initialValues["advocate_enrollment_no"];
      initialValues["bar_council_no"] = initialValues["advocate_enrollment_no"];
      initialValues["advocate_email"] = me?.email || me?.advocate_email || "";
      const isVakTpl =
        templateId === "vakilatnama_criminal" ||
        templateId === "vakilatnama_civil" ||
        Boolean(templateId?.startsWith("vakilatnama")) ||
        t?.id === "vakilatnama_criminal" ||
        t?.id === "vakilatnama_civil" ||
        Boolean(t?.settings?.is_vakalatnama);
      if (isVakTpl) {
        if (initialValues["party_signature_name"] === undefined) {
          delete initialValues["party_signature_name"];
        }
      }
      if (templateId === "reopen_right_to_argue_application") {
        const dVal = initialValues["district"];
        const distObj = districts.find((d: any) => d.id === dVal || d.gu === dVal || d.en === dVal);
        initialValues["place"] = distObj ? (language === "gu" ? distObj.gu : distObj.en) : (dVal || "");
      }
      if (templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji") {
        const dVal = initialValues["district"];
        const tVal = initialValues["taluka"];
        const distObj = districts.find((d: any) => d.id === dVal || d.gu === dVal || d.en === dVal);
        const distLabel = distObj ? (language === "gu" ? distObj.gu : distObj.en) : (dVal || "");
        initialValues["place"] = tVal ? `${tVal}, ${distLabel}` : distLabel;
      }
      const tplHasRepParty = (t?.fields || []).some((f: any) => f.key === "representing_party");
      if (tplHasRepParty) {
        initialValues["representing_party"] = initialValues["representing_party"] || "party";
      }
      initialValues["today"] = new Date().toLocaleDateString("en-GB").replace(/\//g, "-");

      // Support f.default for template fields (e.g. disinterested_party dropdown)
      for (const f of t?.fields || []) {
        if (f.default && !initialValues[f.key]) initialValues[f.key] = f.default;
      }
      if (templateId === "dd_karavani_arji" && !initialValues["disinterested_party"]) {
        initialValues["disinterested_party"] = "ફરિયાદી";
      }

      // Date & dynamic table fields default only when unset (preserving saved/draft dates & rows)
      for (const f of t?.fields || []) {
        if (f.type === "date" && f.key !== "selected_date" && !initialValues[f.key]) initialValues[f.key] = new Date().toISOString().slice(0, 10);
        if (f.type === "evidence_table" && (!Array.isArray(initialValues[f.key]) || initialValues[f.key].length === 0)) {
          initialValues[f.key] = [createEmptyEvidenceRow()];
        }
      }
      if (!initialValues["date"]) initialValues["date"] = new Date().toISOString().slice(0, 10);

      const savedAppValues =
        savedApp && typeof savedApp === "object"
          ? savedApp.form_values || savedApp.values || {}
          : null;

      if (savedApp?.language && !params.lang) {
        setLanguage(savedApp.language === "en" ? "en" : "gu");
      }

      let draftValues: Record<string, any> | null = null;
      if (params.draft === "1" && Array.isArray(drafts) && drafts.length > 0) {
        const baseKey = templateId.replace(/_(gu|en)$/, "");
        const d = drafts.find((x: any) => {
          const xBase = (x.template_id || "").replace(/_(gu|en)$/, "");
          const matchTpl = x.template_id === templateId || x.template_id === effectiveId || xBase === baseKey;
          const matchCase = (x.case_id || undefined) === caseId;
          return matchTpl && matchCase;
        });
        if (d) {
          draftValues = d.values || {};
          if (d.language && !params.lang) setLanguage(d.language);
        }
      }

      setValues((prev) => {
        const merged = normalizeRestoredCaseTypeValues({
          ...initialValues,
          ...(savedAppValues || {}),
          ...(draftValues || {}),
          ...prev,
        });
        const { nextValues, isManual } = initVakalatnamaSigningState(merged, isVakTpl);
        partySignManualRef.current = isManual;
        if (nextValues.deponent_name !== undefined && !nextValues.deponent_signature_name) {
          nextValues.deponent_signature_name = nextValues.deponent_name;
        }
        return nextValues;
      });
      initialLoadDone.current = true;
    } catch (e: any) {
      console.error("[template] load failed", e);
      setError(e?.message || "Could not load template. Please check your network connection.");
    } finally {
      setLoading(false);
    }
  }, [templateId, caseId, params.draft, initialApplicationId]);

  useEffect(() => {
    setActiveApplicationId(initialApplicationId);
  }, [initialApplicationId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Load talukas & courts immediately from cache + SWR when district changes in No-Case mode
  useEffect(() => {
    const key = values.district ? `courts:${values.district}` : "courts:all";
    if (values.district) {
      setTalukas(catalogCache.peekTalukas(values.district));
      setCourts(catalogCache.peekCourts(values.district));
      catalogCache.getTalukas(values.district).then(setTalukas);
      catalogCache.getCourts(values.district).then(setCourts);
    } else {
      setTalukas([]);
      setCourts(catalogCache.peekCourts(undefined));
      catalogCache.getCourts(undefined).then(setCourts);
    }

    const unsub = catalogCache.subscribe(key, (freshCourts) => {
      if (Array.isArray(freshCourts)) {
        setCourts(freshCourts);
      }
    });
    return () => unsub();
  }, [values.district]);

  // Autosave draft only for new/draft flows (never create duplicate drafts when editing a Vault application)
  useEffect(() => {
    if (loading || activeApplicationId || Object.keys(values).length === 0) return;
    if (draftTimer.current) clearTimeout(draftTimer.current);
    draftTimer.current = setTimeout(async () => {
      setAutosaveStatus("saving");
      try {
        await api.saveDraft({
          template_id: templateId,
          case_id: caseId,
          language,
          values: sanitizeCaseTypeFormValuesForSave(values),
        });
        setAutosaveStatus("saved");
        setLastSavedAt(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
      } catch {
        setAutosaveStatus("error");
      }
    }, 1500);
    return () => draftTimer.current && clearTimeout(draftTimer.current);
  }, [values, language, loading, templateId, caseId, activeApplicationId]);

  const update = (k: string, v: any) => {
    if (isVakalatnama && k === "party_signature_name") {
      const strVal = String(v ?? "");
      if (strVal.trim() === "") {
        partySignManualRef.current = false;
      } else {
        const defName = resolveVakalatnamaDefaultSigningName(valuesRef.current);
        partySignManualRef.current = strVal.trim() !== defName.trim();
      }
    }
    setValues((prev) => {
      const { next } = applyVakalatnamaFieldUpdate(
        prev,
        k,
        v,
        isVakalatnama,
        partySignManualRef.current
      );
      if (k === "court") next["court_name"] = v;
      if (k === "court_name") next["court"] = v;
      applyTemplateDropdownDependencies(next, k, v);
      if (isPuravaOrWithdraw || isCopyAffidavit || isCertUncertCopy) {
        if (isDastavejiPurava && k === "evidence_items") {
          setEvidenceRowsError(undefined);
        }
        if (k === "district" || k === "taluka") {
          const curDist = k === "district" ? v : next["district"];
          const curTal = k === "district" ? "" : v;
          if (k === "district") next["taluka"] = "";
          if (isCertUncertCopy) {
            next["place"] = resolveLocalizedPlaceFromMaster("", curDist, talukas, districts, language);
            next["taluka_place"] = resolveLocalizedPlaceFromMaster(curTal, curDist, talukas, districts, language);
          } else {
            next["place"] = resolveLocalizedPlaceFromMaster(curTal, curDist, talukas, districts, language);
          }
        }
        if ((isPuravaOrWithdraw || isCertUncertCopy) && k === "advocate_for") {
          const advRole = resolveEvidenceAdvocateRole(v, language);
          next["advocate_for_role"] = advRole;
          if (isDastavejiPurava) {
            next["party_signature_text"] = resolveEvidenceSignatureText(v, language);
          } else {
            const sig = isCertUncertCopy
              ? (advRole ? (language === "gu" ? `${advRole} ના એડવોકેટ` : `Advocate for the ${advRole}`) : "")
              : resolveWithdrawPurshisSignatureText(v, language);
            next["advocate_signature_text"] = sig;
            next["advocate_name"] = sig;
          }
        }
        if (isCertUncertCopy && k === "copy_reason" && v !== "અન્ય" && v !== "other" && v !== "Other") {
          next["copy_reason_custom"] = "";
        }
        if (isCopyAffidavit) {
          if (k === "deponent_name") {
            next["deponent_signature_name"] = v;
          }
          if (k === "copy_purpose" && v !== "અન્ય" && v !== "other" && v !== "Other") {
            next["copy_purpose_custom"] = "";
            next["other_copy_purpose"] = "";
          }
        }
      }
      if ((templateId === "closing_purshish" || templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") && (k === "advocate_for" || k === "party_1_role" || k === "party_2_role")) {
        const curAdvFor = k === "advocate_for" ? v : next["advocate_for"];
        if (curAdvFor) {
          const effectiveRole = curAdvFor === "party_1" ? next["party_1_role"] : curAdvFor === "party_2" ? next["party_2_role"] : curAdvFor;
          next["advocate_name"] = getAdvocateDesignation(effectiveRole, language, templateId);
        } else {
          next["advocate_name"] = "";
        }
      }
      if (k === "district" && !isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy) {
        next["taluka"] = "";
      }
      if (templateId === "reopen_right_to_argue_application" && k === "district") {
        const distVal = next["district"];
        const distObj = districts.find((d: any) => d.id === distVal || d.gu === distVal || d.en === distVal);
        const distLabel = distObj ? (language === "gu" ? distObj.gu : distObj.en) : (distVal || "");
        next["place"] = distLabel || "";
      }
      if ((templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") && (k === "district" || k === "taluka")) {
        const curDist = next["district"];
        const curTal = next["taluka"];
        const distObj = districts.find((d: any) => d.id === curDist || d.gu === curDist || d.en === curDist);
        const distLabel = distObj ? (language === "gu" ? distObj.gu : distObj.en) : (curDist || "");
        next["place"] = curTal ? `${curTal}, ${distLabel}` : (distLabel || "");
      }
      valuesRef.current = next;
      return next;
    });
  };

  // When language switches, fetch template for new language seamlessly without full reload
  const handleLanguageChange = (newLang: "en" | "gu") => {
    setLanguage(newLang);
    languageRef.current = newLang;
    if (customCaseTypeError) {
      setCustomCaseTypeError(getCustomCaseTypeValidationMessage(newLang));
    }
    const effectiveId = resolveTemplateId(templateId, newLang) || templateId;
    const baseId = templateId.replace(/_(gu|en)$/, "");
    api.template(effectiveId, true)
      .catch(() => api.template(baseId, true))
      .catch(() => api.template(templateId, true))
      .then((newTpl) => {
        if (newTpl) setTemplate(newTpl);
      })
      .catch(() => {});

    let nextValuesForPreview: Record<string, any> | undefined;
    if (userProfile) {
      const currentAdv = values.advocate_name;
      const oldDefault = formatAdvocateName(
        (language === "gu" ? userProfile.advocate_name_gu : userProfile.advocate_name_en) || userProfile.name,
        language
      );
      if (!currentAdv || currentAdv === oldDefault) {
        const newDefault = formatAdvocateName(
          (newLang === "gu" ? userProfile.advocate_name_gu : userProfile.advocate_name_en) || userProfile.name,
          newLang
        );
        update("advocate_name", newDefault);
        nextValuesForPreview = { ...valuesRef.current, advocate_name: newDefault };
      }
    }

    if ((step === "preview" || pdfBase64) && fetchPreviewPdfRef.current) {
      fetchPreviewPdfRef.current(nextValuesForPreview, newLang);
    }
  };

  const toDocValues = (v: Record<string, any>, activeLang: "en" | "gu" = language) => {
    const out: Record<string, any> = {};
    for (const [k, val] of Object.entries(v)) {
      out[k] = isISODate(val) ? formatDateDisplay(val) : val;
    }
    out["template_id"] = templateId;
    const repSide = resolveVakalatnamaPartySide(out);
    if (repSide === "party_1") {
      out["selected_party_role"] = out["party_1_role"] || out["party_role"] || "";
      out["selected_party_name"] = out["party_1_name"] || out["party_name"] || "";
      out["representing_party"] = "party_1";
      out["advocate_side"] = "party";
      out["representing_party_role"] = out["selected_party_role"];
    } else if (repSide === "party_2") {
      out["selected_party_role"] = out["party_2_role"] || out["opposite_party_role"] || "";
      out["selected_party_name"] = out["party_2_name"] || out["opposite_party"] || "";
      out["representing_party"] = "party_2";
      out["advocate_side"] = "opposite";
      out["representing_party_role"] = out["selected_party_role"];
    } else if (out["representing_party"] === "other" || out["advocate_side"] === "other") {
      out["representing_party"] = "other";
    }
    if (isVakalatnama) {
      if (!partySignManualRef.current && !String(out["party_signature_name"] ?? "").trim()) {
        out["party_signature_name"] = resolveVakalatnamaDefaultSigningName(out);
      }
      out["party_sign_name"] = out["party_signature_name"] ?? "";
    }

    // Bidirectional sync and localized resolution for court and court_name
    applyCourtDocValues(out, v, activeLang, courtsRef.current);
    if (out["party_1_name"] && !out["party_name"]) out["party_name"] = out["party_1_name"];
    if (out["party_name"] && !out["party_1_name"]) out["party_1_name"] = out["party_name"];
    if (out["party_2_name"] && !out["opposite_party"]) out["opposite_party"] = out["party_2_name"];
    if (out["opposite_party"] && !out["party_2_name"]) out["party_2_name"] = out["opposite_party"];
    if (out["party_1_role"] && !out["party_role"]) out["party_role"] = out["party_1_role"];
    if (out["party_role"] && !out["party_1_role"]) out["party_1_role"] = out["party_role"];
    if (out["party_2_role"] && !out["opposite_party_role"]) out["opposite_party_role"] = out["party_2_role"];
    if (out["opposite_party_role"] && !out["party_2_role"]) out["party_2_role"] = out["opposite_party_role"];
    applyCaseTypeDocValues(out, v);

    // Derived place & taluka_place:
    // If taluka exists: `${taluka}, ${district}`
    // Otherwise: `${district}`
    const rawDist = (out["district"] || "").trim().replace(/\s+/g, " ").replace(/^,+|,+$/g, "").trim();
    const rawTal = (out["taluka"] || "").trim().replace(/\s+/g, " ").replace(/^,+|,+$/g, "").trim();
    let derivedPlace = "";
    if (rawTal && rawDist) {
      derivedPlace = `${rawTal}, ${rawDist}`;
    } else if (rawDist) {
      derivedPlace = rawDist;
    } else if (rawTal) {
      derivedPlace = rawTal;
    }
    if (templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") {
      out["place"] = (v["place"] !== undefined && v["place"] !== null && v["place"] !== "") ? v["place"] : derivedPlace;
    } else {
      out["place"] = derivedPlace;
    }
    out["taluka_place"] = derivedPlace;

    if (templateId === "ulat_tapas_no_haq_bandh_karavani_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      if (out["advocate_for"]) {
        out["advocate_for_role"] = out["advocate_for"];
        out["advocate_name"] = getAdvocateDesignation(out["advocate_for"], activeLang, templateId);
      }
      if (out["closed_party"]) {
        out["closed_party_role"] = out["closed_party"];
      }
    }

    if (templateId === "ulat_tapas_no_haq_kholvani_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      if (out["advocate_for"]) {
        out["advocate_for_role"] = out["advocate_for"];
        out["advocate_name"] = getAdvocateDesignation(out["advocate_for"], activeLang, templateId);
      }
      const curReason = out["reason"] || out["reopen_reason"];
      const customReason = (out["custom_reason"] || out["reopen_reason_other"] || "").trim();
      if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
        out["reason_text"] = customReason || curReason;
        out["reason"] = customReason || curReason;
        out["reopen_reason"] = customReason || curReason;
      } else {
        out["reason_text"] = curReason || "";
        delete out["custom_reason"];
        delete out["reopen_reason_other"];
      }
    }

    if (templateId === "samadhan_purshish") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      if (out["advocate_for"]) {
        out["advocate_for_role"] = out["advocate_for"];
        out["advocate_name"] = getAdvocateDesignation(out["advocate_for"], activeLang, templateId);
      }
    }

    if (templateId === "warrant_no_hath_bido_apvani_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      if (out["advocate_for"]) {
        out["advocate_for_role"] = out["advocate_for"];
        out["advocate_name"] = getAdvocateDesignation(out["advocate_for"], activeLang, templateId);
      }
      if (!out["process_type"]) {
        out["process_type"] = activeLang === "gu" ? "સમન્સ" : "Summons";
      }
      if (!out["process_person"]) {
        out["process_person"] = activeLang === "gu" ? "આરોપી" : "Accused";
      }
    }

    if (isPuravaOrWithdraw) {
      const dpPlace = resolveLocalizedPlaceFromMaster(
        v.taluka ?? out["taluka"],
        v.district ?? out["district"],
        talukas,
        districts,
        activeLang
      );
      out["place"] = dpPlace;
      out["taluka_place"] = dpPlace;
      const advRole = resolveEvidenceAdvocateRole(v.advocate_for ?? out["advocate_for"], activeLang);
      out["advocate_for_role"] = advRole;
      if (isDastavejiPurava) {
        out["evidence_items"] = sanitizeEvidenceRows(v.evidence_items ?? out["evidence_items"]);
        out["party_signature_text"] = resolveEvidenceSignatureText(v.advocate_for ?? out["advocate_for"], activeLang);
      } else {
        const sig = resolveWithdrawPurshisSignatureText(v.advocate_for ?? out["advocate_for"], activeLang);
        out["advocate_signature_text"] = sig;
        out["advocate_name"] = sig;
      }
    }

    if (isCopyAffidavit) {
      const affPlace = resolveLocalizedPlaceFromMaster(
        v.taluka ?? out["taluka"],
        v.district ?? out["district"],
        talukas,
        districts,
        activeLang
      );
      out["place"] = affPlace;
      out["taluka_place"] = affPlace;
      if (activeLang === "en" && (out["party_2_role"] === "Opponent" || out["party_2_role"] === "opponent" || out["party_2_role"] === "સામાવાળા")) {
        out["party_2_role"] = "Respondent";
      }
      const depName = String(v.deponent_name ?? out["deponent_name"] ?? "").trim();
      out["deponent_name"] = depName;
      out["deponent_signature_name"] = depName;
      out["copy_type_label"] = resolveCopyTypeLabel(v.copy_type ?? out["copy_type"], activeLang);
      out["copy_purpose_text"] = resolveCopyPurposeText(
        v.copy_purpose ?? out["copy_purpose"],
        v.copy_purpose_custom ?? out["copy_purpose_custom"] ?? v.other_copy_purpose ?? out["other_copy_purpose"],
        activeLang
      );
    }

    if (isCertUncertCopy) {
      const distOnly = resolveLocalizedPlaceFromMaster("", v.district ?? out["district"], talukas, districts, activeLang);
      const talDist = resolveLocalizedPlaceFromMaster(v.taluka ?? out["taluka"], v.district ?? out["district"], talukas, districts, activeLang);
      out["place"] = distOnly;
      out["taluka_place"] = talDist;
      const advRole = resolveEvidenceAdvocateRole(v.advocate_for ?? out["advocate_for"], activeLang);
      out["advocate_for_role"] = advRole;
      const sig = advRole
        ? (activeLang === "gu" ? `${advRole} ના એડવોકેટ` : `Advocate for the ${advRole}`)
        : "";
      out["advocate_signature_text"] = sig;
      out["advocate_name"] = sig;
      out["date_type_label"] = resolveCertUncertDateTypeLabel(v.date_type ?? out["date_type"], activeLang);
      out["copy_type_label"] = resolveCopyTypeLabel(v.copy_type ?? out["copy_type"], activeLang);
      out["copy_reason_text"] = resolveCertUncertReasonText(
        v.copy_reason ?? out["copy_reason"],
        v.copy_reason_custom ?? out["copy_reason_custom"],
        activeLang
      );
      const rawRec = String(v.recipient_name ?? out["recipient_name"] ?? "").trim();
      out["recipient_name"] = rawRec;
      out["recipient_display"] = rawRec || "__________";
      let rawDep = String(v.deposit_amount ?? out["deposit_amount"] ?? "").trim();
      for (const pref of ["રૂ.", "રૂ", "Rs.", "rs.", "Rs", "rs", "INR", "inr"]) {
        if (rawDep.startsWith(pref)) {
          rawDep = rawDep.slice(pref.length).trim();
          break;
        }
      }
      out["deposit_amount"] = rawDep;
      out["deposit_display"] = rawDep || "_____";
      out["number_of_copies"] = String(v.number_of_copies ?? out["number_of_copies"] ?? "").trim();
      const rawMob = v.mobile_number !== undefined ? v.mobile_number : out["mobile_number"];
      if (rawMob !== undefined && rawMob !== null && String(rawMob).trim() !== "") {
        out["mobile_number"] = String(rawMob).trim();
      } else if ("mobile_number" in v) {
        out["mobile_number"] = "";
      } else {
        out["mobile_number"] = String(userProfile?.mobile || "").trim();
      }
    }

    if (templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      if (out["advocate_for"]) {
        out["advocate_for_role"] = out["advocate_for"];
        out["advocate_name"] = getAdvocateDesignation(out["advocate_for"], activeLang, templateId);
      }
      const rawAank = String(out["aank_number"] || "").trim();
      if (!rawAank || rawAank === "0" || rawAank === "None" || rawAank === "null" || rawAank === "undefined") {
        out["aank_number"] = "__________";
      }
    }

    if (templateId === "warrant_rad_karvani_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      const curReason = out["absence_reason"];
      const customReason = (out["absence_reason_custom"] || out["absence_reason_other"] || "").trim();
      if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
        out["absence_reason"] = customReason || curReason;
      } else {
        delete out["absence_reason_custom"];
        delete out["absence_reason_other"];
      }
      if (out["advocate_for"]) {
        out["advocate_for_role"] = out["advocate_for"];
        out["advocate_name"] = getAdvocateDesignation(out["advocate_for"], activeLang, templateId);
      }
    }

    if (templateId === "kam_board_par_levani_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      const curReason = out["urgent_reason"];
      const customReason = (out["urgent_reason_custom"] || "").trim();
      if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
        out["urgent_reason"] = customReason || curReason;
      } else {
        delete out["urgent_reason_custom"];
        delete out["urgent_reason_other"];
      }
    }

    if (templateId === "reopen_right_to_argue_application") {
      out["place"] = rawDist || "";
      out["district"] = rawDist || "";
      const curReason = out["argument_failure_reason"];
      const customReason = (out["argument_failure_reason_custom"] || "").trim();
      if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
        if (customReason) {
          out["argument_failure_reason"] = customReason;
        }
      }
    }

    if (templateId === "fs_right_reopen_application") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      const curReason = out["fs_failure_reason"];
      const customReason = (out["fs_failure_reason_custom"] || "").trim();
      if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
        out["fs_failure_reason"] = customReason || curReason;
      } else {
        delete out["fs_failure_reason_custom"];
        delete out["fs_failure_reason_other"];
      }
      if (activeLang === "gu") {
        const rawAdvFor = out["advocate_for"];
        const effRole = rawAdvFor === "party_1" ? out["party_1_role"] : rawAdvFor === "party_2" ? out["party_2_role"] : rawAdvFor;
        if (effRole === "આરોપી" || effRole === "accused" || out["advocate_name"] === "આરોપી ના એડવોકેટ" || out["advocate_name"] === "આરોપીના એડવોકેટ") {
          out["advocate_name"] = "આરોપીના";
        }
      }
    }

    if (templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji") {
      out["place"] = rawTal ? `${rawTal}, ${rawDist}` : (rawDist || "");
      if (templateId === "exemption_arji") {
        const curReason = out["absence_reason"];
        const customReason = (out["absence_reason_custom"] || "").trim();
        if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
          if (customReason) {
            out["absence_reason"] = customReason;
          }
        }
      }
      if (templateId === "dd_karavani_arji") {
        const curReason = out["dismissal_reason"];
        const customReason = (out["dismissal_reason_custom"] || "").trim();
        if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
          out["dismissal_reason"] = customReason || curReason;
        } else {
          delete out["dismissal_reason_custom"];
          delete out["dismissal_reason_other"];
        }
      }
      if (templateId === "mudat_arji") {
        const curReason = out["adjournment_reason"];
        const customReason = (out["other_adjournment_reason"] || out["adjournment_reason_custom"] || "").trim();
        if (curReason === "અન્ય" || curReason === "other" || curReason === "Other") {
          out["adjournment_reason"] = customReason || curReason;
        } else {
          delete out["other_adjournment_reason"];
          delete out["adjournment_reason_custom"];
          delete out["adjournment_reason_other"];
        }
      }
    }

    if (templateId === "certified_copy_application") {
      const curPurpose = out["copy_request_purpose"];
      const customPurpose = (out["other_copy_request_purpose"] || out["copy_request_purpose_custom"] || "").trim();
      if (curPurpose === "અન્ય" || curPurpose === "other" || curPurpose === "Other") {
        out["copy_request_purpose"] = customPurpose || curPurpose;
      } else {
        delete out["other_copy_request_purpose"];
        delete out["copy_request_purpose_custom"];
        delete out["copy_request_purpose_other"];
      }
    }

    if (out["advocate_enrollment_number"] && !out["advocate_enrollment_no"]) {
      out["advocate_enrollment_no"] = out["advocate_enrollment_number"];
    }
    if (out["advocate_enrollment_no"] && !out["advocate_enrollment_number"]) {
      out["advocate_enrollment_number"] = out["advocate_enrollment_no"];
    }
    if (out["advocate_enrollment_number"]) {
      out["sanad_number"] = out["advocate_enrollment_number"];
      out["bar_council_no"] = out["advocate_enrollment_number"];
      out["advocate_sanad_no"] = out["advocate_enrollment_number"];
    }

    return out;
  };
  toDocValuesRef.current = toDocValues;

  // Case-owned application fields read-only card
  const CASE_OWNED_LABELS: [string, string, string][] = [
    ["case_number", "Case No.", "કેસ નં."],
    ["party_name", "Party / Applicant", "અરજદાર / વાદી / ફરિયાદી"],
    ["opposite_party", "Opposite Party", "સામાવાળા / પ્રતિવાદી / આરોપી"],
    ["court", "Court", "કોર્ટ"],
    ["district", "District", "જિલ્લો"],
    ["taluka", "Taluka", "તાલુકો"],
    ["case_type", "Case Type", "કેસનો પ્રકાર"],
    ["party_role", "Party 1 Role", "પક્ષકાર ૧ ની ભૂમિકા"],
    ["opposite_party_role", "Party 2 (Opposite) Role", "સામાવાળા પક્ષકારની ભૂમિકા"],
    ["advocate_name", "Advocate", "એડવોકેટ"],
  ];

  const inheritedRows = useMemo(() => {
    if (!caseData) return [];
    const pRoleLabel = language === "gu"
      ? (PARTY_1_ROLES.find((r) => r.value === values.party_role)?.label_gu || caseData.party_role)
      : (PARTY_1_ROLES.find((r) => r.value === values.party_role)?.label_en || caseData.party_role);
    const oppRoleLabel = language === "gu"
      ? (PARTY_2_ROLES.find((r) => r.value === values.opposite_party_role)?.label_gu || caseData.opposite_party_role)
      : (PARTY_2_ROLES.find((r) => r.value === values.opposite_party_role)?.label_en || caseData.opposite_party_role);

    const courtFromCatalog = Array.isArray(courts) ? courts.find((c: any) => c.id === caseData.court_id) : null;
    const resolvedCourt = courtFromCatalog
      ? (language === "gu" ? courtFromCatalog.gu : courtFromCatalog.en)
      : (caseData.court_source === "custom"
        ? (language === "gu" ? (caseData.custom_court_name_gu || caseData.court_label || caseData.court_custom) : (caseData.custom_court_name_en || caseData.court_label || caseData.court_custom))
        : (caseData.court_label || caseData.court || caseData.court_custom));

    const src: Record<string, string | undefined> = {
      case_number: caseData.case_number,
      party_name: caseData.party_name,
      opposite_party: caseData.opposite_party,
      court: resolvedCourt,
      district: caseData.district_label || caseData.district_id,
      taluka: caseData.taluka_label,
      case_type: caseData.case_type_id === "other" ? (caseData.case_type_custom || caseData.case_type_label) : caseData.case_type_label,
      party_role: pRoleLabel,
      opposite_party_role: oppRoleLabel,
      advocate_name: values.advocate_name || formatAdvocateName(language === "gu" ? userProfile?.advocate_name_gu : userProfile?.advocate_name_en, language),
    };
    const rows: { key: string; label: string; value: string }[] = [];
    for (const [key, lEn, lGu] of CASE_OWNED_LABELS) {
      if (templateId === "certified_copy_application" && (key === "court" || key === "court_name")) {
        continue;
      }
      const v = src[key];
      if (v) rows.push({ key, label: language === "gu" ? lGu : lEn, value: String(v) });
    }
    return rows;
  }, [caseData, language, values.party_role, values.opposite_party_role, values.advocate_name, userProfile, templateId]);

  // Separate template application fields into app-specific vs date field
  // Separate template application fields into app-specific vs date field
  const templateFields = useMemo(() => template?.fields || [], [template]);

  const hasRepresentingParty = useMemo(() => {
    return templateFields.some((f: any) => f.key === "representing_party");
  }, [templateFields]);

  const getParty1RoleLabel = useCallback(() => {
    const raw = values.party_1_role || values.party_role;
    if (!raw) return language === "gu" ? "વાદી" : "Plaintiff";
    const found = PARTY_1_ROLES.find(
      (r) => r.value === raw || r.label_gu === raw || r.label_en === raw
    );
    if (found) return language === "gu" ? found.label_gu : found.label_en;
    return raw;
  }, [values.party_1_role, values.party_role, language]);

  const getParty2RoleLabel = useCallback(() => {
    const raw = values.party_2_role || values.opposite_party_role;
    if (!raw) return language === "gu" ? "પ્રતિવાદી" : "Defendant";
    const found = PARTY_2_ROLES.find(
      (r) => r.value === raw || r.label_gu === raw || r.label_en === raw
    );
    if (found) return language === "gu" ? found.label_gu : found.label_en;
    return raw;
  }, [values.party_2_role, values.opposite_party_role, language]);

  const representingPartyOptions = useMemo(() => {
    const p1Role = getParty1RoleLabel();
    const p2Role = getParty2RoleLabel();
    const p1Name = (values.party_1_name || values.party_name || caseData?.party_name || "").trim();
    const p2Name = (values.party_2_name || values.opposite_party || caseData?.opposite_party || "").trim();

    return [
      {
        value: "party_1",
        label: language === "gu"
          ? (p1Name ? `${p1Role} તરફે — ${p1Name}` : `${p1Role} તરફે`)
          : (p1Name ? `${p1Role} side — ${p1Name}` : `${p1Role} side`),
      },
      {
        value: "party_2",
        label: language === "gu"
          ? (p2Name ? `${p2Role} તરફે — ${p2Name}` : `${p2Role} તરફે`)
          : (p2Name ? `${p2Role} side — ${p2Name}` : `${p2Role} side`),
      },
    ];
  }, [getParty1RoleLabel, getParty2RoleLabel, values.party_1_name, values.party_name, values.party_2_name, values.opposite_party, caseData, language]);

  const appSpecificFields = useMemo(() => {
    return templateFields.filter((f: any) => {
      // In Saved Case mode: hide base case fields, advocate profile fields, and direct-only fields
      if (caseId) {
        if (templateId === "certified_copy_application" && (f.key === "court_name" || f.key === "court")) {
          return true;
        }
        if ((isPuravaOrWithdraw || isCopyAffidavit || isCertUncertCopy || templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish") && ((!isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy && f.key === "advocate_name") || f.key === "place" || f.key === "date")) {
          return true;
        }
        if (BASE_FIELD_KEYS.has(f.key)) return false;
        if (f.source === "saved_case" || f.source === "advocate_profile") return false;
        if (f.mode === "DIRECT_TEMPLATE") return false;
      } else {
        // In Direct Template mode: hide saved-case-only fields and base fields handled in Case Details section
        if (f.mode === "SAVED_CASE") return false;
        if ((isPuravaOrWithdraw || isCopyAffidavit || isCertUncertCopy || templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish") && ((!isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy && f.key === "advocate_name") || f.key === "place" || f.key === "date")) {
          return true;
        }
        if (BASE_FIELD_KEYS.has(f.key)) return false;
      }
      if (f.key === "representing_party") return false;
      if (f.key === "date" && !isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy && templateId !== "closing_argument_right_application" && templateId !== "reopen_right_to_argue_application" && templateId !== "exemption_arji" && templateId !== "dd_karavani_arji" && templateId !== "mudat_arji" && templateId !== "fs_right_closure_application" && templateId !== "fs_right_reopen_application" && templateId !== "kam_board_par_levani_arji" && templateId !== "warrant_rad_karvani_arji" && templateId !== "ulat_tapas_no_haq_bandh_karavani_arji" && templateId !== "ulat_tapas_no_haq_kholvani_arji" && templateId !== "samadhan_purshish") return false;
      return true;
    });
  }, [templateFields, caseId, templateId, isPuravaOrWithdraw, isCopyAffidavit, isCertUncertCopy]);

  const dateField = useMemo(() => {
    const found = templateFields.find((f: any) => f.key === "date");
    return found || {
      key: "date",
      label_en: "Application Date",
      label_gu: "અરજીની તારીખ",
      type: "date",
      required: true,
    };
  }, [templateFields]);

  // Validation
  const missingRequired = useMemo(() => {
    if (templateId === "certified_copy_application" || templateId === "closing_purshish" || templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish") {
      return [];
    }
    const missing: string[] = [];
    if (!caseId) {
      // Required base fields in No-Case mode
      if (!values.district) missing.push("district");
      if (!values.court && !values.court_name) {
        missing.push("court");
      } else {
        const missingCustomCourt = getMissingCustomCourtField(values, language);
        if (missingCustomCourt) missing.push(missingCustomCourt);
      }
      if (!values.case_type) {
        missing.push("case_type");
      } else if (getMissingCustomCaseTypeField(values)) {
        missing.push("case_type_custom");
      }
      if (!values.case_number && !templateId.startsWith("jamin_bond")) missing.push("case_number");
      if (!values.party_name && !values.party_1_name) missing.push("party_name");
      if (!values.opposite_party && !values.party_2_name) missing.push("opposite_party");
      if (!isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy && !values.advocate_name) missing.push("advocate_name");
    }
    if (hasRepresentingParty && !values.representing_party && !values.advocate_side) {
      missing.push("representing_party");
    }
    for (const f of appSpecificFields) {
      if (f.type === "evidence_table") {
        if (validateEvidenceRows(values[f.key], language)) {
          missing.push(f.key);
        }
        continue;
      }
      if (f.required && !String(values[f.key] ?? "").trim()) {
        if (!f.depends_on || values[f.depends_on] === f.show_when) {
          missing.push(f.key);
        }
      }
    }
    if (!String(values.date ?? "").trim()) missing.push("date");
    if (isVakalatnama && !values.advocate_name?.trim()) {
      if (!missing.includes("advocate_name")) {
        missing.push("advocate_name");
      }
    }
    return missing;
  }, [caseId, values, appSpecificFields, templateId, hasRepresentingParty, isVakalatnama, isDastavejiPurava, isPuravaOrWithdraw, isCopyAffidavit, isCertUncertCopy, language]);

  const validateCustomReasons = (): boolean => {
    const showMissing = (gu: string, en: string) => {
      Alert.alert(language === "gu" ? "અધૂરી વિગત" : "Missing Information", language === "gu" ? gu : en);
      return false;
    };
    const isOtherVal = (v: any) => v === "અન્ય" || v === "other" || v === "Other";
    if (templateId === "ulat_tapas_no_haq_kholvani_arji" && (isOtherVal(values.reason) || isOtherVal(values.reopen_reason)) && !(values.custom_reason || values.reopen_reason_other)?.trim()) {
      return showMissing("કૃપા કરીને ઉલટ-તપાસ ન થઈ શકવાનું અન્ય કારણ દાખલ કરો.", "Please enter the custom reason for cross-examination.");
    }
    if (templateId === "warrant_rad_karvani_arji" && isOtherVal(values.absence_reason) && !(values.absence_reason_custom || values.absence_reason_other)?.trim()) {
      return showMissing("કૃપા કરીને ગેરહાજરીનું અન્ય કારણ દાખલ કરો.", "Please enter the custom reason for absence.");
    }
    if (templateId === "kam_board_par_levani_arji" && isOtherVal(values.urgent_reason) && !values.urgent_reason_custom?.trim()) {
      return showMissing("કૃપા કરીને કામ બોર્ડ પર લેવાનું અન્ય કારણ દાખલ કરો.", "Please enter the custom reason for taking the matter on board.");
    }
    if (templateId === "fs_right_reopen_application" && isOtherVal(values.fs_failure_reason) && !values.fs_failure_reason_custom?.trim()) {
      return showMissing("કૃપા કરીને એફ.એસ. ન થઈ શકવાનું અન્ય કારણ દાખલ કરો.", "Please enter the custom reason for not completing F.S.");
    }
    if (templateId === "dd_karavani_arji" && isOtherVal(values.dismissal_reason) && !values.dismissal_reason_custom?.trim()) {
      return showMissing("કૃપા કરીને અન્ય કેસ ડિસમીસ કરવાનું કારણ દાખલ કરો.", "Please enter the custom reason for dismissal.");
    }
    if (templateId === "mudat_arji" && isOtherVal(values.adjournment_reason) && !(values.other_adjournment_reason || values.adjournment_reason_custom)?.trim()) {
      return showMissing("કૃપા કરીને અન્ય મુદ્દત માંગવાનું કારણ દાખલ કરો.", "Please enter the other reason for adjournment.");
    }
    if (templateId === "certified_copy_application" && isOtherVal(values.copy_request_purpose) && !(values.other_copy_request_purpose || values.copy_request_purpose_custom)?.trim()) {
      return showMissing("કૃપા કરીને અન્ય કારણ દાખલ કરો.", "Please enter the custom reason for copy request.");
    }
    if (isCopyAffidavit && isOtherVal(values.copy_purpose) && !(values.copy_purpose_custom || values.other_copy_purpose)?.trim()) {
      return showMissing("કૃપા કરીને નકલ માંગવાનું અન્ય કારણ લખો.", "Please specify the other purpose of copy.");
    }
    if (isCertUncertCopy) {
      if (isOtherVal(values.copy_reason) && !String(values.copy_reason_custom || "").trim()) {
        return showMissing("કૃપા કરીને નકલ માંગવાનું અન્ય કારણ લખો.", "Please specify the custom reason.");
      }
      if (parsePositiveCopyCount(values.number_of_copies) === null) {
        return showMissing("કૃપા કરીને નકલની માન્ય સંખ્યા (૧ કે તેથી વધુ) દાખલ કરો.", "Please enter a valid positive number of copies.");
      }
    }
    if (!caseId && getMissingCustomCaseTypeField(values)) {
      const msg = getCustomCaseTypeValidationMessage(language);
      setCustomCaseTypeError(msg);
      return showMissing(msg, msg);
    }
    if (getMissingCustomCourtField(values, language)) {
      return showMissing(
        "કૃપા કરીને અન્ય કોર્ટનું નામ ગુજરાતીમાં દાખલ કરો.",
        "Please enter the custom court name in English."
      );
    }
    setCustomCaseTypeError(undefined);
    if (isDastavejiPurava) {
      const evErr = validateEvidenceRows(values.evidence_items, language);
      if (evErr) {
        setEvidenceRowsError(evErr);
        return showMissing(evErr, evErr);
      }
      setEvidenceRowsError(undefined);
    }
    return true;
  };

  const validateFormReady = (): boolean => {
    if (isDastavejiPurava) {
      const evErr = validateEvidenceRows(values.evidence_items, language);
      if (evErr) {
        setEvidenceRowsError(evErr);
        if (missingRequired.length === 1 && missingRequired[0] === "evidence_items") {
          Alert.alert(language === "gu" ? "અધૂરી વિગત" : "Missing Information", evErr);
          return false;
        }
      } else {
        setEvidenceRowsError(undefined);
      }
    }
    if (missingRequired.length > 0) {
      Alert.alert(
        language === "gu" ? "અધૂરી વિગત" : "Missing Information",
        language === "gu" ? "કૃપા કરીને બધી જરૂરી વિગતો ભરો." : "Please fill all required fields before continuing."
      );
      return false;
    }
    return validateCustomReasons();
  };

  const getCleanBaseFilename = () =>
    (filename || "document").replace(/\.(pdf|docx|odt|png|zip)$/i, "").trim() || "document";

  const syncClearedSigningName = (): Record<string, any> => {
    const cur = valuesRef.current;
    if (isVakalatnama && !partySignManualRef.current && !String(cur.party_signature_name ?? "").trim()) {
      const restored = resolveVakalatnamaDefaultSigningName(cur);
      if (restored) {
        update("party_signature_name", restored);
        return { ...cur, party_signature_name: restored };
      }
    }
    return cur;
  };

  const genPreview = async () => {
    if (!validateFormReady()) return;
    const submitValues = syncClearedSigningName();
    setBusy(true);
    try {
      const payload = {
        template_id: resolveTemplateId(templateId, language) || templateId,
        case_id: caseId,
        language,
        values: toDocValues(submitValues, language),
      };
      lastPreviewKeyRef.current = JSON.stringify(payload);
      const res = await api.previewApp(payload);
      setPreview(res.content);
      setBlocks(res.blocks || []);
      if (res?.pdf_base64) {
        setPdfBase64(res.pdf_base64);
      }
      setStep("preview");
    } catch (e: any) {
      lastPreviewKeyRef.current = null;
      Alert.alert("Error", e.message);
    } finally {
      setBusy(false);
    }
  };

  const saveApplicationChanges = async () => {
    if (!activeApplicationId || !validateFormReady()) return;
    const submitValues = syncClearedSigningName();
    setSavingApplication(true);
    try {
      await api.updateApplication(activeApplicationId, {
        template_id: resolveTemplateId(templateId, language) || templateId,
        case_id: caseId,
        language,
        values: toDocValues(submitValues, language),
        form_values: sanitizeCaseTypeFormValuesForSave(submitValues),
        filename: getCleanBaseFilename(),
      });
      Alert.alert(
        language === "gu" ? "અરજી અપડેટ થઈ" : "Application Updated",
        language === "gu"
          ? "તમારી સેવ કરેલી અરજી Documents Vault માં અપડેટ થઈ ગઈ છે (નવી ડુપ્લીકેટ અરજી બની નથી)."
          : "Your saved application has been updated in Documents Vault without creating a duplicate.",
        [
          {
            text: language === "gu" ? "પ્રીવ્યૂ / ડાઉનલોડ" : "Preview / Download",
            onPress: () => {
              genPreview();
            },
          },
          {
            text: language === "gu" ? "Vault પર જાઓ" : "Back to Vault",
            onPress: () => router.replace({ pathname: "/vault", params: { tab: "documents" } }),
          },
        ]
      );
    } catch (e: any) {
      Alert.alert("Error", e?.message || "Could not update saved application.");
    } finally {
      setSavingApplication(false);
    }
  };

  const fetchPreviewPdf = useCallback(async (customValues?: Record<string, any>, customLang?: "en" | "gu") => {
    const activeValues = customValues || valuesRef.current;
    const activeLang = customLang || languageRef.current;
    if (
      missingRequired.length > 0 ||
      (!caseId && getMissingCustomCaseTypeField(activeValues)) ||
      getMissingCustomCourtField(activeValues, activeLang)
    ) {
      return;
    }
    if (isDastavejiPurava && validateEvidenceRows(activeValues.evidence_items, activeLang)) return;
    if (
      isCopyAffidavit &&
      (activeValues.copy_purpose === "other" || activeValues.copy_purpose === "અન્ય" || activeValues.copy_purpose === "Other") &&
      !(activeValues.copy_purpose_custom || activeValues.other_copy_purpose)?.trim()
    ) {
      return;
    }
    setPreviewLoading(true);
    try {
      const resolvedDocValues = toDocValuesRef.current
        ? toDocValuesRef.current(activeValues, activeLang)
        : toDocValues(activeValues, activeLang);
      const payload = {
        template_id: resolveTemplateId(templateId, activeLang) || templateId,
        case_id: caseId,
        language: activeLang,
        values: resolvedDocValues,
      };
      lastPreviewKeyRef.current = JSON.stringify(payload);
      const res = await api.previewApp(payload);
      if (res?.pdf_base64) {
        setPdfBase64(res.pdf_base64);
      }
      if (res?.content) {
        setPreview(res.content);
      }
      if (res?.blocks) {
        setBlocks(res.blocks);
      }
    } catch (e: any) {
      console.warn("[preview] failed to refresh preview PDF:", e);
    } finally {
      setPreviewLoading(false);
    }
  }, [templateId, caseId, missingRequired.length]);

  fetchPreviewPdfRef.current = fetchPreviewPdf;

  useEffect(() => {
    if (step !== "preview") return;
    if (missingRequired.length > 0) return;

    const resolvedDocValues = toDocValuesRef.current
      ? toDocValuesRef.current(values, language)
      : toDocValues(values, language);
    const nextKey = JSON.stringify({
      template_id: resolveTemplateId(templateId, language) || templateId,
      case_id: caseId,
      language,
      values: resolvedDocValues,
    });
    if (nextKey === lastPreviewKeyRef.current) return;

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    debounceTimerRef.current = setTimeout(() => {
      fetchPreviewPdf();
    }, 450);

    return () => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
    };
  }, [values, language, step, templateId, caseId, missingRequired.length, fetchPreviewPdf]);

  const download = async (format: "pdf" | "docx" | "odt" | "png") => {
    if (!activeApplicationId && !isUnlimited && walletBalance <= 0) {
      setShowPurchaseModal(true);
      return;
    }
    if (!validateCustomReasons()) return;
    if (draftTimer.current) {
      clearTimeout(draftTimer.current);
      draftTimer.current = null;
    }
    setBusy(true);
    setDownloading(format);
    setNotice(null);
    const submitValues = syncClearedSigningName();
    const wasUpdate = Boolean(activeApplicationId);
    try {
      const res = await api.downloadApp({
        application_id: activeApplicationId,
        template_id: resolveTemplateId(templateId, language) || templateId,
        case_id: caseId,
        language,
        values: toDocValues(submitValues, language),
        form_values: sanitizeCaseTypeFormValuesForSave(submitValues),
        format,
        filename: `${getCleanBaseFilename()}.${format}`,
      });
      if (!res?.base64) {
        throw new Error("The server returned an empty document. Please try again.");
      }
      if (!isUnlimited && !wasUpdate) {
        setWalletBalance((prev) => Math.max(0, prev - 1));
      }
      if (res?.application_id) {
        setActiveApplicationId(String(res.application_id));
      }
      const dlPayload = { filename: res.filename, mime_type: res.mime_type, base64: res.base64 };
      let savedResult: { mode: "downloaded" | "shared"; uri?: string; displayPath?: string };
      try {
        savedResult = await saveDocumentDetailed(dlPayload, format);
      } catch (saveErr: any) {
        const saveMsg = saveErr?.message || "Could not save file to device.";
        setNotice({ tone: "err", text: saveMsg });
        Alert.alert(language === "gu" ? "ફાઇલ સેવ ન થઈ" : "Unable to Save File", saveMsg);
        return;
      }

      const creditNote = isUnlimited || wasUpdate ? "" : " 1 template credit consumed.";
      const savedWhere = savedResult.displayPath ? ` (${savedResult.displayPath})` : "";
      const okText =
        Platform.OS !== "web"
          ? `${res.filename} ફોનમાં સેવ થઈ ગઈ${savedWhere}.${creditNote}`
          : `${res.filename} generated successfully.${creditNote}`;
      setNotice({ tone: "ok", text: `Saved to Phone — ${savedResult.displayPath || res.filename}.${creditNote}` });

      const doneDestination = () =>
        caseId
          ? router.replace({ pathname: "/case/[id]", params: { id: caseId } })
          : wasUpdate
          ? router.replace({ pathname: "/vault", params: { tab: "documents" } })
          : router.replace("/(tabs)/home");

      if (Platform.OS !== "web") {
        Alert.alert(
          language === "gu" ? "ફાઇલ ફોનમાં સેવ થઈ ગઈ" : "Saved to Phone",
          okText,
          [
            {
              text: language === "gu" ? "ફાઇલ ખોલો" : "Open File",
              onPress: () => {
                openSavedDocument(savedResult.uri, dlPayload, format).catch(() => {});
              },
            },
            {
              text: language === "gu" ? "શેર કરો" : "Share",
              onPress: () => {
                shareDocumentFile(dlPayload, format).catch(() => {});
              },
            },
            { text: language === "gu" ? "પૂર્ણ" : "Done", onPress: doneDestination },
          ]
        );
      } else {
        Alert.alert("Document Ready", okText, [{ text: "Done", onPress: doneDestination }]);
      }
    } catch (e: any) {
      const msg = e?.message || "Unknown error";
      if ((msg.toLowerCase().includes("insufficient") || msg.includes("402")) && !isUnlimited && !wasUpdate) {
        setNotice({
          tone: "err",
          text:
            Platform.OS === "web"
              ? "You have no templates remaining. Please purchase a plan."
              : language === "gu"
                ? "તમારી પાસે ક્રેડિટ બાકી નથી. ક્રેડિટ ખરીદવા માટે nyaysetupro.in વેબસાઇટની મુલાકાત લો."
                : "No credits remaining. Visit nyaysetupro.in on your browser to purchase credits.",
        });
        setShowPurchaseModal(true);
      } else if (msg.includes("429") || msg.toLowerCase().includes("too many")) {
        setNotice({ tone: "err", text: "Too many requests. Please wait a moment before trying again." });
        Alert.alert("Too Many Requests", "Please wait a moment before trying again.");
      } else if (msg.toLowerCase().includes("unable to download") || msg.toLowerCase().includes("invalid") || msg.toLowerCase().includes("empty")) {
        setNotice({ tone: "err", text: msg });
        Alert.alert("Unable to download the document", `${msg}`);
      } else if (format === "pdf") {
        setNotice({ tone: "err", text: isUnlimited || wasUpdate ? "PDF generation failed — try Download as Image." : "PDF generation failed. Your credit was refunded — try Download as Image." });
        Alert.alert("PDF generation failed", isUnlimited || wasUpdate ? "PDF generation failed. Try downloading the same document as an image instead." : "Your credit has been refunded. Try downloading the same document as an image instead.", [
          { text: "Cancel", style: "cancel" },
          { text: "Download as Image", onPress: () => download("png") },
        ]);
        console.warn("[download] pdf generation failed", msg);
      } else {
        setNotice({ tone: "err", text: isUnlimited || wasUpdate ? "Unable to download the document. Please try again." : "Unable to download the document. Please try again. Failed generations are refunded automatically." });
        Alert.alert("Unable to download the document", isUnlimited || wasUpdate ? "Please try again." : "Please try again. Your credit has not been lost — failed generations are refunded automatically.");
        console.warn("[download] generation failed", msg);
      }
    } finally {
      setBusy(false);
      setDownloading(null);
    }
  };

  const districtOptions = useMemo(
    () =>
      districts.map((d: any) => ({
        id: d.id,
        label: language === "gu" ? `${d.gu} (${d.en})` : `${d.en} (${d.gu})`,
      })),
    [districts, language]
  );

  const talukaOptions = useMemo(
    () =>
      talukas.map((t: any) => ({
        id: t.id,
        label: language === "gu" ? `${t.gu} (${t.en})` : `${t.en} (${t.gu})`,
      })),
    [talukas, language]
  );

  const directCourtOptions = useMemo(
    () => [
      ...courts.map((c: any) => ({
        id: c.id,
        label: language === "gu" ? `${c.gu} (${c.en})` : `${c.en} (${c.gu})`,
      })),
      { id: "other", label: "Other / અન્ય કોર્ટ" },
    ],
    [courts, language]
  );

  const caseTypeOptions = useMemo(
    () =>
      caseTypes.map((ct: any) => ({
        id: ct.id,
        label: language === "gu" ? `${ct.gu} (${ct.en})` : `${ct.en} (${ct.gu})`,
      })),
    [caseTypes, language]
  );

  const handleCourtSelect = (v: string, fieldKey?: string) => {
    const cleanVal = v ? String(v).trim() : "";
    if (cleanVal === "other") {
      if (fieldKey) update(fieldKey, "other");
      update("court", "other");
    } else {
      if (fieldKey) update(fieldKey, cleanVal);
      update("court", cleanVal);
    }
  };

  const renderCustomCourtFields = () => (
    <View style={{ gap: Spacing.sm, marginTop: Spacing.xs, marginBottom: Spacing.md }}>
      {language === "gu" ? (
        <Field
          testID="field-custom_court_name_gu"
          label="કોર્ટનું નામ (ગુજરાતીમાં) *"
          placeholder="દા.ત. મહે. પ્રિન્સિપાલ સિવિલ જજ સાહેબશ્રીની કોર્ટ"
          value={values.custom_court_name_gu || ""}
          onChangeText={(v) => update("custom_court_name_gu", v)}
        />
      ) : (
        <Field
          testID="field-custom_court_name_en"
          label="English Court Name *"
          placeholder="e.g. In the Court of Ld. Principal Civil Judge"
          value={values.custom_court_name_en || ""}
          onChangeText={(v) => update("custom_court_name_en", v)}
        />
      )}
    </View>
  );

  const renderCustomCaseTypeField = () => {
    const { label, placeholder } = getCustomCaseTypeFieldMeta(language);
    return (
      <Field
        testID="field-case_type_custom"
        label={label}
        placeholder={placeholder}
        value={values.case_type_custom || ""}
        error={customCaseTypeError}
        onChangeText={(txt) => {
          if (customCaseTypeError && txt.trim()) {
            setCustomCaseTypeError(undefined);
          }
          update("case_type_custom", txt);
        }}
      />
    );
  };

  const renderFieldInput = (f: any) => {
    if (f.key === "other_copy_request_purpose" || f.key === "other_adjournment_reason" || (isCertUncertCopy && f.key === "copy_reason_custom") || (templateId === "ulat_tapas_no_haq_kholvani_arji" && (f.key === "custom_reason" || f.key === "reopen_reason_other"))) return null;
    if (f.depends_on && values[f.depends_on] !== f.show_when) return null;
    const label = (language === "gu" ? (f.label_gu || f.label_en || f.label || f.key) : (f.label_en || f.label_gu || f.label || f.key)) + (f.required ? " *" : "");
    const pickLabel = (o: any) => typeof o === "string" ? o : (language === "gu" ? (o.label_gu || o.label_en || o.label || o.value || o.id || o.key || "") : (o.label_en || o.label_gu || o.label || o.value || o.id || o.key || ""));
    const fvalue = values[f.key];

    if (f.type === "evidence_table") {
      return (
        <EvidenceRowsField
          key={f.key}
          label={label}
          language={language}
          value={Array.isArray(fvalue) ? fvalue : [createEmptyEvidenceRow()]}
          onChange={(rows) => update(f.key, rows)}
          error={evidenceRowsError}
        />
      );
    }

    if (f.type === "date") {
      if (isPuravaOrWithdraw || isCopyAffidavit || isCertUncertCopy) {
        return (
          <HybridDateInput
            key={f.key}
            testID={`date-${f.key}`}
            label={label}
            value={fvalue}
            onChange={(v) => update(f.key, v)}
            placeholder={language === "gu" ? "DD/MM/YYYY લખો અથવા કેલેન્ડર પસંદ કરો" : "Type DD/MM/YYYY or select date"}
          />
        );
      }
      return (
        <DateField
          key={f.key}
          testID={`date-${f.key}`}
          label={label}
          value={fvalue}
          onChange={(v) => update(f.key, v)}
          placeholder={language === "gu" ? "તારીખ પસંદ કરો" : "Select date"}
        />
      );
    }

    if (f.type === "select" || f.type === "court_select") {
      if (f.source === "courts" || f.source === "case_court" || f.key === "court" || f.key === "court_name") {
        const isOther = fvalue === "other" || isOtherCourtSelected(values);
        const courtOptions = courts.length > 0
          ? [
              ...courts.map((c: any) => ({
                id: c.id,
                label: language === "gu" ? `${c.gu} (${c.en})` : `${c.en} (${c.gu})`,
              })),
              ...(!isOther && (fvalue || values.court || values.court_name) && !courts.some(c => c.id === (fvalue || values.court || values.court_name) || c.en === (fvalue || values.court || values.court_name) || c.gu === (fvalue || values.court || values.court_name)) ? [{
                id: fvalue || values.court || values.court_name,
                label: fvalue || values.court || values.court_name,
              }] : []),
              { id: "other", label: "Other / અન્ય કોર્ટ" },
            ]
          : [
              ...(f.options || []).map((o: any) => ({
                id: o.value || o.id,
                label: language === "gu" ? (o.label_gu || o.label_en) : (o.label_en || o.label_gu),
              })),
              ...(!isOther && (fvalue || values.court || values.court_name) && !(f.options || []).some((o: any) => (o.value || o.id) === (fvalue || values.court || values.court_name) || o.label_en === (fvalue || values.court || values.court_name) || o.label_gu === (fvalue || values.court || values.court_name)) ? [{
                id: fvalue || values.court || values.court_name,
                label: fvalue || values.court || values.court_name,
              }] : []),
              { id: "other", label: "Other / અન્ય કોર્ટ" },
            ];
        return (
          <View key={f.key} testID={`field-${f.key}`}>
            <Dropdown
              testID="field-court"
              label={label}
              language={language}
              required={Boolean(f.required)}
              value={isOther ? "other" : (fvalue || values.court || values.court_name || null)}
              emptyMessage={language === "gu" ? "કોઈ કોર્ટ ઉપલબ્ધ નથી. કૃપા કરીને એડમિનિસ્ટ્રેટરનો સંપર્ક કરો." : "No courts available. Please contact administrator."}
              options={courtOptions}
              onChange={(v) => handleCourtSelect(v, f.key)}
            />
            {isOther && renderCustomCourtFields()}
          </View>
        );
      }
      let rawOpts = f.options || [];
      if (f.source === "case_parties" && caseData) {
        rawOpts = [
          {
            value: "party",
            label_en: caseData.party_name ? `${caseData.party_name} (Applicant side)` : "Applicant side",
            label_gu: caseData.party_name ? `${caseData.party_name} (ફરિયાદી/અરજદાર/વાદી)` : "ફરિયાદી / અરજદાર / વાદી તરફથી",
          },
          {
            value: "opposite",
            label_en: caseData.opposite_party ? `${caseData.opposite_party} (Opposite side)` : "Opposite party side",
            label_gu: caseData.opposite_party ? `${caseData.opposite_party} (સામાવાળા/પ્રતિવાદી/આરોપી)` : "આરોપી / સામાવાળા / પ્રતિવાદી તરફથી",
          },
        ];
        if (f.key === "advocate_side" && templateId === "certified_report") {
          rawOpts.push({ value: "other", label_en: "Other", label_gu: "અન્ય" });
        }
      }
      if (templateId !== "warrant_rad_karvani_arji" && (f.key === "advocate_for" || f.key === "closed_party") && (values.party_1_role || values.party_2_role)) {
        const p1 = values.party_1_role;
        const p2 = values.party_2_role;
        const prioritized: any[] = [];
        const others: any[] = [];
        for (const opt of rawOpts) {
          const val = opt.value ?? opt.key;
          if (val === p1 || val === p2) {
            prioritized.push(opt);
          } else {
            others.push(opt);
          }
        }
        rawOpts = [...prioritized, ...others];
      }
      const opts = rawOpts.map((o: any) => ({ id: o.value ?? o.key, label: pickLabel(o) }));
      const isOtherReason = f.key === "argument_failure_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherUrgentReason = f.key === "urgent_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherFsFailureReason = f.key === "fs_failure_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherAbsenceReason = f.key === "absence_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherDismissalReason = f.key === "dismissal_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherAdjournmentReason = f.key === "adjournment_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherCopyRequestPurpose = f.key === "copy_request_purpose" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherCopyAffidavitPurpose = f.key === "copy_purpose" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherCertUncertReason = f.key === "copy_reason" && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      const isOtherUlatTapasReason = (f.key === "reason" || f.key === "reopen_reason") && (fvalue === "અન્ય" || fvalue === "other" || fvalue === "Other");
      return (
        <View key={f.key} style={{ marginBottom: Spacing.md }}>
          <Dropdown
            testID={`field-${f.key}`}
            label={label}
            language={language}
            required={Boolean(f.required)}
            value={fvalue || null}
            options={opts}
            onChange={(v) => update(f.key, v)}
          />
          {isOtherReason && (
            <Field
              testID="field-argument_failure_reason_custom"
              label={language === "gu" ? "યોગ્ય કારણ લખો" : "Enter Reason"}
              placeholder={language === "gu" ? "યોગ્ય કારણ લખો" : "Enter appropriate reason"}
              value={values.argument_failure_reason_custom || ""}
              onChangeText={(txt) => update("argument_failure_reason_custom", txt)}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherUrgentReason && (
            <Field
              testID="field-urgent_reason_custom"
              label={language === "gu" ? "યોગ્ય કારણ લખો" : "Enter Reason"}
              placeholder={language === "gu" ? "યોગ્ય કારણ લખો..." : "Enter appropriate reason..."}
              multiline={true}
              value={values.urgent_reason_custom || ""}
              onChangeText={(txt) => update("urgent_reason_custom", txt)}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherAbsenceReason && (
            <Field
              testID="field-absence_reason_custom"
              label={language === "gu" ? "યોગ્ય કારણ લખો" : "Enter Reason"}
              placeholder={language === "gu" ? "યોગ્ય કારણ લખો" : "Enter appropriate reason"}
              value={values.absence_reason_custom || ""}
              onChangeText={(txt) => update("absence_reason_custom", txt)}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherDismissalReason && (
            <Field
              testID="field-dismissal_reason_custom"
              label={language === "gu" ? "અન્ય કેસ ડિસમીસ કરવાનું કારણ" : "Other Reason for Dismissal"}
              placeholder={language === "gu" ? "અન્ય કેસ ડિસમીસ કરવાનું કારણ દાખલ કરો..." : "Enter custom reason for dismissal..."}
              multiline={true}
              value={values.dismissal_reason_custom || ""}
              onChangeText={(txt) => update("dismissal_reason_custom", txt)}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherAdjournmentReason && (
            <Field
              testID="field-other_adjournment_reason"
              label={language === "gu" ? "અન્ય મુદ્દત માંગવાનું કારણ" : "Other Reason for Adjournment"}
              placeholder={language === "gu" ? "અન્ય મુદ્દત માંગવાનું કારણ લખો..." : "Enter custom reason for adjournment..."}
              multiline={true}
              value={values.other_adjournment_reason || values.adjournment_reason_custom || ""}
              onChangeText={(txt) => {
                update("other_adjournment_reason", txt);
                update("adjournment_reason_custom", txt);
              }}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherCopyRequestPurpose && (
            <Field
              testID="field-other_copy_request_purpose"
              label={language === "gu" ? "અન્ય કારણ" : "Other Purpose"}
              placeholder={language === "gu" ? "ઉદાહરણ: સરકારી કચેરીમાં રજૂ કરવા અર્થે" : "Example: For submission to government office"}
              multiline={true}
              value={values.other_copy_request_purpose || values.copy_request_purpose_custom || ""}
              onChangeText={(txt) => {
                update("other_copy_request_purpose", txt);
                update("copy_request_purpose_custom", txt);
              }}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherCopyAffidavitPurpose && (
            <Field
              testID="field-copy_purpose_custom"
              label={language === "gu" ? "અન્ય કારણ લખો *" : "Specify Purpose *"}
              placeholder={language === "gu" ? "નકલ માંગવાનું અન્ય કારણ લખો" : "Enter purpose for copy"}
              value={values.copy_purpose_custom || values.other_copy_purpose || ""}
              onChangeText={(txt) => {
                update("copy_purpose_custom", txt);
                update("other_copy_purpose", txt);
              }}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherCertUncertReason && (
            <Field
              testID="field-copy_reason_custom"
              label={language === "gu" ? "અન્ય કારણ લખો *" : "Specify Reason *"}
              placeholder={language === "gu" ? "નકલ માંગવાનું અન્ય કારણ લખો" : "Enter custom reason"}
              value={values.copy_reason_custom || ""}
              onChangeText={(txt) => update("copy_reason_custom", txt)}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherFsFailureReason && (
            <Field
              testID="field-fs_failure_reason_custom"
              label={language === "gu" ? "યોગ્ય કારણ લખો" : "Enter Reason"}
              placeholder={language === "gu" ? "યોગ્ય કારણ લખો..." : "Enter appropriate reason..."}
              multiline={true}
              value={values.fs_failure_reason_custom || ""}
              onChangeText={(txt) => update("fs_failure_reason_custom", txt)}
              style={{ marginTop: Spacing.sm }}
            />
          )}
          {isOtherUlatTapasReason && (
            <Field
              testID="field-custom_reason"
              label={language === "gu" ? "અન્ય કારણ" : "Custom Reason"}
              placeholder={language === "gu" ? "ઉલટ-તપાસ ન થઈ શકવાનું ચોક્કસ કારણ લખો" : "Enter specific reason"}
              value={values.custom_reason || values.reopen_reason_other || ""}
              onChangeText={(txt) => {
                update("custom_reason", txt);
                update("reopen_reason_other", txt);
              }}
              style={{ marginTop: Spacing.sm }}
            />
          )}
        </View>
      );
    }

    if (f.type === "radio") {
      const opts = f.options || [];
      return (
        <View key={f.key} style={{ marginBottom: Spacing.md }}>
          <Text style={[styles.fieldLbl, { color: colors.onSurfaceSecondary }]}>{label}</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: Spacing.sm }}>
            {opts.map((o: any) => {
              const v = o.value ?? o.key;
              const active = fvalue === v;
              return (
                <Pressable
                  key={v}
                  testID={`field-${f.key}-opt-${v}`}
                  onPress={() => update(f.key, v)}
                  style={[
                    styles.langChip,
                    {
                      backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary,
                      borderColor: active ? colors.brandPrimary : colors.border,
                      minHeight: 40,
                    },
                  ]}
                >
                  <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontWeight: "700" }}>{pickLabel(o)}</Text>
                </Pressable>
              );
            })}
          </View>
        </View>
      );
    }

    if ((templateId === "closing_argument_right_application" || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") && f.key === "advocate_name") {
      return (
        <Field
          key={f.key}
          testID="field-advocate_name"
          label={language === "gu" ? (templateId === "dd_karavani_arji" ? (f.label_gu || "વકીલશ્રી નું નામ") : templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji" ? "ના એડવોકેટ" : "ના એડવોકેટ (હોદ્દો)") : (f.label_en || "Advocate Name")}
          placeholder={language === "gu" ? "કોના તરફે એડવોકેટ માંથી આપોઆપ આવશે" : "Auto-derived from Advocate For"}
          value={fvalue || ""}
          editable={false}
          style={{ opacity: 0.9, backgroundColor: colors.surfaceSecondary }}
        />
      );
    }

    if ((isPuravaOrWithdraw || isCopyAffidavit || isCertUncertCopy || templateId === "reopen_right_to_argue_application" || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji") && f.key === "place") {
      const displayPlace = isCertUncertCopy
        ? resolveLocalizedPlaceFromMaster("", values.district, talukas, districts, language)
        : (isPuravaOrWithdraw || isCopyAffidavit)
        ? resolveLocalizedPlaceFromMaster(values.taluka, values.district, talukas, districts, language) || fvalue || ""
        : fvalue || "";
      const sigPreview = isDastavejiPurava
        ? resolveEvidenceSignatureText(values.advocate_for, language)
        : isWithdrawPurshis
        ? resolveWithdrawPurshisSignatureText(values.advocate_for, language)
        : "";
      return (
        <View key={f.key}>
          <Field
            testID="field-place"
            label={label}
            placeholder={language === "gu" ? (isPuravaOrWithdraw || isCopyAffidavit || templateId === "exemption_arji" || templateId === "dd_karavani_arji" || templateId === "mudat_arji" || templateId === "fs_right_closure_application" || templateId === "fs_right_reopen_application" || templateId === "kam_board_par_levani_arji" || templateId === "warrant_rad_karvani_arji" || templateId === "ulat_tapas_no_haq_bandh_karavani_arji" || templateId === "ulat_tapas_no_haq_kholvani_arji" || templateId === "samadhan_purshish" || templateId === "warrant_no_hath_bido_apvani_arji" || templateId === "document_exhibit_application" || templateId === "aanke_padvani_arji" ? "તાલુકા અને જીલ્લા માંથી આપોઆપ આવશે" : "જીલ્લા માંથી આપોઆપ આવશે") : "Auto-derived from Location"}
            value={displayPlace}
            editable={false}
            style={{ opacity: 0.9, backgroundColor: colors.surfaceSecondary }}
          />
          {sigPreview ? (
            <View
              testID="evidence-signature-preview"
              style={{
                backgroundColor: colors.surfaceSecondary,
                borderColor: colors.border,
                borderWidth: 1,
                borderRadius: Radius.md,
                paddingHorizontal: 12,
                paddingVertical: 10,
                marginBottom: Spacing.md,
              }}
            >
              <Text style={{ color: colors.muted, fontSize: 11, fontWeight: "600", marginBottom: 2 }}>
                {language === "gu" ? "આપોઆપ સહી વિગત" : "Auto-Derived Signature Label"}
              </Text>
              <Text style={{ color: colors.onSurface, fontSize: 14, fontWeight: "700" }}>{sigPreview}</Text>
            </View>
          ) : null}
        </View>
      );
    }

    if (isCopyAffidavit && f.key === "deponent_signature_name") {
      return (
        <Field
          key={f.key}
          testID="field-deponent_signature_name"
          label={label}
          placeholder={language === "gu" ? "સોગંદનામું કરનારના નામમાંથી આપોઆપ આવશે" : "Auto-filled from Name of Deponent"}
          value={values.deponent_name || fvalue || ""}
          editable={false}
          style={{ opacity: 0.9, backgroundColor: colors.surfaceSecondary }}
        />
      );
    }

    const kt =
      f.type === "number"
        ? "number-pad"
        : f.type === "mobile"
        ? "phone-pad"
        : f.type === "email"
        ? "email-address"
        : "default";

    return (
      <Field
        key={f.key}
        testID={`field-${f.key}`}
        label={label}
        multiline={f.type === "textarea"}
        placeholder={language === "gu" ? f.placeholder_gu || f.placeholder : f.placeholder_en || f.placeholder}
        keyboardType={kt as any}
        maxLength={f.type === "mobile" ? 15 : undefined}
        autoCapitalize={f.type === "email" ? "none" : undefined}
        value={fvalue || ""}
        onChangeText={(v) => update(f.key, v)}
      />
    );
  };

  if (loading) {
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
        <View style={[styles.header, { borderBottomColor: colors.border }]}>
          <Pressable
            testID="tpl-loading-back"
            onPress={() => safeBack(caseId ? `/case/${caseId}` : "/(tabs)/home")}
            hitSlop={12}
          >
            <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
          </Pressable>
          <Text style={[styles.h1, { color: colors.onSurface }]} numberOfLines={1}>Loading...</Text>
          <View style={{ width: 24 }} />
        </View>
        <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}>
          <ActivityIndicator size="large" color={colors.brandPrimary} />
        </View>
      </SafeAreaView>
    );
  }

  if (!template) {
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface, alignItems: "center", justifyContent: "center", padding: Spacing.xl }}>
        <Ionicons name="alert-circle-outline" size={54} color={colors.error || "#B91C1C"} />
        <Text style={{ color: colors.onSurface, fontSize: 18, fontWeight: "700", marginTop: Spacing.md, textAlign: "center" }}>
          {language === "gu" ? "અરજી લોડ કરી શકાઈ નથી" : "Could not load application template"}
        </Text>
        <Text style={{ color: colors.muted, fontSize: 13, marginTop: Spacing.xs, textAlign: "center", maxWidth: 420 }}>
          {error || (language === "gu" ? "કૃપા કરીને તમારું નેટવર્ક કનેક્શન તપાસો અથવા ફરી પ્રયાસ કરો." : "Please check your network connection and try again.")}
        </Text>
        <View style={{ flexDirection: "row", gap: Spacing.md, marginTop: Spacing.xl }}>
          <Pressable
            testID="tpl-error-back"
            onPress={() => safeBack(caseId ? `/case/${caseId}` : "/(tabs)/home")}
            style={{ paddingHorizontal: Spacing.lg, paddingVertical: 12, borderRadius: Radius.md, borderWidth: 1, borderColor: colors.border }}
          >
            <Text style={{ color: colors.onSurface, fontWeight: "600" }}>
              {language === "gu" ? "પાછા જાઓ (Back)" : "Back"}
            </Text>
          </Pressable>
          <Pressable
            testID="tpl-error-retry"
            onPress={loadData}
            style={{ paddingHorizontal: Spacing.xl, paddingVertical: 12, borderRadius: Radius.md, backgroundColor: colors.brandPrimary }}
          >
            <Text style={{ color: colors.onBrandPrimary, fontWeight: "700" }}>
              {language === "gu" ? "ફરી પ્રયાસ કરો (Retry)" : "Retry"}
            </Text>
          </Pressable>
        </View>
      </SafeAreaView>
    );
  }

  return (
    <ErrorBoundary fallbackTitle={language === "gu" ? "અરજી પ્રદર્શિત કરવામાં ક્ષતિ" : "Template Rendering Error"} onRetry={loadData}>
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
          {/* Header */}
          <View style={[styles.header, { borderBottomColor: colors.border }]}>
            <Pressable
              testID="tpl-back"
              onPress={() => (step === "fields" ? safeBack(caseId ? `/case/${caseId}` : initialApplicationId ? "/vault" : "/(tabs)/home") : setStep("fields"))}
              hitSlop={12}
            >
              <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
            </Pressable>
            <Text style={[styles.h1, { color: colors.onSurface }]} numberOfLines={1}>
              {language === "gu" ? template?.name_gu || template?.name_en : template?.name_en || template?.name_gu}
            </Text>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
              {autosaveStatus !== "idle" && (
                <View
                  testID="autosave-status-badge"
                  style={{
                    flexDirection: "row",
                    alignItems: "center",
                    gap: 4,
                    backgroundColor: autosaveStatus === "error" ? "#FEE2E2" : autosaveStatus === "saving" ? "#FEF3C7" : "#DCFCE7",
                    paddingHorizontal: 8,
                    paddingVertical: 4,
                    borderRadius: Radius.full,
                    borderWidth: 1,
                    borderColor: autosaveStatus === "error" ? "#FCA5A5" : autosaveStatus === "saving" ? "#FDE68A" : "#86EFAC",
                  }}
                >
                  {autosaveStatus === "saving" ? (
                    <ActivityIndicator size="small" color="#D97706" style={{ transform: [{ scale: 0.65 }] }} />
                  ) : (
                    <Ionicons
                      name={autosaveStatus === "saved" ? "checkmark-circle" : "alert-circle"}
                      size={12}
                      color={autosaveStatus === "saved" ? "#15803D" : "#B91C1C"}
                    />
                  )}
                  <Text
                    style={{
                      fontSize: 10,
                      fontWeight: "700",
                      color: autosaveStatus === "error" ? "#B91C1C" : autosaveStatus === "saving" ? "#92400E" : "#15803D",
                    }}
                  >
                    {autosaveStatus === "saving"
                      ? (language === "gu" ? "સેવ થાય છે…" : "Saving…")
                      : autosaveStatus === "saved"
                      ? (language === "gu" ? `સેવ થયું ${lastSavedAt || ""}` : `Saved ${lastSavedAt || ""}`)
                      : (language === "gu" ? "સેવ નિષ્ફળ" : "Save failed")}
                  </Text>
                </View>
              )}
              <Pressable
                testID="template-wallet-badge"
                onPress={() => !isUnlimited && setShowPurchaseModal(true)}
                style={{
                  flexDirection: "row",
                  alignItems: "center",
                  gap: 4,
                  backgroundColor: colors.surfaceSecondary,
                  paddingHorizontal: 10,
                  paddingVertical: 5,
                  borderRadius: Radius.md,
                  borderWidth: 1,
                  borderColor: colors.border,
                }}
              >
                <Ionicons name="diamond" size={13} color="#C5A059" />
                <Text style={{ fontSize: 11, fontWeight: "700", color: isUnlimited ? "#10B981" : walletBalance > 0 ? colors.onSurface : "#EF4444" }}>
                  {isUnlimited ? (language === "gu" ? "અમર્યાદિત" : "Unlimited") : walletBalance}
                </Text>
              </Pressable>
            </View>
          </View>

        {/* Step indicator */}
        <View style={styles.steps}>
          {(["fields", "preview", "output"] as Step[]).map((s, i) => {
            const active = step === s;
            const done = ["fields", "preview", "output"].indexOf(step) > i;
            return (
              <View key={s} style={{ flex: 1, alignItems: "center" }}>
                <View
                  style={[
                    styles.stepDot,
                    { backgroundColor: active || done ? colors.brandPrimary : colors.surfaceTertiary },
                  ]}
                >
                  {done ? (
                    <Ionicons name="checkmark" size={14} color={colors.onBrandPrimary} />
                  ) : (
                    <Text style={{ color: active ? colors.onBrandPrimary : colors.muted, fontWeight: "700", fontSize: 12 }}>
                      {i + 1}
                    </Text>
                  )}
                </View>
                <Text style={{ color: active ? colors.onSurface : colors.muted, fontSize: 10, marginTop: 4, fontWeight: "600" }}>
                  {s === "fields" ? (language === "gu" ? "વિગતો" : "Details") : s === "preview" ? (language === "gu" ? "પ્રીવ્યૂ" : "Preview") : (language === "gu" ? "ડાઉનલોડ" : "Download")}
                </Text>
              </View>
            );
          })}
        </View>

        {step === "fields" && (
          <KeyboardAwareScrollView
            contentContainerStyle={isDesktop ? { alignItems: "center", padding: Spacing.xl, paddingBottom: 140 } : { padding: Spacing.lg, paddingBottom: 120 }}
            keyboardShouldPersistTaps="handled"
          >
            <View style={isDesktop ? { maxWidth: 1100, width: "100%", flexDirection: "row", gap: Spacing.xxl, alignItems: "flex-start" } : undefined}>
            <View style={isDesktop ? { flex: 1, minWidth: 0 } : undefined}>

            {/* Case Mode: Auto-filled from case — read-only, inherited, never re-entered */}
            {caseId && inheritedRows.length > 0 && (
              <View style={[styles.autofill, { backgroundColor: colors.brandTertiary, borderColor: colors.brandPrimary + "40", marginBottom: Spacing.lg }]}>
                <View style={{ flexDirection: "row", alignItems: "center", marginBottom: Spacing.xs }}>
                  <Ionicons name="sparkles" size={16} color={colors.onBrandTertiary} />
                  <Text style={{ color: colors.onBrandTertiary, fontWeight: "800", fontSize: 12, marginLeft: 6, letterSpacing: 0.5 }}>
                    AUTO-FILLED FROM CASE
                  </Text>
                </View>
                <Text style={{ color: colors.onBrandTertiary, opacity: 0.8, fontSize: 11, marginBottom: Spacing.sm }}>
                  {language === "gu" ? "કેસમાંથી મેળવેલ વિગતો — ફરીથી ભરવાની જરૂર નથી." : "Taken from the linked case — locked, no need to enter again."}
                </Text>
                {inheritedRows.map((r) => (
                  <View
                    key={r.key}
                    style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: 3 }}
                  >
                    <Text style={{ color: colors.onBrandTertiary, opacity: 0.85, fontSize: 12 }}>{r.label}</Text>
                    <Text
                      style={{ color: colors.onBrandTertiary, fontWeight: "700", fontSize: 12, flexShrink: 1, marginLeft: Spacing.md, textAlign: "right" }}
                      numberOfLines={2}
                    >
                      {r.value}
                    </Text>
                  </View>
                ))}
              </View>
            )}

            {/* Vakalatnama: Dedicated Advocate Details Section */}
            {isVakalatnama && (
              <View style={{ marginBottom: Spacing.lg }}>
                <Text style={[styles.lbl, { color: colors.onSurface, marginBottom: Spacing.xs }]}>
                  {language === "gu" ? "એડવોકેટ વિગત" : "Advocate Details"}
                </Text>
                <Text style={{ color: colors.muted, fontSize: 12, marginBottom: Spacing.md }}>
                  {language === "gu"
                    ? "પ્રોફાઇલમાંથી મેળવેલ વિગતો — આ વકીલાતનામા માટે જરૂર મુજબ ફેરફાર કરી શકો છો"
                    : "Pre-filled from advocate profile — edit if needed for this Vakalatnama."}
                </Text>

                <Field
                  testID="field-advocate_name"
                  label={(language === "gu" ? "એડવોકેટનું નામ" : "Advocate Name") + " *"}
                  placeholder={language === "gu" ? "દા.ત. એડવોકેટ જે એમ જાદવ" : "e.g. Adv. J M Jadav"}
                  value={values.advocate_name || ""}
                  onChangeText={(v) => update("advocate_name", v)}
                />

                <Field
                  testID="field-advocate_qualification"
                  label={language === "gu" ? "લાયકાત" : "Qualification (Optional)"}
                  placeholder={language === "gu" ? "દા.ત. B.A., LL.B." : "e.g. B.A., LL.B."}
                  value={values.advocate_qualification || ""}
                  onChangeText={(v) => update("advocate_qualification", v)}
                />

                <Field
                  testID="field-advocate_enrollment_number"
                  label={language === "gu" ? "સનદ / એનરોલમેન્ટ નંબર" : "Sanad / Enrollment Number (Optional)"}
                  placeholder={language === "gu" ? "દા.ત. G/522/2025" : "e.g. G/522/2025"}
                  value={values.advocate_enrollment_number || values.advocate_enrollment_no || values.sanad_number || ""}
                  onChangeText={(v) => {
                    update("advocate_enrollment_number", v);
                    update("advocate_enrollment_no", v);
                    update("sanad_number", v);
                    update("bar_council_no", v);
                  }}
                />

                <Field
                  testID="field-advocate_address"
                  label={language === "gu" ? "એડવોકેટ સરનામું" : "Advocate Address (Optional)"}
                  placeholder={language === "gu" ? "ઓફિસનું સરનામું દાખલ કરો" : "Enter office address"}
                  value={values.advocate_address || ""}
                  multiline
                  numberOfLines={3}
                  onChangeText={(v) => update("advocate_address", v)}
                />

                <Field
                  testID="field-advocate_email"
                  label={language === "gu" ? "ઇમેઇલ આઇડી" : "Email ID (Optional)"}
                  placeholder={language === "gu" ? "દા.ત. advocate@example.com" : "e.g. advocate@example.com"}
                  value={values.advocate_email || ""}
                  keyboardType="email-address"
                  onChangeText={(v) => update("advocate_email", v)}
                />

                <Field
                  testID="field-advocate_mobile"
                  label={language === "gu" ? "મોબાઇલ નંબર" : "Mobile Number (Optional)"}
                  placeholder={language === "gu" ? "દા.ત. 9876543210" : "e.g. 9876543210"}
                  value={values.advocate_mobile || ""}
                  keyboardType="phone-pad"
                  onChangeText={(v) => update("advocate_mobile", v)}
                />
              </View>
            )}

            {/* No-Case Mode: Render dynamic Base / Header Fields */}
            {!caseId && (
              <View style={{ marginBottom: Spacing.lg }}>
                <Text style={[styles.lbl, { color: colors.onSurface, marginBottom: Spacing.xs }]}>
                  {language === "gu" ? "કેસ અને કોર્ટ વિગત" : "Case & Court Details"}
                </Text>
                <Text style={{ color: colors.muted, fontSize: 12, marginBottom: Spacing.md }}>
                  {language === "gu" ? "આ અરજી માટે જરૂરી મુખ્ય વિગતો" : "Basic court & party details required for this application"}
                </Text>

                <Dropdown
                  testID="field-district"
                  searchable
                  required
                  language={language}
                  label={(language === "gu" ? "જિલ્લો" : "District") + " *"}
                  value={values.district || null}
                  options={districtOptions}
                  onChange={(v) => update("district", v)}
                />

                <Dropdown
                  testID="field-taluka"
                  searchable
                  language={language}
                  label={language === "gu" ? "તાલુકો (વૈકલ્પિક)" : "Taluka (Optional)"}
                  value={values.taluka || null}
                  options={talukaOptions}
                  onChange={(v) => update("taluka", v)}
                />

                {(() => {
                  const isOther = isOtherCourtSelected(values);
                  return (
                    <View>
                      <Dropdown
                        testID="field-court"
                        searchable
                        required
                        language={language}
                        label={(language === "gu" ? "કોર્ટનું નામ" : "Court Name") + " *"}
                        value={isOther ? "other" : (values.court || values.court_name || null)}
                        emptyMessage={language === "gu" ? "કોઈ કોર્ટ ઉપલબ્ધ નથી. કૃપા કરીને એડમિનિસ્ટ્રેટરનો સંપર્ક કરો." : "No courts available. Please contact administrator."}
                        options={directCourtOptions}
                        onChange={(v) => handleCourtSelect(v)}
                      />
                      {isOther && renderCustomCourtFields()}
                    </View>
                  );
                })()}

                {(() => {
                  const isOtherCaseType = isOtherCaseTypeSelected(values);
                  return (
                    <View>
                      <Dropdown
                        testID="field-case_type"
                        searchable
                        required
                        language={language}
                        label={(language === "gu" ? "કેસનો પ્રકાર" : "Case Type") + " *"}
                        value={isOtherCaseType ? "other" : (values.case_type || null)}
                        options={caseTypeOptions}
                        onChange={(v) => {
                          update("case_type", v);
                          setCustomCaseTypeError(undefined);
                        }}
                      />
                      {isOtherCaseType && renderCustomCaseTypeField()}
                    </View>
                  );
                })()}

                <Field
                  testID="field-case_number"
                  label={(language === "gu" ? "કેસ નંબર" : "Case Number") + (templateId === "jamin_bond" ? "" : " *")}
                  placeholder={
                    templateId === "jamin_bond"
                      ? (language === "gu" ? "દા.ત. ૧૨૩૪/૨૦૨૬ અથવા ગુન્હા રજી. નં." : "e.g. 1234/2026 or Crime Reg. No.")
                      : (language === "gu" ? "દા.ત. ૧૨૩૪/૨૦૨૬" : "e.g. 1234/2026")
                  }
                  value={values.case_number || ""}
                  onChangeText={(v) => update("case_number", v)}
                />

                <RoleChips
                  label={language === "gu" ? "પક્ષકાર-૧ની ભૂમિકા" : "Party 1 Role"}
                  options={PARTY_1_ROLES.map((r) => ({
                    value: r.value,
                    label:
                      language === "gu"
                        ? (isPuravaOrWithdraw || isCopyAffidavit) && r.value === "complainant"
                          ? "ફરિયાદી"
                          : r.label_gu
                        : r.label_en,
                  }))}
                  value={values.party_role || values.party_1_role || "complainant"}
                  onChange={(v) => {
                    update("party_role", v);
                    update("party_1_role", v);
                  }}
                />

                <Field
                  testID="field-party_name"
                  label={(language === "gu" ? "પક્ષકાર - ૧ નું નામ" : "Party 1 Name") + " *"}
                  placeholder={language === "gu" ? "પક્ષકાર-૧નું પૂરું નામ" : "Full Name of Party 1"}
                  value={values.party_name || values.party_1_name || ""}
                  onChangeText={(v) => {
                    update("party_name", v);
                    update("party_1_name", v);
                  }}
                />

                <RoleChips
                  label={language === "gu" ? "પક્ષકાર-૨ની ભૂમિકા" : "Party 2 Role"}
                  options={PARTY_2_ROLES.map((r) => ({
                    value: r.value,
                    label:
                      language === "gu"
                        ? r.label_gu
                        : isCopyAffidavit && r.value === "opponent"
                        ? "Respondent"
                        : r.label_en,
                  }))}
                  value={values.opposite_party_role || values.party_2_role || "accused"}
                  onChange={(v) => {
                    update("opposite_party_role", v);
                    update("party_2_role", v);
                  }}
                />

                <Field
                  testID="field-opposite_party"
                  label={(language === "gu" ? "પક્ષકાર - ૨ નું નામ" : "Party 2 Name") + " *"}
                  placeholder={language === "gu" ? "પક્ષકાર-૨નું પૂરું નામ" : "Full Name of Party 2"}
                  value={values.opposite_party || values.party_2_name || ""}
                  onChangeText={(v) => {
                    update("opposite_party", v);
                    update("party_2_name", v);
                  }}
                />

                {!isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy && templateId !== "closing_argument_right_application" && templateId !== "reopen_right_to_argue_application" && templateId !== "exemption_arji" && templateId !== "dd_karavani_arji" && templateId !== "mudat_arji" && templateId !== "fs_right_closure_application" && templateId !== "fs_right_reopen_application" && templateId !== "kam_board_par_levani_arji" && templateId !== "warrant_rad_karvani_arji" && templateId !== "ulat_tapas_no_haq_bandh_karavani_arji" && templateId !== "ulat_tapas_no_haq_kholvani_arji" && templateId !== "samadhan_purshish" && templateId !== "warrant_no_hath_bido_apvani_arji" && templateId !== "document_exhibit_application" && templateId !== "aanke_padvani_arji" && !isVakalatnama && (
                  <Field
                    testID="field-advocate_name"
                    label={(language === "gu" ? "એડવોકેટનું નામ" : "Advocate Name") + " *"}
                    placeholder={language === "gu" ? "દા.ત. એડવોકેટ રોનક સોલંકી" : "e.g. Adv. Ronak Solanki"}
                    value={values.advocate_name || ""}
                    onChangeText={(v) => update("advocate_name", v)}
                  />
                )}
              </View>
            )}

            {/* Application-Specific Fields */}
            <Text style={[styles.lbl, { color: colors.onSurface, marginTop: Spacing.md }]}>
              {language === "gu" ? "અરજીની વિગત" : "Application Details"}
            </Text>
            <Text style={{ color: colors.muted, fontSize: 12, marginBottom: Spacing.md, marginTop: 4 }}>
              {language === "gu" ? "આ અરજી માટે જરૂરી ચોક્કસ વિગતો" : "Only the fields required specifically for this application."}
            </Text>

            {hasRepresentingParty && (
              <RoleChips
                label={(language === "gu" ? "કોના તરફે એડવોકેટ *" : "Advocate For *")}
                options={representingPartyOptions}
                value={
                  values.representing_party === "party_2" || values.representing_party === "opposite"
                    ? "party_2"
                    : "party_1"
                }
                onChange={(v) => {
                  update("representing_party", v);
                  update("advocate_side", v === "party_2" ? "opposite" : "party");
                }}
              />
            )}

            {isVakalatnama && (() => {
              const defaultSigningName = resolveVakalatnamaDefaultSigningName(values);
              return (
                <Field
                  testID="field-party_signature_name"
                  label={language === "gu" ? "પક્ષકારનું નામ (સહી કરનાર) (વૈકલ્પિક)" : "Name of Party Signing (Optional)"}
                  placeholder={
                    defaultSigningName ||
                    (language === "gu" ? "સહી કરનાર પક્ષકારનું નામ" : "Name of party signing")
                  }
                  value={values.party_signature_name !== undefined ? values.party_signature_name : ""}
                  onChangeText={(v) => update("party_signature_name", v)}
                  onBlur={() => {
                    if (!partySignManualRef.current && !String(valuesRef.current.party_signature_name ?? "").trim()) {
                      const fallback = resolveVakalatnamaDefaultSigningName(valuesRef.current);
                      if (fallback) update("party_signature_name", fallback);
                    }
                  }}
                />
              );
            })()}

            {appSpecificFields.map((f: any) => renderFieldInput(f))}

            {/* Date Field — ALWAYS THE LAST FIELD (except closing_argument_right_application, reopen_right_to_argue_application, exemption_arji, dd_karavani_arji, mudat_arji, fs_right_closure_application, fs_right_reopen_application, kam_board_par_levani_arji, warrant_rad_karvani_arji, ulat_tapas_no_haq_bandh_karavani_arji, ulat_tapas_no_haq_kholvani_arji, samadhan_purshish, warrant_no_hath_bido_apvani_arji, and document_exhibit_application where date is in template sequence) */}
            {!isPuravaOrWithdraw && !isCopyAffidavit && !isCertUncertCopy && templateId !== "closing_argument_right_application" && templateId !== "reopen_right_to_argue_application" && templateId !== "exemption_arji" && templateId !== "dd_karavani_arji" && templateId !== "mudat_arji" && templateId !== "fs_right_closure_application" && templateId !== "fs_right_reopen_application" && templateId !== "kam_board_par_levani_arji" && templateId !== "warrant_rad_karvani_arji" && templateId !== "ulat_tapas_no_haq_bandh_karavani_arji" && templateId !== "ulat_tapas_no_haq_kholvani_arji" && templateId !== "samadhan_purshish" && templateId !== "warrant_no_hath_bido_apvani_arji" && templateId !== "document_exhibit_application" && templateId !== "aanke_padvani_arji" && (
              <View style={{ marginTop: Spacing.sm }}>
                {renderFieldInput(dateField)}
              </View>
            )}

            </View>

            {/* Desktop summary panel */}
            {isDesktop ? (
              <View style={{ width: 340, flexShrink: 0 }}>
                <View style={[styles.dSummary, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
                  <Text style={[styles.lbl, { color: colors.brandPrimary, letterSpacing: 1, fontSize: 11 }]}>
                    DOCUMENT SUMMARY
                  </Text>
                  <Text style={{ color: colors.onSurface, fontWeight: "800", fontSize: 16, fontFamily: "serif", marginTop: Spacing.sm }}>
                    {language === "gu" ? template?.name_gu || template?.name_en : template?.name_en || template?.name_gu}
                  </Text>
                  <Text style={{ color: colors.muted, fontSize: 12, marginTop: 2 }} numberOfLines={1}>
                    {language === "gu" ? template?.name_en || template?.name_gu : template?.name_gu || template?.name_en}
                  </Text>

                  <View style={[styles.dSummaryRow, { borderTopColor: colors.divider }]}>
                    <Ionicons name="wallet-outline" size={16} color={colors.brandPrimary} />
                    <Text style={styles.dSummaryLabel}>Cost</Text>
                    <Text style={styles.dSummaryValue}>{isUnlimited ? (language === "gu" ? "મફત / અમર્યાદિત" : "Free / Unlimited") : "1 template credit"}</Text>
                  </View>

                  {caseData ? (
                    <View style={[styles.dSummaryRow, { borderTopColor: colors.divider }]}>
                      <Ionicons name="link-outline" size={16} color={colors.brandPrimary} />
                      <Text style={styles.dSummaryLabel}>Case</Text>
                      <Text style={styles.dSummaryValue} numberOfLines={1}>
                        {caseData.case_number || caseData.nickname || "Linked case"}
                      </Text>
                    </View>
                  ) : null}

                  {inheritedRows.length > 0 ? (
                    <View style={[styles.dSummaryRow, { borderTopColor: colors.divider }]}>
                      <Ionicons name="sparkles-outline" size={16} color={colors.success} />
                      <Text style={styles.dSummaryLabel}>Auto-filled</Text>
                      <Text style={[styles.dSummaryValue, { color: colors.success }]}>
                        {inheritedRows.length} field{inheritedRows.length > 1 ? "s" : ""} from case
                      </Text>
                    </View>
                  ) : null}

                  <View style={[styles.dSummaryRow, { borderTopColor: colors.divider }]}>
                    <Ionicons
                      name={missingRequired.length > 0 ? "alert-circle-outline" : "checkmark-circle-outline"}
                      size={16}
                      color={missingRequired.length > 0 ? colors.warning : colors.success}
                    />
                    <Text style={styles.dSummaryLabel}>Required fields</Text>
                    <Text style={[styles.dSummaryValue, { color: missingRequired.length > 0 ? colors.warning : colors.success }]}>
                      {missingRequired.length > 0 ? `${missingRequired.length} remaining` : "All complete"}
                    </Text>
                  </View>

                  <Text style={{ color: colors.muted, fontSize: 11, marginTop: Spacing.md, lineHeight: 16 }}>
                    Preview button is at the bottom. Drafts autosave every change — nothing is lost if you leave.
                  </Text>
                </View>
              </View>
            ) : null}
            </View>
          </KeyboardAwareScrollView>
        )}

        {step === "preview" && (
          <ScrollView contentContainerStyle={isDesktop ? { alignItems: "center", padding: Spacing.xl, paddingBottom: 140 } : { padding: Spacing.lg, paddingBottom: 120 }}>
            <View
              style={[
                styles.previewHintBanner,
                isDesktop && { maxWidth: 780, width: "100%" },
                { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
              ]}
            >
              <Ionicons name="shield-checkmark-outline" size={16} color={colors.brandPrimary} />
              <View style={{ flex: 1, marginLeft: 8 }}>
                <Text style={{ color: colors.onSurface, fontSize: 12, fontWeight: "600" }}>
                  {language === "gu"
                    ? "દસ્તાવેજ પ્રીવ્યૂ — ફોનમાં સેવ કરતા પહેલાં અરજીની બધી વિગતો તપાસો."
                    : "Document Preview — Review your formatted application before saving to your phone."}
                </Text>
                <Text style={{ color: colors.muted, fontSize: 11, marginTop: 2 }}>
                  {Platform.OS === "android"
                    ? language === "gu"
                      ? "સુરક્ષિત પ્રીવ્યૂ: સ્ક્રીનશોટ અને સ્ક્રીન રેકોર્ડિંગ પ્રતિબંધિત (FLAG_SECURE)."
                      : "Protected Preview: Screenshots & screen recording restricted (FLAG_SECURE)."
                    : Platform.OS === "ios"
                    ? language === "gu"
                      ? "રેકોર્ડિંગ અને એપ-સ્વિચર સુરક્ષા સક્રિય (iOS પર સિસ્ટમ સ્ક્રીનશોટ સંપૂર્ણપણે રોકી શકાતા નથી)."
                      : "Capture-state & app-switcher protection active (iOS cannot block all system screenshots)."
                    : language === "gu"
                    ? "વોટરમાર્ક અને વિઝિબિલિટી સુરક્ષા સક્રિય (બાહ્ય OS કે કેમેરા કેપ્ચર રોકી શકાતા નથી)."
                    : "Preview watermark & visibility guard active (external OS/camera capture cannot be blocked)."}
                </Text>
              </View>
            </View>
            <View
              style={[
                styles.previewContainer,
                isDesktop && styles.previewContainerDesktop,
              ]}
              testID="preview-doc"
            >
              <ProtectedDocumentPreview active={step === "preview"} language={language} user={user}>
                {pdfBase64 ? (
                  <ActualPdfViewer
                    base64={pdfBase64}
                    blocks={blocks}
                    loading={busy || previewLoading}
                    language={language}
                    isDesktop={isDesktop}
                    borderColor={colors.border}
                    testID="actual-pdf-viewer"
                    disableSelection
                  />
                ) : (
                  <BlocksPaperPreview
                  blocks={blocks}
                  language={language}
                  isDesktop={isDesktop}
                  borderColor={colors.border}
                  disableSelection
                />
                )}
              </ProtectedDocumentPreview>
            </View>
            <Pressable
              testID="edit-btn"
              onPress={() => setStep("fields")}
              style={[
                styles.editRow,
                isDesktop && { maxWidth: 780, width: "100%" },
                { borderColor: colors.brandPrimary },
              ]}
            >
              <Ionicons name="create-outline" size={18} color={colors.brandPrimary} />
              <Text style={{ color: colors.brandPrimary, fontWeight: "700", marginLeft: 8 }}>
                {language === "gu" ? "વિગતો સુધારો" : "Edit Details"}
              </Text>
            </Pressable>
          </ScrollView>
        )}

        {step === "output" && (
          <ScrollView
            contentContainerStyle={isDesktop ? { alignItems: "center", padding: Spacing.xl, paddingBottom: 140 } : { padding: Spacing.lg, paddingBottom: 120 }}
            keyboardShouldPersistTaps="handled"
          >
          <View style={isDesktop ? { maxWidth: 780, width: "100%" } : undefined}>
            {notice && (
              <View
                testID="download-notice"
                style={[
                  styles.notice,
                  {
                    backgroundColor: notice.tone === "ok" ? colors.brandTertiary : "#FDE8E8",
                    borderColor: notice.tone === "ok" ? colors.brandPrimary + "55" : "#B3261E",
                  },
                ]}
              >
                <Ionicons
                  name={notice.tone === "ok" ? "checkmark-circle" : "alert-circle"}
                  size={18}
                  color={notice.tone === "ok" ? colors.brandPrimary : "#B3261E"}
                />
                <Text style={{ color: notice.tone === "ok" ? colors.onBrandTertiary : "#7A1C1C", fontSize: 13, flex: 1, marginLeft: 8 }}>
                  {notice.text}
                </Text>
              </View>
            )}
            <Text style={[styles.lbl, { color: colors.onSurface }]}>
              {language === "gu" ? "ફાઇલનું નામ" : "Rename File"}
            </Text>
            <View style={{ height: Spacing.sm }} />
            <Field testID="filename-input" value={filename} onChangeText={setFilename} placeholder="File name" />

            <Text style={[styles.lbl, { color: colors.onSurface, marginTop: Spacing.md }]}>
              {language === "gu" ? "ફોર્મેટ પસંદ કરો" : "Select Format"}
            </Text>
            <View style={{ gap: Spacing.md, marginTop: Spacing.sm, flexDirection: isDesktop ? "row" : "column" }}>
              <Pressable
                testID="download-pdf"
                onPress={() => download("pdf")}
                disabled={busy}
                style={[styles.formatCard, isDesktop && { flex: 1 }, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
              >
                <View style={[styles.formatIcon, { backgroundColor: "#7A1C1C20" }]}>
                  <Ionicons name="document" size={22} color="#7A1C1C" />
                </View>
                <View style={{ flex: 1, marginLeft: Spacing.md }}>
                  <Text style={{ color: colors.onSurface, fontWeight: "700" }}>
                    {downloading === "pdf" ? (language === "gu" ? "PDF બને છે…" : "Generating PDF…") : "PDF Document"}
                  </Text>
                  <Text style={{ color: colors.muted, fontSize: 12 }}>
                    {language === "gu" ? "પ્રિન્ટ અને ફાઇલિંગ માટે તૈયાર" : "Ready to print & file"}
                  </Text>
                </View>
                {downloading === "pdf" ? (
                  <ActivityIndicator size="small" color={colors.brandPrimary} />
                ) : (
                  <Ionicons name="download-outline" size={20} color={colors.brandPrimary} />
                )}
              </Pressable>
              <Pressable
                testID="download-docx"
                onPress={() => download("docx")}
                disabled={busy}
                style={[styles.formatCard, isDesktop && { flex: 1 }, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
              >
                <View style={[styles.formatIcon, { backgroundColor: "#1D2D5020" }]}>
                  <Ionicons name="document-text" size={22} color="#1D2D50" />
                </View>
                <View style={{ flex: 1, marginLeft: Spacing.md }}>
                  <Text style={{ color: colors.onSurface, fontWeight: "700" }}>
                    {downloading === "docx" ? (language === "gu" ? "Word ફાઇલ બને છે…" : "Generating Word…") : "Word Document"}
                  </Text>
                  <Text style={{ color: colors.muted, fontSize: 12 }}>
                    {language === "gu" ? "સુધારી શકાય તેવું .docx ફોર્મેટ" : "Editable .docx format"}
                  </Text>
                </View>
                {downloading === "docx" ? (
                  <ActivityIndicator size="small" color={colors.brandPrimary} />
                ) : (
                  <Ionicons name="download-outline" size={20} color={colors.brandPrimary} />
                )}
              </Pressable>
              <Pressable
                testID="download-odt"
                onPress={() => download("odt")}
                disabled={busy}
                style={[styles.formatCard, isDesktop && { flex: 1 }, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
              >
                <View style={[styles.formatIcon, { backgroundColor: "#0B6E4F20" }]}>
                  <Ionicons name="document-outline" size={22} color="#0B6E4F" />
                </View>
                <View style={{ flex: 1, marginLeft: Spacing.md }}>
                  <Text style={{ color: colors.onSurface, fontWeight: "700" }}>
                    {downloading === "odt" ? (language === "gu" ? "Writer ફાઇલ બને છે…" : "Generating Writer…") : "Writer Document"}
                  </Text>
                  <Text style={{ color: colors.muted, fontSize: 12 }}>LibreOffice .odt format</Text>
                </View>
                {downloading === "odt" ? (
                  <ActivityIndicator size="small" color={colors.brandPrimary} />
                ) : (
                  <Ionicons name="download-outline" size={20} color={colors.brandPrimary} />
                )}
              </Pressable>
              <Pressable
                testID="download-png"
                onPress={() => download("png")}
                disabled={busy}
                style={[styles.formatCard, isDesktop && { flex: 1 }, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}
              >
                <View style={[styles.formatIcon, { backgroundColor: "#8A5A0020" }]}>
                  <Ionicons name="image-outline" size={22} color="#8A5A00" />
                </View>
                <View style={{ flex: 1, marginLeft: Spacing.md }}>
                  <Text style={{ color: colors.onSurface, fontWeight: "700" }}>
                    {downloading === "png" ? (language === "gu" ? "Image બને છે…" : "Generating Image…") : "Image Document"}
                  </Text>
                  <Text style={{ color: colors.muted, fontSize: 12 }}>
                    {language === "gu" ? "PNG ઇમેજ પેજીસ" : "PNG pages — share when PDF unavailable"}
                  </Text>
                </View>
                {downloading === "png" ? (
                  <ActivityIndicator size="small" color={colors.brandPrimary} />
                ) : (
                  <Ionicons name="download-outline" size={20} color={colors.brandPrimary} />
                )}
              </Pressable>
            </View>

            <Text style={{ color: colors.muted, fontSize: 12, marginTop: Spacing.sm }}>
              PDF — print &amp; file · Word — edit · Writer (ODT) — LibreOffice · Image — PNG pages
            </Text>

            <View style={[styles.note, { backgroundColor: colors.surfaceSecondary }]}>
              <Ionicons name="information-circle-outline" size={16} color={colors.muted} />
              <Text style={{ color: colors.muted, fontSize: 11, flex: 1, marginLeft: 6 }}>
                {activeApplicationId
                  ? (language === "gu"
                      ? "સેવ કરેલી અરજી અપડેટ થશે — નવી ડુપ્લીકેટ અરજી બનશે નહીં અને વધારાની ક્રેડિટ કપાશે નહીં."
                      : "Updating your saved Vault application — no duplicate entry or extra credit consumed.")
                  : isUnlimited
                  ? (language === "gu"
                      ? "ઓનર/પાર્ટનર અમર્યાદિત ઍક્સેસ સક્રિય છે. કોઈ ક્રેડિટ કપાશે નહીં."
                      : "Owner/Partner Unlimited Access active. No credits consumed.")
                  : (language === "gu"
                      ? "દસ્તાવેજ બનાવવાથી ૧ ક્રેડિટ વપરાશે. કોર્ટમાં રજૂ કરતા પહેલાં અરજીની ચકાસણી કરવી."
                      : "Generating consumes 1 template credit. Review your document — you remain responsible for its accuracy before filing.")}
              </Text>
            </View>
            {busy && <ActivityIndicator color={colors.brandPrimary} style={{ marginTop: Spacing.lg }} />}
          </View>
          </ScrollView>
        )}

        {/* Footer CTA */}
        {step === "fields" && (
          <View style={[styles.footer, { backgroundColor: colors.surface, borderTopColor: colors.border }]}>
            <View
              style={[
                isDesktop ? { maxWidth: 780, width: "100%", alignSelf: "center" } : undefined,
                activeApplicationId ? { flexDirection: "row", gap: Spacing.sm } : undefined,
              ]}
            >
              {activeApplicationId ? (
                <>
                  <Button
                    testID="save-application-changes-btn"
                    variant="outline"
                    fullWidth={false}
                    style={{ flex: 1 }}
                    title={language === "gu" ? "ફેરફાર સેવ કરો" : "Save Changes"}
                    loading={savingApplication}
                    disabled={busy}
                    onPress={saveApplicationChanges}
                  />
                  <Button
                    testID="continue-preview-btn"
                    fullWidth={false}
                    style={{ flex: 1 }}
                    title={language === "gu" ? "પ્રીવ્યૂ જુઓ" : "Preview Document"}
                    loading={busy}
                    disabled={savingApplication}
                    onPress={genPreview}
                  />
                </>
              ) : (
                <Button
                  testID="continue-preview-btn"
                  title={language === "gu" ? "અરજીનું પ્રીવ્યૂ જુઓ" : "Preview Document"}
                  loading={busy}
                  onPress={genPreview}
                />
              )}
            </View>
          </View>
        )}
        {step === "preview" && (
          <View style={[styles.footer, { backgroundColor: colors.surface, borderTopColor: colors.border }]}>
            <View style={isDesktop ? { maxWidth: 780, width: "100%", alignSelf: "center" } : undefined}>
              <Button
                testID="to-output-btn"
                title={language === "gu" ? "ખાતરી કરો અને ફોનમાં સેવ કરો" : "Confirm & Save to Phone"}
                onPress={() => setStep("output")}
              />
            </View>
          </View>
        )}
      </KeyboardAvoidingView>
      <PlanPurchaseModal
        visible={showPurchaseModal}
        currentBalance={walletBalance}
        onClose={() => setShowPurchaseModal(false)}
        onSuccess={(newBal) => {
          setWalletBalance(newBal);
          setNotice({ tone: "ok", text: `Credits added successfully. Available balance: ${newBal} templates.` });
        }}
      />
      <LanguageSelectModal
        visible={showLanguageModal}
        onClose={() => setShowLanguageModal(false)}
        templateNameGu={template?.name_gu}
        templateNameEn={template?.name_en}
        category={template?.category}
        onSelect={(lang) => {
          handleLanguageChange(lang);
          setShowLanguageModal(false);
        }}
      />
    </SafeAreaView>
    </ErrorBoundary>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: "row", alignItems: "center", justifyContent: "space-between",
    paddingHorizontal: Spacing.lg, paddingVertical: Spacing.md, borderBottomWidth: StyleSheet.hairlineWidth,
  },
  h1: { fontSize: 16, fontWeight: "700", fontFamily: "serif", flex: 1, textAlign: "center", marginHorizontal: 8 },
  steps: { flexDirection: "row", paddingHorizontal: Spacing.xl, paddingVertical: Spacing.md },
  stepDot: { width: 26, height: 26, borderRadius: 13, alignItems: "center", justifyContent: "center" },
  lbl: { fontSize: 14, fontWeight: "800", letterSpacing: 0.3 },
  fieldLbl: { fontSize: 13, fontWeight: "600", marginBottom: Spacing.xs },
  langChip: { flex: 1, height: 46, borderRadius: Radius.md, borderWidth: 1.5, alignItems: "center", justifyContent: "center" },
  autofill: { padding: Spacing.md, borderRadius: Radius.md, borderWidth: 1 },
  autoChip: { paddingHorizontal: 10, paddingVertical: 5, borderRadius: 8 },
  doc: { padding: Spacing.lg, borderRadius: Radius.md, borderWidth: 1 },
  previewContainer: {
    width: "100%",
    alignItems: "center",
  },
  previewHintBanner: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.md,
    borderWidth: 1,
    marginBottom: Spacing.md,
    width: "100%",
  },
  previewContainerDesktop: {
    maxWidth: 780,
    width: "100%",
  },
  docText: { color: "#111", fontSize: 13, lineHeight: 22 },
  editRow: {
    flexDirection: "row", alignItems: "center", justifyContent: "center",
    marginTop: Spacing.md, paddingVertical: Spacing.md, borderRadius: Radius.md, borderWidth: 1.5,
  },
  formatCard: { flexDirection: "row", alignItems: "center", padding: Spacing.md, borderRadius: Radius.md, borderWidth: 1 },
  formatIcon: { width: 42, height: 42, borderRadius: 12, alignItems: "center", justifyContent: "center" },
  notice: { flexDirection: "row", alignItems: "flex-start", padding: Spacing.md, borderRadius: Radius.md, marginBottom: Spacing.lg, borderWidth: 1 },
  note: { flexDirection: "row", alignItems: "flex-start", padding: Spacing.md, borderRadius: Radius.md, marginTop: Spacing.lg },
  footer: { position: "absolute", bottom: 0, left: 0, right: 0, padding: Spacing.lg, borderTopWidth: StyleSheet.hairlineWidth },
  docDesktop: {
    maxWidth: 780,
    width: "100%",
    minHeight: 1000,
    padding: Spacing.xxxl,
    borderRadius: 4,
    shadowColor: "#000",
    shadowOpacity: 0.12,
    shadowRadius: 24,
    shadowOffset: { width: 0, height: 8 },
    elevation: 6,
  },
  dSummary: { padding: Spacing.lg, borderRadius: 14, borderWidth: 1 },
  dSummaryRow: {
    flexDirection: "row", alignItems: "center",
    paddingTop: Spacing.md, marginTop: Spacing.md, borderTopWidth: StyleSheet.hairlineWidth, gap: 8,
  },
  dSummaryLabel: { color: "#6B7280", fontSize: 12, fontWeight: "600", flex: 1 },
  dSummaryValue: { color: "#0B1B3D", fontSize: 13, fontWeight: "700", maxWidth: "60%" },
  previewTable: {
    borderTopWidth: 1,
    borderLeftWidth: 1,
    marginVertical: 10,
    width: "100%",
  },
  previewTableRow: {
    flexDirection: "row",
    width: "100%",
  },
  previewTableCell: {
    borderRightWidth: 1,
    borderBottomWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 6,
  },
});
