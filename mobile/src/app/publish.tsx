import { LocationPickerMap } from "@/components/map/location-picker-map";
import { colors, Fonts } from "@/constants/theme";
import { ApiError, describeError } from "@/lib/api";
import { CATEGORY_LABELS, formatRupiah } from "@/lib/format";
import { type LatLng } from "@/lib/map";
import { usePublishQuest } from "@/lib/queries";
import { useCurrentLocation } from "@/lib/use-location";
import type { QuestCategory } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useMemo, useState, type ReactNode } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

/**
 * Publish a quest, with the location chosen on a map.
 *
 * The form mirrors `QuestCreateSerializer` exactly — the same minimum title and
 * description lengths, the same payment and level bounds, the same one-hour lead
 * time and fourteen-day window — so the first refusal the user sees is the one
 * next to the field they got wrong. The server remains the authority: its
 * per-field errors are rendered through `ApiError.fieldError` when the two
 * disagree.
 *
 * Times are collected as "starts in N hours" and "runs for N hours" rather than
 * as dates, because there is no date picker in this app and a text field for an
 * ISO timestamp is a form nobody can fill. The two numbers become `start_by` and
 * `expires_at` at submit.
 *
 * Coordinates come only from the picker: the form never guesses a point, and the
 * submit button stays disabled until the picker has one. A quest pinned at the
 * null island is worse than a quest the user has to place.
 */

/** Mirrors `MIN_TITLE_LENGTH` / `MAX_TITLE_LENGTH` in the create serializer. */
const MIN_TITLE = 5;
const MAX_TITLE = 100;
const MIN_DESCRIPTION = 20;
const MAX_DESCRIPTION = 2000;
/** Mirrors `MIN_PAYMENT_AMOUNT` / `MAX_PAYMENT_AMOUNT`. */
const MIN_PAYMENT = 10_000;
const MAX_PAYMENT = 5_000_000;
const MIN_LEVEL = 1;
const MAX_LEVEL = 50;
/** `MIN_LEAD_TIME`, and the `MAX_WINDOW` cap, in hours. */
const MIN_LEAD_HOURS = 1;
const MAX_WINDOW_HOURS = 14 * 24;

const CATEGORIES = Object.keys(CATEGORY_LABELS) as QuestCategory[];

