import { Ionicons } from "@expo/vector-icons";
import Animated from "react-native-reanimated";

import {
  exitFade,
  staggerEnter,
} from "@/components/motion/animations";
import { useHeroSource } from "@/components/motion/hero-transition";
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
 * One quest, as the Guild and Home list it.
 *
 * Everything it prints is already formatted by the caller: the distance, the
 * schedule, the bounty and the applicant count each come from `lib/format` or
 * from the server's own number, and the card does not re-derive them. That is
 * why `location` is a string and not coordinates — a card that measured distance
 * itself would disagree with the map pin beside it.
 */
export function QuestCard({
  quest,
  index = 0,
  onPress,
  onOptionsPress,
}: QuestCardProps) {
  const avatarSource = quest.creator.avatar ?? require("@/assets/images/avatar.png");
  const { reduced } = useMotionConfig();
  const { ref: heroRef, openHero } = useHeroSource();

  return (
    <Animated.View
      entering={staggerEnter(index, reduced)}
      exiting={exitFade(reduced)}
    >
      <Box ref={heroRef} collapsable={false}>
        <Pressable
          className="gap-3 rounded-2xl border border-border bg-card p-4 data-[active=true]:border-primary/30 data-[active=true]:bg-accent"
        onPress={
          onPress
            ? () => openHero({ kind: "card", title: quest.title }, onPress)
            : undefined
        }
      >
      {/* Card Header Status */}
      <HStack className="items-center justify-between">
        <HStack className="shrink items-center gap-2">
          <HStack className="items-center gap-1.5 rounded-full bg-accent px-2.5 py-1">
            <Box className="h-1.5 w-1.5 rounded-full bg-primary" />
            <Text size="xs" bold className="text-accent-foreground">
              {quest.status || "Active"}
            </Text>
          </HStack>
          {quest.postedAt ? (
            <Text size="xs" className="text-muted-foreground">
              {quest.postedAt}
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
        ) : null}
      </HStack>

      {/* Quest Description */}
      <Text
        size="lg"
        bold
        className="leading-snug tracking-tight text-foreground"
        numberOfLines={2}
      >
        {quest.title}
      </Text>

      {/* Creator Row */}
      <HStack space="sm" className="items-center">
        <Box className="h-9 w-9">
          <StyledImage
            source={avatarSource}
            className="h-9 w-9 rounded-full border-[1.5px] border-primary"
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

        <VStack space="xs" className="flex-1">
          <Text size="xs" bold className="text-foreground" numberOfLines={1}>
            {quest.creator.name}
          </Text>
          <Text size="xs" bold className="text-primary" numberOfLines={1}>
            {quest.creator.role}
          </Text>
        </VStack>
      </HStack>

      {/* Location & Time Info */}
      <HStack className="flex-wrap items-center gap-3 pt-0.5">
        <HStack className="min-w-0 flex-1 items-center gap-1">
          <Ionicons name="location-sharp" size={14} color={colors.primary} />
          <Text size="xs" bold className="shrink text-primary" numberOfLines={1}>
            {quest.location}
          </Text>
        </HStack>

        <HStack className="shrink-0 items-center gap-1">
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

        {/* Card Footer: Applicants & Bounty */}
        <HStack className="items-center justify-between">
        <HStack className="min-w-0 shrink items-center gap-1.5">
          <Ionicons
            name="people-outline"
            size={16}
            color={colors.textSecondary}
          />
          <Text size="xs" className="text-muted-foreground" numberOfLines={1}>
            {typeof quest.applicantsCount === "number"
              ? `${quest.applicantsCount} applicants`
              : quest.applicantsCount}
          </Text>
        </HStack>

        <Box className="shrink-0 rounded-full bg-accent px-2.5 py-1">
          <Text size="xs" bold className="text-accent-foreground">
            {quest.bounty}
          </Text>
        </Box>
        </HStack>
        </Pressable>
      </Box>
    </Animated.View>
  );
}
