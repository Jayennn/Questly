import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { request } from "./api";
import type {
  BankAccount,
  BankAccountList,
  Gamification,
  Quest,
  QuestPage,
  StatementPage,
  TopUp,
  User,
  VerificationSubmission,
  VerificationSubmit,
  VerificationView,
  Wallet,
  Withdrawal,
} from "./types";

/**
 * Server state, one hook per read or write.
 *
 * Query keys are centralised so an invalidation cannot miss a cache entry by
 * spelling the key differently — the usual way stale data survives a mutation.
 */

export const queryKeys = {
  me: ["users", "me"] as const,
  // Deliberately not `["wallet"]`: invalidation matches by prefix, so a bare
  // `["wallet"]` would also invalidate every top-up and withdrawal query — and
  // since each poll invalidates the balance when it sees a terminal state, that
  // would make every poll trigger the next one, forever.
  wallet: ["wallet", "balance"] as const,
  // Its own key rather than a bare `["wallet"]` for the reason above: the
  // statement is a separate read that must not be pulled by the balance's
  // invalidations unless the ledger actually changed.
  statement: ["wallet", "statement"] as const,
  topUp: (id: string) => ["wallet", "top-ups", id] as const,
  bankAccounts: ["wallet", "bank-accounts"] as const,
  withdrawal: (id: string) => ["wallet", "withdrawals", id] as const,
  myQuests: ["quests", "mine"] as const,
  quest: (id: string) => ["quests", "detail", id] as const,
  guild: (latitude: number, longitude: number) =>
    ["quests", "guild", latitude, longitude] as const,
  gamification: ["gamification", "me"] as const,
  verification: ["users", "me", "verification"] as const,
};

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => request<User>("/users/me/"),
    // The session provider seeds this on sign-in, and nothing else in the app
    // changes it, so a refetch on every mount would be waste.
    staleTime: 60_000,
  });
}

/**
 * The caller's own quests, in every status.
 *
 * No coordinates: `scope=mine` has no radius to apply, which is why it is a
 * separate query from the Guild rather than the same one with a flag.
 */
export function useMyQuests() {
  return useQuery({
    queryKey: queryKeys.myQuests,
    queryFn: () => request<QuestPage>("/quests/?scope=mine"),
    staleTime: 30_000,
  });
}

/**
 * The Guild: open quests within 2 km of a position.
 *
 * The position is part of the key, so moving re-queries instead of serving rows
 * measured from somewhere else. Disabled until a position exists, because the
 * endpoint answers 400 without one.
 */
export function useGuild(position: { latitude: number; longitude: number } | null) {
  return useQuery({
    queryKey: queryKeys.guild(position?.latitude ?? 0, position?.longitude ?? 0),
    queryFn: () =>
      request<QuestPage>(
        `/quests/?latitude=${position!.latitude}&longitude=${position!.longitude}`,
      ),
    enabled: position !== null,
    staleTime: 30_000,
  });
}

/**
 * One quest as this viewer may see it.
 *
 * A separate query from the Guild because the detail endpoint is the only one
 * that carries the caller's own application, and because it needs no position —
 * so a screen opened from a link still has something to show.
 */
export function useQuest(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.quest(id ?? ""),
    queryFn: () => request<Quest>(`/quests/${id}/`),
    enabled: Boolean(id),
    // Short, because the row moves through its lifecycle while the screen is
    // open and a stale status would offer an action the server has retired.
    staleTime: 15_000,
  });
}

/** What `POST /quests/<id>/apply/` answers: the application, plus the quest it changed. */
export interface ApplyResult {
  application: { id: string; status: string; applied_at: string };
  quest: {
    id: string;
    status: string;
    my_role: string;
    application_count: number;
  };
}

/**
 * Apply to a quest.
 *
 * No optimistic update: whether this caller may apply at all — level, own quest,
 * verification, an application already live — is decided by the server, and an
 * "Applied" badge that a rejection then contradicts is worse than the latency.
 */
export function useApplyToQuest() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, message }: { id: string; message?: string }) =>
      request<ApplyResult>(`/quests/${id}/apply/`, {
        method: "POST",
        body: { message: message ?? "" },
      }),
    onSuccess: (_result, { id }) => {
      // Every quest list carries this quest's status and the viewer's role in
      // it, so the prefix is invalidated rather than one key.
      void queryClient.invalidateQueries({ queryKey: queryKeys.quest(id) });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
    },
  });
}

/**
 * XP, level, Trust Score and badges, recomputed by the server on every read.
 *
 * Separate from `useMe()` because the user row's `level` is a cached column
 * while this is arithmetic over the caller's quests; showing the cached one next
 * to a badge derived from this would let the two disagree.
 */
