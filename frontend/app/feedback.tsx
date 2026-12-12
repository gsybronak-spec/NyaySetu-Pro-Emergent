import React, { useCallback, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import Ionicons from "@expo/vector-icons/Ionicons";
import { useFocusEffect } from "expo-router";

import { useTheme } from "@/src/theme/ThemeContext";
import { useAppLanguage } from "@/src/context/AppLanguageContext";
import { api } from "@/src/api/client";
import { Radius, Spacing } from "@/src/theme/tokens";
import { useResponsive } from "@/src/hooks/useResponsive";
import { DesktopPage } from "@/src/components/DesktopPage";
import { safeBack } from "@/src/utils/navigation";

function formatFbDate(iso?: string) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export default function FeedbackScreen() {
  const { colors } = useTheme();
  const { ui } = useAppLanguage();
  const { isDesktop } = useResponsive();

  const [category, setCategory] = useState("general");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [loadingList, setLoadingList] = useState(true);
  const [feedbacks, setFeedbacks] = useState<any[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const categories = [
    { key: "general", label: ui("General", "સામાન્ય") },
    { key: "feature", label: ui("Feature Idea", "નવી સુવિધા") },
    { key: "template", label: ui("Template Request", "નવું ટેમ્પલેટ") },
    { key: "bug", label: ui("Report Issue", "સમસ્યા જણાવો") },
  ];

  const loadMine = useCallback(async () => {
    try {
      const res = await api.myFeedbacks();
      setFeedbacks(Array.isArray(res?.feedbacks) ? res.feedbacks : []);
    } catch {
      // Keep previous list on transient network error
    } finally {
      setLoadingList(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadMine();
    }, [loadMine])
  );

  const handleSubmit = async () => {
    setFormError(null);
    setSuccessMsg(null);
    const trimmed = message.trim();
    if (trimmed.length < 3) {
      setFormError(
        ui(
          "Please enter at least 3 characters in your feedback.",
          "કૃપા કરીને તમારા ફીડબેકમાં ઓછામાં ઓછા ૩ અક્ષરો લખો."
        )
      );
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.submitFeedback({
        category,
        subject: subject.trim() || undefined,
        message: trimmed,
      });
      if (res?.feedback) {
        setFeedbacks((prev) => [res.feedback, ...prev]);
      } else {
        await loadMine();
      }
      setSubject("");
      setMessage("");
      setCategory("general");
      setSuccessMsg(
        ui(
          "Thank you! Your feedback has been sent to the NyaySetu Pro team. When we reply, you will see our answer in your Notifications.",
          "આભાર! તમારો ફીડબેક NyaySetu Pro ટીમને મોકલાયો છે. જ્યારે અમે જવાબ આપીશું ત્યારે તમને તમારા નોટિફિકેશનમાં જવાબ દેખાશે."
        )
      );
    } catch (err: any) {
      const msg =
        err?.message ||
        ui("Could not submit feedback right now.", "હાલમાં ફીડબેક મોકલી શકાયો નથી.");
      setFormError(msg);
      Alert.alert(ui("Submission Error", "ભૂલ"), msg);
    } finally {
      setSubmitting(false);
    }
  };

  const categoryLabel = (cat?: string) => {
    const found = categories.find((c) => c.key === cat);
    return found ? found.label : ui("General", "સામાન્ય");
  };

  const innerContent = (
    <>
      {/* Private notice */}
      <View
        style={[
          styles.noticeCard,
          { backgroundColor: colors.brandPrimary + "12", borderColor: colors.brandPrimary + "35" },
        ]}
      >
        <Ionicons name="lock-closed-outline" size={20} color={colors.brandPrimary} />
        <Text style={{ flex: 1, marginLeft: Spacing.sm, color: colors.onSurface, fontSize: 13, lineHeight: 19 }}>
          {ui(
            "Your feedback is private and visible only to NyaySetu Pro admins. Our team's reply will appear directly in your app Notifications.",
            "તમારો ફીડબેક ખાનગી છે અને ફક્ત NyaySetu Pro એડમિનને જ દેખાશે. અમારી ટીમનો જવાબ સીધો તમારા એપ નોટિફિકેશનમાં દેખાશે."
          )}
        </Text>
      </View>

      {/* Form card */}
      <View style={[styles.formCard, { backgroundColor: colors.surfaceSecondary, borderColor: colors.border }]}>
        <Text style={[styles.label, { color: colors.onSurfaceSecondary }]}>
          {ui("CATEGORY", "શ્રેણી")}
        </Text>
        <View style={styles.catRow}>
          {categories.map((c) => {
            const active = category === c.key;
            return (
              <Pressable
                key={c.key}
                testID={`feedback-cat-${c.key}`}
                onPress={() => setCategory(c.key)}
                style={[
                  styles.catChip,
                  {
                    backgroundColor: active ? colors.brandPrimary : colors.surface,
                    borderColor: active ? colors.brandPrimary : colors.border,
                  },
                ]}
              >
                <Text
                  style={{
                    color: active ? colors.onBrandPrimary : colors.onSurface,
                    fontSize: 12.5,
                    fontWeight: active ? "700" : "500",
                  }}
                >
                  {c.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        <Text style={[styles.label, { color: colors.onSurfaceSecondary, marginTop: Spacing.md }]}>
          {ui("SUBJECT (OPTIONAL)", "વિષય (વૈકલ્પિક)")}
        </Text>
        <TextInput
          testID="feedback-subject-input"
          value={subject}
          onChangeText={setSubject}
          maxLength={200}
          placeholder={ui("Short summary (optional)", "ટૂંકો વિષય લખો (વૈકલ્પિક)")}
          placeholderTextColor={colors.muted}
          style={[
            styles.input,
            {
              backgroundColor: colors.surface,
              borderColor: colors.border,
              color: colors.onSurface,
            },
          ]}
        />

        <Text style={[styles.label, { color: colors.onSurfaceSecondary, marginTop: Spacing.md }]}>
          {ui("YOUR FEEDBACK *", "તમારો ફીડબેક *")}
        </Text>
        <TextInput
          testID="feedback-message-input"
          value={message}
          onChangeText={(val) => {
            setMessage(val);
            if (formError) setFormError(null);
          }}
          multiline
          maxLength={3000}
          textAlignVertical="top"
          placeholder={ui(
            "Share suggestions, missing court templates, or any issue you faced...",
            "તમારા સૂચનો, જરૂરી કોર્ટ અરજીઓ અથવા કોઈ સમસ્યા હોય તો અહીં લખો..."
          )}
          placeholderTextColor={colors.muted}
          style={[
            styles.textarea,
            {
              backgroundColor: colors.surface,
              borderColor: colors.border,
              color: colors.onSurface,
            },
          ]}
        />
        <Text style={{ alignSelf: "flex-end", color: colors.muted, fontSize: 11, marginTop: 4 }}>
          {message.length} / 3000
        </Text>

        {formError ? (
          <View style={[styles.banner, { backgroundColor: "#EF444418", borderColor: "#EF444450" }]}>
            <Ionicons name="alert-circle-outline" size={16} color="#DC2626" />
            <Text style={{ color: "#DC2626", fontSize: 12.5, flex: 1, marginLeft: 6 }}>{formError}</Text>
          </View>
        ) : null}

        {successMsg ? (
          <View
            testID="feedback-success-banner"
            style={[styles.banner, { backgroundColor: "#10B98118", borderColor: "#10B98150" }]}
          >
            <Ionicons name="checkmark-circle-outline" size={18} color="#059669" />
            <Text style={{ color: "#059669", fontSize: 12.5, flex: 1, marginLeft: 6, lineHeight: 18 }}>
              {successMsg}
            </Text>
          </View>
        ) : null}

        <Pressable
          testID="feedback-submit-btn"
          onPress={handleSubmit}
          disabled={submitting}
          style={[
            styles.submitBtn,
            { backgroundColor: colors.brandPrimary, opacity: submitting ? 0.7 : 1 },
          ]}
        >
          {submitting ? (
            <ActivityIndicator size="small" color={colors.onBrandPrimary} />
          ) : (
            <>
              <Ionicons name="send" size={16} color={colors.onBrandPrimary} />
              <Text style={{ color: colors.onBrandPrimary, fontWeight: "700", fontSize: 14, marginLeft: 8 }}>
                {ui("Submit Feedback", "ફીડબેક મોકલો")}
              </Text>
            </>
          )}
        </Pressable>
      </View>

      {/* Previous user feedback & admin replies */}
      <Text style={[styles.sectionHeading, { color: colors.onSurfaceSecondary, marginTop: Spacing.xl }]}>
        {ui("MY SUBMITTED FEEDBACK", "મારા મોકલેલા ફીડબેક")}
      </Text>

      {loadingList ? (
        <View style={{ paddingVertical: Spacing.xl, alignItems: "center" }}>
          <ActivityIndicator color={colors.brandPrimary} />
        </View>
      ) : feedbacks.length === 0 ? (
        <View
          style={[
            styles.emptyCard,
            { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
          ]}
        >
          <Ionicons name="chatbox-outline" size={28} color={colors.muted} />
          <Text style={{ color: colors.muted, fontSize: 13, marginTop: Spacing.xs, textAlign: "center" }}>
            {ui(
              "You haven't submitted any feedback yet.",
              "તમે હજુ સુધી કોઈ ફીડબેક મોકલ્યો નથી."
            )}
          </Text>
        </View>
      ) : (
        <View style={{ gap: Spacing.sm }}>
          {feedbacks.map((item) => {
            const isReplied = item.status === "replied" || Boolean(item.admin_reply);
            return (
              <View
                key={item.id}
                testID={`feedback-item-${item.id}`}
                style={[
                  styles.itemCard,
                  { backgroundColor: colors.surfaceSecondary, borderColor: colors.border },
                ]}
              >
                <View style={styles.itemTop}>
                  <View style={[styles.catBadge, { backgroundColor: colors.surface, borderColor: colors.border }]}>
                    <Text style={{ color: colors.onSurfaceSecondary, fontSize: 11, fontWeight: "600" }}>
                      {categoryLabel(item.category)}
                    </Text>
                  </View>
                  <View
                    style={[
                      styles.statusBadge,
                      {
                        backgroundColor: isReplied ? "#10B98120" : "#F59E0B20",
                      },
                    ]}
                  >
                    <Text
                      style={{
                        color: isReplied ? "#059669" : "#D97706",
                        fontSize: 11,
                        fontWeight: "700",
                      }}
                    >
                      {isReplied
                        ? ui("Replied", "જવાબ મળ્યો")
                        : ui("Pending Review", "સમીક્ષા હેઠળ")}
                    </Text>
                  </View>
                </View>

                {item.subject ? (
                  <Text style={{ color: colors.onSurface, fontWeight: "700", fontSize: 14, marginTop: 8 }}>
                    {item.subject}
                  </Text>
                ) : null}

                <Text style={{ color: colors.onSurface, fontSize: 13.5, lineHeight: 20, marginTop: 6 }}>
                  {item.message}
                </Text>

                <Text style={{ color: colors.muted, fontSize: 11, marginTop: 6 }}>
                  {ui("Sent:", "મોકલ્યા તારીખ:")} {formatFbDate(item.created_at)}
                </Text>

                {item.admin_reply ? (
                  <View
                    testID={`feedback-reply-${item.id}`}
                    style={[
                      styles.replyBox,
                      { backgroundColor: "#10B98112", borderColor: "#10B98140" },
                    ]}
                  >
                    <View style={{ flexDirection: "row", alignItems: "center", gap: 6, marginBottom: 4 }}>
                      <Ionicons name="shield-checkmark" size={14} color="#059669" />
                      <Text style={{ color: "#059669", fontSize: 12, fontWeight: "700" }}>
                        {ui("Reply from NyaySetu Pro Team", "NyaySetu Pro ટીમનો જવાબ")}
                      </Text>
                    </View>
                    <Text style={{ color: colors.onSurface, fontSize: 13.5, lineHeight: 20 }}>
                      {item.admin_reply}
                    </Text>
                    {item.replied_at ? (
                      <Text style={{ color: colors.muted, fontSize: 11, marginTop: 4 }}>
                        {formatFbDate(item.replied_at)}
                      </Text>
                    ) : null}
                  </View>
                ) : null}
              </View>
            );
          })}
        </View>
      )}
    </>
  );

  if (isDesktop) {
    return (
      <DesktopPage
        sidebarOffset={false}
        onBack={() => safeBack("/(tabs)/profile")}
        title={ui("Feedback & Suggestions", "ફીડબેક અને સૂચનો")}
        subtitle={ui(
          "Share feedback directly with the NyaySetu Pro admin team",
          "તમારા સૂચનો સીધા NyaySetu Pro એડમિન ટીમને મોકલો"
        )}
      >
        <View style={{ maxWidth: 680 }}>{innerContent}</View>
      </DesktopPage>
    );
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.surface }} edges={["top", "bottom"]}>
      <View style={[styles.header, { borderBottomColor: colors.border }]}>
        <Pressable onPress={() => safeBack("/(tabs)/profile")} hitSlop={8} testID="feedback-back-btn">
          <Ionicons name="arrow-back" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={[styles.h1, { color: colors.onSurface }]}>
          {ui("Feedback & Suggestions", "ફીડબેક અને સૂચનો")}
        </Text>
        <View style={{ width: 24 }} />
      </View>

      <ScrollView contentContainerStyle={styles.container}>
        {innerContent}
        <View style={{ height: Spacing.xxl }} />
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
  },
  h1: { fontSize: 18, fontWeight: "700" },
  container: { padding: Spacing.lg },
  noticeCard: {
    flexDirection: "row",
    alignItems: "flex-start",
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
    marginBottom: Spacing.md,
  },
  formCard: {
    padding: Spacing.lg,
    borderRadius: Radius.lg,
    borderWidth: 1,
  },
  label: {
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.8,
    marginBottom: 6,
  },
  catRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  catChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: Radius.full,
    borderWidth: 1,
  },
  input: {
    borderWidth: 1,
    borderRadius: Radius.md,
    paddingHorizontal: Spacing.md,
    paddingVertical: 10,
    fontSize: 14,
  },
  textarea: {
    borderWidth: 1,
    borderRadius: Radius.md,
    paddingHorizontal: Spacing.md,
    paddingVertical: 12,
    fontSize: 14,
    minHeight: 120,
  },
  banner: {
    flexDirection: "row",
    alignItems: "center",
    padding: Spacing.sm,
    borderRadius: Radius.md,
    borderWidth: 1,
    marginTop: Spacing.md,
  },
  submitBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 14,
    borderRadius: Radius.md,
    marginTop: Spacing.md,
  },
  sectionHeading: {
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1,
    marginBottom: Spacing.sm,
  },
  emptyCard: {
    alignItems: "center",
    justifyContent: "center",
    padding: Spacing.xl,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  itemCard: {
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
  itemTop: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  catBadge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: Radius.sm,
    borderWidth: 1,
  },
  statusBadge: {
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: Radius.full,
  },
  replyBox: {
    marginTop: Spacing.sm,
    padding: Spacing.md,
    borderRadius: Radius.md,
    borderWidth: 1,
  },
});