export default function PublishScreen() {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<QuestCategory>("deliver_or_collect");
  const [payment, setPayment] = useState("");
  const [minimumLevel, setMinimumLevel] = useState("1");
  const [startInHours, setStartInHours] = useState("2");
  const [windowHours, setWindowHours] = useState("24");
  const [point, setPoint] = useState<LatLng | null>(null);

  const { location, locating, locate } = useCurrentLocation();
  const publish = usePublishQuest();

  const paymentAmount = Number(payment.replace(/\D/g, "")) || 0;
  const level = Number(minimumLevel.replace(/\D/g, "")) || MIN_LEVEL;
  const leadHours = Number(startInHours.replace(/\D/g, "")) || 0;
  const runHours = Number(windowHours.replace(/\D/g, "")) || 0;

  const problems = useMemo(() => {
    const found: Record<string, string> = {};
    if (title.trim().length < MIN_TITLE) {
      found.title = `At least ${MIN_TITLE} characters.`;
    } else if (title.trim().length > MAX_TITLE) {
      found.title = `At most ${MAX_TITLE} characters.`;
    }
    if (description.trim().length < MIN_DESCRIPTION) {
      found.description = `At least ${MIN_DESCRIPTION} characters.`;
    } else if (description.trim().length > MAX_DESCRIPTION) {
      found.description = `At most ${MAX_DESCRIPTION} characters.`;
    }
    if (paymentAmount < MIN_PAYMENT || paymentAmount > MAX_PAYMENT) {
      found.payment = `${formatRupiah(MIN_PAYMENT)} – ${formatRupiah(MAX_PAYMENT)}.`;
    }
    if (level < MIN_LEVEL || level > MAX_LEVEL) {
      found.minimumLevel = `${MIN_LEVEL} – ${MAX_LEVEL}.`;
    }
    if (leadHours < MIN_LEAD_HOURS) {
      found.startInHours = `At least ${MIN_LEAD_HOURS} hour from now.`;
    }
    if (runHours < MIN_LEAD_HOURS || runHours > MAX_WINDOW_HOURS) {
      found.windowHours = `Between ${MIN_LEAD_HOURS} and ${MAX_WINDOW_HOURS} hours.`;
    }
    if (!point) {
      found.location = "Choose the quest location on the map.";
    }
    return found;
  }, [title, description, paymentAmount, level, leadHours, runHours, point]);

  const valid = Object.keys(problems).length === 0;

  // A server refusal is per field, and DRF nests it under `location` for the
  // coordinate pair — so the two paths are looked up separately.
  const serverError = publish.error instanceof ApiError ? publish.error : null;
  const fieldError = (path: string) => serverError?.fieldError(path);

  const submit = () => {
    if (!valid || !point || publish.isPending) {
      return;
    }
    const now = Date.now();
    publish.mutate(
      {
        title: title.trim(),
        description: description.trim(),
        category,
        location: point,
        paymentAmount,
        minimumLevel: level,
        startBy: new Date(now + leadHours * 3_600_000).toISOString(),
        expiresAt: new Date(now + (leadHours + runHours) * 3_600_000).toISOString(),
      },
      {
        onSuccess: (quest) => {
          // Straight to the quest that was just published: it is the one thing
          // the user now wants to look at, and the sheet is where it lives.
          router.replace(`/quest/${quest.id}`);
        },
      },
    );
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View style={styles.header}>
          <Pressable
            style={styles.backButton}
            onPress={() => (router.canGoBack() ? router.back() : router.replace("/explore"))}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="Close"
          >
            <Ionicons name="close" size={22} color={colors.textPrimary} />
          </Pressable>
          <Text style={styles.headerTitle}>Publish a quest</Text>
        </View>

        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <Field label="Title" error={problems.title ?? fieldError("title")}>
            <TextInput
              style={styles.input}
              value={title}
              onChangeText={setTitle}
              placeholder="What do you need done?"
              placeholderTextColor="rgba(30,30,30,0.4)"
              maxLength={MAX_TITLE}
            />
          </Field>

          <Field
            label="Description"
            error={problems.description ?? fieldError("description")}
          >
            <TextInput
              style={[styles.input, styles.multiline]}
              value={description}
              onChangeText={setDescription}
              placeholder="Details an Adventurer needs: what, where, and any constraints."
              placeholderTextColor="rgba(30,30,30,0.4)"
              multiline
              maxLength={MAX_DESCRIPTION}
            />
          </Field>

          <Field label="Category">
            <View style={styles.chips}>
              {CATEGORIES.map((code) => (
                <Pressable
                  key={code}
                  onPress={() => setCategory(code)}
                  style={[styles.chip, category === code && styles.chipActive]}
                >
                  <Text
                    style={[
                      styles.chipText,
                      category === code && styles.chipTextActive,
                    ]}
                  >
                    {CATEGORY_LABELS[code]}
                  </Text>
                </Pressable>
              ))}
            </View>
          </Field>

          <Field
            label="Quest location"
            error={problems.location ?? fieldError("location") ?? fieldError("location.latitude")}
          >
            <LocationPickerMap
              value={point}
              onChange={setPoint}
              userLocation={location}
              locating={locating}
              onLocate={locate}
            />
          </Field>

          <View style={styles.row}>
            <Field
              label="Payout (IDR)"
              error={problems.payment ?? fieldError("payment_amount")}
              style={styles.half}
            >
              <TextInput
                style={styles.input}
                value={payment}
                onChangeText={(text) => setPayment(text.replace(/\D/g, "").slice(0, 7))}
                placeholder="50000"
                placeholderTextColor="rgba(30,30,30,0.4)"
                keyboardType="numeric"
              />
            </Field>

            <Field
              label="Minimum level"
              error={problems.minimumLevel ?? fieldError("minimum_level")}
              style={styles.half}
            >
              <TextInput
                style={styles.input}
                value={minimumLevel}
                onChangeText={(text) =>
                  setMinimumLevel(text.replace(/\D/g, "").slice(0, 2))
                }
                placeholder="1"
                placeholderTextColor="rgba(30,30,30,0.4)"
                keyboardType="numeric"
              />
            </Field>
          </View>

          <View style={styles.row}>
            <Field
              label="Starts in (hours)"
              error={problems.startInHours ?? fieldError("start_by")}
              style={styles.half}
            >
              <TextInput
                style={styles.input}
                value={startInHours}
                onChangeText={(text) =>
                  setStartInHours(text.replace(/\D/g, "").slice(0, 3))
                }
                keyboardType="numeric"
              />
            </Field>

            <Field
              label="Runs for (hours)"
              error={problems.windowHours ?? fieldError("expires_at")}
              style={styles.half}
            >
              <TextInput
                style={styles.input}
                value={windowHours}
                onChangeText={(text) =>
                  setWindowHours(text.replace(/\D/g, "").slice(0, 3))
                }
                keyboardType="numeric"
              />
            </Field>
          </View>

          {publish.error ? (
            <Text style={styles.formError}>{describeError(publish.error)}</Text>
          ) : null}

          <Text style={styles.escrowNote}>
            Publishing holds {paymentAmount > 0 ? formatRupiah(paymentAmount) : "the payout"} from
            your available balance until the quest is paid out or expires.
          </Text>

          <Pressable
            style={[styles.submit, !valid && styles.submitDisabled]}
            onPress={submit}
            disabled={!valid || publish.isPending}
            accessibilityRole="button"
          >
            {publish.isPending ? (
              <ActivityIndicator color="#ffffff" />
            ) : (
              <Text style={styles.submitText}>Publish quest</Text>
            )}
          </Pressable>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function Field({
  label,
  error,
  style,
  children,
}: {
  label: string;
  error?: string;
  style?: StyleProp<ViewStyle>;
  children: ReactNode;
}) {
  return (
    <View style={[styles.field, style]}>
      <Text style={styles.fieldLabel}>{label}</Text>
      {children}
      {error ? <Text style={styles.fieldError}>{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  flex: { flex: 1 },
  header: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 20,
    paddingVertical: 12,
  },
  backButton: {
    width: 32,
    height: 32,
    alignItems: "center",
    justifyContent: "center",
  },
  headerTitle: {
    fontSize: 17,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  content: { paddingHorizontal: 20, paddingBottom: 32, gap: 16 },
  field: { gap: 6 },
  fieldLabel: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  fieldError: {
    fontSize: 11,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  input: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 14,
    color: colors.textPrimary,
    backgroundColor: colors.surface,
    fontFamily: Fonts?.sans,
  },
  multiline: { minHeight: 96, textAlignVertical: "top" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  chipActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  chipText: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  chipTextActive: { color: "#ffffff" },
  row: { flexDirection: "row", gap: 12 },
  half: { flex: 1 },
  formError: {
    fontSize: 12,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  escrowNote: {
    fontSize: 11,
    lineHeight: 16,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  submit: {
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 15,
    borderRadius: 999,
    backgroundColor: colors.primary,
  },
  submitDisabled: { backgroundColor: "#c7d7f2" },
  submitText: {
    color: "#ffffff",
    fontSize: 15,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
});
