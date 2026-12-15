import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  RefreshControl,
  SectionList,
  View,
} from "react-native";

import { SubmitError } from "@/components/feedback";
import { AppHeader, Screen, StatusBlock } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { goBackOrReplace } from "@/lib/navigation";
import {
  NOTIFICATION_PRESENTATION,
  TONE_COLORS,
  buildNotificationSections,
  formatNotificationAge,
  openNotificationEntry,
  type NotificationDisplayEntry,
  type NotificationTone,
} from "@/lib/notifications";
import {
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotifications,
  useUnreadNotifications,
} from "@/lib/queries";

type Filter = "all" | "unread";

const TONE_BACKGROUND: Record<NotificationTone, string> = {
  info: "bg-primary/10",
  success: "bg-success/15",
  warning: "bg-warning/15",
  danger: "bg-destructive/10",
};

/**
 * Notifications inbox: modern clean list with hairline dividers, soft brand-blue
 * unread highlights, time section headers (Hari Ini / Kemarin / Sebelumnya),
 * smart applicant grouping, and instant mark-as-read + deep linking.
 */
export default function NotificationsScreen() {
  const [filter, setFilter] = useState<Filter>("all");
  const list = useNotifications(filter === "unread");
  const badge = useUnreadNotifications();
  const markRead = useMarkNotificationRead();
  const markAll = useMarkAllNotificationsRead();

  const notifications = useMemo(
    () => list.data?.pages.flatMap((page) => page.results) ?? [],
    [list.data],
  );
  const sections = useMemo(
    () => buildNotificationSections(notifications),
    [notifications],
  );
  const unreadCount = badge.data?.unread_count ?? 0;
  const canMarkAll = unreadCount > 0 && !markAll.isPending;

  const handleOpen = (entry: NotificationDisplayEntry) => {
    openNotificationEntry(entry, {
      markRead: (id) => markRead.mutate(id),
      navigate: (target) => router.push(target),
    });
  };

  const close = () => {
    goBackOrReplace(router, "/(tabs)");
  };

  return (
    <Screen
      edges={["top", "bottom"]}
      scroll={false}
      header={
        <VStack className="border-b border-border bg-background pb-3">
          <AppHeader
            align="left"
            title="Notifications"
            onBack={close}
            backLabel="Tutup notifikasi"
            right={
              <Pressable
                className={
                  canMarkAll
                    ? "flex-row items-center gap-1 rounded-full bg-accent px-3.5 py-1.5 active:opacity-75"
                    : "flex-row items-center gap-1 rounded-full bg-secondary px-3.5 py-1.5"
                }
                onPress={() => markAll.mutate()}
                disabled={!canMarkAll}
                accessibilityRole="button"
                accessibilityState={{ disabled: !canMarkAll }}
              >
                <Ionicons
                  name="checkmark-done-outline"
                  size={14}
                  color={canMarkAll ? colors.primary : colors.textTertiary}
                />
                <Text
                  size="xs"
                  bold
                  className={
                    canMarkAll ? "text-primary" : "text-tertiary-foreground"
                  }
                  numberOfLines={1}
                >
                  Tandai dibaca
                </Text>
              </Pressable>
            }
          />

          {markAll.error ? (
            <Box className="px-5 pb-2">
              <SubmitError message={describeError(markAll.error)} />
            </Box>
          ) : null}

          <Box className="px-5">
            <SegmentedControl
              value={filter}
              onChange={setFilter}
              accessibilityLabel="Filter notifikasi"
              fullWidth
              options={[
                { value: "all", label: "All" },
                {
                  value: "unread",
                  label: `Unread${unreadCount ? ` (${unreadCount > 99 ? "99+" : unreadCount})` : ""}`,
                },
              ]}
            />
          </Box>
        </VStack>
      }
    >
      {list.isPending ? (
        <StatusBlock variant="loading" label="Memuat notifikasi…" />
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
        <SectionList
          className="flex-1 bg-background"
          sections={sections}
          keyExtractor={(entry) => entry.key}
          stickySectionHeadersEnabled={false}
          contentContainerClassName={
            sections.length === 0 ? LAYOUT.listContentEmpty : "pb-8"
          }
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={list.isFetching && !list.isPending}
              onRefresh={() => {
                void list.refetch();
                void badge.refetch();
              }}
              tintColor={colors.primary}
            />
          }
          onEndReachedThreshold={0.4}
          onEndReached={() => {
            if (list.hasNextPage && !list.isFetchingNextPage) {
              void list.fetchNextPage();
            }
          }}
          renderSectionHeader={({ section }) => (
            <Box className="bg-secondary/70 px-5 py-2">
              <Text
                size="xs"
                bold
                className="tracking-wide text-muted-foreground uppercase"
              >
                {section.title}
              </Text>
            </Box>
          )}
          ItemSeparatorComponent={() => (
            <Box className="ml-[76px] h-px bg-border" />
          )}
          ListFooterComponent={
            list.isFetchingNextPage ? (
              <ActivityIndicator color={colors.primary} className="my-5" />
            ) : undefined
          }
          ListEmptyComponent={
            <View className="flex-1 justify-center px-5">
              <StatusBlock
                variant="empty"
                icon={
                  filter === "unread"
                    ? "checkmark-done-outline"
                    : "notifications-off-outline"
                }
                title={
                  filter === "unread"
                    ? "Semua sudah terbaca"
                    : "Belum ada notifikasi"
                }
                body={
                  filter === "unread"
                    ? "Tidak ada notifikasi yang belum dibaca saat ini."
                    : "Pembaruan tentang quest, pelamar, verifikasi, dan saldo akan muncul di sini."
                }
              />
            </View>
          }
          renderItem={({ item }) => (
            <NotificationRow entry={item} onPress={() => handleOpen(item)} />
          )}
        />
      ) : null}
    </Screen>
  );
}

