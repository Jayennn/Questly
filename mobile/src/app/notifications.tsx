import { colors, Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  NOTIFICATION_PRESENTATION,
  TONE_COLORS,
  formatNotificationAge,
  notificationSummary,
  notificationTarget,
} from "@/lib/notifications";
import {
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotifications,
  useUnreadNotifications,
} from "@/lib/queries";
import type { NotificationItem } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

type Filter = "all" | "unread";

/**
 * The inbox.
 *
 * Reads the same two queries the bell does, so the badge and the list cannot
 * disagree: opening this screen and marking everything read leaves the bell at
 * zero without a reload.
 *
 * ## Tapping
 *
 * A tap marks the row read **and** navigates, in that order, and the navigation
 * does not wait for the write. Marking read is idempotent and its failure is not
 * something a user can act on; holding the tap hostage to a round trip would
 * make the list feel broken on a slow connection. The badge is updated
 * optimistically by the mutation, so the number is right immediately either way.
 *
 * ## What it does not do
 *
 * There is no preference toggle. `E-47`–`E-51` fix device registration, not a
 * per-type opt-out, and a switch with no endpoint behind it would be a control
 * that lies. The only user setting the contract defines is which devices receive
 * a push, and that belongs to the client that can mint an Expo token.
 */
export default function NotificationsScreen() {
  const [filter, setFilter] = useState<Filter>("all");
  const list = useNotifications(filter === "unread");
  const badge = useUnreadNotifications();
  const markRead = useMarkNotificationRead();
  const markAll = useMarkAllNotificationsRead();

  const notifications = list.data?.pages.flatMap((page) => page.results) ?? [];
  const unreadCount = badge.data?.unread_count ?? 0;

  const open = (notification: NotificationItem) => {
    if (notification.read_at === null) {
      markRead.mutate(notification.id);
    }
    const target = notificationTarget(notification);
    if (target) {
      router.push(target);
    }
  };

  const close = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/(tabs)");
    }
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
      <View style={styles.header}>
        <Pressable
          style={styles.headerButton}
          onPress={close}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Close notifications"
        >
          <Ionicons name="chevron-back" size={20} color={colors.textPrimary} />
        </Pressable>
        <Text style={styles.headerTitle}>Notifications</Text>
        <Pressable
          style={styles.markAllButton}
          onPress={() => markAll.mutate()}
          disabled={unreadCount === 0 || markAll.isPending}
          accessibilityRole="button"
          accessibilityState={{ disabled: unreadCount === 0 }}
        >
          <Text
            style={[
              styles.markAllText,
              (unreadCount === 0 || markAll.isPending) && styles.markAllDisabled,
            ]}
          >
            Mark all read
          </Text>
        </Pressable>
      </View>

      <View style={styles.segmented}>
        {(["all", "unread"] as const).map((value) => (
          <Pressable
            key={value}
            onPress={() => setFilter(value)}
            style={[styles.segment, filter === value && styles.segmentActive]}
            accessibilityRole="button"
            accessibilityState={{ selected: filter === value }}
          >
            <Text
              style={[
                styles.segmentText,
                filter === value && styles.segmentTextActive,
              ]}
            >
              {value === "all" ? "All" : `Unread${unreadCount ? ` (${unreadCount})` : ""}`}
            </Text>
          </Pressable>
        ))}
      </View>

      {list.isPending ? (
        <View style={styles.centered}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : null}

      {list.error ? (
        <View style={styles.centered}>
          <Ionicons name="alert-circle-outline" size={28} color={colors.error} />
          <Text style={styles.message}>{describeError(list.error)}</Text>
          <Pressable style={styles.retry} onPress={() => void list.refetch()}>
            <Text style={styles.retryText}>Try again</Text>
          </Pressable>
        </View>
      ) : null}

      {!list.isPending && !list.error ? (
        <FlatList
          style={styles.flex}
          data={notifications}
          keyExtractor={(item) => item.id}
          contentContainerStyle={styles.listContent}
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={list.isFetching && !list.isPending}
              onRefresh={() => void list.refetch()}
              tintColor={colors.primary}
            />
          }
          onEndReachedThreshold={0.4}
          onEndReached={() => {
            if (list.hasNextPage && !list.isFetchingNextPage) {
              void list.fetchNextPage();
            }
          }}
          ListFooterComponent={
            list.isFetchingNextPage ? (
              <ActivityIndicator color={colors.primary} style={styles.footerSpinner} />
            ) : undefined
          }
          ListEmptyComponent={
            <View style={styles.centered}>
              <Ionicons
                name={filter === "unread" ? "checkmark-done-outline" : "notifications-off-outline"}
                size={28}
                color={colors.textSecondary}
              />
              <Text style={styles.message}>
                {filter === "unread"
                  ? "Nothing unread. You are all caught up."
                  : "No notifications yet."}
              </Text>
            </View>
          }
          renderItem={({ item }) => (
            <NotificationRow
              notification={item}
              onPress={() => open(item)}
            />
          )}
        />
      ) : null}
    </SafeAreaView>
  );
}

