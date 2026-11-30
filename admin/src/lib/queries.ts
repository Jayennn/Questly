import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { request } from "@/lib/api";
import type {
  AdminWithdrawalRow,
  Page,
  QuestModerationDetail,
  ReportDetail,
  ReportedQuestRow,
  ReportedUserRow,
  ReportQueuePage,
  UserModerationDetail,
  VerificationDetail,
  VerificationQueueRow,
} from "@/lib/types";

/**
 * Every server-state hook the console uses.
 *
 * One file, because the console has one surface and the keys are the part that
 * has to stay consistent: invalidation matches by prefix, so a key written
 * inline at a call site is a list that silently stops refreshing. Spell every
 * key through `queryKeys`.
 *
 * Paths are version-relative — `request()` prepends `/api/v1` — and end with a
 * slash. Query values go in `params` so axios encodes them.
 */

export const queryKeys = {
  health: ["health"] as const,

  verifications: (filters: VerificationFilters) =>
    ["admin", "verifications", filters] as const,
  verification: (id: string | null) => ["admin", "verification", id] as const,

  reports: (filters: ReportFilters) => ["admin", "reports", filters] as const,
  report: (id: string | null) => ["admin", "report", id] as const,

  reportedQuests: (page: number) => ["admin", "reported-quests", page] as const,
  reportedQuest: (id: string | null) => ["admin", "reported-quest", id] as const,

  reportedUsers: (page: number) => ["admin", "reported-users", page] as const,
  reportedUser: (id: string | null) => ["admin", "reported-user", id] as const,

  withdrawals: (filters: WithdrawalFilters) =>
    ["admin", "withdrawals", filters] as const,
};

// ------------------------------------------------------------------ filters

export interface VerificationFilters {
  status: string;
  /** `""` for both lists, `"true"` for mine, `"false"` for unclaimed. */
  claimed: string;
  page: number;
}

export interface ReportFilters {
  status: string;
  page: number;
}

export interface WithdrawalFilters {
  /** `""` lists every status, which is what an operator checking one payout needs. */
  status: string;
  page: number;
}

/** Drop empty filters so the server applies its documented defaults. */
function params(filters: Record<string, string | number>): Record<string, string> {
  return Object.fromEntries(
    Object.entries(filters)
      .filter(([, value]) => value !== "")
      .map(([key, value]) => [key, String(value)]),
  );
}

// ------------------------------------------------------------------- health

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => request<{ status: string }>("/health/"),
  });
}

// ------------------------------------------------------------- verification

export function useVerificationQueue(filters: VerificationFilters) {
  return useQuery({
    queryKey: queryKeys.verifications(filters),
    queryFn: () =>
      request<Page<VerificationQueueRow>>("/admin/verifications/", {
        params: params({
          status: filters.status,
          claimed: filters.claimed,
          page: filters.page,
        }),
      }),
  });
}

/**
 * One submission, with the identity number and a short-lived signed URL.
 *
 * Disabled until a submission is selected: the read is refused unless the caller
 * holds the claim, and `claimVerification` is what obtains it.
 */
export function useVerificationDetail(id: string | null) {
  return useQuery({
    queryKey: queryKeys.verification(id),
    queryFn: () =>
      request<VerificationDetail>(`/admin/verifications/${id}/`, {
        // Every read mints a new signed URL *and* writes a `ktp_document_viewed`
        // audit row, so a cached response is wrong twice over: it hands back a
        // link that may already have expired, and it hides an issuance the audit
        // trail is supposed to record. `no-store` also keeps the document URL out
        // of the browser's disk cache.
        headers: { "Cache-Control": "no-store" },
      }),
    enabled: id !== null,
    // A signed URL is issued per read and expires in minutes; keeping a stale one
    // on screen would show a broken image rather than a fresh document.
    staleTime: 0,
    gcTime: 0,
  });
}

/** E-63: take the exclusive, expiring lease that authorizes the detail read. */
export function useClaimVerification() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      request(`/admin/verifications/${id}/claim/`, { method: "POST" }),
    onSuccess: () => invalidate(queryClient, ["admin", "verifications"]),
  });
}

