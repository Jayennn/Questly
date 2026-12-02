import { Fonts, colors } from "@/constants/theme";
import { unreadBadgeLabel } from "@/lib/notifications";
import { useUnreadNotifications } from "@/lib/queries";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";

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
export function NotificationBell({ tone = "light", size = 20 }: NotificationBellProps) {
  const { data } = useUnreadNotifications();
  const badge = unreadBadgeLabel(data?.unread_count ?? 0);

  return (
    <Pressable
      style={styles.button}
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
        color={tone === "dark" ? "#ffffff" : colors.textPrimary}
      />
      {badge ? (
        <View style={styles.badge}>
          <Text style={styles.badgeText} numberOfLines={1}>
            {badge}
          </Text>
        </View>
      ) : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: "#f5f5f7",
    alignItems: "center",
    justifyContent: "center",
  },
  badge: {
    position: "absolute",
    top: 3,
    right: 3,
    minWidth: 16,
    height: 16,
    paddingHorizontal: 3,
    borderRadius: 8,
    backgroundColor: colors.error,
    borderWidth: 1.5,
    borderColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
  },
  badgeText: {
    color: "#ffffff",
    fontSize: 9,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
});
