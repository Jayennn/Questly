import { useInfiniteQuery, useQuery, type QueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type { StatementPage, Wallet } from "../types";
import { queryKeys } from "./keys";

/**
 * The balance and the ledger behind it.
 *
 * These two are one reading of one ledger, so they are invalidated together — see
 * `invalidateLedger`. Every module that moves money imports it from here rather
 * than invalidating the balance alone.
 */

/**
 * The caller's balance, derived from the ledger server-side.
 *
 * `held_balance` is money committed to quests that have not finished, so the card
 * shows `available_balance`: the figure a user can actually spend.
 */
export function useWallet() {
  return useQuery({
    queryKey: queryKeys.wallet,
    queryFn: () => request<Wallet>("/wallet/"),
    staleTime: 15_000,
  });
}

/** How many postings one page of the statement holds. */
const STATEMENT_PAGE_SIZE = 20;

/**
 * Mark the balance and the statement stale together.
 *
 * They are two readings of one ledger. Invalidating only the balance leaves the
 * statement showing postings the balance has already moved past, which reads as a
 * bug to anyone reconciling the two on screen.
 */
export function invalidateLedger(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: queryKeys.wallet });
  void queryClient.invalidateQueries({ queryKey: queryKeys.statement });
}

/**
 * The ledger behind the balance, newest first, a page at a time.
 *
 * Paged rather than fetched whole because an active account accumulates one row
 * per posting and never deletes them. `balance_after` on each row is computed by
 * replaying the ledger server-side, so the newest row's figure is the same number
 * `useWallet()` reports — which is what lets a reader reconcile the list by eye.
 */
export function useStatement() {
  return useInfiniteQuery({
    queryKey: queryKeys.statement,
    queryFn: ({ pageParam }) =>
      request<StatementPage>("/wallet/transactions/", {
        params: { page: pageParam, page_size: STATEMENT_PAGE_SIZE },
      }),
    initialPageParam: 1,
    // The server answers 404 for a page past the end, so the guard is the count
    // it already returned rather than an optimistic "try one more".
    getNextPageParam: (last) => {
      const seen = last.page * last.page_size;
      return seen < last.count ? last.page + 1 : undefined;
    },
    staleTime: 15_000,
  });
}
