import { SurfaceCard } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
import { Ionicons } from "@expo/vector-icons";
import { ScrollView } from "react-native";

import {
  CORNER_ROTATIONS,
  cardFrameClass,
  cardFrameFilledClass,
  cardPreviewClass,
  cornerBLClass,
  cornerBRClass,
  cornerClass,
  cornerHorizontalClass,
  cornerTLClass,
  cornerTRClass,
  cornerVerticalClass,
  flexClass,
  heroBodyClass,
  heroClass,
  heroHeadingClass,
  heroIconClass,
  heroTextClass,
  privacyBodyClass,
  privacyHeadingClass,
  stepBodyClass,
  stepNumberClass,
  stepNumberTextClass,
  stepRowClass,
  stepTextClass,
  stepTitleClass,
} from "./styles";

/**
 * The intro: what the flow is, in two steps, before anything is photographed.
 *
 * Step zero of the wizard — no counter and no progress segments, because a
 * "Step 0 of 2" bar would be a fourth timeline that says nothing.
 */
export function IntroView({ retentionYears }: { retentionYears?: number }) {
  return (
    <ScrollView
      className={flexClass}
      contentContainerClassName={LAYOUT.scrollContent}
      showsVerticalScrollIndicator={false}
    >
      <VStack className={heroClass}>
        <Box className={heroIconClass}>
          <Ionicons name="shield-checkmark" size={32} color={colors.primary} />
        </Box>
        <VStack className={heroTextClass}>
          <Heading size="2xl" bold className={`${heroHeadingClass} tracking-tight`}>
            Verifikasi identitas kamu
          </Heading>
          <Text size="sm" className={heroBodyClass}>
            Selesaikan verifikasi untuk membuka akses penuh ke semua quest.
            Proses peninjauan umumnya selesai dalam 1–2 hari kerja.
          </Text>
        </VStack>
      </VStack>

      <SurfaceCard>
        {(
          [
            [
              1,
              "Foto e-KTP",
              "Gunakan e-KTP asli. Pastikan keempat sudut terlihat jelas, tidak silau, dan masih berlaku.",
            ],
            [
              2,
              "Lengkapi data diri",
              "Nama lengkap, NIK, dan tanggal lahir persis seperti yang tertera di kartu.",
            ],
          ] as const
        ).map(([number, title, body]) => (
          <Box key={number} className={stepRowClass}>
            <Box className={stepNumberClass}>
              <Text size="sm" className={stepNumberTextClass}>
                {number}
              </Text>
            </Box>
            <VStack className={stepTextClass}>
              <Text size="md" bold className={`${stepTitleClass} tracking-tight`}>
                {title}
              </Text>
              <Text size="sm" className={stepBodyClass}>
                {body}
              </Text>
            </VStack>
          </Box>
        ))}
      </SurfaceCard>

      <SurfaceCard variant="accent">
        <Text size="md" bold className={privacyHeadingClass}>
          Data kamu tetap rahasia
        </Text>
        <Text size="sm" className={privacyBodyClass}>
          {retentionYears === undefined
            ? "Hanya digunakan untuk verifikasi sesuai ketentuan hukum yang berlaku."
            : `Hanya digunakan untuk verifikasi sesuai ketentuan hukum yang berlaku. Dihapus ${retentionYears} tahun setelah keputusan.`}
        </Text>
      </SurfaceCard>
    </ScrollView>
  );
}

/**
 * The card frame of step one, and the photograph once one is staged.
 *
 * A `Pressable` rather than a `Box` because tapping the frame is the same act as
 * the primary button: retake, or take.
 */
export function CardFrame({
  uri,
  scanning = false,
  onPress,
}: {
  uri?: string;
  scanning?: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      className={uri ? cardFrameFilledClass : cardFrameClass}
      onPress={onPress}
      disabled={scanning}
      accessibilityRole="button"
      accessibilityLabel={uri ? "Ganti foto e-KTP" : "Ambil foto e-KTP"}
    >
      {uri ? (
        <>
          <StyledImage
            source={{ uri }}
            className={cardPreviewClass}
            contentFit="cover"
          />
          {scanning ? (
            <Box className="absolute inset-0 bg-primary/10" />
          ) : (
            <HStack className="absolute top-2.5 right-2.5 items-center gap-1.5 rounded-full bg-background/90 px-3 py-1.5">
              <Ionicons name="camera-reverse-outline" size={14} color={colors.primary} />
              <Text size="xs" className="font-semibold text-primary">
                Ganti foto
              </Text>
            </HStack>
          )}
        </>
      ) : (
        <>
          <VStack className="absolute inset-0 items-center justify-center gap-2">
            <Box className="h-12 w-12 items-center justify-center rounded-full bg-background">
              <Ionicons name="camera" size={22} color={colors.primary} />
            </Box>
            <Text size="sm" className="font-medium text-primary">
              Ketuk untuk memotret e-KTP
            </Text>
          </VStack>
          <Corner className={cornerTLClass} />
          <Corner className={cornerTRClass} rotation={CORNER_ROTATIONS.tr} />
          <Corner className={cornerBRClass} rotation={CORNER_ROTATIONS.br} />
          <Corner className={cornerBLClass} rotation={CORNER_ROTATIONS.bl} />
        </>
      )}
    </Pressable>
  );
}

/** One corner bracket of the card frame, drawn with two strokes rather than an icon. */
function Corner({
  className,
  rotation,
}: {
  className: string;
  rotation?: (typeof CORNER_ROTATIONS)[keyof typeof CORNER_ROTATIONS];
}) {
  return (
    <Box className={`${cornerClass} ${className}`} style={rotation}>
      <Box className={cornerHorizontalClass} />
      <Box className={cornerVerticalClass} />
    </Box>
  );
}