function NotificationRow({
  entry,
  onPress,
}: {
  entry: NotificationDisplayEntry;
  onPress: () => void;
}) {
  const { primary, count, unreadIds, summary } = entry;
  const presentation = NOTIFICATION_PRESENTATION[primary.type];
  const unread = unreadIds.length > 0;
  const tone = presentation
    ? TONE_COLORS[presentation.tone]
    : colors.textSecondary;
  const toneBackground = presentation
    ? TONE_BACKGROUND[presentation.tone]
    : "bg-secondary";

  return (
    <Pressable
      onPress={onPress}
      className={`flex-row items-start gap-3.5 px-5 py-4 active:opacity-75 ${
        unread ? "bg-accent/70" : "bg-background"
      }`}
      accessibilityRole="button"
      accessibilityLabel={`${presentation?.label ?? primary.type}. ${summary}${
        unread ? " Belum dibaca." : ""
      }`}
    >
      {/* Contextual Category Icon */}
      <Box className="relative">
        <Box
          className={`h-11 w-11 items-center justify-center rounded-2xl ${toneBackground}`}
        >
          <Ionicons
            name={
              (presentation?.icon ??
                "notifications-outline") as keyof typeof Ionicons.glyphMap
            }
            size={20}
            color={tone}
          />
        </Box>
        {count > 1 ? (
          <Box className="absolute -top-1 -right-1 min-w-5 items-center justify-center rounded-full border-2 border-background bg-primary px-1 py-px">
            <Text size="2xs" bold className="text-primary-foreground">
              {count}
            </Text>
          </Box>
        ) : null}
      </Box>

      {/* Title, Time & Summary */}
      <VStack className="min-w-0 flex-1 gap-1">
        <HStack className="items-center justify-between gap-2">
          <Text
            size="sm"
            bold={unread}
            className={`min-w-0 flex-1 ${
              unread
                ? "text-foreground"
                : "font-semibold text-foreground/85"
            }`}
            numberOfLines={1}
          >
            {presentation?.label ?? primary.type}
          </Text>

          <HStack className="shrink-0 items-center gap-2">
            <Text size="2xs" className="text-muted-foreground" numberOfLines={1}>
              {formatNotificationAge(primary.created_at)}
            </Text>
            {unread ? (
              <Box className="h-2.5 w-2.5 rounded-full bg-primary" />
            ) : null}
          </HStack>
        </HStack>

        <Text
          size="xs"
          className={`leading-relaxed ${
            unread ? "text-foreground/90" : "text-muted-foreground"
          }`}
          numberOfLines={2}
        >
          {summary}
        </Text>
      </VStack>
    </Pressable>
  );
}
