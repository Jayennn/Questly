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

import { Button } from "@/components/ui/button";
import { colors, Fonts } from "@/constants/theme";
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
    <SafeAreaView style={styles.container} edges={["top"]}>
      <FlatList
        // Remounted per scope so the list does not open the other side at the
        // scroll position the first one was left at.
        key={scope}
        data={quests}
        keyExtractor={(quest) => quest.id}
        contentContainerStyle={[
          styles.content,
          quests.length === 0 && styles.contentEmpty,
        ]}
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <View style={styles.header}>
            <Text style={styles.title}>Mission History</Text>
            {total > 0 ? (
              <Text style={styles.subtitle}>
                {total === 1 ? "1 quest" : `${total} quests`}
              </Text>
            ) : null}
            <View style={styles.segments}>
              {SCOPES.map((entry) => (
                <Pressable
                  key={entry.value}
                  onPress={() => setScope(entry.value)}
                  style={[
                    styles.segment,
                    scope === entry.value && styles.segmentActive,
                  ]}
                  accessibilityRole="tab"
                  accessibilityState={{ selected: scope === entry.value }}
                >
                  <Text
                    style={[
                      styles.segmentText,
                      scope === entry.value && styles.segmentTextActive,
                    ]}
                  >
                    {entry.label}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>
        }
        renderItem={({ item }) => <QuestRow quest={item} scope={scope} />}
        ListEmptyComponent={
          isPending ? (
            <ActivityIndicator color={colors.primary} style={styles.spinner} />
          ) : error ? (
            <View style={styles.errorCard}>
              <Text style={styles.errorText}>{describeError(error)}</Text>
              <Button
                text="Try again"
                variant="outline"
                onPress={() => void refetch()}
              />
            </View>
          ) : (
            <View style={styles.empty}>
              <Ionicons
                name="albums-outline"
                size={28}
                color={colors.textTertiary}
              />
              <Text style={styles.emptyTitle}>{copy.emptyTitle}</Text>
              <Text style={styles.emptyBody}>{copy.emptyBody}</Text>
            </View>
          )
        }
        ListFooterComponent={
          isFetchingNextPage ? (
            <ActivityIndicator color={colors.primary} style={styles.footer} />
          ) : error && quests.length > 0 ? (
            /*
              A page that failed after the first one left rows on screen, so the
              empty-state error never renders. Without this line the list would
              simply stop and look complete.
            */
            <Text style={styles.footerError}>{describeError(error)}</Text>
          ) : !hasNextPage && quests.length > 0 ? (
            <Text style={styles.end}>{copy.end}</Text>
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
  const tone = statusTone(quest.status);

  return (
    <Pressable
      style={styles.row}
      onPress={() => router.push(`/quest/${quest.id}`)}
      accessibilityRole="button"
      accessibilityLabel={`${quest.title}, ${STATUS_LABELS[quest.status]}`}
    >
      <View style={styles.rowHeader}>
        <View style={[styles.pill, tone.pill]}>
          <Text style={[styles.pillText, tone.text]}>
            {STATUS_LABELS[quest.status]}
          </Text>
        </View>
        <Text style={styles.amount}>{formatRupiah(quest.payment_amount)}</Text>
      </View>

      <Text style={styles.rowTitle} numberOfLines={2}>
        {quest.title}
      </Text>

      {/*
        The date is the quest's, not the caller's: `created_at` is when it was
        posted, which on the "Worked on" side is somebody else's date. Naming the
        Quest Giver there is what makes the row readable as work taken on rather
        than work published.
      */}
      <Text style={styles.rowMeta}>
        {CATEGORY_LABELS[quest.category]} ·{" "}
        {scope === "assigned"
          ? `by @${quest.quest_giver.username} · ${formatDate(quest.created_at)}`
          : `Published ${formatDate(quest.created_at)}`}
      </Text>
    </Pressable>
  );
}

/**
 * How a status reads at a glance.
 *
 * Three tones, not eight: a payout that happened, an ending that paid nobody, and
 * everything still in flight. More shades would be a legend nobody asked for.
 */
function statusTone(status: QuestStatus): {
  pill: { backgroundColor: string };
  text: { color: string };
} {
  if (status === "paid" || status === "completed") {
    return {
      pill: { backgroundColor: "#e3f8e9" },
      text: { color: "#1f7a3f" },
    };
  }
  if (status === "cancelled" || status === "expired") {
    return {
      pill: { backgroundColor: "#f0f0f3" },
      text: { color: colors.textTertiary },
    };
  }
  return {
    pill: { backgroundColor: colors.primaryLight },
    text: { color: colors.primary },
  };
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  content: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 32 },
  contentEmpty: { flexGrow: 1 },
  header: { gap: 2, paddingBottom: 16 },
  title: {
    fontSize: 20,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
  },
  subtitle: {
    fontSize: 12,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  segments: {
    flexDirection: "row",
    gap: 6,
    marginTop: 12,
    padding: 3,
    borderRadius: 999,
    backgroundColor: colors.surface,
  },
  segment: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 7,
    borderRadius: 999,
  },
  segmentActive: {
    backgroundColor: colors.background,
    // A shadow rather than a border: the active pill sits on the grey track the
    // way the platform's own segmented control does.
    shadowColor: "#000",
    shadowOpacity: 0.08,
    shadowRadius: 4,
    shadowOffset: { width: 0, height: 1 },
    elevation: 1,
  },
  segmentText: {
    fontSize: 13,
    fontWeight: "500",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  segmentTextActive: { color: colors.textPrimary },
  row: {
    gap: 6,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: "#e5e7ec",
  },
  rowHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 12,
  },
  pill: { borderRadius: 999, paddingVertical: 3, paddingHorizontal: 10 },
  pillText: {
    fontSize: 11,
    fontWeight: "600",
    fontFamily: Fonts?.sans,
  },
  amount: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  rowTitle: {
    fontSize: 15,
    lineHeight: 20,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  rowMeta: {
    fontSize: 12,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  spinner: { marginTop: 32 },
  footer: { marginTop: 16 },
  footerError: {
    marginTop: 16,
    fontSize: 12,
    textAlign: "center",
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  end: {
    marginTop: 20,
    fontSize: 11,
    textAlign: "center",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  errorCard: {
    gap: 12,
    padding: 16,
    borderRadius: 16,
    backgroundColor: "#fff4f3",
  },
  errorText: {
    fontSize: 13,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  empty: { flex: 1, alignItems: "center", justifyContent: "center", gap: 8 },
  emptyTitle: {
    fontSize: 15,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  emptyBody: {
    fontSize: 13,
    lineHeight: 19,
    textAlign: "center",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
});
