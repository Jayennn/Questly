import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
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
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <FlatList
        data={rows}
        keyExtractor={(row) => String(row.seq)}
        contentContainerClassName={
          rows.length === 0 ? "grow px-4 pt-2 pb-8" : "px-4 pt-2 pb-8"
        }
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <VStack className="gap-0.5 pb-4">
            <HStack className="items-center gap-2">
              <Pressable
                className="h-8 w-8 items-center justify-center rounded-full"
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
                <Ionicons
                  name="arrow-back"
                  size={18}
                  color={colors.textPrimary}
                />
              </Pressable>
              <Heading
                size="2xl"
                bold
                className="tracking-tight text-foreground"
              >
                Transaction History
              </Heading>
            </HStack>
            {total > 0 ? (
              <Text size="xs" className="pl-10 text-muted-foreground">
                {total === 1 ? "1 posting" : `${total} postings`}
              </Text>
            ) : null}
          </VStack>
        }
        renderItem={({ item }) => <StatementItem row={item} />}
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
            // `View` rather than `VStack`: VirtualizedList clones the empty
            // component with a style array, and on web `VStack` is a raw `div`.
            <View className="flex-1 items-center justify-center gap-2">
              <Ionicons
                name="receipt-outline"
                size={28}
                color={colors.textTertiary}
              />
              <Text size="md" className="font-medium text-foreground">
                No transactions yet
              </Text>
              <Text
                size="sm"
                className="text-center leading-relaxed text-tertiary-foreground"
              >
                A top-up, a quest payment or a withdrawal will appear here.
              </Text>
            </View>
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
              That is the whole statement.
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

/** One posting: what happened, when, for how much, and the balance after it. */
function StatementItem({ row }: { row: StatementRow }) {
  const credit = row.direction === "credit";

  return (
    <HStack className="items-center gap-3 border-b border-input py-3">
      <VStack className="min-w-0 flex-1 gap-0.5">
        <Text size="sm" className="font-medium text-foreground" numberOfLines={1}>
          {EVENT_TYPE_LABELS[row.event_type]}
        </Text>
        <Text size="xs" className="text-muted-foreground">
          {formatTimestamp(row.created_at)}
        </Text>
      </VStack>

      <VStack className="shrink-0 items-end gap-0.5">
        <Text
          size="sm"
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
        <Text size="2xs" className="text-tertiary-foreground">
          Balance {formatRupiah(Number(row.balance_after))}
        </Text>
      </VStack>
    </HStack>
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
