import { SubmitError } from "@/components/feedback";
import {
  AppHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  NOTIFICATION_PRESENTATION,
  TONE_COLORS,
  formatNotificationAge,
  notificationSummary,
  notificationTarget,
  type NotificationTone,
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
import { ActivityIndicator, FlatList, RefreshControl } from "react-native";

type Filter = "all" | "unread";

/** The icon disc's tint, at 10% of the tone's colour. */
const TONE_BACKGROUND: Record<NotificationTone, string> = {
  info: "bg-primary/10",
  success: "bg-success/10",
  warning: "bg-warning/10",
  danger: "bg-destructive/10",
};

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
    <Screen
      edges={["top", "bottom"]}
      scroll={false}
      header={
        <Box>
          <AppHeader
            align="left"
            title="Notifications"
            onBack={close}
            backLabel="Close notifications"
            right={
              <Pressable
                className={
                  unreadCount === 0 || markAll.isPending
                    ? "rounded-full px-3 py-1.5"
                    : "rounded-full bg-accent px-3 py-1.5"
                }
                onPress={() => markAll.mutate()}
                disabled={unreadCount === 0 || markAll.isPending}
                accessibilityRole="button"
                accessibilityState={{ disabled: unreadCount === 0 }}
              >
                <Text
                  size="xs"
                  bold
                  className={
                    unreadCount === 0 || markAll.isPending
                      ? "text-tertiary-foreground"
                      : "text-primary"
                  }
                  numberOfLines={1}
                >
                  Mark all read
                </Text>
              </Pressable>
            }
          />

          {markAll.error ? (
            <Box className="px-5 pb-2">
              <SubmitError message={describeError(markAll.error)} />
            </Box>
          ) : null}

          <SegmentedControl
            value={filter}
            onChange={setFilter}
            accessibilityLabel="Notification filter"
            className="mx-5 mb-3 self-start"
            options={[
              { value: "all", label: "All" },
              {
                value: "unread",
                label: `Unread${unreadCount ? ` (${unreadCount > 99 ? "99+" : unreadCount})` : ""}`,
              },
            ]}
          />
        </Box>
      }
    >
      {list.isPending ? (
        <StatusBlock variant="loading" label="Loading notifications…" />
      ) : null}

      {list.error ? (
        <StatusBlock
          variant="error"
          title="Could not load notifications"
          error={list.error}
          onRetry={() => void list.refetch()}
        />
      ) : null}

      {!list.isPending && !list.error ? (
        <FlatList
          className="flex-1"
          data={notifications}
          keyExtractor={(item) => item.id}
          contentContainerClassName={
            notifications.length === 0
              ? LAYOUT.listContentEmpty
              : LAYOUT.listContent
          }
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
              <ActivityIndicator
                color={colors.primary}
                className="my-4"
              />
            ) : undefined
          }
          /*
            `EmptyState`'s root is a plain `View`, which is what
            VirtualizedList's cloned empty slot requires on web.
          */
          ListEmptyComponent={
            <StatusBlock
              variant="empty"
              icon={
                filter === "unread"
                  ? "checkmark-done-outline"
                  : "notifications-off-outline"
              }
              title={
                filter === "unread"
                  ? "You are all caught up"
                  : "No notifications yet"
              }
              body={
                filter === "unread"
                  ? "Nothing unread right now."
                  : "Updates about your quests will appear here."
              }
            />
          }
          renderItem={({ item }) => (
            <NotificationRow notification={item} onPress={() => open(item)} />
          )}
        />
      ) : null}
    </Screen>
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
  const toneBackground = presentation
    ? TONE_BACKGROUND[presentation.tone]
    : "bg-secondary";

  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={`${presentation?.label ?? notification.type}. ${
        unread ? "Unread." : ""
      }`}
    >
      <SurfaceCard
        variant={unread ? "accent" : "default"}
        className="flex-row items-center gap-3"
      >
        <Box
          className={`h-9 w-9 items-center justify-center rounded-full ${toneBackground}`}
        >
          <Ionicons
            // The presentation map carries the glyph as a plain string (the bell
            // reads the same map), so it is narrowed to Ionicons' glyph union.
            name={
              (presentation?.icon ??
                "notifications-outline") as keyof typeof Ionicons.glyphMap
            }
            size={18}
            color={tone}
          />
        </Box>

        <VStack className="flex-1 gap-1">
          <HStack className="items-center gap-2">
            <Text size="sm" bold className="flex-1 text-foreground" numberOfLines={1}>
              {presentation?.label ?? notification.type}
            </Text>
            <Text size="2xs" className="shrink-0 text-muted-foreground" numberOfLines={1}>
              {formatNotificationAge(notification.created_at)}
            </Text>
          </HStack>
          <Text
            size="xs"
            className="leading-snug text-tertiary-foreground"
            numberOfLines={2}
          >
            {notificationSummary(notification)}
          </Text>
        </VStack>

        {unread ? <Box className="h-2 w-2 rounded-full bg-primary" /> : null}
      </SurfaceCard>
    </Pressable>
  );
}