function NotificationRow({
  notification,
  onPress,
}: {
  notification: NotificationItem;
  onPress: () => void;
}) {
  const presentation = NOTIFICATION_PRESENTATION[notification.type];
  const unread = notification.read_at === null;
  const tone = presentation ? TONE_COLORS[presentation.tone] : colors.textSecondary;

  return (
    <Pressable
      onPress={onPress}
      style={[styles.row, unread && styles.rowUnread]}
      accessibilityRole="button"
      accessibilityLabel={`${presentation?.label ?? notification.type}. ${
        unread ? "Unread." : ""
      }`}
    >
      <View style={[styles.iconWrap, { backgroundColor: `${tone}1a` }]}>
        <Ionicons
          name={(presentation?.icon ?? "notifications-outline") as never}
          size={18}
          color={tone}
        />
      </View>

      <View style={styles.rowBody}>
        <View style={styles.rowHeader}>
          <Text style={styles.rowTitle} numberOfLines={1}>
            {presentation?.label ?? notification.type}
          </Text>
          <Text style={styles.rowAge}>
            {formatNotificationAge(notification.created_at)}
          </Text>
        </View>
        <Text style={styles.rowText} numberOfLines={2}>
          {notificationSummary(notification)}
        </Text>
      </View>

      {unread ? <View style={styles.unreadDot} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  flex: { flex: 1 },
  header: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  headerButton: {
    width: 32,
    height: 32,
    alignItems: "center",
    justifyContent: "center",
  },
  headerTitle: {
    flex: 1,
    fontSize: 17,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  markAllButton: { paddingVertical: 6, paddingHorizontal: 4 },
  markAllText: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
  markAllDisabled: { color: colors.textSecondary },
  segmented: {
    flexDirection: "row",
    alignSelf: "flex-start",
    marginHorizontal: 16,
    marginBottom: 8,
    backgroundColor: colors.surface,
    borderRadius: 999,
    padding: 3,
    gap: 2,
  },
  segment: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 999,
  },
  segmentActive: { backgroundColor: colors.primary },
  segmentText: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  segmentTextActive: { color: "#ffffff" },
  listContent: { paddingHorizontal: 16, paddingBottom: 24, gap: 8 },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: 12,
    borderRadius: 14,
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
  },
  rowUnread: { backgroundColor: colors.primaryLight, borderColor: "#dbe8ff" },
  iconWrap: {
    width: 34,
    height: 34,
    borderRadius: 17,
    alignItems: "center",
    justifyContent: "center",
  },
  rowBody: { flex: 1, gap: 3 },
  rowHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  rowTitle: {
    flex: 1,
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  rowAge: {
    fontSize: 11,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  rowText: {
    fontSize: 12,
    lineHeight: 17,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  unreadDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.primary,
  },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    padding: 32,
    minHeight: 200,
  },
  message: {
    fontSize: 13,
    textAlign: "center",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  retry: {
    marginTop: 4,
    paddingHorizontal: 16,
    paddingVertical: 9,
    borderRadius: 999,
    backgroundColor: colors.surface,
  },
  retryText: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
  footerSpinner: { marginVertical: 16 },
});
