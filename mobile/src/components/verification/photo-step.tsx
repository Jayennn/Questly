import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
import type { KtpScanState } from "@/lib/ktpScan";
import { Ionicons } from "@expo/vector-icons";
import { useEffect, useState } from "react";
import { Animated, Easing, ScrollView, View } from "react-native";

import { CardFrame } from "./intro-view";
import { descriptionClass, flexClass, headingClass, introClass } from "./styles";

/**
 * Step one: photograph the physical card.
 *
 * The frame spans the screen's horizontal margin at the ID-1 card ratio, so the
 * photograph fills it instead of floating in grey. Under it, in reading order:
 * what the scan found (or why it could not), then the three quality checks — the
 * place a person looks right after seeing their photo.
 */
export function PhotoStep({
  uri,
  scan,
  onCapture,
}: {
  uri?: string;
  scan: KtpScanState;
  onCapture: () => void;
}) {
  return (
    <ScrollView
      className={flexClass}
      contentContainerClassName={LAYOUT.scrollContent}
      showsVerticalScrollIndicator={false}
    >
      <VStack className={introClass}>
        <Heading size="xl" bold className={`${headingClass} tracking-tight`}>
          Foto e-KTP Fisik
        </Heading>
        <Text size="sm" className={descriptionClass}>
          Kami membaca NIK dan nama dari kartu untuk mengisi data otomatis. Foto
          disimpan terenkripsi dan hanya dilihat petugas verifikasi.
        </Text>
      </VStack>

      <CardFrame
        uri={uri}
        scanning={scan.kind === "scanning"}
        onPress={onCapture}
      />

      <ScanStatusCard scan={scan} />

      <PhotoGuideCard />
    </ScrollView>
  );
}

/** The result of the RapidOCR read, one card per state. */
export function ScanStatusCard({ scan }: { scan: KtpScanState }) {
  switch (scan.kind) {
    case "idle":
      return null;
    case "scanning":
      return (
        <VStack className="gap-3 rounded-2xl border border-primary/20 bg-accent p-4">
          <HStack className="items-center gap-3">
            <Box className="h-9 w-9 items-center justify-center rounded-full bg-background">
              <Ionicons name="scan-outline" size={18} color={colors.primary} />
            </Box>
            <VStack className="flex-1 gap-0.5">
              <Text size="sm" bold className="text-foreground">
                Membaca data e-KTP...
              </Text>
              <Text size="xs" className="text-muted-foreground">
                Biasanya hanya beberapa detik.
              </Text>
            </VStack>
          </HStack>
          <ScanBar />
        </VStack>
      );
    case "read":
      return (
        <VStack className="gap-3 rounded-2xl border border-success/30 bg-success/10 p-4">
          <HStack className="items-center gap-2">
            <Ionicons name="checkmark-circle" size={18} color={colors.success} />
            <Text size="sm" bold className="flex-1 text-foreground">
              Data berhasil terbaca
            </Text>
          </HStack>
          <VStack className="gap-2 rounded-xl bg-background px-3.5 py-3">
            <ReadRow label="NIK" value={scan.nik ?? "—"} mono />
            <Box className="h-px bg-border" />
            <ReadRow label="Nama" value={scan.fullName ?? "Belum terbaca"} />
          </VStack>
          {scan.notes.map((note) => (
            <HStack key={note} className="items-start gap-2">
              <Ionicons name="alert-circle" size={15} color={colors.warning} />
              <Text size="xs" className="flex-1 text-muted-foreground">
                {note}
              </Text>
            </HStack>
          ))}
          <Text size="xs" className="text-muted-foreground">
            Periksa kembali di langkah berikutnya — semua data masih bisa diubah.
          </Text>
        </VStack>
      );
    case "unreadable":
      return (
        <VStack className="gap-2.5 rounded-2xl border border-warning/30 bg-warning/10 p-4">
          <HStack className="items-center gap-2">
            <Ionicons name="warning" size={18} color={colors.warning} />
            <Text size="sm" bold className="flex-1 text-foreground">
              e-KTP belum terbaca jelas
            </Text>
          </HStack>
          {scan.reasons.map((reason) => (
            <Text key={reason} size="sm" className="text-muted-foreground">
              • {reason}
            </Text>
          ))}
          <Text size="xs" className="text-muted-foreground">
            Ambil ulang foto di tempat terang tanpa lampu kilat. Kamu juga bisa
            lanjut dan mengisi data secara manual.
          </Text>
        </VStack>
      );
    case "failed":
      return (
        <HStack className="items-start gap-3 rounded-2xl border border-border bg-secondary p-4">
          <Ionicons name="create-outline" size={18} color={colors.textSecondary} />
          <Text size="sm" className="flex-1 text-muted-foreground">
            Data tidak bisa dibaca otomatis saat ini. Lanjutkan dan isi data
            sesuai e-KTP secara manual.
          </Text>
        </HStack>
      );
  }
}

function ReadRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <HStack className="items-center justify-between gap-3">
      <Text size="xs" className="text-muted-foreground">
        {label}
      </Text>
      <Text
        size="sm"
        bold
        numberOfLines={1}
        className={`shrink text-right text-foreground ${mono ? "tracking-wider" : ""}`}
      >
        {value}
      </Text>
    </HStack>
  );
}

/**
 * An indeterminate progress bar: a short segment sliding across a track.
 *
 * The animated value lives in state (created once) rather than a ref, so render
 * never reads a mutable ref; the loop is the effect's external system.
 */
function ScanBar() {
  const [progress] = useState(() => new Animated.Value(0));
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const loop = Animated.loop(
      Animated.timing(progress, {
        toValue: 1,
        duration: 1200,
        easing: Easing.inOut(Easing.quad),
        useNativeDriver: true,
      }),
    );
    loop.start();
    return () => loop.stop();
  }, [progress]);

  const segment = Math.max(width * 0.35, 1);
  const translateX = progress.interpolate({
    inputRange: [0, 1],
    outputRange: [-segment, width],
  });

  return (
    <View
      className="h-1.5 w-full overflow-hidden rounded-full bg-primary/15"
      onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
    >
      <Animated.View
        className="h-full rounded-full bg-primary"
        style={{ width: segment, transform: [{ translateX }] }}
      />
    </View>
  );
}

const GUIDE = [
  ["sunny-outline", "Tidak silau", "Hindari pantulan lampu atau sinar matahari."],
  ["scan-outline", "Semua sudut terlihat", "Keempat sudut kartu masuk ke dalam bingkai."],
  ["card-outline", "e-KTP asli", "Bukan fotokopi, foto layar, atau hasil scan."],
] as const;

/** The three checks that decide whether a reviewer can read the photo. */
export function PhotoGuideCard() {
  return (
    <VStack className="gap-3 rounded-2xl border border-border bg-background p-4">
      <Text size="sm" bold className="text-foreground">
        Panduan foto
      </Text>
      {GUIDE.map(([icon, title, body]) => (
        <HStack key={title} className="items-start gap-3">
          <Box className="h-8 w-8 items-center justify-center rounded-full bg-accent">
            <Ionicons name={icon} size={16} color={colors.primary} />
          </Box>
          <VStack className="flex-1 gap-0.5">
            <Text size="sm" className="font-medium text-foreground">
              {title}
            </Text>
            <Text size="xs" className="text-muted-foreground">
              {body}
            </Text>
          </VStack>
        </HStack>
      ))}
    </VStack>
  );
}
