import { SurfaceCard } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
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
            Verify your identity
          </Heading>
          <Text size="sm" className={heroBodyClass}>
            Complete verification to unlock full access to quests. Most checks
            finish in 1-2 business days.
          </Text>
        </VStack>
      </VStack>

      <SurfaceCard>
        {(
          [
            [
              1,
              "Foto e-KTP",
              "Use your original card. All four corners visible, no glare, not expired.",
            ],
            [
              2,
              "Lengkapi data diri",
              "Full name, NIK and birth date exactly as printed on the card.",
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
          Your data stays confidential
        </Text>
        <Text size="sm" className={privacyBodyClass}>
          {retentionYears === undefined
            ? "Used only for verification, in accordance with legal regulations."
            : `Used only for verification, in accordance with legal regulations. Deleted ${retentionYears} years after a decision.`}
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
  onPress,
}: {
  uri?: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      className={cardFrameClass}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel="Take an e-KTP photo"
    >
      {uri ? (
        <StyledImage
          source={{ uri }}
          className={cardPreviewClass}
          contentFit="cover"
        />
      ) : null}
      <Corner className={cornerTLClass} />
      <Corner className={cornerTRClass} rotation={CORNER_ROTATIONS.tr} />
      <Corner className={cornerBRClass} rotation={CORNER_ROTATIONS.br} />
      <Corner className={cornerBLClass} rotation={CORNER_ROTATIONS.bl} />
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
