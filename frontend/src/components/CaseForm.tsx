import { useEffect, useMemo, useState } from "react";
import { ActivityIndicator, Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router } from "expo-router";

import { Button } from "@/src/components/Button";
import { Field } from "@/src/components/Field";
import { Dropdown } from "@/src/components/Dropdown";
import { DateField } from "@/src/components/DateField";
import { KeyboardAwareScrollView } from "@/src/components/KeyboardAwareScrollView";
import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { api } from "@/src/api/client";
import { catalogCache } from "@/src/services/catalogCache";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { safeBack } from "@/src/utils/navigation";

export interface CaseFormValues {
  language: "en" | "gu";
  nickname: string;
  case_number: string;
  case_type_id: string | null;
  case_type_custom: string;
  complaint_type: string | null;
  law_id: string | null;
  law_custom: string;
  section_id: string | null;
  complaint_custom?: string;
  party_name: string;
  opposite_party: string;
  party_role: string;
  opposite_party_role: string;
  court_id: string | null;
  court_custom: string;
  court_source?: "catalog" | "custom";
  custom_court_name_gu?: string;
  custom_court_name_en?: string;
  court_label?: string;
  district_id: string | null;
  taluka_id: string | null;
  police_station_id: string | null;
  police_station_custom: string;
  notes: string;
  custom_fields?: Record<string, any>;
  // Flat client details (D3) — captured here, stored on the case.
  client_mobile: string;
  client_email: string;
  client_address: string;
}

function showAlert(title: string, message: string) {
  if (Platform.OS === "web" && typeof window !== "undefined") {
    window.alert(`${title}: ${message}`);
  } else {
    Alert.alert(title, message);
  }
}

const DEFAULTS: CaseFormValues = {
  language: "en",
  nickname: "",
  case_number: "",
  case_type_id: null,
  case_type_custom: "",
  complaint_type: null,
  law_id: null,
  law_custom: "",
  section_id: null,
  complaint_custom: "",
  party_name: "",
  opposite_party: "",
  party_role: "",
  opposite_party_role: "",
  court_id: null,
  court_custom: "",
  court_source: "catalog",
  custom_court_name_gu: "",
  custom_court_name_en: "",
  district_id: null,
  taluka_id: null,
  police_station_id: null,
  police_station_custom: "",
  notes: "",
  custom_fields: {},
  client_mobile: "",
  client_email: "",
  client_address: "",
};

// autofill_map resolves against the CLIENT context (D1), not the advocate's user record.
function resolveAutofill(map: string | undefined, ctx: Record<string, string | undefined>): string | undefined {
  if (!map) return undefined;
  const key = (map.split(".").pop() || "").toLowerCase();
  const val = ctx[key];
  return val ? String(val) : undefined;
}

function buildClientContext(form: CaseFormValues, districts: any[]): Record<string, string | undefined> {
  const d = districts.find((x) => x.id === form.district_id);
  return {
    name: form.party_name || undefined,
    mobile: form.client_mobile || undefined,
    email: form.client_email || undefined,
    address: form.client_address || undefined,
    district: (form.language === "gu" ? d?.gu : d?.en) || d?.en || undefined,
  };
}