export function useGamification() {
  return useQuery({
    queryKey: queryKeys.gamification,
    queryFn: () => request<Gamification>("/gamification/me/"),
    staleTime: 60_000,
  });
}

/**
 * The caller's latest verification request, or `null` when they never sent one.
 *
 * `null` is a real answer here, not an empty object: the endpoint returns it for
 * an account with no submission, and the screen's "Not started" state is exactly
 * that absence.
 */
export function useVerification() {
  return useQuery({
    queryKey: queryKeys.verification,
    queryFn: () => request<VerificationView | null>("/users/me/verification/"),
    // A decision is made by an administrator in another process, so a fresh read
    // on focus is what tells the user their standing changed.
    staleTime: 15_000,
  });
}

/**
 * Send an identity document for review.
 *
 * Multipart because the document is bytes: base64 in a JSON body would inflate
 * it by a third and hold the whole image in memory as a string. The server
 * re-encodes the image, so the declared content type is a hint rather than the
 * thing it trusts.
 */
export function useSubmitVerification() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ legal_name, id_number, birth_date, document }: VerificationSubmit) => {
      const form = new FormData();
      form.append("document_type", "ktp");
      form.append("legal_name", legal_name);
      form.append("id_number", id_number);
      form.append("birth_date", birth_date);
      // Web hands over a real `File`; a device has only a URI, which React
      // Native's FormData understands and the browser's does not.
      if (document.file) {
        form.append("file", document.file);
      } else {
        form.append("file", {
          uri: document.uri,
          name: document.name,
          type: document.type,
        } as unknown as Blob);
      }

      return request<VerificationSubmission>("/users/me/verification/", {
        method: "POST",
        body: form,
      });
    },
    onSuccess: () => {
      // The account's standing moved to `pending_review`, so both the submission
      // and the user row are stale.
      void queryClient.invalidateQueries({ queryKey: queryKeys.verification });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

export interface ProfileUpdate {
  username?: string;
  phone_number?: string;
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (changes: ProfileUpdate) =>
      request<User>("/users/me/", { method: "PATCH", body: changes }),
    onSuccess: (user) => {
      // The response is the updated profile, so it can replace the cache entry
      // directly instead of triggering a second read.
      queryClient.setQueryData(queryKeys.me, user);
    },
  });
}

/**
 * The caller's balance, derived from the ledger server-side.
 *
 * `held_balance` is money committed to quests that have not finished, so the
 * card shows `available_balance`: the figure a user can actually spend.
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
 * statement showing postings the balance has already moved past, which reads as
 * a bug to anyone reconciling the two on screen.
 */
function invalidateLedger(queryClient: QueryClient): void {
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

/**
 * Ask for a payable QRIS code.
 *
 * The response is not money: it is a code to scan. The balance changes only when
 * the gateway tells the backend it settled, which is why nothing here touches the
 * wallet cache optimistically — a top-up shown as credited before it settled
 * would be a lie the user could act on.
 */
export function useCreateTopUp() {
  return useMutation({
    mutationFn: (amount: number) =>
      request<TopUp>("/wallet/top-ups/", {
        method: "POST",
        body: { amount },
      }),
  });
}

/**
 * Poll one top-up until it settles.
 *
 * Polling rather than a socket: the only event is "paid", it arrives within
 * seconds of the user finishing on the gateway's page, and a query that stops
 * itself costs far less than a connection to keep alive.
 */
export function useTopUpStatus(id: string | null) {
  const queryClient = useQueryClient();

  return useQuery({
    queryKey: queryKeys.topUp(id ?? ""),
    queryFn: async () => {
      const topUp = await request<TopUp>(`/wallet/top-ups/${id}/`);
      if (topUp.status === "paid") {
        // The balance changed on the server; the cached one is now wrong.
        invalidateLedger(queryClient);
      }
      return topUp;
    },
    enabled: id !== null,
    // Stop once the outcome is known: `paid`, `expired` and `failed` are all
    // terminal, and continuing to poll a settled top-up is pure waste.
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === undefined || status === "pending" ? 2000 : false;
    },
  });
}

/**
 * Mark a top-up paid without money moving. Sandbox only.
 *
 * The sandbox returns a placeholder QR string that no scanner can read, so
 * without this the demo loop never reaches `paid`. The backend refuses this
 * outside test mode, and answers 404 rather than 403 so the route is not
 * discoverable by probing.
 *
 * The ledger is invalidated here rather than left to `useTopUpStatus`: the
 * simulation settles inside the request (the backend polls the gateway and posts
 * the credit before answering), and the screen holds the returned `paid` row, so
 * the poll is disabled the moment this resolves. Relying on it would leave the
 * balance and the statement showing the pre-top-up ledger.
 */
