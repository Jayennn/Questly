import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";

import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import type { ActionBannerModel } from "@/lib/actionRequired";

/**
 * Interactive brand-blue "Perlu Tindakan" banner shown on Explore and Home
 * whenever the signed-in user has pending Quest Giver approvals/confirmations
 * or active Adventurer missions.
 */
export function ActionRequiredBanner({
  banner,
  className,
}: {
  banner: ActionBannerModel | null;
  className?: string;
}) {
  if (!banner) {
    return null;
  }

  return (
    <Pressable
      onPress={() => router.push(banner.target)}
      className={`rounded-2xl border border-primary/25 bg-accent px-4 py-3.5 active:opacity-85 ${className ?? ""}`}
      accessibilityRole="button"
      accessibilityLabel={`${banner.title}. ${banner.message}. ${banner.ctaLabel}`}
    >
      <HStack className="items-center gap-3">
        <Box className="h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-primary/15">
          <Ionicons
            name="notifications-circle-outline"
            size={22}
            color={colors.primary}
          />
        </Box>

        <VStack className="min-w-0 flex-1 gap-0.5">
          <HStack className="items-center gap-1.5">
            <Text size="xs" bold className="text-primary">
              {banner.title}
            </Text>
            <Box className="rounded-full bg-primary px-1.5 py-px">
              <Text size="2xs" bold className="text-primary-foreground">
                {banner.totalCount}
              </Text>
            </Box>
          </HStack>
          <Text
            size="xs"
            className="leading-snug text-accent-foreground"
            numberOfLines={2}
          >
            {banner.message}
          </Text>
        </VStack>

        <Box className="shrink-0 rounded-full bg-primary px-3.5 py-2">
          <Text size="xs" bold className="text-primary-foreground">
            {banner.ctaLabel}
          </Text>
        </Box>
      </HStack>
    </Pressable>
  );
}
