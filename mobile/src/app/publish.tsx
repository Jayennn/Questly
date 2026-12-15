import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { SubmitError } from "@/components/feedback";
import { AppHeader, Screen, SurfaceCard } from "@/components/layout";
import { LocationPickerMap } from "@/components/map/location-picker-map";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { ApiError, describeError } from "@/lib/api";
import {
  CATEGORY_SHORT_LABELS,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { type LatLng } from "@/lib/map";
import { usePublishQuest, useWallet } from "@/lib/queries";
import type { QuestCategory } from "@/lib/types";
import { useCurrentLocation } from "@/lib/use-location";

/** Mirrors `MIN_TITLE_LENGTH` / `MAX_TITLE_LENGTH` in the create serializer. */
const MIN_TITLE = 5;
const MAX_TITLE = 100;
const MAX_DESCRIPTION = 2000;
/** Mirrors `MIN_PAYMENT_AMOUNT` / `MAX_PAYMENT_AMOUNT`. */
const MIN_PAYMENT = 10_000;
const MAX_PAYMENT = 5_000_000;
const DEFAULT_MIN_LEVEL = 1;
/** `MIN_LEAD_TIME`, and the `MAX_WINDOW` cap, in hours. */
const MIN_LEAD_HOURS = 1;
const MAX_WINDOW_HOURS = 14 * 24;

const CATEGORIES = Object.keys(CATEGORY_SHORT_LABELS) as QuestCategory[];

const CATEGORY_ICONS: Record<QuestCategory, keyof typeof Ionicons.glyphMap> = {
  deliver_or_collect: "bicycle-outline",
  buy_on_behalf: "bag-handle-outline",
  light_physical_assistance: "barbell-outline",
  queue_or_wait: "hourglass-outline",
  tutoring: "book-outline",
  cleaning: "sparkles-outline",
  light_technical_assistance: "construct-outline",
};

const PAYOUT_PRESETS = [25_000, 50_000, 100_000, 150_000] as const;

const START_PRESETS = [
  { label: "1 Jam Lagi", hours: 1 },
  { label: "2 Jam Lagi", hours: 2 },
  { label: "6 Jam Lagi", hours: 6 },
] as const;

const DURATION_PRESETS = [
  { label: "6 Jam", hours: 6 },
  { label: "12 Jam", hours: 12 },
  { label: "24 Jam", hours: 24 },
  { label: "3 Hari", hours: 72 },
] as const;

type TouchedField =
  | "title"
  | "description"
  | "payment"
  | "startInHours"
  | "windowHours"
  | "location";

function formatThousands(digits: string): string {
  const clean = digits.replace(/\D/g, "");
  if (!clean) {
    return "";
  }
  return Number(clean).toLocaleString("id-ID");
}

export default function PublishScreen() {
  const insets = useSafeAreaInsets();
  const [openedAt] = useState(() => Date.now());
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<QuestCategory>("deliver_or_collect");
  const [paymentDigits, setPaymentDigits] = useState("");
  const [startInHours, setStartInHours] = useState("1");
  const [windowHours, setWindowHours] = useState("24");
  const [point, setPoint] = useState<LatLng | null>(null);
  const [touched, setTouched] = useState<Partial<Record<TouchedField, boolean>>>(
    {},
  );
  const [submitted, setSubmitted] = useState(false);

  const { location, locating, notice, locate, dismissNotice } =
    useCurrentLocation();
  const wallet = useWallet();
  const publish = usePublishQuest();

  const paymentAmount = Number(paymentDigits) || 0;
  const leadHours = Number(startInHours.replace(/\D/g, "")) || 0;
  const runHours = Number(windowHours.replace(/\D/g, "")) || 0;
  const availableBalance = wallet.data
    ? Number(wallet.data.available_balance)
    : null;
  const insufficientBalance =
    availableBalance !== null &&
    paymentAmount >= MIN_PAYMENT &&
    paymentAmount > availableBalance;

  const markTouched = (field: TouchedField) => {
    setTouched((prev) => (prev[field] ? prev : { ...prev, [field]: true }));
  };

  const problems = useMemo(() => {
    const found: Partial<Record<TouchedField, string>> = {};
    if (title.trim().length < MIN_TITLE) {
      found.title = `Minimal ${MIN_TITLE} karakter.`;
    } else if (title.trim().length > MAX_TITLE) {
      found.title = `Maksimal ${MAX_TITLE} karakter.`;
    }
    if (description.trim().length > MAX_DESCRIPTION) {
      found.description = `Maksimal ${MAX_DESCRIPTION} karakter.`;
    }
    if (paymentAmount < MIN_PAYMENT || paymentAmount > MAX_PAYMENT) {
      found.payment = `Nominal antara ${formatRupiah(MIN_PAYMENT)} – ${formatRupiah(MAX_PAYMENT)}.`;
    }
    if (leadHours < MIN_LEAD_HOURS) {
      found.startInHours = `Minimal ${MIN_LEAD_HOURS} jam dari sekarang.`;
    }
    if (runHours < MIN_LEAD_HOURS || runHours > MAX_WINDOW_HOURS) {
      found.windowHours = `Antara ${MIN_LEAD_HOURS} hingga ${MAX_WINDOW_HOURS} jam.`;
    }
    if (!point) {
      found.location = "Pilih lokasi quest pada peta.";
    }
    return found;
  }, [title, description, paymentAmount, leadHours, runHours, point]);

  const valid = Object.keys(problems).length === 0 && !insufficientBalance;

  // Smart validation: never show red borders/errors on a pristine field until
  // blurred (`touched`) or after a submit attempt (`submitted`).
  const visibleError = (field: TouchedField) =>
    touched[field] || submitted ? problems[field] : undefined;

  const serverError = publish.error instanceof ApiError ? publish.error : null;
  const fieldError = (path: string) => serverError?.fieldError(path);
  const locationError =
    visibleError("location") ??
    fieldError("location") ??
    fieldError("location.latitude");

  const schedulePreview = useMemo(() => {
    if (leadHours < MIN_LEAD_HOURS || runHours < MIN_LEAD_HOURS) {
      return null;
    }
    const startIso = new Date(openedAt + leadHours * 3_600_000).toISOString();
    const endIso = new Date(
      openedAt + (leadHours + runHours) * 3_600_000,
    ).toISOString();
    return {
      start: formatSchedule(startIso),
      end: formatSchedule(endIso),
    };
  }, [leadHours, openedAt, runHours]);

  const submit = () => {
    setSubmitted(true);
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
        minimumLevel: DEFAULT_MIN_LEVEL,
        startBy: new Date(now + leadHours * 3_600_000).toISOString(),
        expiresAt: new Date(
          now + (leadHours + runHours) * 3_600_000,
        ).toISOString(),
      },
      {
        onSuccess: (quest) => {
          router.replace(`/quest/${quest.id}`);
        },
      },
    );
  };

  const footer = (
    <VStack
      className="gap-3 border-t border-border bg-background px-5 pt-3"
      style={{ paddingBottom: Math.max(insets.bottom, 16) }}
    >
      <HStack className="items-center justify-between gap-3">
        <VStack className="gap-0.5">
          <Text size="xs" className="text-muted-foreground">
            Ditahan di escrow
          </Text>
          <Text size="lg" bold className="tracking-tight text-primary">
            {paymentAmount > 0 ? formatRupiah(paymentAmount) : "—"}
          </Text>
        </VStack>

        <Box className="flex-1 max-w-56">
          <Button
            variant={valid ? "primary" : "secondary"}
            text={publish.isPending ? undefined : "Terbitkan Quest"}
            icon={
              publish.isPending ? (
                <ActivityIndicator color={colors.background} />
              ) : undefined
            }
            onPress={submit}
            disabled={publish.isPending}
            accessibilityRole="button"
          />
        </Box>
      </HStack>
    </VStack>
  );

  return (
    <Screen
      edges={["top"]}
      keyboardAvoiding
      header={
        <AppHeader
          align="left"
          title="Buat Quest"
          onBack={() =>
            router.canGoBack() ? router.back() : router.replace("/explore")
          }
          backIcon="close"
          backLabel="Tutup"
        />
      }
      footer={footer}
      scrollViewProps={{ keyboardDismissMode: "on-drag" }}
    >
      {/* Detail Quest */}
      <SurfaceCard className="gap-4">
        <Input
          label="Judul Quest"
          value={title}
          onChangeText={setTitle}
          onBlur={() => markTouched("title")}
          placeholder="Contoh: Bantu angkut galon ke lantai 2"
          maxLength={MAX_TITLE}
          helperText="Minimal 5 karakter agar mudah dipahami."
          error={visibleError("title") ?? fieldError("title")}
        />

        <Input
          label="Deskripsi (opsional)"
          value={description}
          onChangeText={setDescription}
          onBlur={() => markTouched("description")}
          placeholder="Tambahkan detail tugas, barang, atau instruksi khusus."
          multiline
          maxLength={MAX_DESCRIPTION}
          helperText={
            description.length > 0
              ? `${description.trim().length}/${MAX_DESCRIPTION} karakter`
              : "Opsional — bantu adventurer memahami detail tugas."
          }
          error={visibleError("description") ?? fieldError("description")}
          inputContainerStyle={{
            height: 108,
            alignItems: "flex-start",
            paddingVertical: 12,
          }}
          style={{ height: "100%", textAlignVertical: "top" }}
        />

        <VStack className="gap-2.5">
          <Text size="sm" bold className="text-foreground">
            Kategori
          </Text>
          <HStack className="flex-wrap gap-2">
            {CATEGORIES.map((code) => {
              const active = category === code;
              return (
                <Pressable
                  key={code}
                  onPress={() => setCategory(code)}
                  className={`flex-row items-center gap-1.5 rounded-full border px-3.5 py-2 active:opacity-80 ${
                    active
                      ? "border-primary bg-primary"
                      : "border-border bg-background"
                  }`}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                >
                  <Ionicons
                    name={CATEGORY_ICONS[code]}
                    size={14}
                    color={active ? colors.background : colors.primary}
                  />
                  <Text
                    size="xs"
                    bold
                    className={
                      active ? "text-primary-foreground" : "text-foreground"
                    }
                  >
                    {CATEGORY_SHORT_LABELS[code]}
                  </Text>
                </Pressable>
              );
            })}
          </HStack>
        </VStack>
      </SurfaceCard>

      {/* Lokasi Quest */}
      <SurfaceCard className="gap-3">
        <VStack className="gap-0.5">
          <Text size="sm" bold className="text-foreground">
            Lokasi Quest
          </Text>
          <Text size="xs" className="text-muted-foreground">
            Ketuk peta untuk memilih titik lokasi yang akurat.
          </Text>
        </VStack>
        <LocationPickerMap
          value={point}
          onChange={(next) => {
            setPoint(next);
            markTouched("location");
          }}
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
      </SurfaceCard>

      {/* Bayaran & Saldo */}
      <SurfaceCard className="gap-4">
        <Input
          label="Bayaran"
          value={formatThousands(paymentDigits)}
          onChangeText={(text) =>
            setPaymentDigits(text.replace(/\D/g, "").slice(0, 7))
          }
          onBlur={() => markTouched("payment")}
          placeholder="50.000"
          keyboardType="numeric"
          leftAccessory={
            <Text size="md" bold className="text-primary">
              Rp
            </Text>
          }
          helperText={`Rentang bayaran ${formatRupiah(MIN_PAYMENT)} – ${formatRupiah(MAX_PAYMENT)}.`}
          error={visibleError("payment") ?? fieldError("payment_amount")}
        />

        <HStack className="flex-wrap gap-2">
          {PAYOUT_PRESETS.map((amount) => {
            const active = paymentAmount === amount;
            return (
              <Pressable
                key={amount}
                onPress={() => {
                  setPaymentDigits(String(amount));
                  markTouched("payment");
                }}
                className={`rounded-full border px-3.5 py-1.5 active:opacity-80 ${
                  active
                    ? "border-primary bg-accent"
                    : "border-border bg-secondary"
                }`}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
              >
                <Text
                  size="xs"
                  bold
                  className={active ? "text-primary" : "text-muted-foreground"}
                >
                  {formatRupiah(amount)}
                </Text>
              </Pressable>
            );
          })}
        </HStack>

        <HStack
          className={`items-center justify-between gap-3 rounded-2xl border px-3.5 py-3 ${
            insufficientBalance
              ? "border-destructive/30 bg-destructive/5"
              : "border-border bg-secondary/70"
          }`}
        >
          <HStack className="min-w-0 flex-1 items-center gap-2">
            <Ionicons
              name={
                insufficientBalance
                  ? "alert-circle-outline"
                  : "wallet-outline"
              }
              size={18}
              color={insufficientBalance ? colors.error : colors.primary}
            />
            <VStack className="min-w-0 flex-1">
              <Text size="xs" className="text-muted-foreground">
                Saldo tersedia
              </Text>
              <Text
                size="sm"
                bold
                className={
                  insufficientBalance ? "text-destructive" : "text-foreground"
                }
              >
                {availableBalance !== null
                  ? formatRupiah(availableBalance)
                  : wallet.isPending
                    ? "Memuat saldo…"
                    : "—"}
              </Text>
            </VStack>
          </HStack>

          {insufficientBalance ? (
            <Pressable
              onPress={() => router.push("/top-up")}
              className="rounded-full bg-primary px-3.5 py-1.5 active:opacity-85"
              accessibilityRole="button"
              accessibilityLabel="Isi saldo"
            >
              <Text size="xs" bold className="text-primary-foreground">
                Isi Saldo
              </Text>
            </Pressable>
          ) : null}
        </HStack>
      </SurfaceCard>

      {/* Jadwal Quest */}
      <SurfaceCard className="gap-4">
        <VStack className="gap-2">
          <Text size="sm" bold className="text-foreground">
            Mulai Dalam
          </Text>
          <HStack className="flex-wrap gap-2">
            {START_PRESETS.map((preset) => {
              const active = leadHours === preset.hours;
              return (
                <Pressable
                  key={preset.hours}
                  onPress={() => {
                    setStartInHours(String(preset.hours));
                    markTouched("startInHours");
                  }}
                  className={`rounded-full border px-3.5 py-1.5 active:opacity-80 ${
                    active
                      ? "border-primary bg-primary"
                      : "border-border bg-background"
                  }`}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                >
                  <Text
                    size="xs"
                    bold
                    className={
                      active ? "text-primary-foreground" : "text-muted-foreground"
                    }
                  >
                    {preset.label}
                  </Text>
                </Pressable>
              );
            })}
          </HStack>
        </VStack>

        <VStack className="gap-2">
          <Text size="sm" bold className="text-foreground">
            Durasi Quest
          </Text>
          <HStack className="flex-wrap gap-2">
            {DURATION_PRESETS.map((preset) => {
              const active = runHours === preset.hours;
              return (
                <Pressable
                  key={preset.hours}
                  onPress={() => {
                    setWindowHours(String(preset.hours));
                    markTouched("windowHours");
                  }}
                  className={`rounded-full border px-3.5 py-1.5 active:opacity-80 ${
                    active
                      ? "border-primary bg-primary"
                      : "border-border bg-background"
                  }`}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                >
                  <Text
                    size="xs"
                    bold
                    className={
                      active ? "text-primary-foreground" : "text-muted-foreground"
                    }
                  >
                    {preset.label}
                  </Text>
                </Pressable>
              );
            })}
          </HStack>
        </VStack>

        {/* Compact 2-column custom inputs */}
        <HStack className="items-start gap-3">
          <Box className="flex-1">
            <Input
              label="Mulai (jam)"
              value={startInHours}
              onChangeText={(text) =>
                setStartInHours(text.replace(/\D/g, "").slice(0, 3))
              }
              onBlur={() => markTouched("startInHours")}
              keyboardType="numeric"
              error={visibleError("startInHours") ?? fieldError("start_by")}
            />
          </Box>
          <Box className="flex-1">
            <Input
              label="Durasi (jam)"
              value={windowHours}
              onChangeText={(text) =>
                setWindowHours(text.replace(/\D/g, "").slice(0, 3))
              }
              onBlur={() => markTouched("windowHours")}
              keyboardType="numeric"
              error={visibleError("windowHours") ?? fieldError("expires_at")}
            />
          </Box>
        </HStack>

        {schedulePreview ? (
          <HStack className="items-center gap-2.5 rounded-2xl bg-accent/70 px-3.5 py-2.5">
            <Ionicons name="calendar-outline" size={16} color={colors.primary} />
            <Text size="xs" className="flex-1 leading-relaxed text-accent-foreground">
              Aktif mulai <Text size="xs" bold className="text-primary">{schedulePreview.start}</Text>{" "}
              hingga <Text size="xs" bold className="text-primary">{schedulePreview.end}</Text>
            </Text>
          </HStack>
        ) : null}
      </SurfaceCard>

      {/* Info Escrow */}
      <SurfaceCard variant="accent" className="flex-row items-start gap-3">
        <Ionicons
          name="shield-checkmark-outline"
          size={20}
          color={colors.primary}
        />
        <Text
          size="xs"
          className="flex-1 leading-relaxed text-accent-foreground"
        >
          Dana sebesar{" "}
          {paymentAmount > 0 ? formatRupiah(paymentAmount) : "bayaran quest"}{" "}
          akan ditahan di escrow dan otomatis dilepaskan setelah pekerjaan
          selesai atau dikembalikan jika quest dibatalkan/kedaluwarsa.
        </Text>
      </SurfaceCard>

      {publish.error ? (
        <SubmitError message={describeError(publish.error)} />
      ) : null}
    </Screen>
  );
}
