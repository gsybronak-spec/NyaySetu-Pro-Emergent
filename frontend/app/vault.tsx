import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { router, useFocusEffect, useLocalSearchParams } from "expo-router";

import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { api, invalidateApiCache } from "@/src/api/client";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { useKeyboardHeight } from "@/src/hooks/useKeyboardHeight";
import { DesktopPage } from "@/src/components/DesktopPage";
import { ConfirmModal } from "@/src/components/ConfirmModal";
import { openSavedDocument, saveDocumentDetailed, shareDocumentFile } from "@/src/utils/download";
import { safeBack } from "@/src/utils/navigation";

type VaultTab = "all" | "documents" | "drafts";

function fmtDate(iso?: string) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso.slice(0, 10);
  return (
    d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" }) +
    " · " +
    d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })
  );
}

function fmtFileSize(bytes?: number) {
  if (!bytes || bytes <= 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentVault() {
  const { colors } = useTheme();
  const { t, ui } = useAppLanguage();
  const { isDesktop } = useResponsive();
  const params = useLocalSearchParams<{ tab?: string; filter?: string }>();

  const initialTab: VaultTab =
    params.tab === "drafts" || params.filter === "drafts"
      ? "drafts"
      : params.tab === "documents" || params.filter === "documents"
      ? "documents"
      : "all";

  const [activeTab, setActiveTab] = useState<VaultTab>(initialTab);
  const [searchQuery, setSearchQuery] = useState("");
  const { keyboardHeight } = useKeyboardHeight();
  const [documents, setDocuments] = useState<any[]>([]);
  const [drafts, setDrafts] = useState<any[]>([]);
  const [selectedDraftIds, setSelectedDraftIds] = useState<Set<string>>(new Set());
  const [selectedDocIds, setSelectedDocIds] = useState<Set<string>>(new Set());
  const [bulkDeletingKind, setBulkDeletingKind] = useState<"drafts" | "docs" | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [confirmModal, setConfirmModal] = useState<{
    title: string;
    message: string;
    confirmLabel?: string;
    onConfirm: () => Promise<void>;
  } | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);

  useEffect(() => {
    const t = params.tab || (params.filter === "drafts" ? "drafts" : params.filter === "documents" ? "documents" : null);
    if (t && (t === "all" || t === "documents" || t === "drafts")) {
      setActiveTab(t as VaultTab);
    }
  }, [params.tab, params.filter]);

  const getItemId = (item: any): string => item?.id || item?._id || "";

  const loadData = useCallback(async () => {
    try {
      const [docsRes, draftsRes] = await Promise.all([
        api.history().catch(() => []),
        api.drafts().catch(() => []),
      ]);
      const nextDocs = Array.isArray(docsRes) ? docsRes : [];
      const nextDrafts = Array.isArray(draftsRes) ? draftsRes : [];
      setDocuments(nextDocs);
      setDrafts(nextDrafts);
      // Prune stale selections if items were removed elsewhere
      const docIdSet = new Set(nextDocs.map(getItemId).filter(Boolean));
      const draftIdSet = new Set(nextDrafts.map(getItemId).filter(Boolean));
      setSelectedDocIds((prev) => new Set([...prev].filter((id) => docIdSet.has(id))));
      setSelectedDraftIds((prev) => new Set([...prev].filter((id) => draftIdSet.has(id))));
    } catch {
      // Fallback
    } finally {
      setLoading(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadData();
    }, [loadData])
  );

  const onRefresh = async () => {
    setRefreshing(true);
    invalidateApiCache("/applications/history");
    invalidateApiCache("/drafts");
    await loadData();
    setRefreshing(false);
  };

  const isDraftEligible = useCallback((d: any) => {
    const isCompleted = d.is_completed || d.status === "completed" || d.submitted || d.is_submitted;
    return !isCompleted && Boolean(d.id || d._id);
  }, []);

  const handleConfirmProceed = async () => {
    if (!confirmModal || confirmBusy) return;
    setConfirmBusy(true);
    try {
      await confirmModal.onConfirm();
      setConfirmModal(null);
    } finally {
      setConfirmBusy(false);
    }
  };

  const handleDeleteDocument = (doc: any) => {
    const docId = doc.id || doc._id;
    if (!docId) return;
    setConfirmModal({
      title: ui("Delete Document", "દસ્તાવેજ કાઢી નાખો"),
      message: ui("Remove this generated/downloaded application from your Vault?", "તમારા વૉલ્ટમાંથી આ તૈયાર થયેલી/ડાઉનલોડ કરેલી અરજી દૂર કરવી છે?"),
      confirmLabel: t("delete"),
      onConfirm: async () => {
        try {
          await api.deleteApplication(docId);
          setDocuments((prev) => prev.filter((d) => (d.id || d._id) !== docId));
          setSelectedDocIds((prev) => {
            const next = new Set(prev);
            next.delete(docId);
            return next;
          });
        } catch (err: any) {
          Alert.alert(t("errorTitle"), err?.message || ui("Could not delete document", "દસ્તાવેજ કાઢી શકાયો નથી"));
        }
      },
    });
  };

  const handleDeleteDraft = (draft: any) => {
    const draftId = draft.id || draft._id;
    if (!draftId) return;
    setConfirmModal({
      title: ui("Delete Draft", "ડ્રાફ્ટ કાઢી નાખો"),
      message: ui("Are you sure you want to permanently delete this saved draft?", "શું તમે ખરેખર આ સાચવેલ ડ્રાફ્ટ કાયમ માટે કાઢી નાખવા માંગો છો?"),
      confirmLabel: t("delete"),
      onConfirm: async () => {
        try {
          await api.deleteDraft(draftId);
          setDrafts((prev) => prev.filter((d) => (d.id || d._id) !== draftId));
          setSelectedDraftIds((prev) => {
            const next = new Set(prev);
            next.delete(draftId);
            return next;
          });
        } catch (err: any) {
          Alert.alert(t("errorTitle"), err?.message || ui("Could not delete draft", "ડ્રાફ્ટ કાઢી શકાયો નથી"));
        }
      },
    });
  };

  const executeBulkDelete = async (kind: "drafts" | "docs") => {
    const isDrafts = kind === "drafts";
    const toDeleteIds = Array.from(isDrafts ? selectedDraftIds : selectedDocIds);
    if (toDeleteIds.length === 0) return;
    setBulkDeletingKind(kind);

    const successfulIds: string[] = [];
    const failedIds: string[] = [];
    const deleteFn = isDrafts ? api.deleteDraft : api.deleteApplication;

    await Promise.all(
      toDeleteIds.map(async (id) => {
        try {
          await deleteFn(id);
          successfulIds.push(id);
        } catch {
          failedIds.push(id);
        }
      })
    );

    if (successfulIds.length > 0) {
      const successSet = new Set(successfulIds);
      const setItems = isDrafts ? setDrafts : setDocuments;
      const setSelected = isDrafts ? setSelectedDraftIds : setSelectedDocIds;
      setItems((prev) => prev.filter((item) => !successSet.has(getItemId(item))));
      setSelected((prev) => {
        const next = new Set(prev);
        successfulIds.forEach((id) => next.delete(id));
        return next;
      });
    }

    setBulkDeletingKind(null);

    if (failedIds.length > 0) {
      Alert.alert(
        ui("Partial Failure", "આંશિક નિષ્ફળતા"),
        isDrafts
          ? ui(
              `Deleted ${successfulIds.length} draft(s). Failed to delete ${failedIds.length} draft(s). Please try again.`,
              `${successfulIds.length} ડ્રાફ્ટ કાઢી નાખ્યા. ${failedIds.length} ડ્રાફ્ટ કાઢવામાં નિષ્ફળતા. કૃપા કરીને ફરી પ્રયાસ કરો.`
            )
          : ui(
              `Deleted ${successfulIds.length} document(s). Failed to delete ${failedIds.length} document(s). Please try again.`,
              `${successfulIds.length} દસ્તાવેજ કાઢી નાખ્યા. ${failedIds.length} દસ્તાવેજ કાઢવામાં નિષ્ફળતા. કૃપા કરીને ફરી પ્રયાસ કરો.`
            )
      );
    }
  };

  const handleBulkDelete = (kind: "drafts" | "docs") => {
    const isDrafts = kind === "drafts";
    const count = (isDrafts ? selectedDraftIds : selectedDocIds).size;
    if (count === 0) return;
    setConfirmModal({
      title: isDrafts
        ? ui("Delete Selected Drafts", "પસંદ કરેલા ડ્રાફ્ટ્સ કાઢી નાખો")
        : ui("Delete Selected Documents", "પસંદ કરેલા દસ્તાવેજો કાઢી નાખો"),
      message: isDrafts
        ? ui(
            `Are you sure you want to permanently delete ${count} selected draft(s)? This action cannot be undone.`,
            `શું તમે પસંદ કરેલા ${count} ડ્રાફ્ટ્સ કાયમ માટે કાઢી નાખવા માંગો છો? આ ક્રિયા પૂર્વવત્ કરી શકાતી નથી.`
          )
        : ui(
            `Are you sure you want to permanently delete ${count} selected document(s) from your Vault? This action cannot be undone.`,
            `શું તમે તમારા વૉલ્ટમાંથી પસંદ કરેલા ${count} દસ્તાવેજો કાયમ માટે કાઢી નાખવા માંગો છો? આ ક્રિયા પૂર્વવત્ કરી શકાતી નથી.`
          ),
      confirmLabel: ui(`Delete (${count})`, `કાઢી નાખો (${count})`),
      onConfirm: () => executeBulkDelete(kind),
    });
  };

  const handleReDownload = async (doc: any) => {
    const docId = doc.id || doc._id;
    setDownloadingId(docId);
    const savedValues = doc.values || doc.form_values || {};
    const hasSavedValues = Object.keys(savedValues).length > 0;
    try {
      const payload: any = {
        application_id: docId,
        template_id: doc.template_id,
        template_version: doc.template_version,
        case_id: doc.case_id || undefined,
        language: doc.language || "gu",
        format: doc.format || "pdf",
        filename: doc.filename || "legal_document",
        values: savedValues,
        form_values: doc.form_values || undefined,
      };
      const res = await api.downloadApp(payload);
      if (res && res.base64) {
        const dlPayload = {
          filename: res.filename || doc.filename,
          mime_type: res.mime_type,
          base64: res.base64,
        };
        const fmt = (doc.format || "pdf") as "pdf" | "docx" | "odt" | "png";
        const saved = await saveDocumentDetailed(dlPayload, fmt);
        if (Platform.OS !== "web") {
          const where = saved.displayPath ? ` (${saved.displayPath})` : "";
          Alert.alert(
            ui("Saved to Phone", "ફોનમાં સેવ થયું"),
            ui(
              `${dlPayload.filename} has been saved directly to your phone${where}.`,
              `${dlPayload.filename} સીધું તમારા ફોનમાં સેવ થઈ ગયું છે${where}.`
            ),
            [
              {
                text: ui("Open File", "ફાઇલ ખોલો"),
                onPress: () => {
                  openSavedDocument(saved.uri, dlPayload, fmt).catch(() => {});
                },
              },
              {
                text: t("share"),
                onPress: () => {
                  shareDocumentFile(dlPayload, fmt).catch(() => {});
                },
              },
              { text: t("ok") },
            ]
          );
        } else {
          Alert.alert(
            ui("Download Complete", "ડાઉનલોડ પૂર્ણ"),
            ui(`${dlPayload.filename} has been downloaded.`, `${dlPayload.filename} ડાઉનલોડ થઈ ગયું છે.`)
          );
        }
      } else {
        throw new Error(ui("The server returned an empty document. Please try again.", "સર્વર તરફથી ખાલી દસ્તાવેજ મળ્યો. કૃપા કરીને ફરી પ્રયાસ કરો."));
      }
    } catch (err: any) {
      const msg = String(err?.message || "");
      const looksMissingFields =
        !hasSavedValues &&
        (msg.toLowerCase().includes("missing") ||
          msg.toLowerCase().includes("required") ||
          msg.includes("400") ||
          msg.includes("422"));
      if (looksMissingFields) {
        router.push({
          pathname: "/template/[id]",
          params: {
            id: doc.template_id,
            case_id: doc.case_id || "",
            lang: doc.language || "gu",
            application_id: docId,
          },
        } as any);
      } else {
        Alert.alert(ui("Download Failed", "ડાઉનલોડ નિષ્ફળ"), msg || ui("Could not save document to your device.", "દસ્તાવેજ તમારા ડિવાઇસમાં સેવ થઈ શક્યો નથી."));
      }
    } finally {
      setDownloadingId(null);
    }
  };

  const q = searchQuery.trim().toLowerCase();

  const filteredDocs = documents.filter((d) => {
    if (!q) return true;
    return (
      (d.template_name || "").toLowerCase().includes(q) ||
      (d.filename || "").toLowerCase().includes(q) ||
      (d.case_id || "").toLowerCase().includes(q) ||
      (d.format || "").toLowerCase().includes(q)
    );
  });

  const filteredDrafts = drafts.filter((d) => {
    if (!q) return true;
    return (
      (d.template_name || d.template_id || "").toLowerCase().includes(q) ||
      (d.case_number || d.case_id || "").toLowerCase().includes(q) ||
      (d.party_name || "").toLowerCase().includes(q)
    );
  });

  const eligibleDrafts = useMemo(() => {
    return filteredDrafts.filter(isDraftEligible);
  }, [filteredDrafts, isDraftEligible]);

  const eligibleDocs = useMemo(() => {
    return filteredDocs.filter((d) => Boolean(getItemId(d)));
  }, [filteredDocs]);

  const isAllDraftsSelected = eligibleDrafts.length > 0 && eligibleDrafts.every((d) => selectedDraftIds.has(getItemId(d)));
  const isAllDocsSelected = eligibleDocs.length > 0 && eligibleDocs.every((d) => selectedDocIds.has(getItemId(d)));

  const toggleSelection = (
    setter: React.Dispatch<React.SetStateAction<Set<string>>>,
    id: string
  ) => {
    if (!id) return;
    setter((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const toggleSelectAll = (
    items: any[],
    allSelected: boolean,
    setter: React.Dispatch<React.SetStateAction<Set<string>>>
  ) => {
    setter(allSelected ? new Set() : new Set(items.map(getItemId).filter(Boolean)));
  };

  const renderBulkToolbar = ({
    selectAllTestID,
    bulkDeleteTestID,
    allSelected,
    selectedCount,
    busy,
    onToggleSelectAll,
    onBulkDelete,
  }: {
    selectAllTestID: string;
    bulkDeleteTestID: string;
    allSelected: boolean;
    selectedCount: number;
    busy: boolean;
    onToggleSelectAll: () => void;
    onBulkDelete: () => void;
  }) => (
    <View style={{ flexDirection: "row", alignItems: "center", gap: Spacing.sm, flexWrap: "wrap" }}>
      <Pressable
        testID={selectAllTestID}
        onPress={onToggleSelectAll}
        style={[
          styles.bulkActionBtn,
          { borderColor: colors.border, backgroundColor: colors.surfaceSecondary },
        ]}
      >
        <Ionicons
          name={allSelected ? "checkbox" : "square-outline"}
          size={16}
          color={allSelected ? colors.brandPrimary : colors.muted}
        />
        <Text style={[styles.bulkActionText, { color: colors.onSurface }]}>
          {allSelected ? ui("Deselect All", "પસંદગી રદ કરો") : ui("Select All", "બધા પસંદ કરો")}
        </Text>
      </Pressable>

      {selectedCount > 0 && (
        <Pressable
          testID={bulkDeleteTestID}
          onPress={onBulkDelete}
          disabled={busy}
          style={[
            styles.bulkDeleteBtn,
            { backgroundColor: colors.error },
          ]}
        >
          {busy ? (
            <ActivityIndicator size="small" color="#FFFFFF" />
          ) : (
            <>
              <Ionicons name="trash-outline" size={14} color="#FFFFFF" />
              <Text style={styles.bulkDeleteText}>
                {ui(`Delete Selected (${selectedCount})`, `પસંદ કરેલા કાઢી નાખો (${selectedCount})`)}
              </Text>
            </>
          )}
        </Pressable>
      )}
    </View>
  );

  const renderDocumentCard = (doc: any) => {
    const docId = doc.id || doc._id;
    const isSelected = Boolean(docId && selectedDocIds.has(docId));
    const isDocx = doc.format === "docx";
    const isOdt = doc.format === "odt";
    const iconColor = isDocx ? "#2563EB" : isOdt ? "#0D9488" : "#B91C1C";
    const isDownloading = downloadingId === docId;

    return (
      <View
        key={`doc-${docId}`}
        style={[
          styles.card,
          {
            backgroundColor: colors.surfaceSecondary,
            borderColor: isSelected ? colors.brandPrimary : colors.border,
          },
        ]}
      >
        {docId ? (
          <Pressable
            testID={`vault-doc-checkbox-${docId}`}
            onPress={() => toggleSelection(setSelectedDocIds, docId)}
            hitSlop={8}
            style={styles.checkboxTouch}
          >
            <Ionicons
              name={isSelected ? "checkbox" : "square-outline"}
              size={20}
              color={isSelected ? colors.brandPrimary : colors.muted}
            />
          </Pressable>
        ) : null}

        <View style={[styles.iconBox, { backgroundColor: iconColor + "18" }]}>
          <Ionicons
            name={isDocx ? "document-text" : isOdt ? "newspaper" : "document"}
            size={22}
            color={iconColor}
          />
        </View>

        <View style={{ flex: 1, minWidth: 0, marginHorizontal: Spacing.sm }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <Text style={[styles.cardTitle, { color: colors.onSurface }]} numberOfLines={1}>
              {doc.template_name || doc.filename || ui("Legal Document", "કાનૂની દસ્તાવેજ")}
            </Text>
            <View style={[styles.pill, { backgroundColor: iconColor + "20" }]}>
              <Text style={[styles.pillText, { color: iconColor }]}>
                {(doc.format || "pdf").toUpperCase()}
              </Text>
            </View>
            <View style={[styles.pill, { backgroundColor: colors.border }]}>
              <Text style={[styles.pillText, { color: colors.muted }]}>
                {doc.language === "gu" ? "ગુજરાતી" : "English"}
              </Text>
            </View>
          </View>

          <Text style={[styles.cardMeta, { color: colors.muted }]} numberOfLines={1}>
            {doc.filename || "document"} • {fmtFileSize(doc.file_size)} • {fmtDate(doc.created_at)}
          </Text>

          {doc.case_id ? (
            <Text style={[styles.cardCase, { color: colors.brandPrimary }]} numberOfLines={1}>
              {ui("Linked Case:", "સંબંધિત કેસ:")} {doc.case_id}
            </Text>
          ) : null}
        </View>

        <View style={styles.actionCol}>
          <Pressable
            testID={`vault-download-${docId}`}
            onPress={() => handleReDownload(doc)}
            disabled={isDownloading}
            style={[
              styles.actionBtn,
              { backgroundColor: colors.brandPrimary, borderColor: colors.brandPrimary },
            ]}
          >
            {isDownloading ? (
              <ActivityIndicator size="small" color={colors.onBrandPrimary} />
            ) : (
              <>
                <Ionicons name="cloud-download-outline" size={15} color={colors.onBrandPrimary} />
                <Text style={[styles.actionBtnText, { color: colors.onBrandPrimary }]}>{t("download")}</Text>
              </>
            )}
          </Pressable>

          <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
            <Pressable
              testID={`vault-open-${docId}`}
              onPress={() =>
                router.push({
                  pathname: "/template/[id]",
                  params: {
                    id: doc.template_id,
                    case_id: doc.case_id || "",
                    lang: doc.language || "gu",
                    application_id: docId,
                  },
                } as any)
              }
              style={[styles.actionBtnSecondary, { borderColor: colors.border }]}
            >
              <Ionicons name="create-outline" size={14} color={colors.onSurface} />
              <Text style={[styles.actionBtnSecondaryText, { color: colors.onSurface }]}>{t("edit")}</Text>
            </Pressable>

            <Pressable
              testID={`vault-del-doc-${docId}`}
              onPress={() => handleDeleteDocument(doc)}
              hitSlop={6}
              style={[styles.actionBtnDanger, { borderColor: colors.error + "40" }]}
            >
              <Ionicons name="trash-outline" size={14} color={colors.error} />
            </Pressable>
          </View>
        </View>
      </View>
    );
  };

  const renderDraftCard = (draft: any) => {
    const draftId = draft.id || draft._id;
    const isSelected = selectedDraftIds.has(draftId);
    const isEligible = isDraftEligible(draft);

    return (
      <View
        key={`draft-${draftId}`}
        style={[
          styles.card,
          {
            backgroundColor: colors.surfaceSecondary,
            borderColor: isSelected ? colors.brandPrimary : colors.border,
          },
        ]}
      >
        {isEligible && (
          <Pressable
            testID={`vault-draft-checkbox-${draftId}`}
            onPress={() => toggleSelection(setSelectedDraftIds, draftId)}
            hitSlop={8}
            style={styles.checkboxTouch}
          >
            <Ionicons
              name={isSelected ? "checkbox" : "square-outline"}
              size={20}
              color={isSelected ? colors.brandPrimary : colors.muted}
            />
          </Pressable>
        )}

        <View style={[styles.iconBox, { backgroundColor: "#F59E0B18" }]}>
          <Ionicons name="time" size={22} color="#D97706" />
        </View>

        <View style={{ flex: 1, minWidth: 0, marginHorizontal: Spacing.sm }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            <Text style={[styles.cardTitle, { color: colors.onSurface }]} numberOfLines={1}>
              {draft.template_name || draft.template_id || ui("Unfinished Draft", "અધૂરો ડ્રાફ્ટ")}
            </Text>
            <View style={[styles.pill, { backgroundColor: "#FEF3C7" }]}>
              <Text style={[styles.pillText, { color: "#B45309" }]}>{ui("DRAFT", "ડ્રાફ્ટ")}</Text>
            </View>
          </View>

          <Text style={[styles.cardMeta, { color: colors.muted }]} numberOfLines={1}>
            {ui("Last edited:", "છેલ્લો સુધારો:")} {fmtDate(draft.updated_at || draft.created_at)}
          </Text>

          {draft.case_number || draft.case_id ? (
            <Text style={[styles.cardCase, { color: colors.brandPrimary }]} numberOfLines={1}>
              {ui("Case:", "કેસ:")} {draft.case_number || draft.case_id}
            </Text>
          ) : null}
        </View>

        <View style={styles.actionCol}>
          <Pressable
            testID={`vault-resume-${draftId}`}
            onPress={() =>
              router.push(
                `/template/${draft.template_id}?case_id=${draft.case_id || ""}&lang=${
                  draft.language || "gu"
                }&draft=1` as any
              )
            }
            style={[
              styles.actionBtn,
              { backgroundColor: colors.brandPrimary, borderColor: colors.brandPrimary },
            ]}
          >
            <Ionicons name="arrow-forward" size={15} color={colors.onBrandPrimary} />
            <Text style={[styles.actionBtnText, { color: colors.onBrandPrimary }]}>{t("resume")}</Text>
          </Pressable>

          <Pressable
            testID={`vault-del-draft-${draftId}`}
            onPress={() => handleDeleteDraft(draft)}
            style={[styles.actionBtnDanger, { borderColor: colors.error + "40" }]}
          >
            <Ionicons name="trash-outline" size={14} color={colors.error} />
          </Pressable>
        </View>
      </View>
    );
  };

  const content = (
    <View style={isDesktop ? { maxWidth: 960, width: "100%", alignSelf: "center" } : { flex: 1 }}>
      {/* Search and filter header */}
      <View style={{ paddingHorizontal: Spacing.md, paddingTop: Spacing.sm }}>
        <View
          style={[
            styles.searchBar,
            { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
          ]}
        >
          <Ionicons name="search" size={18} color={colors.muted} />
          <TextInput
            testID="vault-search-input"
            value={searchQuery}
            onChangeText={setSearchQuery}
            placeholder={ui("Search documents, drafts, cases...", "દસ્તાવેજો, ડ્રાફ્ટ્સ, કેસ શોધો...")}
            placeholderTextColor={colors.muted}
            style={[styles.searchInput, { color: colors.onSurface }]}
          />
          {searchQuery ? (
            <Pressable onPress={() => setSearchQuery("")} hitSlop={8}>
              <Ionicons name="close-circle" size={18} color={colors.muted} />
            </Pressable>
          ) : null}
        </View>

        {/* Tab Pills */}
        <View style={styles.tabRow}>
          {[
            { id: "all", label: ui(`All (${documents.length + drafts.length})`, `બધા (${documents.length + drafts.length})`) },
            { id: "documents", label: ui(`Generated (${documents.length})`, `તૈયાર થયેલ (${documents.length})`) },
            { id: "drafts", label: ui(`Drafts (${drafts.length})`, `ડ્રાફ્ટ્સ (${drafts.length})`) },
          ].map((tabItem) => {
            const active = activeTab === tabItem.id;
            return (
              <Pressable
                key={tabItem.id}
                testID={`vault-tab-${tabItem.id}`}
                onPress={() => setActiveTab(tabItem.id as VaultTab)}
                style={[
                  styles.tabChip,
                  {
                    backgroundColor: active ? colors.brandPrimary : colors.surfaceSecondary,
                    borderColor: active ? colors.brandPrimary : colors.border,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.tabChipText,
                    { color: active ? colors.onBrandPrimary : colors.onSurface },
                  ]}
                >
                  {tabItem.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {/* Main List */}
      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={colors.brandPrimary} />
          <Text style={{ color: colors.muted, marginTop: Spacing.md }}>{ui("Loading vault...", "વૉલ્ટ લોડ થઈ રહ્યું છે...")}</Text>
        </View>
      ) : (
        <ScrollView
          style={{ flex: 1 }}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: Spacing.md, paddingBottom: 100 + (keyboardHeight > 0 ? keyboardHeight : 0) }}
        >
          {(activeTab === "all" || activeTab === "drafts") && filteredDrafts.length > 0 && (
            <View style={{ marginBottom: Spacing.lg }}>
              <View
                style={[
                  styles.sectionHeader,
                  { justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: Spacing.xs },
                ]}
              >
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexShrink: 1 }}>
                  <Ionicons name="time-outline" size={16} color={colors.brandPrimary} />
                  <Text style={[styles.sectionTitle, { color: colors.onSurface }]}>
                    {ui(`Unsaved Drafts (${filteredDrafts.length})`, `અધૂરા ડ્રાફ્ટ્સ (${filteredDrafts.length})`)}
                  </Text>
                </View>

                {eligibleDrafts.length > 0 &&
                  renderBulkToolbar({
                    selectAllTestID: "vault-select-all-btn",
                    bulkDeleteTestID: "vault-bulk-delete-btn",
                    allSelected: isAllDraftsSelected,
                    selectedCount: selectedDraftIds.size,
                    busy: bulkDeletingKind === "drafts",
                    onToggleSelectAll: () => toggleSelectAll(eligibleDrafts, isAllDraftsSelected, setSelectedDraftIds),
                    onBulkDelete: () => handleBulkDelete("drafts"),
                  })}
              </View>
              {filteredDrafts.map(renderDraftCard)}
            </View>
          )}

          {(activeTab === "all" || activeTab === "documents") && filteredDocs.length > 0 && (
            <View>
              <View
                style={[
                  styles.sectionHeader,
                  { justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: Spacing.xs },
                ]}
              >
                <View style={{ flexDirection: "row", alignItems: "center", gap: 6, flexShrink: 1 }}>
                  <Ionicons name="document-text-outline" size={16} color={colors.brandPrimary} />
                  <Text style={[styles.sectionTitle, { color: colors.onSurface }]}>
                    {ui(`Generated Documents & Downloads (${filteredDocs.length})`, `તૈયાર થયેલા દસ્તાવેજો અને ડાઉનલોડ્સ (${filteredDocs.length})`)}
                  </Text>
                </View>

                {eligibleDocs.length > 0 &&
                  renderBulkToolbar({
                    selectAllTestID: "vault-doc-select-all-btn",
                    bulkDeleteTestID: "vault-doc-bulk-delete-btn",
                    allSelected: isAllDocsSelected,
                    selectedCount: selectedDocIds.size,
                    busy: bulkDeletingKind === "docs",
                    onToggleSelectAll: () => toggleSelectAll(eligibleDocs, isAllDocsSelected, setSelectedDocIds),
                    onBulkDelete: () => handleBulkDelete("docs"),
                  })}
              </View>
              {filteredDocs.map(renderDocumentCard)}
            </View>
          )}

          {filteredDocs.length === 0 && filteredDrafts.length === 0 && (
            <View style={styles.emptyState}>
              <Ionicons name="file-tray-outline" size={54} color={colors.muted} />
              <Text style={[styles.emptyTitle, { color: colors.onSurface }]}>
                {searchQuery ? ui("No matching records found", "કોઈ મળતો રેકોર્ડ મળ્યો નથી") : ui("Your Vault is empty", "તમારું વૉલ્ટ ખાલી છે")}
              </Text>
              <Text style={[styles.emptySubtitle, { color: colors.muted }]}>
                {searchQuery
                  ? ui("Try searching for a different keyword or check spelling.", "કૃપા કરીને બીજો શબ્દ શોધો અથવા સ્પેલિંગ તપાસો.")
                  : ui("All documents you generate or draft will automatically appear here for quick access.", "તમે બનાવેલી અથવા અધૂરી અરજીઓ ઝડપી ઍક્સેસ માટે અહીં આપોઆપ દેખાશે.")}
              </Text>
              <Pressable
                testID="vault-goto-templates"
                onPress={() => router.push("/(tabs)/templates")}
                style={[
                  styles.emptyBtn,
                  { backgroundColor: colors.brandPrimary },
                ]}
              >
                <Text style={[styles.emptyBtnText, { color: colors.onBrandPrimary }]}>
                  {ui("Explore Templates", "અરજીઓ જુઓ")}
                </Text>
              </Pressable>
            </View>
          )}
        </ScrollView>
      )}

      <ConfirmModal
        visible={confirmModal !== null}
        title={confirmModal?.title || ""}
        message={confirmModal?.message || ""}
        confirmLabel={confirmModal?.confirmLabel}
        busy={confirmBusy}
        onCancel={() => {
          if (!confirmBusy) setConfirmModal(null);
        }}
        onConfirm={handleConfirmProceed}
      />
    </View>
  );

  if (isDesktop) {
    return (
      <DesktopPage
        sidebarOffset={false}
        onBack={() => safeBack("/(tabs)/home")}
        title={t("tabDocVault")}
        subtitle={ui("Manage generated legal documents, download history, and unfinished drafts", "તૈયાર થયેલા કાનૂની દસ્તાવેજો, ડાઉનલોડ ઇતિહાસ અને અધૂરા ડ્રાફ્ટ્સ મેનેજ કરો")}
      >
        {content}
      </DesktopPage>
    );
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top"]}>
      <View style={[styles.mobileHeader, { borderBottomColor: colors.border }]}>
        <Pressable testID="vault-back" onPress={() => safeBack("/(tabs)/home")} hitSlop={12}>
          <Ionicons name="chevron-back" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={[styles.mobileTitle, { color: colors.onSurface }]}>{t("tabDocVault")}</Text>
        <View style={{ width: 24 }} />
      </View>
      {content}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  mobileHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: Spacing.md,
    paddingVertical: 12,
    borderBottomWidth: 1,
  },
  mobileTitle: {
    fontSize: 18,
    fontWeight: "700",
  },
  searchBar: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: Spacing.md,
    paddingVertical: Platform.OS === "ios" ? 10 : 6,
    borderRadius: Radius.md,
    borderWidth: 1,
    marginBottom: Spacing.sm,
  },
  searchInput: {
    flex: 1,
    fontSize: 14,
    marginLeft: Spacing.sm,
  },
  tabRow: {
    flexDirection: "row",
    gap: Spacing.xs,
    marginBottom: Spacing.sm,
  },
  tabChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: Radius.full,
    borderWidth: 1,
  },
  tabChipText: {
    fontSize: 12,
    fontWeight: "700",
  },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginBottom: Spacing.xs,
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: "700",
    textTransform: "uppercase",
    letterSpacing: 0.5,
  },
  card: {
    flexDirection: "row",
    alignItems: "center",
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
    marginBottom: Spacing.sm,
  },
  iconBox: {
    width: 44,
    height: 44,
    borderRadius: Radius.md,
    alignItems: "center",
    justifyContent: "center",
  },
  cardTitle: {
    fontSize: 15,
    fontWeight: "700",
  },
  pill: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: Radius.sm,
  },
  pillText: {
    fontSize: 10,
    fontWeight: "800",
  },
  cardMeta: {
    fontSize: 12,
    marginTop: 3,
  },
  cardCase: {
    fontSize: 12,
    fontWeight: "600",
    marginTop: 2,
  },
  actionCol: {
    gap: 6,
    alignItems: "flex-end",
  },
  actionBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: Radius.sm,
    borderWidth: 1,
  },
  actionBtnText: {
    fontSize: 12,
    fontWeight: "700",
  },
  actionBtnSecondary: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: Radius.sm,
    borderWidth: 1,
  },
  actionBtnSecondaryText: {
    fontSize: 12,
    fontWeight: "600",
  },
  actionBtnDanger: {
    paddingHorizontal: 8,
    paddingVertical: 5,
    borderRadius: Radius.sm,
    borderWidth: 1,
  },
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 60,
  },
  emptyState: {
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 60,
    paddingHorizontal: Spacing.xl,
  },
  emptyTitle: {
    fontSize: 17,
    fontWeight: "700",
    marginTop: Spacing.md,
  },
  emptySubtitle: {
    fontSize: 13,
    textAlign: "center",
    marginTop: Spacing.xs,
    lineHeight: 18,
    maxWidth: 380,
  },
  emptyBtn: {
    paddingHorizontal: Spacing.lg,
    paddingVertical: 10,
    borderRadius: Radius.md,
    marginTop: Spacing.lg,
  },
  emptyBtnText: {
    fontSize: 14,
    fontWeight: "700",
  },
  bulkActionBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: Radius.sm,
    borderWidth: 1,
  },
  bulkActionText: {
    fontSize: 12,
    fontWeight: "600",
  },
  bulkDeleteBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: Radius.sm,
  },
  bulkDeleteText: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "700",
  },
  checkboxTouch: {
    marginRight: Spacing.xs,
    justifyContent: "center",
    alignItems: "center",
    padding: 2,
  },
});
