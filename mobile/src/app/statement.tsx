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
  EVENT_TYPE_LABELS,
  formatRupiah,
  formatSignedRupiah,
} from "@/lib/format";
import { useStatement } from "@/lib/queries";
import type { StatementRow } from "@/lib/types";

/**
 * The wallet statement: every posting to the caller's ledger, newest first.
 *
 * This is the same ledger the balance is derived from, not a list of quests — a
 * hold, its release, the commission and a withdrawal are four separate rows
 * because they are four separate movements of money. Each row carries the
 * balance that followed it, so the newest row's figure is the number the wallet
 * card shows; if the two ever disagree, the ledger is the one that is right.
 *
 * Read from `wallet/transactions/`, which pages the list server-side. Nothing
 * here computes a balance, a total, or a running figure: the server replays the
 * entries and sends the result, and a second implementation here is a second
 * answer waiting to differ.
 */
export default function StatementScreen() {
  const {
    data,
    isPending,
    error,
    refetch,
    isRefetching,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useStatement();

  const rows = data?.pages.flatMap((page) => page.results) ?? [];
  const total = data?.pages[0]?.count ?? 0;

  return (
    <SafeAreaView style={styles.container} edges={["top", "bottom"]}>
      <FlatList
        data={rows}
        keyExtractor={(row) => String(row.seq)}
        contentContainerStyle={[
          styles.content,
          rows.length === 0 && styles.contentEmpty,
        ]}
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <View style={styles.header}>
            <View style={styles.headerRow}>
              <Pressable
                style={styles.backButton}
                onPress={() => {
                  // A deep link into this route has nothing behind it, so the
                  // profile is the honest destination rather than a `back()`
                  // that does nothing.
                  if (router.canGoBack()) {
                    router.back();
                  } else {
                    router.replace("/profile");
                  }
                }}
                hitSlop={8}
                accessibilityRole="button"
                accessibilityLabel="Go back"
              >
                <Ionicons name="arrow-back" size={18} color={colors.textPrimary} />
              </Pressable>
              <Text style={styles.title}>Transaction History</Text>
            </View>
            {total > 0 ? (
              <Text style={styles.subtitle}>
                {total === 1 ? "1 posting" : `${total} postings`}
              </Text>
            ) : null}
          </View>
        }
        renderItem={({ item }) => <StatementItem row={item} />}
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
                name="receipt-outline"
                size={28}
                color={colors.textTertiary}
              />
              <Text style={styles.emptyTitle}>No transactions yet</Text>
              <Text style={styles.emptyBody}>
                A top-up, a quest payment or a withdrawal will appear here.
              </Text>
            </View>
          )
        }
        ListFooterComponent={
          isFetchingNextPage ? (
            <ActivityIndicator color={colors.primary} style={styles.footer} />
          ) : error && rows.length > 0 ? (
            /*
              A page that failed after the first one left rows on screen, so the
              empty-state error never renders. Without this line the list would
              simply stop and look complete.
            */
            <Text style={styles.footerError}>{describeError(error)}</Text>
          ) : !hasNextPage && rows.length > 0 ? (
            <Text style={styles.end}>That is the whole statement.</Text>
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

/** One posting: what happened, when, for how much, and the balance after it. */
function StatementItem({ row }: { row: StatementRow }) {
  const credit = row.direction === "credit";

  return (
    <View style={styles.row}>
      <View style={styles.rowText}>
        <Text style={styles.rowTitle}>{EVENT_TYPE_LABELS[row.event_type]}</Text>
        <Text style={styles.rowDate}>{formatTimestamp(row.created_at)}</Text>
      </View>

      <View style={styles.rowAmounts}>
        <Text style={[styles.amount, credit ? styles.amountCredit : null]}>
          {formatSignedRupiah(row.signed_amount)}
        </Text>
        {/*
          The balance after this posting, printed as the server computed it.
          Formatted by the same helper the wallet card uses, so the two screens
          cannot print one balance two ways.
        */}
        <Text style={styles.balanceAfter}>
          Balance {formatRupiah(Number(row.balance_after))}
        </Text>
      </View>
    </View>
  );
}

/** `2026-11-16T09:21:59.529142+00:00` as `16 Nov 2026, 16:21`. */
function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  content: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 32 },
  contentEmpty: { flexGrow: 1 },
  header: { gap: 2, paddingBottom: 16 },
  headerRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  backButton: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: "center",
    justifyContent: "center",
  },
  title: {
    fontSize: 20,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
  },
  subtitle: {
    fontSize: 12,
    paddingLeft: 40,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  row: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: "#e5e7ec",
  },
  rowText: { flex: 1, gap: 2 },
  rowTitle: {
    fontSize: 14,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  rowDate: {
    fontSize: 12,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  rowAmounts: { alignItems: "flex-end", gap: 2 },
  amount: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  amountCredit: { color: colors.success },
  balanceAfter: {
    fontSize: 11,
    color: colors.textTertiary,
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