export function useSimulateTopUp() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      request<TopUp>(`/wallet/top-ups/${id}/simulate/`, { method: "POST" }),
    onSuccess: () => {
      invalidateLedger(queryClient);
    },
  });
}

/** What a withdrawal needs from the caller. The server re-validates both. */
export interface WithdrawalRequest {
  amount: number;
  /**
   * A saved destination, never an inline one.
   *
   * The account was checked when it was saved, so the request cannot carry a
   * number the platform has never seen — which is what a mistyped inline body is.
   */
  bank_account_id: string;
}

/** What saving a destination needs. The server compares the name to the KTP. */
export interface BankAccountRequest {
  bank_code: string;
  account_number: string;
  account_holder_name: string;
}

/**
 * The caller's saved destinations.
 *
 * No polling: nothing in the app changes this except the two mutations below,
 * which invalidate it. Unpaginated on the server because a person saves a
 * handful.
 */
export function useBankAccounts() {
  return useQuery({
    queryKey: queryKeys.bankAccounts,
    queryFn: () => request<BankAccountList>("/wallet/bank-accounts/"),
    staleTime: 60_000,
  });
}

/**
 * Save a destination, checked against the verified legal name.
 *
 * A name that does not match is refused here rather than at withdrawal time, so
 * the user finds out while they can still correct it — instead of after the funds
 * have been reserved and the gateway has been asked.
 */
export function useCreateBankAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (body: BankAccountRequest) =>
      request<BankAccount>("/wallet/bank-accounts/", {
        method: "POST",
        body,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.bankAccounts });
    },
  });
}

/**
 * Remove a saved destination.
 *
 * Safe at any time: a payout copied the destination onto itself when it was
 * created, so deleting the saved account cannot rewrite where money went.
 */
export function useDeleteBankAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      request<{ id: string }>(`/wallet/bank-accounts/${id}/`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.bankAccounts });
    },
  });
}

/**
 * Ask the bank to put money in an account.
 *
 * The server reserves the funds before it talks to the gateway, so a successful
 * response has already moved the balance into clearing. The wallet cache is
 * therefore stale whatever happens next, which is why it is invalidated on
 * success rather than waiting for the payout to settle.
 */
export function useCreateWithdrawal() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (body: WithdrawalRequest) =>
      request<Withdrawal>("/wallet/withdrawals/", {
        method: "POST",
        body,
      }),
    onSuccess: () => {
      // The reserve posting is already in the ledger, so the statement is stale
      // for the same reason the balance is.
      invalidateLedger(queryClient);
    },
  });
}

/**
 * Poll one withdrawal until the bank has answered.
 *
 * The same shape as the top-up poll: `processing` is the only non-terminal
 * state, and `succeeded`, `failed` and `reversed` all mean the money is no
 * longer in flight — two of them because it came back.
 */
export function useWithdrawalStatus(id: string | null) {
  const queryClient = useQueryClient();

  return useQuery({
    queryKey: queryKeys.withdrawal(id ?? ""),
    queryFn: async () => {
      const withdrawal = await request<Withdrawal>(
        `/wallet/withdrawals/${id}/`,
      );
      if (withdrawal.status !== "processing") {
        // The reversal or settle posting changed the balance.
        invalidateLedger(queryClient);
      }
      return withdrawal;
    },
    enabled: id !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === undefined || status === "processing" ? 2000 : false;
    },
  });
}

/**
 * Finish a withdrawal without a real payout. Sandbox only.
 *
 * The sandbox account has no domestic bank payout channel, so a payout asked for
 * there never settles on its own. The backend refuses this outside test mode and
 * answers 404, and `Withdrawal.simulatable` says which mode the server is in.
 */
export function useSimulateWithdrawal() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      outcome,
    }: {
      id: string;
      outcome: "succeed" | "fail";
    }) =>
      request<Withdrawal>(`/wallet/withdrawals/${id}/simulate/`, {
        method: "POST",
        body: { outcome },
      }),
    onSuccess: (withdrawal) => {
      // A failure gives the money back, and the screen stops polling once the
      // row it holds is terminal — so the balance refresh has to happen here
      // rather than in the poll.
      queryClient.setQueryData(queryKeys.withdrawal(withdrawal.id), withdrawal);
      invalidateLedger(queryClient);
    },
  });
}
