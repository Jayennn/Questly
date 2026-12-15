import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { ActivityIndicator, FlatList, RefreshControl } from "react-native";

import {
  AppHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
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
    <Screen
      edges={["top", "bottom"]}
      scroll={false}
      header={
        <AppHeader
          align="left"
          title="Transaction History"
          onBack={() => {
            // A deep link into this route has nothing behind it, so the
            // profile is the honest destination rather than a `back()`
            // that does nothing.
            if (router.canGoBack()) {
              router.back();
            } else {
              router.replace("/profile");
            }
          }}
        />
      }
    >
      <FlatList
        data={rows}
        keyExtractor={(row) => String(row.seq)}
        contentContainerClassName={
          rows.length === 0 ? LAYOUT.listContentEmpty : LAYOUT.listContent
        }
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          total > 0 ? (
            <Text size="xs" className="pb-4 text-muted-foreground">
              {`${total} transaksi`}
            </Text>
          ) : undefined
        }
        renderItem={({ item }) => <StatementItem row={item} />}
        ListEmptyComponent={
          isPending ? (
            <StatusBlock variant="loading" />
          ) : error ? (
            <StatusBlock
              variant="error"
              error={error}
              title="Could not load your statement"
              onRetry={() => void refetch()}
            />
          ) : (
            <StatusBlock
              variant="empty"
              icon="receipt-outline"
              title="No transactions yet"
              body="Riwayat top-up, pembayaran quest, dan penarikan dana akan muncul di sini."
            />
          )
        }
        ListFooterComponent={
          isFetchingNextPage ? (
            <ActivityIndicator color={colors.primary} className="mt-4" />
          ) : error && rows.length > 0 ? (
            /*
              A page that failed after the first one left rows on screen, so the
              empty-state error never renders. Without this line the list would
              simply stop and look complete.
            */
            <Text size="xs" className="mt-4 text-center text-destructive">
              {describeError(error)}
            </Text>
          ) : !hasNextPage && rows.length > 0 ? (
            <Text size="2xs" className="mt-5 text-center text-tertiary-foreground">
              Semua riwayat transaksi sudah ditampilkan.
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
    </Screen>
  );
}

/** One posting: what happened, when, for how much, and the balance after it. */
function StatementItem({ row }: { row: StatementRow }) {
  const credit = row.direction === "credit";

  return (
    <SurfaceCard className="flex-row items-center gap-3">
      <Box
        className={`h-10 w-10 items-center justify-center rounded-2xl ${
          credit ? "bg-success/15" : "bg-secondary"
        }`}
      >
        <Ionicons
          name={credit ? "arrow-down-outline" : "arrow-up-outline"}
          size={19}
          color={credit ? colors.success : colors.textSecondary}
        />
      </Box>

      <VStack className="min-w-0 flex-1 gap-0.5">
        <Text size="md" className="font-semibold text-foreground" numberOfLines={1}>
          {EVENT_TYPE_LABELS[row.event_type]}
        </Text>
        <Text size="xs" className="text-muted-foreground">
          {formatTimestamp(row.created_at)}
        </Text>
      </VStack>

      <VStack className="shrink-0 items-end gap-0.5">
        <Text
          size="md"
          bold
          className={credit ? "text-success" : "text-foreground"}
          numberOfLines={1}
        >
          {formatSignedRupiah(row.signed_amount)}
        </Text>
        {/*
          The balance after this posting, printed as the server computed it.
          Formatted by the same helper the wallet card uses, so the two screens
          cannot print one balance two ways.
        */}
        <Text size="xs" className="text-muted-foreground">
          Saldo {formatRupiah(Number(row.balance_after))}
        </Text>
      </VStack>
    </SurfaceCard>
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
