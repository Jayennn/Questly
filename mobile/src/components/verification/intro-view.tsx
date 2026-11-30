import { Ionicons } from "@expo/vector-icons";
import { Image } from "expo-image";
import { Pressable, ScrollView, Text, View } from "react-native";

import { BLUE, styles } from "./styles";

/**
 * The intro: what the flow is, in two steps, before anything is photographed.
 *
 * Step zero of the wizard — no counter and no progress segments, because a
 * "Step 0 of 2" bar would be a fourth timeline that says nothing.
 */
export function IntroView({ retentionYears }: { retentionYears?: number }) {
  return (
    <ScrollView
      style={styles.flex}
      contentContainerStyle={styles.introContent}
      showsVerticalScrollIndicator={false}
    >
      <View style={styles.hero}>
        <View style={styles.heroIcon}>
          <Ionicons name="shield-checkmark" size={32} color={BLUE} />
        </View>
        <View style={styles.heroText}>
          <Text style={styles.heroHeading}>Verify your identity</Text>
          <Text style={styles.heroBody}>
            Complete verification to unlock full access to quests. Most checks
            finish in 1-2 business days.
          </Text>
        </View>
      </View>

      <View style={styles.steps}>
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
          <View key={number} style={styles.stepRow}>
            <View style={styles.stepNumber}>
              <Text style={styles.stepNumberText}>{number}</Text>
            </View>
            <View style={styles.stepText}>
              <Text style={styles.stepTitle}>{title}</Text>
              <Text style={styles.stepBody}>{body}</Text>
            </View>
          </View>
        ))}
      </View>

      <View style={styles.privacy}>
        <Text style={styles.privacyHeading}>Your data stays confidential</Text>
        <Text style={styles.privacyBody}>
          {retentionYears === undefined
            ? "Used only for verification, in accordance with legal regulations."
            : `Used only for verification, in accordance with legal regulations. Deleted ${retentionYears} years after a decision.`}
        </Text>
      </View>
    </ScrollView>
  );
}

/**
 * The card frame of step one, and the photograph once one is staged.
 *
 * A `Pressable` rather than a `View` because tapping the frame is the same act as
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
      style={styles.cardFrame}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel="Take an e-KTP photo"
    >
      {uri ? (
        <Image source={{ uri }} style={styles.cardPreview} contentFit="cover" />
      ) : null}
      <Corner style={styles.cornerTL} />
      <Corner style={styles.cornerTR} />
      <Corner style={styles.cornerBR} />
      <Corner style={styles.cornerBL} />
    </Pressable>
  );
}

/** One corner bracket of the card frame, drawn with two strokes rather than an icon. */
function Corner({ style }: { style: object }) {
  return (
    <View style={[styles.corner, style]}>
      <View style={styles.cornerHorizontal} />
      <View style={styles.cornerVertical} />
    </View>
  );
}
