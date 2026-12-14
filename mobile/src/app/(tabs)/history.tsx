import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  formatDate,
  formatRupiah,
} from "@/lib/format";
import { useQuestHistory, type QuestHistoryScope } from "@/lib/queries";
import type { Quest, QuestStatus } from "@/lib/types";

/**
 * Both sides of the same history: the quests this account published, and the ones
 * it was accepted to do.
 *
 * The two are one backend listing with a different filter — `scope=mine` selects
 * on `quest_giver`, `scope=assigned` on the caller's accepted application — which
 * is why they share a screen and a row rather than becoming two tabs of their own.
 * A quest the caller published and somebody else ran appears on both sides, and
 * that is correct: each side answers "what happened to me", not "which quests
 * exist".
 *
 * Every status is included, because the point of a history is what happened to
 * each quest — `open` is still in progress, `paid` finished, `cancelled` and
 * `expired` ended without a payout. The row prints the status rather than
 * filtering by it, and nothing here computes a total: the count is the server's.
 */
export default function HistoryScreen() {
  const [scope, setScope] = useState<QuestHistoryScope>("mine");
  const {
    data,
    isPending,
    error,
    refetch,
    isRefetching,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useQuestHistory(scope);

  const quests = data?.pages.flatMap((page) => page.results) ?? [];
  const total = data?.pages[0]?.count ?? 0;
  const copy = SCOPE_COPY[scope];

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top"]}>
      <FlatList
        // Remounted per scope so the list does not open the other side at the
        // scroll position the first one was left at.
        key={scope}
        data={quests}
        keyExtractor={(quest) => quest.id}
        contentContainerClassName={
          quests.length === 0 ? "grow px-5 pt-2 pb-8" : "px-5 pt-2 pb-8"
        }
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <VStack space="xs" className="pb-4">
            <Text size="2xl" bold className="tracking-tight text-foreground">
              Mission History
            </Text>
            {total > 0 ? (
              <Text size="xs" className="text-muted-foreground">
                {total === 1 ? "1 quest" : `${total} quests`}
              </Text>
            ) : null}
            <HStack className="mt-3 flex-row gap-1.5 rounded-full bg-secondary p-[3px]">
              {SCOPES.map((entry) => (
                <Pressable
                  key={entry.value}
                  onPress={() => setScope(entry.value)}
                  className={
                    scope === entry.value
                      ? "flex-1 items-center rounded-full bg-background py-1.5 shadow-sm"
                      : "flex-1 items-center rounded-full py-1.5"
                  }
                  accessibilityRole="tab"
                  accessibilityState={{ selected: scope === entry.value }}
                >
                  <Text
                    size="sm"
                    className={
                      scope === entry.value
                        ? "text-foreground"
                        : "text-tertiary-foreground"
                    }
                  >
                    {entry.label}
                  </Text>
                </Pressable>
              ))}
            </HStack>
          </VStack>
        }
        renderItem={({ item }) => <QuestRow quest={item} scope={scope} />}
        ListEmptyComponent={
          isPending ? (
            <ActivityIndicator color={colors.primary} className="mt-8" />
          ) : error ? (
            <View className="gap-3 rounded-2xl bg-destructive/10 p-4">
              <Text size="sm" className="text-destructive">
                {describeError(error)}
              </Text>
              <Button
                text="Try again"
                variant="outline"
                onPress={() => void refetch()}
              />
            </View>
          ) : (
            // `View` rather than `Box`: VirtualizedList clones the empty
            // component with a style array, and on web `Box` is a raw `div`.
            <View className="flex-1 items-center justify-center gap-2">
              <Ionicons
                name="albums-outline"
                size={28}
                color={colors.textTertiary}
              />
              <Text size="sm" className="text-foreground">
                {copy.emptyTitle}
              </Text>
              <Text size="sm" className="text-center leading-relaxed text-tertiary-foreground">
                {copy.emptyBody}
              </Text>
            </View>
          )
        }
        ListFooterComponent={
          isFetchingNextPage ? (
            <ActivityIndicator color={colors.primary} className="mt-4" />
          ) : error && quests.length > 0 ? (
            /*
              A page that failed after the first one left rows on screen, so the
              empty-state error never renders. Without this line the list would
              simply stop and look complete.
            */
            <Text size="xs" className="mt-4 text-center text-destructive">
              {describeError(error)}
            </Text>
          ) : !hasNextPage && quests.length > 0 ? (
            <Text size="2xs" className="mt-5 text-center text-tertiary-foreground">
              {copy.end}
            </Text>
          ) : undefined
        }
        onEndReachedThreshold={0.4}
        onEndReached={() => {
          // Guarded because `onEndReached` fires again on every scroll frame
          // near the end, and an unguarded call would request the same page
          // repeatedly.
          if (hasNextPage && !isFetchingNextPage) {
            void fetchNextPage();
          }
        }}
        refreshControl={
          <RefreshControl
            refreshing={isRefetching}
            onRefresh={() => void refetch()}
            tintColor={colors.primary}
          />
        }
      />
    </SafeAreaView>
  );
}

