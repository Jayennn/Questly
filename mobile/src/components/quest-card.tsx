import { Ionicons } from "@expo/vector-icons";
import Animated from "react-native-reanimated";

import {
  exitFade,
  staggerEnter,
} from "@/components/motion/animations";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { useMotionConfig } from "@/lib/motion";

export interface QuestCreator {
  name: string;
  role: string;
  level?: string;
  avatar?: string;
}

export interface QuestItem {
  id?: string;
  title: string;
  status?: string;
  postedAt?: string;
  creator: QuestCreator;
  location: string;
  scheduledTime: string;
  applicantsCount: number | string;
  bounty: string;
}

export interface QuestCardProps {
  quest: QuestItem;
  /** Position in the visible list, for the capped entrance stagger. */
  index?: number;
  onPress?: () => void;
  /** Omitted when there is no menu to open, so no dead ellipsis is drawn. */
  onOptionsPress?: () => void;
}

/**
 * One quest, as the Guild, Home, and History screens list it.
 *
 * Everything it prints is already formatted by the caller: the distance, the
 * schedule, the bounty and the applicant count each come from `lib/format` or
 * from the server's own number, and the card does not re-derive them.
 *
 * Pressing opens the native `QuestDetailSheet` directly (without the root hero
 * overlay) so the screen behind the translucent bottom-sheet scrim stays clean
 * and glitch-free on Android and iOS.
 */
export function QuestCard({
  quest,
  index = 0,
  onPress,
  onOptionsPress,
}: QuestCardProps) {
  const avatarSource = quest.creator.avatar
    ? { uri: quest.creator.avatar }
    : require("@/assets/images/avatar.png");
  const { reduced } = useMotionConfig();
  const applicantsLabel =
    typeof quest.applicantsCount === "number"
      ? `${quest.applicantsCount} applicants`
      : quest.applicantsCount;

  return (
    <Animated.View
      entering={staggerEnter(index, reduced)}
      exiting={exitFade(reduced)}
    >
      <Pressable
        className="gap-3.5 rounded-3xl border border-border bg-card p-4 active:opacity-85"
        onPress={onPress}
        accessibilityRole="button"
        accessibilityLabel={`${quest.title}, ${quest.bounty}`}
      >
        {/* Top Row: Category Label + Posted Time / Options */}
        <HStack className="items-center justify-between gap-2">
          <HStack className="min-w-0 flex-1 items-center gap-1.5">
            <Box className="h-1.5 w-1.5 shrink-0 rounded-full bg-primary" />
            <Text size="xs" bold className="text-primary" numberOfLines={1}>
              {quest.status || "Active"}
            </Text>
            {quest.postedAt ? (
              <Text size="xs" className="text-muted-foreground" numberOfLines={1}>
                · {quest.postedAt}
              </Text>
            ) : null}
          </HStack>

          {onOptionsPress ? (
            <Pressable
              hitSlop={8}
              onPress={onOptionsPress}
              accessibilityRole="button"
              accessibilityLabel="Quest options"
            >
              <Ionicons
                name="ellipsis-horizontal"
                size={18}
                color={colors.textSecondary}
              />
            </Pressable>
          ) : (
            <Ionicons
              name="chevron-forward"
              size={16}
              color={colors.textTertiary}
            />
          )}
        </HStack>

        {/* Quest Title */}
        <Text
          size="lg"
          bold
          className="leading-snug tracking-tight text-foreground"
          numberOfLines={2}
        >
          {quest.title}
        </Text>

        {/* Clean Inline Metadata: Distance & Schedule (no redundant pills) */}
        <HStack className="flex-wrap items-center gap-x-4 gap-y-1">
          <HStack className="items-center gap-1.5">
            <Ionicons name="location-outline" size={14} color={colors.textSecondary} />
            <Text size="xs" className="font-medium text-muted-foreground" numberOfLines={1}>
              {quest.location}
            </Text>
          </HStack>

          <HStack className="items-center gap-1.5">
            <Ionicons
              name="time-outline"
              size={14}
              color={colors.textSecondary}
            />
            <Text size="xs" className="text-muted-foreground" numberOfLines={1}>
              {quest.scheduledTime}
            </Text>
          </HStack>
        </HStack>

        {/* Footer: Creator + Applicants on Left, Prominent Reward on Right */}
        <HStack className="items-center justify-between gap-3 border-t border-border pt-3">
          <HStack className="min-w-0 flex-1 items-center gap-2.5">
            <Box className="h-9 w-9 shrink-0">
              <StyledImage
                source={avatarSource}
                className="h-9 w-9 rounded-full border-[1.5px] border-primary bg-secondary"
                contentFit="cover"
              />
              {quest.creator.level ? (
                <Box className="absolute -right-0.5 -bottom-0.5 rounded-full border border-primary-variant bg-primary px-1 py-px">
                  <Text className="text-[7.5px] font-bold text-primary-foreground">
                    {quest.creator.level}
                  </Text>
                </Box>
              ) : null}
            </Box>

            <VStack className="min-w-0 flex-1 gap-0.5">
              <Text size="sm" bold className="text-foreground" numberOfLines={1}>
                {quest.creator.name}
              </Text>
              <Text
                size="xs"
                className="text-muted-foreground"
                numberOfLines={1}
              >
                {quest.creator.role} · {applicantsLabel}
              </Text>
            </VStack>
          </HStack>

          <Text size="md" bold className="shrink-0 tracking-tight text-primary">
            {quest.bounty}
          </Text>
        </HStack>
      </Pressable>
    </Animated.View>
  );
}
