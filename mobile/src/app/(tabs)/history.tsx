import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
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
import { useMyQuests } from "@/lib/queries";
import type { Quest, QuestStatus } from "@/lib/types";

/**
 * The quests this account has published, newest first.
 *
 * Read from `quests/?scope=mine`, which filters on `quest_giver` — so this is the
 * history of what the caller asked others to do, not of work they took on. There
 * is no endpoint for the latter: `scope=assigned` is refused by the backend with
 * "not available until assignments exist". The empty state says "published" for
 * that reason; do not reword it to "missions you ran".
 *
 * Every status is included, because the point of a history is what happened to
 * each quest — `open` is still in progress, `paid` finished, `cancelled` and
 * `expired` ended without a payout. The row prints the status rather than
 * filtering by it, and nothing here computes a total: the count is the server's.
 */
export default function HistoryScreen() {
  const { data, isPending, error, refetch, isRefetching } = useMyQuests();

  const quests = data?.results ?? [];
  const total = data?.count ?? 0;
  // `scope=mine` is a plain first-page read, so the tab cannot page. Saying how
  // many were left out is the difference between a limited list and a wrong one.
  const truncated = total > quests.length;

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <FlatList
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
          </View>
        }
        renderItem={({ item }) => <QuestRow quest={item} />}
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
              <Text style={styles.emptyTitle}>No quests yet</Text>
              <Text style={styles.emptyBody}>
                Quests you publish will appear here, with the status each one
                ended in.
              </Text>
            </View>
          )
        }
        ListFooterComponent={
          truncated ? (
            <Text style={styles.end}>
              Showing the {quests.length} most recent of {total}.
            </Text>
          ) : quests.length > 0 ? (
            <Text style={styles.end}>That is every quest you have published.</Text>
          ) : undefined
        }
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

/** One published quest: what it was, what it paid, and how it ended. */
function QuestRow({ quest }: { quest: Quest }) {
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

      <Text style={styles.rowMeta}>
        {CATEGORY_LABELS[quest.category]} · Published{" "}
        {formatDate(quest.created_at)}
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