const SCOPES = [
  { value: "mine", label: "Published" },
  { value: "assigned", label: "Worked on" },
] as const;

/**
 * The words each side uses.
 *
 * Kept together because the three sentences have to agree with the filter above
 * them: an empty "Worked on" tab that says "quests you publish will appear here"
 * is a screen telling a user their history is empty when it is not.
 */
const SCOPE_COPY: Record<
  QuestHistoryScope,
  { emptyTitle: string; emptyBody: string; end: string }
> = {
  mine: {
    emptyTitle: "No quests published",
    emptyBody:
      "Quests you publish will appear here, with the status each one ended in.",
    end: "That is every quest you have published.",
  },
  assigned: {
    emptyTitle: "No quests worked on",
    emptyBody:
      "Quests whose application you were accepted for will appear here, from acceptance to payout.",
    end: "That is every quest you have worked on.",
  },
};

/** One quest: what it was, what it paid, and how it ended. */
function QuestRow({ quest, scope }: { quest: Quest; scope: QuestHistoryScope }) {
  const tone = STATUS_TONE[statusTone(quest.status)];

  return (
    <Pressable
      className="gap-1.5 border-b border-input py-3.5"
      onPress={() => router.push(`/quest/${quest.id}`)}
      accessibilityRole="button"
      accessibilityLabel={`${quest.title}, ${STATUS_LABELS[quest.status]}`}
    >
      <HStack className="items-center justify-between gap-3">
        <Box className={`shrink-0 rounded-full px-2.5 py-1 ${tone.pill}`}>
          <Text size="2xs" bold className={tone.text}>
            {STATUS_LABELS[quest.status]}
          </Text>
        </Box>
        <Text size="sm" bold className="shrink-0 text-foreground">
          {formatRupiah(quest.payment_amount)}
        </Text>
      </HStack>

      <Text size="md" className="text-foreground" numberOfLines={2}>
        {quest.title}
      </Text>

      {/*
        The date is the quest's, not the caller's: `created_at` is when it was
        posted, which on the "Worked on" side is somebody else's date. Naming the
        Quest Giver there is what makes the row readable as work taken on rather
        than work published.
      */}
      <Text size="xs" className="text-muted-foreground" numberOfLines={2}>
        {CATEGORY_LABELS[quest.category]} ·{" "}
        {scope === "assigned"
          ? `by @${quest.quest_giver.username} · ${formatDate(quest.created_at)}`
          : `Published ${formatDate(quest.created_at)}`}
      </Text>
    </Pressable>
  );
}

type Tone = "paid" | "ended" | "live";

/**
 * How a status reads at a glance.
 *
 * Three tones, not eight: a payout that happened, an ending that paid nobody, and
 * everything still in flight. More shades would be a legend nobody asked for.
 */
function statusTone(status: QuestStatus): Tone {
  if (status === "paid" || status === "completed") {
    return "paid";
  }
  if (status === "cancelled" || status === "expired") {
    return "ended";
  }
  return "live";
}

/**
 * The three tones, as classNames rather than style objects.
 *
 * `ended` is `bg-muted` with a darker text token than `muted-foreground`: 11px
 * text on that grey needs more than the tertiary grey to stay readable.
 */
const STATUS_TONE: Record<Tone, { pill: string; text: string }> = {
  paid: { pill: "bg-success/15", text: "text-success" },
  ended: { pill: "bg-muted", text: "text-secondary-foreground/80" },
  live: { pill: "bg-accent", text: "text-primary" },
};