export function useApproveVerification() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      request(`/admin/verifications/${id}/approve/`, {
        method: "POST",
        // Required by the API, and required to be true: the flag is the
        // reviewer's assertion that the typed name is the name on the document.
        data: { name_matches_document: true },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

export function useRejectVerification() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      request(`/admin/verifications/${id}/reject/`, {
        method: "POST",
        data: { reason },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

// ------------------------------------------------------------------ reports

export function useReportQueue(filters: ReportFilters) {
  return useQuery({
    queryKey: queryKeys.reports(filters),
    queryFn: () =>
      request<ReportQueuePage>("/admin/reports/", {
        params: params({ status: filters.status, page: filters.page }),
      }),
  });
}

export function useReportDetail(id: string | null) {
  return useQuery({
    queryKey: queryKeys.report(id),
    queryFn: () => request<ReportDetail>(`/admin/reports/${id}/`),
    enabled: id !== null,
  });
}

/** E-44: route a report to the flow that can decide it. */
export function useForwardReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      destination,
      note,
    }: {
      id: string;
      destination: "quest_moderation" | "user_moderation";
      note: string;
    }) =>
      request(`/admin/reports/${id}/forward/`, {
        method: "POST",
        data: { destination, note },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

/** E-45: judge a report unfounded. */
export function useRejectReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      request(`/admin/reports/${id}/reject/`, {
        method: "POST",
        data: { reason },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

// ----------------------------------------------------------- quest moderation

export function useReportedQuests(page: number) {
  return useQuery({
    queryKey: queryKeys.reportedQuests(page),
    queryFn: () =>
      request<Page<ReportedQuestRow>>("/admin/quests/reported/", {
        params: { page: String(page) },
      }),
  });
}

export function useReportedQuest(id: string | null) {
  return useQuery({
    queryKey: queryKeys.reportedQuest(id),
    queryFn: () => request<QuestModerationDetail>(`/admin/quests/${id}/`),
    enabled: id !== null,
  });
}

/** E-56: soft-delete a violating quest, refunding only if it still holds funds. */
export function useDeleteQuest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      request(`/admin/quests/${id}/`, {
        method: "DELETE",
        data: { reason },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

// ------------------------------------------------------------ user moderation

export function useReportedUsers(page: number) {
  return useQuery({
    queryKey: queryKeys.reportedUsers(page),
    queryFn: () =>
      request<Page<ReportedUserRow>>("/admin/users/reported/", {
        params: { page: String(page) },
      }),
  });
}

export function useReportedUser(id: string | null) {
  return useQuery({
    queryKey: queryKeys.reportedUser(id),
    queryFn: () => request<UserModerationDetail>(`/admin/users/${id}/moderation/`),
    enabled: id !== null,
  });
}

/** E-59: stop an account from transacting, reversibly. */
export function useSuspendUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      request(`/admin/users/${id}/suspend/`, {
        method: "POST",
        data: { reason },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

/** E-60: close the account and resolve what other people were waiting on. */
export function useBanUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      request(`/admin/users/${id}/ban/`, {
        method: "POST",
        data: { reason },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

/** E-64: restore operating access. Requires one of the five locked reason codes. */
export function useLiftSanction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      reason,
      reasonCode,
    }: {
      id: string;
      reason: string;
      reasonCode: string;
    }) =>
      request(`/admin/users/${id}/sanction/lift/`, {
        method: "POST",
        data: { reason, sanction_reason_code: reasonCode },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

// --------------------------------------------------------------- withdrawals

export function useAdminWithdrawals(filters: WithdrawalFilters) {
  return useQuery({
    queryKey: queryKeys.withdrawals(filters),
    queryFn: () =>
      request<Page<AdminWithdrawalRow>>("/admin/withdrawals/", {
        // `status` is passed even when empty: on this endpoint an absent status
        // means "the queue as normally read" (`processing`) while a present but
        // empty one means "every row regardless of state". Dropping the empty
        // value would make the All tab silently show only in-flight payouts.
        params: { status: filters.status, page: String(filters.page) },
      }),
  });
}

/**
 * Refresh every admin query under `prefix`.
 *
 * A decision moves several lists at once — banning an account closes its quests
 * and releases its assignments, and deleting a quest clears a reported row — so
 * invalidating the one list on screen would leave the others stale.
 */
function invalidate(queryClient: QueryClient, prefix: readonly unknown[]): void {
  void queryClient.invalidateQueries({ queryKey: prefix });
}
