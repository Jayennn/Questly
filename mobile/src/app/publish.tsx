import { LocationPickerMap } from "@/components/map/location-picker-map";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Heading } from "@/components/ui/heading";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { ApiError, describeError } from "@/lib/api";
import { CATEGORY_LABELS, formatRupiah } from "@/lib/format";
import { type LatLng } from "@/lib/map";
import { usePublishQuest } from "@/lib/queries";
import { useCurrentLocation } from "@/lib/use-location";
import type { QuestCategory } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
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

  const { location, locating, notice, locate, dismissNotice } =
    useCurrentLocation();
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
  const locationError =
    problems.location ?? fieldError("location") ?? fieldError("location.latitude");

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
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        className="flex-1"
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <HStack className="items-center gap-2.5 px-5 py-3">
          <Pressable
            className="h-8 w-8 items-center justify-center"
            onPress={() => (router.canGoBack() ? router.back() : router.replace("/explore"))}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="Close"
          >
            <Ionicons name="close" size={22} color={colors.textPrimary} />
          </Pressable>
          <Heading size="md" className="text-foreground">
            Publish a quest
          </Heading>
        </HStack>

        <ScrollView
          contentContainerClassName="gap-4 px-5 pb-8"
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          showsVerticalScrollIndicator={false}
        >
          <Input
            label="Title"
            value={title}
            onChangeText={setTitle}
            placeholder="What do you need done?"
            maxLength={MAX_TITLE}
            error={problems.title ?? fieldError("title")}
          />

          <Input
            label="Description"
            value={description}
            onChangeText={setDescription}
            placeholder="Details an Adventurer needs: what, where, and any constraints."
            multiline
            maxLength={MAX_DESCRIPTION}
            error={problems.description ?? fieldError("description")}
            // The description is a text area, not a one-line pill: the adapter's
            // pill container is overridden for this single field.
            inputContainerStyle={{ height: 96, borderRadius: 12 }}
            style={{ textAlignVertical: "top" }}
          />

          <VStack className="gap-1.5">
            <Text className="text-sm font-semibold text-foreground">Category</Text>
            <HStack className="flex-wrap gap-2">
              {CATEGORIES.map((code) => (
                <Pressable
                  key={code}
                  onPress={() => setCategory(code)}
                  className={`rounded-full border px-3 py-2 ${
                    category === code
                      ? "border-primary bg-primary"
                      : "border-border bg-secondary"
                  }`}
                >
                  <Text
                    size="xs"
                    bold
                    className={
                      category === code
                        ? "text-primary-foreground"
                        : "text-tertiary-foreground"
                    }
                  >
                    {CATEGORY_LABELS[code]}
                  </Text>
                </Pressable>
              ))}
            </HStack>
          </VStack>

          <VStack className="gap-1.5">
            <Text className="text-sm font-semibold text-foreground">Quest location</Text>
            <LocationPickerMap
              value={point}
              onChange={setPoint}
              userLocation={location}
              locating={locating}
              onLocate={locate}
              locationNotice={notice}
              onDismissNotice={dismissNotice}
            />
            {locationError ? (
              <Text size="xs" className="text-destructive" accessibilityRole="alert">
                {locationError}
              </Text>
            ) : null}
          </VStack>

          <HStack className="gap-3">
            <Box className="flex-1">
              <Input
                label="Payout (IDR)"
                value={payment}
                onChangeText={(text) => setPayment(text.replace(/\D/g, "").slice(0, 7))}
                placeholder="50000"
                keyboardType="numeric"
                error={problems.payment ?? fieldError("payment_amount")}
              />
            </Box>

            <Box className="flex-1">
              <Input
                label="Minimum level"
                value={minimumLevel}
                onChangeText={(text) =>
                  setMinimumLevel(text.replace(/\D/g, "").slice(0, 2))
                }
                placeholder="1"
                keyboardType="numeric"
                error={problems.minimumLevel ?? fieldError("minimum_level")}
              />
            </Box>
          </HStack>

          <HStack className="gap-3">
            <Box className="flex-1">
              <Input
                label="Starts in (hours)"
                value={startInHours}
                onChangeText={(text) =>
                  setStartInHours(text.replace(/\D/g, "").slice(0, 3))
                }
                keyboardType="numeric"
                error={problems.startInHours ?? fieldError("start_by")}
              />
            </Box>

            <Box className="flex-1">
              <Input
                label="Runs for (hours)"
                value={windowHours}
                onChangeText={(text) =>
                  setWindowHours(text.replace(/\D/g, "").slice(0, 3))
                }
                keyboardType="numeric"
                error={problems.windowHours ?? fieldError("expires_at")}
              />
            </Box>
          </HStack>

          {publish.error ? (
            <Text size="xs" className="leading-snug text-destructive">
              {describeError(publish.error)}
            </Text>
          ) : null}

          {!valid ? (
            <Text size="xs" className="text-center leading-snug text-tertiary-foreground">
              Complete the highlighted fields before publishing.
            </Text>
          ) : null}

          <Text size="xs" className="leading-snug text-tertiary-foreground">
            Publishing holds {paymentAmount > 0 ? formatRupiah(paymentAmount) : "the payout"} from
            your available balance until the quest is paid out or expires.
          </Text>

          {/* The adapter's primary variant has no disabled paint of its own, so
              the invalid state drops to the muted variant instead. */}
          <Button
            variant={valid ? "primary" : "secondary"}
            text={publish.isPending ? undefined : "Publish quest"}
            icon={
              publish.isPending ? (
                <ActivityIndicator color={colors.primary} />
              ) : undefined
            }
            onPress={submit}
            disabled={!valid || publish.isPending}
            accessibilityRole="button"
          />
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