// Party-role selector (v2 catalog): the case stores which role each party plays
// (ફરિયાદી/અરજદાર/વાદી and આરોપી/સામાવાળા/પ્રતિવાદી) once, and every
// application inherited from the case reuses it.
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
    <View style={{ marginBottom: 12 }}>
      <Text style={{ color: colors.onSurfaceSecondary, fontSize: 13, fontWeight: "600", marginBottom: 6 }}>{label}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        {options.map((o) => {
          const active = value === o.value;
          return (
            <Pressable
              key={o.value}
              onPress={() => onChange(o.value)}
              style={[
                {
                  paddingHorizontal: 14,
                  paddingVertical: 8,
                  borderRadius: 20,
                  borderWidth: 1.5,
                  borderColor: active ? colors.brandPrimary : colors.border,
                  backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary,
                },
              ]}
            >
              <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontWeight: "700", fontSize: 13 }}>{o.label}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const PARTY_1_ROLE_OPTIONS = [
  { value: "plaintiff", label_en: "Plaintiff", label_gu: "વાદી" },
  { value: "applicant", label_en: "Applicant", label_gu: "અરજદાર" },
  { value: "complainant", label_en: "Complainant", label_gu: "ફરિયાદી" },
];

const PARTY_2_ROLE_OPTIONS = [
  { value: "defendant", label_en: "Defendant", label_gu: "પ્રતિવાદી" },
  { value: "opponent", label_en: "Opponent / Respondent", label_gu: "સામાવાળા" },
  { value: "accused", label_en: "Accused", label_gu: "આરોપી" },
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

interface Props {
  title: string;
  submitLabel: string;
  initial?: Partial<CaseFormValues>;
  saving: boolean;
  onSubmit: (values: CaseFormValues) => void;
}

export function CaseForm({ title, submitLabel, initial, saving, onSubmit }: Props) {
  const { colors } = useTheme();
  const { ui } = useAppLanguage();
  const { isDesktop } = useResponsive();
  const [form, setForm] = useState<CaseFormValues>(() => {
    const rawP = initial?.party_role || "";
    const rawOpp = initial?.opposite_party_role || "";
    return {
      ...DEFAULTS,
      ...initial,
      party_role: NORMALIZE_ROLE_MAP[rawP] || rawP || "plaintiff",
      opposite_party_role: NORMALIZE_ROLE_MAP[rawOpp] || rawOpp || "defendant",
    };
  });
  const [caseTypes, setCaseTypes] = useState<any[]>(() => catalogCache.peekCaseTypes());
  const [laws, setLaws] = useState<any[]>(() => catalogCache.peekLaws());
  const [sections, setSections] = useState<any[]>([]);
  const [districts, setDistricts] = useState<any[]>(() => catalogCache.peekDistricts());
  const [talukas, setTalukas] = useState<any[]>(() => catalogCache.peekTalukas(initial?.district_id || undefined));
  const [courts, setCourts] = useState<any[]>(() => catalogCache.peekCourts(initial?.district_id || undefined));
  const [policeStations, setPoliceStations] = useState<any[]>([]);
  const [favCourts, setFavCourts] = useState<string[]>(() => catalogCache.peekFavCourts());

  // Mobile Lookup State
  const [searchMobile, setSearchMobile] = useState<string>("");
  const [lookupLoading, setLookupLoading] = useState<boolean>(false);
  const [lookupStatus, setLookupStatus] = useState<{ type: "success" | "warning" | "error"; message: string } | null>(null);

  // Dynamic Case Form Configuration from Admin API
  const [dynamicFields, setDynamicFields] = useState<any[]>([]);
  const [customValues, setCustomValues] = useState<Record<string, any>>(initial?.custom_fields || {});
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    catalogCache.getCaseTypes().then(setCaseTypes);
    catalogCache.getLaws().then(setLaws);
    catalogCache.getDistricts().then(setDistricts);
    catalogCache.getFavCourts().then(setFavCourts);
  }, []);

  useEffect(() => {
    if (form.case_type_id) {
      catalogCache.getCaseFormConfig(form.case_type_id)
        .then((cfg) => {
          if (cfg && Array.isArray(cfg.fields)) {
            setDynamicFields(cfg.fields);
          } else {
            setDynamicFields([]);
          }
        })
        .catch(() => setDynamicFields([]));
    } else {
      setDynamicFields([]);
    }
  }, [form.case_type_id]);

  useEffect(() => {
    if (form.law_id && form.law_id !== "other_law") {
      api.lawSections(form.law_id).then(setSections).catch(() => setSections([]));
    } else {
      setSections([]);
    }
  }, [form.law_id]);

  useEffect(() => {
    const key = form.district_id ? `courts:${form.district_id}` : "courts:all";
    if (form.district_id) {
      catalogCache.getTalukas(form.district_id).then(setTalukas);
      catalogCache.getCourts(form.district_id).then(setCourts);
      api.policeStations(form.district_id).then((r) => setPoliceStations(r || [])).catch(() => {});
    } else {
      setTalukas([]);
      catalogCache.getCourts(undefined).then(setCourts);
      api.policeStations(undefined).then((r) => setPoliceStations(r || [])).catch(() => {});
    }

    const unsub = catalogCache.subscribe(key, (freshCourts) => {
      if (Array.isArray(freshCourts)) {
        setCourts(freshCourts);
      }
    });
    return () => unsub();
  }, [form.district_id]);

  const onDistrictChange = (dId: string) => {
    setForm((f) => ({
      ...f,
      district_id: dId,
      taluka_id: null,
      court_id: null,
      court_source: "catalog",
      court_custom: "",
      custom_court_name_gu: "",
      custom_court_name_en: "",
    }));
  };

  const language = form.language;
  const isCurrentCourtInList = !form.court_id || form.court_id === "other" || courts.some((c) => c.id === form.court_id);
  const historicalCourtOption = (!isCurrentCourtInList && form.court_id) ? [{
    id: form.court_id,
    label: (initial?.court_label || form.court_id) + (language === "gu" ? " (ઐતિહાસિક / સંગ્રહિત)" : " (Historical / Archived)"),
    sublabel: language === "gu" ? "કેસમાંથી સાચવેલ" : "Preserved from saved case",
    pinnable: false,
  }] : [];

  const courtOptions = [
    ...historicalCourtOption,
    ...courts.map((c) => ({ id: c.id, label: language === "gu" ? c.gu : c.en, sublabel: language === "gu" ? c.en : c.gu })),
    { id: "other", label: language === "gu" ? "અન્ય કોર્ટ" : "Other", sublabel: language === "gu" ? "અન્ય કોર્ટ દાખલ કરો" : "Enter custom court name", pinnable: false },
  ];

  const onCourtChange = (v: string | null) => {
    if (v === "other") {
      setForm((f) => ({
        ...f,
        court_id: "other",
        court_source: "custom",
      }));
    } else {
      setForm((f) => ({
        ...f,
        court_id: v,
        court_source: "catalog",
        custom_court_name_gu: "",
        custom_court_name_en: "",
        court_custom: "",
      }));
    }
  };

  const update = (k: keyof CaseFormValues, v: any) => {
    if (formError) setFormError(null);
    if (k === "case_type_id" && !v) {
      setForm((f) => ({
        ...f,
        case_type_id: "",
        case_type_custom: "",
        complaint_type: "",
        law_id: "",
        law_custom: "",
        section_id: "",
        police_station_id: null,
        police_station_custom: "",
        complaint_custom: "",
      }));
      return;
    }
    if (k === "law_id") {
      setForm((f) => ({ ...f, law_id: v, law_custom: v === "other_law" ? f.law_custom : "", section_id: "" }));
      return;
    }
    if (k === "complaint_type" && (!v || v === "private")) {
      setForm((f) => ({
        ...f,
        complaint_type: v,
        law_id: !v ? "" : f.law_id,
        law_custom: !v ? "" : f.law_custom,
        section_id: !v ? "" : f.section_id,
        complaint_custom: !v ? "" : f.complaint_custom,
        police_station_id: null,
        police_station_custom: "",
      }));
      setCustomValues((prev) => {
        const next = { ...prev };
        delete next.fir_number;
        delete next.police_station;
        delete next.investigating_officer;
        delete next.arrest_date;
        return next;
      });
      return;
    }
    setForm((f) => ({ ...f, [k]: v }));
  };
  const updateCustom = (k: string, v: any) => {
    if (formError) setFormError(null);
    setCustomValues((prev) => ({ ...prev, [k]: v }));
  };

  const handleMobileLookup = async () => {
    if (!searchMobile || searchMobile.trim().length < 10) {
      setLookupStatus({ type: "error", message: ui("Please enter a valid 10-digit mobile number.", "કૃપા કરીને માન્ય ૧૦-અંકનો મોબાઇલ નંબર દાખલ કરો.") });
      return;
    }
    setLookupLoading(true);
    setLookupStatus(null);
    try {
      const res = await api.lookupClient(searchMobile.trim());
      if (res.found && res.client) {
        const c = res.client;
        setLookupStatus({
          type: "success",
          message: ui(
            `Client found: ${c.name || "Registered User"} (${c.mobile})`,
            `અસીલ મળી ગયા: ${c.name || "નોંધાયેલ વપરાશકર્તા"} (${c.mobile})`
          ),
        });
        // Autofill matching core fields
        if (c.name) update("party_name", c.name);
        if (c.district) {
          const matchedDistrict = districts.find((d) => d.en.toLowerCase() === c.district.toLowerCase() || d.id === c.district);
          if (matchedDistrict) update("district_id", matchedDistrict.id);
        }
        // Flat client details (D3)
        update("client_mobile", c.mobile || searchMobile.trim());
        if (c.email) update("client_email", c.email);
        if (c.address && !form.client_address) update("client_address", c.address);
        // Prefill admin-configured fields via autofill_map against CLIENT context (D1)
        const ctx: Record<string, string | undefined> = {
          name: c.name || form.party_name || undefined,
          mobile: c.mobile || searchMobile.trim() || undefined,
          email: c.email || form.client_email || undefined,
          address: c.address || form.client_address || undefined,
          district: c.district || undefined,
        };
        setCustomValues((prev) => {
          const next = { ...prev };
          for (const df of dynamicFields) {
            const am = df.autofill_map;
            if (am && (next[df.key] === undefined || next[df.key] === "")) {
              const val = resolveAutofill(am, ctx);
              if (val) next[df.key] = val;
            }
          }
          return next;
        });
      } else {
        setLookupStatus({
          type: "warning",
          message: res.message || ui(
            `Client with mobile '${searchMobile}' not found. You can enter details manually.`,
            `મોબાઇલ નંબર '${searchMobile}' સાથે કોઈ અસીલ મળ્યા નથી. તમે વિગતો જાતે ભરી શકો છો.`
          ),
        });
      }
    } catch (e: any) {
      setLookupStatus({ type: "error", message: e.message || ui("Client lookup failed.", "અસીલ શોધવામાં નિષ્ફળતા.") });
    } finally {
      setLookupLoading(false);
    }
  };

  const toggleFavCourt = (id: string) => {
    const isFav = favCourts.includes(id);
    setFavCourts((prev) => (isFav ? prev.filter((x) => x !== id) : [...prev, id]));
    (isFav ? api.removeFavCourt(id) : api.addFavCourt(id))
      .then((r) => setFavCourts(r.favourite_courts || []))
      .catch(() => {});
  };

  const showComplaint = !!form.case_type_id;
  const showLaw = showComplaint && form.complaint_type === "private";
  const showOther = showComplaint && form.complaint_type === "other";

  // Keep stored custom field keys editable even if the admin form config changed (edit persistence).
  const orphanCustomFields = useMemo(() => {
    if (!initial?.custom_fields) return [];
    const configKeys = new Set(dynamicFields.map((df) => df.key));
    return Object.keys(initial.custom_fields)
      .filter((k) => !configKeys.has(k))
      .map((k) => ({ key: k, label_en: k, label_gu: k, type: "text", required: false, order: 99 }));
  }, [dynamicFields, initial?.custom_fields]);

  const allDynamicFields = useMemo(() => {
    const fields = [...dynamicFields, ...orphanCustomFields];
    if (form.complaint_type === "private") {
      return fields.filter(
        (df) =>
          df.key !== "fir_number" &&
          df.key !== "police_station" &&
          df.key !== "investigating_officer" &&
          df.key !== "arrest_date"
      );
    }
    return fields;
  }, [dynamicFields, orphanCustomFields, form.complaint_type]);

  const handleFormSubmit = () => {
    if (saving) return;
    setFormError(null);

    // Court validation when other/custom selected
    const isCustomCourt = form.court_id === "other" || form.court_source === "custom";
    if (isCustomCourt) {
      const guTrim = (form.custom_court_name_gu || "").trim();
      const enTrim = (form.custom_court_name_en || "").trim();
      if (!guTrim || !enTrim) {
        const errorMsg =
          language === "gu"
            ? "કૃપા કરીને અન્ય કોર્ટ માટે ગુજરાતી અને અંગ્રેજી બંને કોર્ટનું નામ દાખલ કરો."
            : "Please provide both Gujarati and English Court Name for Other court.";
        setFormError(errorMsg);
        showAlert(
          language === "gu" ? "વિગત ખૂટે છે" : "Missing Information",
          errorMsg
        );
        return;
      }
    }

    // 1. Resolve autofill_map against client context for any empty mapped fields (D1).
    const ctx = buildClientContext(form, districts);
    const finalCustom: Record<string, any> = { ...customValues };
    if (form.complaint_type === "private") {
      delete finalCustom.fir_number;
      delete finalCustom.police_station;
      delete finalCustom.investigating_officer;
      delete finalCustom.arrest_date;
    }
    for (const df of allDynamicFields) {
      const am = df.autofill_map;
      if (am && (finalCustom[df.key] === undefined || finalCustom[df.key] === "")) {
        const val = resolveAutofill(am, ctx);
        if (val) finalCustom[df.key] = val;
      }
    }
    // 2. Dynamic admin fields are master/draft data (ZERO mandatory-field blocking on Case Create/Edit).
    // Required fields are enforced downstream at Document/Template Generation time.
    // 3. Flat client fields (D3). client_name/client_district are derived and
    //    stored on the case (the API accepts them; they are not form state).
    const d = districts.find((x) => x.id === form.district_id);
    const payload: any = {
      ...form,
      police_station_id: form.complaint_type === "private" ? null : form.police_station_id,
      police_station_custom: form.complaint_type === "private" ? "" : form.police_station_custom,
      court_id: isCustomCourt ? null : form.court_id,
      court_source: isCustomCourt ? "custom" : "catalog",
      custom_court_name_gu: isCustomCourt ? form.custom_court_name_gu?.trim() : null,
      custom_court_name_en: isCustomCourt ? form.custom_court_name_en?.trim() : null,
      court_custom: isCustomCourt ? (form.custom_court_name_en?.trim() || form.custom_court_name_gu?.trim()) : null,
      court: isCustomCourt
        ? (form.language === "gu" ? form.custom_court_name_gu?.trim() : form.custom_court_name_en?.trim())
        : undefined,
      client_name: form.party_name || undefined,
      client_district: (form.language === "gu" ? d?.gu : d?.en) || d?.en || undefined,
      custom_fields: finalCustom,
    };
    onSubmit(payload);
  };

  const renderDynamicField = (df: any) => {
    const label = (form.language === "gu" ? df.label_gu || df.label_en : df.label_en) + (df.required ? " *" : "");
    const value = customValues[df.key];
    const setVal = (v: any) => updateCustom(df.key, v);
    const pickLabel = (o: any) => (form.language === "gu" ? o.label_gu || o.label_en : o.label_en);
    switch (df.type) {
      case "textarea":
        return <Field key={df.key} testID={`dynamic-${df.key}`} label={label} multiline placeholder={df.placeholder || `Enter ${df.label_en}`} value={value || ""} onChangeText={setVal} />;
      case "number":
        return <Field key={df.key} testID={`dynamic-${df.key}`} label={label} keyboardType="number-pad" placeholder={df.placeholder || `Enter ${df.label_en}`} value={value || ""} onChangeText={setVal} />;
      case "mobile":
        return <Field key={df.key} testID={`dynamic-${df.key}`} label={label} keyboardType="phone-pad" maxLength={15} placeholder={df.placeholder || "10-digit mobile"} value={value || ""} onChangeText={setVal} />;
      case "email":
        return <Field key={df.key} testID={`dynamic-${df.key}`} label={label} keyboardType="email-address" autoCapitalize="none" placeholder={df.placeholder || "you@example.com"} value={value || ""} onChangeText={setVal} />;
      case "date":
        return (
          <DateField
            key={df.key}
            testID={`dynamic-date-${df.key}`}
            label={label}
            value={value}
            onChange={setVal}
            placeholder={df.placeholder || "Select date"}
          />
        );
      case "select": {
        const opts = (df.options || []).map((o: any) => ({ id: o.value ?? o.key, label: pickLabel(o) }));
        return <Dropdown key={df.key} testID={`dynamic-select-${df.key}`} label={label} placeholder={ui("Select...", "પસંદ કરો...")} value={value || null} options={opts} onChange={setVal} />;
      }
      case "radio": {
        const opts = df.options || [];
        return (
          <View key={df.key} style={{ marginBottom: Spacing.md }}>
            <Text style={{ color: colors.onSurfaceSecondary, fontSize: 13, fontWeight: "600", marginBottom: Spacing.xs }}>{label}</Text>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: Spacing.sm }}>
              {opts.map((o: any) => {
                const v = o.value ?? o.key;
                const active = value === v;
                return (
                  <Pressable
                    key={v}
                    testID={`dynamic-radio-${df.key}-${v}`}
                    onPress={() => setVal(v)}
                    style={[styles.chip, { backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary, borderColor: active ? colors.brandPrimary : colors.border }]}
                  >
                    <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontSize: 13, fontWeight: "700" }}>{pickLabel(o)}</Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        );
      }
      case "checkbox": {
        const opts = df.options || [];
        if (opts.length === 0) {
          const checked = value === "Yes";
          return (
            <Pressable
              key={df.key}
              testID={`dynamic-check-${df.key}`}
              onPress={() => setVal(checked ? "No" : "Yes")}
              style={[styles.checkRow, { borderColor: colors.border, backgroundColor: colors.surfaceSecondary }]}
            >
              <Ionicons name={checked ? "checkbox" : "square-outline"} size={20} color={checked ? colors.brandPrimary : colors.muted} />
              <Text style={{ color: colors.onSurface, fontSize: 14, marginLeft: Spacing.sm, flex: 1 }}>{label}</Text>
            </Pressable>
          );
        }
        const selected = (value ? String(value).split(",") : []).filter(Boolean);
        const toggle = (v: string) => {
          const next = selected.includes(v) ? selected.filter((x) => x !== v) : [...selected, v];
          setVal(next.join(","));
        };
        return (
          <View key={df.key} style={{ marginBottom: Spacing.md }}>
            <Text style={{ color: colors.onSurfaceSecondary, fontSize: 13, fontWeight: "600", marginBottom: Spacing.xs }}>{label}</Text>
            {opts.map((o: any) => {
              const v = o.value ?? o.key;
              const on = selected.includes(v);
              return (
                <Pressable
                  key={v}
                  testID={`dynamic-check-${df.key}-${v}`}
                  onPress={() => toggle(v)}
                  style={[styles.checkRow, { borderColor: colors.border, backgroundColor: colors.surfaceSecondary, marginBottom: Spacing.xs }]}
                >
                  <Ionicons name={on ? "checkbox" : "square-outline"} size={20} color={on ? colors.brandPrimary : colors.muted} />
                  <Text style={{ color: colors.onSurface, fontSize: 14, marginLeft: Spacing.sm, flex: 1 }}>{pickLabel(o)}</Text>
                </Pressable>
              );
            })}
          </View>
        );
      }
      default:
        return <Field key={df.key} testID={`dynamic-${df.key}`} label={label} placeholder={df.placeholder || `Enter ${df.label_en}`} value={value || ""} onChangeText={setVal} />;
    }
  };

  // ------------------------- DESKTOP (two-column workspace) -------------------------
  if (isDesktop) {
    return (
      <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
        <KeyboardAvoidingView style={{ flex: 1 }}>
          <View style={[styles.header, { borderBottomColor: colors.border }]}>
            <Pressable testID="case-form-back" onPress={() => safeBack("/(tabs)/cases")} hitSlop={12}>
              <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
            </Pressable>
            <Text style={[styles.h1, { color: colors.onSurface }]}>{title}</Text>
            <View style={{ width: 24 }} />
          </View>

          <ScrollView
            style={{ flex: 1 }}
            contentContainerStyle={{ alignItems: "center", padding: Spacing.xl, paddingBottom: 160 }}
            keyboardShouldPersistTaps="handled"
          >
            <View style={{ maxWidth: 1100, width: "100%", flexDirection: "row", gap: Spacing.xxl, alignItems: "flex-start" }}>
              <View style={{ flex: 1, minWidth: 0 }}>
                {/* Client lookup */}
                <View style={[styles.lookupCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
                  <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Client Mobile Lookup & Autofill", "અસીલ મોબાઇલ શોધ અને ઓટોફિલ")}</Text>
                  <View style={{ flexDirection: "row", gap: Spacing.sm, alignItems: "center" }}>
                    <View style={{ flex: 1 }}>
                      <Field
                        testID="client-mobile-search"
                        label=""
                        placeholder={ui("Enter 10-digit Client Mobile Number", "અસીલનો ૧૦-અંકનો મોબાઇલ નંબર દાખલ કરો")}
                        value={searchMobile}
                        onChangeText={setSearchMobile}
                      />
                    </View>
                    <Pressable
                      testID="lookup-btn"
                      onPress={handleMobileLookup}
                      disabled={lookupLoading}
                      style={[styles.searchBtn, { backgroundColor: colors.brandPrimary }]}
                    >
                      {lookupLoading ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.searchBtnText}>{ui("Search", "શોધો")}</Text>}
                    </Pressable>
                  </View>
                  {lookupStatus && (
                    <View
                      style={[
                        styles.statusBanner,
                        { backgroundColor: lookupStatus.type === "success" ? "#dcfce7" : lookupStatus.type === "warning" ? "#fef3c7" : "#fee2e2" },
                      ]}
                    >
                      <Text style={{ color: lookupStatus.type === "success" ? "#166534" : lookupStatus.type === "warning" ? "#92400e" : "#991b1b", fontSize: 13, fontWeight: "600" }}>
                        {lookupStatus.message}
                      </Text>
                    </View>
                  )}
                </View>

                <View style={{ height: Spacing.xl }} />

                <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Client Details", "અસીલની વિગતો")}</Text>
                <Text style={{ color: colors.muted, fontSize: 12, marginBottom: Spacing.md, marginTop: -6 }}>
                  {ui("Auto-filled from client search. Name & district are set under Parties & Court below.", "અસીલ શોધ પરથી આપોઆપ ભરાય છે. નામ અને જિલ્લો નીચે પક્ષકારો વિભાગમાં ભરાશે.")}
                </Text>
                <Field testID="client-mobile" label={ui("Client Mobile", "અસીલ મોબાઇલ")} placeholder={ui("10-digit mobile", "૧૦-અંકનો મોબાઇલ")} keyboardType="phone-pad" maxLength={15} value={form.client_mobile} onChangeText={(v) => update("client_mobile", v)} />
                <Field testID="client-email" label={ui("Client Email (optional)", "અસીલ ઈમેલ (વૈકલ્પિક)")} placeholder="client@example.com" keyboardType="email-address" autoCapitalize="none" value={form.client_email} onChangeText={(v) => update("client_email", v)} />
                <Field testID="client-address" label={ui("Client Address (optional)", "અસીલનું સરનામું (વૈકલ્પિક)")} placeholder={ui("Full address", "પૂરું સરનામું")} multiline value={form.client_address} onChangeText={(v) => update("client_address", v)} />

                <View style={{ height: Spacing.xl }} />

                <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Document Language", "દસ્તાવેજની ભાષા")}</Text>
                <View style={styles.langRow}>
                  {[
                    { id: "en", label: "English", sub: "Please enter application details in English." },
                    { id: "gu", label: "ગુજરાતી", sub: "કૃપા કરીને વિગતો ગુજરાતીમાં ભરો." },
                  ].map((l) => {
                    const active = language === l.id;
                    return (
                      <Pressable
                        key={l.id}
                        testID={`lang-${l.id}`}
                        onPress={() => update("language", l.id)}
                        style={[
                          styles.langCard,
                          { backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary, borderColor: active ? colors.brandPrimary : colors.border },
                        ]}
                      >
                        <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontWeight: "800", fontSize: 15 }}>{l.label}</Text>
                        <Text style={{ color: active ? colors.onBrandPrimary : colors.muted, fontSize: 11, marginTop: 4 }} numberOfLines={2}>{l.sub}</Text>
                      </Pressable>
                    );
                  })}
                </View>

                <View style={{ height: Spacing.xl }} />
                <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Case Information", "કેસની માહિતી")}</Text>

                <Field testID="case-nickname" label={ui("Case Nickname (optional)", "કેસનું ઉપનામ (વૈકલ્પિક)")} placeholder={ui("e.g. Patel Matter", "દા.ત. પટેલ કેસ")} value={form.nickname} onChangeText={(v) => update("nickname", v)} />
                <Field testID="case-number" label={ui("Case Number", "કેસ નંબર")} placeholder="e.g. 12345/2024" value={form.case_number} onChangeText={(v) => update("case_number", v)} />

                <Dropdown
                  testID="case-type"
                  label={ui("Case Type", "કેસનો પ્રકાર")}
                  placeholder={ui("Select case type", "કેસનો પ્રકાર પસંદ કરો")}
                  searchable
                  value={form.case_type_id}
                  options={caseTypes.map((c) => ({ id: c.id, label: language === "gu" ? c.gu : c.en, sublabel: c.cat }))}
                  onChange={(v) => update("case_type_id", v)}
                />
                {form.case_type_id === "other" && (
                  <Field testID="case-type-custom" label={ui("Other Case Type", "અન્ય કેસ પ્રકાર")} placeholder={ui("Enter case type", "કેસનો પ્રકાર લખો")} value={form.case_type_custom} onChangeText={(v) => update("case_type_custom", v)} />
                )}

                {showComplaint && (
                  <Dropdown
                    testID="complaint-type"
                    label={ui("Complaint Type", "ફરિયાદનો પ્રકાર")}
                    placeholder={ui("Select complaint type", "ફરિયાદનો પ્રકાર પસંદ કરો")}
                    value={form.complaint_type}
                    options={[
                      { id: "private", label: ui("Private Complaint", "ખાનગી ફરિયાદ") },
                      { id: "police", label: ui("Police Complaint", "પોલીસ ફરિયાદ") },
                      { id: "other", label: ui("Other", "અન્ય") },
                    ]}
                    onChange={(v) => update("complaint_type", v)}
                  />
                )}

                {showLaw && (
                  <>
                    <Dropdown
                      testID="law"
                      label={ui("Applicable Law", "લાગુ પડતો કાયદો")}
                      placeholder={ui("Select law", "કાયદો પસંદ કરો")}
                      searchable
                      value={form.law_id}
                      options={laws.map((l) => ({ id: l.id, label: language === "gu" ? l.gu : l.en }))}
                      onChange={(v) => update("law_id", v)}
                    />
                    {form.law_id === "other_law" && (
                      <Field testID="law-custom" label={ui("Other Law", "અન્ય કાયદો")} placeholder={ui("Specify law", "કાયદો લખો")} value={form.law_custom} onChangeText={(v) => update("law_custom", v)} />
                    )}
                    {sections.length > 0 && (
                      <Dropdown
                        testID="section"
                        label={ui("Section / Provision", "કલમ / જોગવાઈ")}
                        placeholder={ui("Select section", "કલમ પસંદ કરો")}
                        searchable
                        value={form.section_id}
                        options={sections.map((s: any) => ({ id: s.id, label: s.label }))}
                        onChange={(v) => update("section_id", v)}
                      />
                    )}
                  </>
                )}

                {showComplaint && form.complaint_type === "police" && (
                  <>
                    <Dropdown
                      testID="police-station"
                      label={ui("Police Station", "પોલીસ સ્ટેશન")}
                      placeholder={ui("Select police station", "પોલીસ સ્ટેશન પસંદ કરો")}
                      searchable
                      value={form.police_station_id}
                      options={[
                        ...policeStations.map((p) => ({ id: p.id, label: language === "gu" ? p.gu : p.en })),
                        { id: "other", label: ui("Other (type manually)", "અન્ય (જાતે લખો)") },
                      ]}
                      onChange={(v) => update("police_station_id", v)}
                    />
                    {form.police_station_id === "other" && (
                      <Field testID="police-station-custom" label={ui("Enter Police Station", "પોલીસ સ્ટેશનનું નામ લખો")} value={form.police_station_custom} onChangeText={(v) => update("police_station_custom", v)} />
                    )}
                  </>
                )}

                {showOther && (
                  <Field testID="complaint-custom" label={ui("Other Complaint Type", "અન્ય ફરિયાદ પ્રકાર")} placeholder={ui("Describe complaint type", "ફરિયાદની વિગત લખો")} value={form.complaint_custom} onChangeText={(v) => update("complaint_custom", v)} />
                )}
              </View>

              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Parties & Court", "પક્ષકારો અને કોર્ટ")}</Text>
                <Field testID="party-name" label={ui("Primary Party / Client Name", "મુખ્ય પક્ષકાર / અસીલનું નામ")} placeholder={ui("Applicant name", "અરજદારનું નામ")} value={form.party_name} onChangeText={(v) => update("party_name", v)} />
                <RoleChips
                  label={form.language === "gu" ? "પક્ષકાર ૧ ની ભૂમિકા" : "Party 1 Role"}
                  options={PARTY_1_ROLE_OPTIONS.map((o) => ({
                    value: o.value,
                    label: form.language === "gu" ? o.label_gu : o.label_en,
                  }))}
                  value={form.party_role}
                  onChange={(v) => update("party_role", v)}
                />
                <Field testID="opposite-party" label={ui("Opposite Party (optional)", "સામાવાળા પક્ષકાર (વૈકલ્પિક)")} value={form.opposite_party} onChangeText={(v) => update("opposite_party", v)} />
                <RoleChips
                  label={form.language === "gu" ? "પક્ષકાર ૨ (સામાવાળા) ની ભૂમિકા" : "Party 2 (Opposite) Role"}
                  options={PARTY_2_ROLE_OPTIONS.map((o) => ({
                    value: o.value,
                    label: form.language === "gu" ? o.label_gu : o.label_en,
                  }))}
                  value={form.opposite_party_role}
                  onChange={(v) => update("opposite_party_role", v)}
                />
                <Dropdown
                  testID="district"
                  label={ui("District", "જિલ્લો")}
                  placeholder={ui("Select district", "જિલ્લો પસંદ કરો")}
                  searchable
                  value={form.district_id}
                  options={districts.map((d) => ({ id: d.id, label: language === "gu" ? d.gu : d.en, sublabel: language === "gu" ? d.en : d.gu }))}
                  onChange={onDistrictChange}
                />
                <Dropdown
                  testID="taluka"
                  label={ui("Taluka (Optional)", "તાલુકો (વૈકલ્પિક)")}
                  placeholder={form.district_id ? ui("Select Taluka (Optional)", "તાલુકો પસંદ કરો (વૈકલ્પિક)") : ui("Select District first", "પહેલા જિલ્લો પસંદ કરો")}
                  searchable
                  disabled={!form.district_id}
                  value={form.taluka_id}
                  options={talukas.map((t) => ({ id: t.id, label: language === "gu" ? t.gu : t.en, sublabel: language === "gu" ? t.en : t.gu }))}
                  onChange={(v) => update("taluka_id", v)}
                />
                <Dropdown
                  testID="court"
                  label={ui("Court", "કોર્ટ")}
                  placeholder={ui("Select court", "કોર્ટ પસંદ કરો")}
                  searchable
                  value={form.court_id}
                  favouriteIds={favCourts}
                  onToggleFavourite={toggleFavCourt}
                  emptyMessage={language === "gu" ? "કોઈ કોર્ટ ઉપલબ્ધ નથી. કૃપા કરીને એડમિનિસ્ટ્રેટરનો સંપર્ક કરો." : "No courts available. Please contact administrator."}
                  options={courtOptions}
                  onChange={onCourtChange}
                />
                {(form.court_id === "other" || form.court_source === "custom") && (
                  <View style={{ gap: Spacing.sm, marginTop: Spacing.xs, marginBottom: Spacing.md }}>
                    <Field
                      testID="custom-court-name-gu"
                      label={(language === "gu" ? "કોર્ટનું નામ (ગુજરાતીમાં)" : "Gujarati Court Name") + " *"}
                      placeholder="દા.ત. મહે. પ્રિન્સિપાલ સિવિલ જજ સાહેબશ્રીની કોર્ટ"
                      value={form.custom_court_name_gu || ""}
                      onChangeText={(v) => update("custom_court_name_gu", v)}
                    />
                    <Field
                      testID="custom-court-name-en"
                      label={(language === "gu" ? "કોર્ટનું નામ (અંગ્રેજીમાં)" : "English Court Name") + " *"}
                      placeholder="e.g. In the Court of Ld. Principal Civil Judge"
                      value={form.custom_court_name_en || ""}
                      onChangeText={(v) => update("custom_court_name_en", v)}
                    />
                  </View>
                )}
              </View>
            </View>
          </ScrollView>

          <View style={[styles.footer, { backgroundColor: colors.surface, borderTopColor: colors.border }]}>
            <View style={{ maxWidth: 1100, width: "100%", alignSelf: "center" }}>
              {formError ? (
                <View style={[styles.errorBanner, { backgroundColor: "#fee2e2", borderColor: "#ef4444" }]}>
                  <Ionicons name="alert-circle" size={18} color="#991b1b" />
                  <Text style={styles.errorBannerText}>{formError}</Text>
                </View>
              ) : null}
              <Button testID="save-case-btn" title={submitLabel} loading={saving} onPress={handleFormSubmit} />
            </View>
          </View>
        </KeyboardAvoidingView>
      </SafeAreaView>
    );
  }

  // ------------------------- MOBILE (unchanged) -------------------------
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
        <View style={[styles.header, { borderBottomColor: colors.border }]}>
          <Pressable testID="case-form-back" onPress={() => safeBack("/(tabs)/cases")} hitSlop={12}>
            <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
          </Pressable>
          <Text style={[styles.h1, { color: colors.onSurface }]}>{title}</Text>
          <View style={{ width: 24 }} />
        </View>

        <KeyboardAwareScrollView
          style={{ flex: 1 }}
          contentContainerStyle={{ padding: Spacing.lg, paddingBottom: 160 }}
          keyboardShouldPersistTaps="handled"
        >
          {/* Client Mobile Lookup Header */}
          <View style={[styles.lookupCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
            <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Client Mobile Lookup & Autofill", "અસીલ મોબાઇલ શોધ અને ઓટોફિલ")}</Text>
            <View style={{ flexDirection: "row", gap: Spacing.sm, alignItems: "center" }}>
              <View style={{ flex: 1 }}>
                <Field
                  testID="client-mobile-search"
                  label=""
                  placeholder={ui("Enter 10-digit Client Mobile Number", "અસીલનો ૧૦-અંકનો મોબાઇલ નંબર દાખલ કરો")}
                  value={searchMobile}
                  onChangeText={setSearchMobile}
                />
              </View>
              <Pressable
                testID="lookup-btn"
                onPress={handleMobileLookup}
                disabled={lookupLoading}
                style={[styles.searchBtn, { backgroundColor: colors.brandPrimary }]}
              >
                {lookupLoading ? <ActivityIndicator size="small" color="#fff" /> : <Text style={styles.searchBtnText}>{ui("Search", "શોધો")}</Text>}
              </Pressable>
            </View>
            {lookupStatus && (
              <View
                style={[
                  styles.statusBanner,
                  {
                    backgroundColor:
                      lookupStatus.type === "success" ? "#dcfce7" : lookupStatus.type === "warning" ? "#fef3c7" : "#fee2e2",
                  },
                ]}
              >
                <Text
                  style={{
                    color: lookupStatus.type === "success" ? "#166534" : lookupStatus.type === "warning" ? "#92400e" : "#991b1b",
                    fontSize: 13,
                    fontWeight: "600",
                  }}
                >
                  {lookupStatus.message}
                </Text>
              </View>
            )}
          </View>

          <View style={{ height: Spacing.lg }} />

          {/* Client Details (flat fields, D3) — autofilled on lookup, editable */}
          <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Client Details", "અસીલની વિગતો")}</Text>
          <Text style={{ color: colors.muted, fontSize: 12, marginBottom: Spacing.md, marginTop: -6 }}>
            {ui("Auto-filled from client search. Name & district are set under Parties & Court below.", "અસીલ શોધ પરથી આપોઆપ ભરાય છે. નામ અને જિલ્લો નીચે પક્ષકારો વિભાગમાં ભરાશે.")}
          </Text>
          <Field
            testID="client-mobile"
            label={ui("Client Mobile", "અસીલ મોબાઇલ")}
            placeholder={ui("10-digit mobile", "૧૦-અંકનો મોબાઇલ")}
            keyboardType="phone-pad"
            maxLength={15}
            value={form.client_mobile}
            onChangeText={(v) => update("client_mobile", v)}
          />
          <Field
            testID="client-email"
            label={ui("Client Email (optional)", "અસીલ ઈમેલ (વૈકલ્પિક)")}
            placeholder="client@example.com"
            keyboardType="email-address"
            autoCapitalize="none"
            value={form.client_email}
            onChangeText={(v) => update("client_email", v)}
          />
          <Field
            testID="client-address"
            label={ui("Client Address (optional)", "અસીલનું સરનામું (વૈકલ્પિક)")}
            placeholder={ui("Full address", "પૂરું સરનામું")}
            multiline
            value={form.client_address}
            onChangeText={(v) => update("client_address", v)}
          />

          <View style={{ height: Spacing.lg }} />

          {/* Language toggle */}
          <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Document Language", "દસ્તાવેજની ભાષા")}</Text>
          <View style={styles.langRow}>
            {[
              { id: "en", label: "English", sub: "Please enter application details in English." },
              { id: "gu", label: "ગુજરાતી", sub: "કૃપા કરીને વિગતો ગુજરાતીમાં ભરો." },
            ].map((l) => {
              const active = language === l.id;
              return (
                <Pressable
                  key={l.id}
                  testID={`lang-${l.id}`}
                  onPress={() => update("language", l.id)}
                  style={[
                    styles.langCard,
                    { backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary, borderColor: active ? colors.brandPrimary : colors.border },
                  ]}
                >
                  <Text style={{ color: active ? colors.onBrandPrimary : colors.onSurface, fontWeight: "800", fontSize: 15 }}>{l.label}</Text>
                  <Text style={{ color: active ? colors.onBrandPrimary : colors.muted, fontSize: 11, marginTop: 4 }} numberOfLines={2}>{l.sub}</Text>
                </Pressable>
              );
            })}
          </View>

          <View style={{ height: Spacing.lg }} />
          <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Case Information", "કેસની માહિતી")}</Text>

          <Field testID="case-nickname" label={ui("Case Nickname (optional)", "કેસનું ઉપનામ (વૈકલ્પિક)")} placeholder={ui("e.g. Patel Matter", "દા.ત. પટેલ કેસ")} value={form.nickname} onChangeText={(v) => update("nickname", v)} />
          <Field testID="case-number" label={ui("Case Number", "કેસ નંબર")} placeholder="e.g. 12345/2024" value={form.case_number} onChangeText={(v) => update("case_number", v)} />

          <Dropdown
            testID="case-type"
            label={ui("Case Type", "કેસનો પ્રકાર")}
            placeholder={ui("Select case type", "કેસનો પ્રકાર પસંદ કરો")}
            searchable
            value={form.case_type_id}
            options={caseTypes.map((c) => ({ id: c.id, label: language === "gu" ? c.gu : c.en, sublabel: c.cat }))}
            onChange={(v) => update("case_type_id", v)}
          />
          {form.case_type_id === "other" && (
            <Field testID="case-type-custom" label={ui("Other Case Type", "અન્ય કેસ પ્રકાર")} placeholder={ui("Enter case type", "કેસનો પ્રકાર લખો")} value={form.case_type_custom} onChangeText={(v) => update("case_type_custom", v)} />
          )}

          {showComplaint && (
            <Dropdown
              testID="complaint-type"
              label={ui("Complaint Type", "ફરિયાદનો પ્રકાર")}
              placeholder={ui("Select complaint type", "ફરિયાદનો પ્રકાર પસંદ કરો")}
              value={form.complaint_type}
              options={[
                { id: "private", label: ui("Private Complaint", "ખાનગી ફરિયાદ") },
                { id: "police", label: ui("Police Complaint", "પોલીસ ફરિયાદ") },
                { id: "other", label: ui("Other", "અન્ય") },
              ]}
              onChange={(v) => update("complaint_type", v)}
            />
          )}

          {showLaw && (
            <>
              <Dropdown
                testID="law"
                label={ui("Applicable Law", "લાગુ પડતો કાયદો")}
                placeholder={ui("Select law", "કાયદો પસંદ કરો")}
                searchable
                value={form.law_id}
                options={laws.map((l) => ({ id: l.id, label: language === "gu" ? l.gu : l.en }))}
                onChange={(v) => update("law_id", v)}
              />
              {form.law_id === "other_law" && (
                <Field testID="law-custom" label={ui("Other Law", "અન્ય કાયદો")} placeholder={ui("Specify law", "કાયદો લખો")} value={form.law_custom} onChangeText={(v) => update("law_custom", v)} />
              )}
              {sections.length > 0 && (
                <Dropdown
                  testID="section"
                  label={ui("Section / Provision", "કલમ / જોગવાઈ")}
                  placeholder={ui("Select section", "કલમ પસંદ કરો")}
                  searchable
                  value={form.section_id}
                  options={sections.map((s: any) => ({ id: s.id, label: s.label }))}
                  onChange={(v) => update("section_id", v)}
                />
              )}
            </>
          )}

          {showComplaint && form.complaint_type === "police" && (
            <>
              <Dropdown
                testID="police-station"
                label={ui("Police Station", "પોલીસ સ્ટેશન")}
                placeholder={ui("Select police station", "પોલીસ સ્ટેશન પસંદ કરો")}
                searchable
                value={form.police_station_id}
                options={[
                  ...policeStations.map((p) => ({ id: p.id, label: language === "gu" ? p.gu : p.en })),
                  { id: "other", label: ui("Other (type manually)", "અન્ય (જાતે લખો)") },
                ]}
                onChange={(v) => update("police_station_id", v)}
              />
              {form.police_station_id === "other" && (
                <Field testID="police-station-custom" label={ui("Enter Police Station", "પોલીસ સ્ટેશનનું નામ લખો")} value={form.police_station_custom} onChangeText={(v) => update("police_station_custom", v)} />
              )}
            </>
          )}

          {showOther && (
            <Field testID="complaint-custom" label={ui("Other Complaint Type", "અન્ય ફરિયાદ પ્રકાર")} placeholder={ui("Describe complaint type", "ફરિયાદની વિગત લખો")} value={form.complaint_custom} onChangeText={(v) => update("complaint_custom", v)} />
          )}

          <View style={{ height: Spacing.md }} />
          <Text style={[styles.sectionLbl, { color: colors.onSurface }]}>{ui("Parties & Court", "પક્ષકારો અને કોર્ટ")}</Text>
          <Field testID="party-name" label={ui("Primary Party / Client Name", "મુખ્ય પક્ષકાર / અસીલનું નામ")} placeholder={ui("Applicant name", "અરજદારનું નામ")} value={form.party_name} onChangeText={(v) => update("party_name", v)} />
          <RoleChips
            label={form.language === "gu" ? "પક્ષકાર ૧ ની ભૂમિકા" : "Party 1 Role"}
            options={PARTY_1_ROLE_OPTIONS.map((o) => ({
              value: o.value,
              label: form.language === "gu" ? o.label_gu : o.label_en,
            }))}
            value={form.party_role}
            onChange={(v) => update("party_role", v)}
          />
          <Field testID="opposite-party" label={ui("Opposite Party (optional)", "સામાવાળા પક્ષકાર (વૈકલ્પિક)")} value={form.opposite_party} onChangeText={(v) => update("opposite_party", v)} />
          <RoleChips
            label={form.language === "gu" ? "પક્ષકાર ૨ (સામાવાળા) ની ભૂમિકા" : "Party 2 (Opposite) Role"}
            options={PARTY_2_ROLE_OPTIONS.map((o) => ({
              value: o.value,
              label: form.language === "gu" ? o.label_gu : o.label_en,
            }))}
            value={form.opposite_party_role}
            onChange={(v) => update("opposite_party_role", v)}
          />
          <Dropdown
            testID="district"
            label={ui("District", "જિલ્લો")}
            placeholder={ui("Select district", "જિલ્લો પસંદ કરો")}
            searchable
            value={form.district_id}
            options={districts.map((d) => ({ id: d.id, label: language === "gu" ? d.gu : d.en, sublabel: language === "gu" ? d.en : d.gu }))}
            onChange={onDistrictChange}
          />
          <Dropdown
            testID="taluka"
            label={ui("Taluka (Optional)", "તાલુકો (વૈકલ્પિક)")}
            placeholder={form.district_id ? ui("Select Taluka (Optional)", "તાલુકો પસંદ કરો (વૈકલ્પિક)") : ui("Select District first", "પહેલા જિલ્લો પસંદ કરો")}
            searchable
            disabled={!form.district_id}
            value={form.taluka_id}
            options={talukas.map((t) => ({ id: t.id, label: language === "gu" ? t.gu : t.en, sublabel: language === "gu" ? t.en : t.gu }))}
            onChange={(v) => update("taluka_id", v)}
          />
          <Dropdown
            testID="court"
            label={ui("Court", "કોર્ટ")}
            placeholder={ui("Select court", "કોર્ટ પસંદ કરો")}
            searchable
            value={form.court_id}
            favouriteIds={favCourts}
            onToggleFavourite={toggleFavCourt}
            emptyMessage={language === "gu" ? "કોઈ કોર્ટ ઉપલબ્ધ નથી. કૃપા કરીને એડમિનિસ્ટ્રેટરનો સંપર્ક કરો." : "No courts available. Please contact administrator."}
            options={courtOptions}
            onChange={onCourtChange}
          />
          {(form.court_id === "other" || form.court_source === "custom") && (
            <View style={{ gap: Spacing.sm, marginTop: Spacing.xs, marginBottom: Spacing.md }}>
              <Field
                testID="custom-court-name-gu"
                label={(language === "gu" ? "કોર્ટનું નામ (ગુજરાતીમાં)" : "Gujarati Court Name") + " *"}
                placeholder="દા.ત. મહે. પ્રિન્સિપાલ સિવિલ જજ સાહેબશ્રીની કોર્ટ"
                value={form.custom_court_name_gu || ""}
                onChangeText={(v) => update("custom_court_name_gu", v)}
              />
              <Field
                testID="custom-court-name-en"
                label={(language === "gu" ? "કોર્ટનું નામ (અંગ્રેજીમાં)" : "English Court Name") + " *"}
                placeholder="e.g. In the Court of Ld. Principal Civil Judge"
                value={form.custom_court_name_en || ""}
                onChangeText={(v) => update("custom_court_name_en", v)}
              />
            </View>
          )}
        </KeyboardAwareScrollView>

        <View style={[styles.footer, { backgroundColor: colors.surface, borderTopColor: colors.border }]}>
          {formError ? (
            <View style={[styles.errorBanner, { backgroundColor: "#fee2e2", borderColor: "#ef4444" }]}>
              <Ionicons name="alert-circle" size={18} color="#991b1b" />
              <Text style={styles.errorBannerText}>{formError}</Text>
            </View>
          ) : null}
          <Button testID="save-case-btn" title={submitLabel} loading={saving} onPress={handleFormSubmit} />
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: "row", alignItems: "center", justifyContent: "space-between",
    paddingHorizontal: Spacing.lg, paddingVertical: Spacing.md, borderBottomWidth: StyleSheet.hairlineWidth,
  },
  h1: { fontSize: 18, fontWeight: "700", fontFamily: "serif" },
  sectionLbl: { fontSize: 14, fontWeight: "800", marginBottom: Spacing.md, letterSpacing: 0.5 },
  langRow: { flexDirection: "row", gap: Spacing.md },
  langCard: { flex: 1, padding: Spacing.md, borderRadius: Radius.md, borderWidth: 1.5, minHeight: 78 },
  lookupCard: { padding: Spacing.md, borderRadius: Radius.md, borderWidth: 1 },
  searchBtn: { paddingHorizontal: Spacing.lg, paddingVertical: Spacing.md, borderRadius: Radius.md, justifyContent: "center", alignItems: "center" },
  searchBtnText: { color: "#ffffff", fontWeight: "700", fontSize: 14 },
  statusBanner: { marginTop: Spacing.sm, padding: Spacing.sm, borderRadius: Radius.sm },
  dynamicSection: { padding: Spacing.md, borderRadius: Radius.md, borderWidth: 1, marginVertical: Spacing.md },
  chip: {
    height: 36,
    paddingHorizontal: Spacing.lg,
    borderRadius: 999,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  checkRow: {
    flexDirection: "row",
    alignItems: "center",
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  errorBanner: {
    flexDirection: "row",
    alignItems: "center",
    gap: Spacing.sm,
    padding: Spacing.sm,
    borderRadius: Radius.sm,
    borderWidth: 1,
    marginBottom: Spacing.sm,
  },
  errorBannerText: {
    color: "#991b1b",
    fontSize: 13,
    fontWeight: "600",
    flex: 1,
  },
  footer: {
    position: "absolute",
    bottom: 0,
    left: 0,
    right: 0,
    padding: Spacing.lg,
    borderTopWidth: StyleSheet.hairlineWidth,
    zIndex: 100,
    elevation: 5,
  },
});
