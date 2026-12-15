import { Ionicons } from "@expo/vector-icons";
import { HStack } from "@/components/ui/hstack";
import { StyledLinearGradient } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";

export interface RunningMission {
  title: string;
  bounty: string;
  /**
   * The other party on the quest — its Quest Giver, from the Adventurer's side.
   *
   * Not the adventurer: the quest payload carries no accepted-adventurer field, so
   * a card that claimed to name one could only print the caller, and the caller
   * reading their own name is not information. The Quest Giver is the name the
   * payload does carry, and the one the person doing the work needs.
   */
  questGiver: string;
  remainingTime: string;
}

export interface RunningMissionCardProps {
  mission: RunningMission;
  /** Opens the quest this card is about. The card is not a dead end. */
  onDetails: () => void;
}

export function RunningMissionCard({
  mission,
  onDetails,
}: RunningMissionCardProps) {
  return (
    <StyledLinearGradient
      colors={[colors.primaryVariant, colors.primary, colors.primaryDark]}
      locations={[0, 0.55, 1]}
      start={{ x: 0, y: 0 }}
      end={{ x: 1, y: 1 }}
      className="min-h-50 justify-between gap-4 rounded-3xl p-5"
    >
      <HStack className="items-start justify-between gap-3">
        <VStack space="xs" className="flex-1">
          <Text size="2xl" bold className="tracking-tight text-primary-foreground" numberOfLines={1}>
            {mission.bounty}
          </Text>
          <Text size="xs" className="text-primary-foreground/85" numberOfLines={1}>
            Quest Giver: {mission.questGiver}
          </Text>
        </VStack>

        <HStack className="shrink-0 items-center gap-1.5 rounded-full bg-background/20 px-3 py-1.5">
          <Ionicons name="time-outline" size={14} color={colors.background} />
          <Text
            size="xs"
            bold
            className="text-primary-foreground"
            numberOfLines={1}
          >
            {mission.remainingTime}
          </Text>
        </HStack>
      </HStack>

      <Text
        size="lg"
        bold
        className="leading-snug text-primary-foreground"
        numberOfLines={3}
      >
        {mission.title}
      </Text>

      {/* Chat has no screen or endpoint behind it, so the card offers no chat
          control rather than one that does nothing. */}
      <Pressable
        className="flex-row items-center justify-center gap-1.5 rounded-2xl bg-background px-4 py-3.5 active:opacity-85"
        onPress={onDetails}
        accessibilityRole="button"
        accessibilityLabel={`Open details for ${mission.title}`}
      >
        <Text size="sm" bold className="text-primary">
          View details
        </Text>
        <Ionicons name="chevron-forward" size={16} color={colors.primary} />
      </Pressable>
    </StyledLinearGradient>
  );
}
