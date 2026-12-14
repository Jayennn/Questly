import { Box } from "@/components/ui/box";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { unreadBadgeLabel } from "@/lib/notifications";
import { useUnreadNotifications } from "@/lib/queries";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";

export interface NotificationBellProps {
  /** `light` for a header drawn on the app's surface, `dark` for a coloured one. */
  tone?: "light" | "dark";
  size?: number;
}

/**
 * The inbox's entry point, with a live unread badge.
 *
 * One component so the bell on Home and the bell on the Guild cannot disagree
 * about the count — they read the same query, and React Query de-duplicates the
 * poll while both screens are mounted.
 *
 * The badge is hidden at zero rather than rendered as "0": a badge exists to say
 * "there is something", and a zero is a badge saying nothing.
 */
export function NotificationBell({
  tone = "light",
  size = 20,
}: NotificationBellProps) {
  const { data } = useUnreadNotifications();
  const badge = unreadBadgeLabel(data?.unread_count ?? 0);

  return (
    <Pressable
      className="h-10 w-10 items-center justify-center rounded-full bg-muted"
      onPress={() => router.push("/notifications")}
      hitSlop={8}
      accessibilityRole="button"
      accessibilityLabel={
        badge ? `Notifications, ${data?.unread_count} unread` : "Notifications"
      }
    >
      <Ionicons
        name="notifications-outline"
        size={size}
        color={tone === "dark" ? colors.background : colors.textPrimary}
      />
      {badge ? (
        <Box className="absolute top-1 right-1 h-4 min-w-4 items-center justify-center rounded-full border-[1.5px] border-background bg-destructive px-1">
          <Text className="text-[9px] font-bold text-primary-foreground" numberOfLines={1}>
            {badge}
          </Text>
        </Box>
      ) : null}
    </Pressable>
  );
}
