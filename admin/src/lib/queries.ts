import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { request } from "@/lib/api";
import type {
  AdminDirectoryRow,
  AdminWithdrawalRow,
  ReconciliationOutcome,
  AuditLogRow,
  Page,
  QuestEvidenceList,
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
  // One key for every queue count, because the sidebar and the dashboard read
  // the same numbers and a second key would be a second set of requests.
  counts: ["admin", "counts"] as const,
  recentActivity: (limit: number) =>
    ["admin", "recent-activity", limit] as const,

  verifications: (filters: VerificationFilters) =>
    ["admin", "verifications", filters] as const,
  verification: (id: string | null) => ["admin", "verification", id] as const,

  reports: (filters: ReportFilters) => ["admin", "reports", filters] as const,
  report: (id: string | null) => ["admin", "report", id] as const,

  reportedQuests: (page: number) => ["admin", "reported-quests", page] as const,
  reportedQuest: (id: string | null) => ["admin", "reported-quest", id] as const,
  // The quest's completion photos, read with the admin's token. Its own key
  // because removal invalidates the listing without touching the quest detail.
  questEvidence: (id: string | null) => ["admin", "quest-evidence", id] as const,

  reportedUsers: (page: number) => ["admin", "reported-users", page] as const,
  // One key for the account detail, whichever screen opened it: the queue and the
  // directory read the same `GET /admin/users/{id}/moderation/`, and two keys would
  // be two copies of one account's state.
  userModeration: (id: string | null) => ["admin", "user-moderation", id] as const,

  auditLogs: (filters: AuditLogFilters) =>
    ["admin", "audit-logs", filters] as const,

  directory: (filters: DirectoryFilters) =>
    ["admin", "directory", filters] as const,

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

/**
 * The audit log's filters.
 *
 * The two id filters are free text rather than pickers: an operator arrives with
 * an id from somewhere else — a support ticket, a quest screen — and the log is
 * the place that answers "what happened to this". Empty means "any".
 */
export interface AuditLogFilters {
  /** One value from the closed catalogue; `""` for every action. */
  action: string;
  objectType: string;
  objectId: string;
  actorId: string;
  page: number;
}

export interface DirectoryFilters {
  /** Matched server-side against username and email; empty lists everyone. */
  search: string;
  accountStatus: string;
  verificationStatus: string;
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

/**
 * The numbers an operator opens the console to see.
 *
 * Six `COUNT`s, not six listings: each queue is asked for one row and the
 * envelope's `count` is read from it. The sidebar shows the same values, so the
 * query is shared by key rather than fetched twice.
 *
 * A failure is not fatal to the page — a queue whose count could not be read is
 * still a queue an operator can open — so callers treat `data` as optional and
 * the nav simply shows no badge.
 */
export interface AdminCounts {
  pendingVerifications: number;
  openReports: number;
  reportedQuests: number;
  reportedUsers: number;
  pendingWithdrawals: number;
  accounts: number;
}

export function useAdminCounts() {
  return useQuery({
    queryKey: queryKeys.counts,
    queryFn: async (): Promise<AdminCounts> => {
      const count = async (path: string, filters: Record<string, string> = {}) => {
        const page = await request<Page<unknown>>(path, {
          params: { ...filters, page_size: "1" },
        });
        return page.count;
      };

      const [
        pendingVerifications,
        openReports,
        reportedQuests,
        reportedUsers,
        pendingWithdrawals,
        accounts,
      ] = await Promise.all([
        count("/admin/verifications/", { status: "pending" }),
        count("/admin/reports/", { status: "open" }),
        count("/admin/quests/reported/"),
        count("/admin/users/reported/"),
        count("/admin/withdrawals/", { status: "processing" }),
        count("/admin/users/"),
      ]);

      return {
        pendingVerifications,
        openReports,
        reportedQuests,
        reportedUsers,
        pendingWithdrawals,
        accounts,
      };
    },
    // Counts are a glance, not a ledger: half a minute of staleness costs nothing
    // and stops every navigation from firing six more requests.
    staleTime: 30_000,
  });
}

/** The newest entries in the audit log, for the dashboard. */
export function useRecentActivity(limit = 8) {
  return useQuery({
    queryKey: queryKeys.recentActivity(limit),
    queryFn: () =>
      request<Page<AuditLogRow>>("/admin/audit-logs/", {
        params: { page: "1", page_size: String(limit) },
      }),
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

export function useReleaseSuspendedAssignee() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (questId: string) =>
      request(`/admin/quests/${questId}/release-suspended-assignee/`, {
        method: "POST",
        data: {},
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

/**
 * The quest's completion photos (E-35, read by an Admin).
 *
 * `enabled` only while a quest is open in the panel: the signed URLs expire in
 * ten minutes, and a listing fetched for every row in the queue would be dead by
 * the time an operator looked at it.
 */
export function useQuestEvidence(questId: string | null) {
  return useQuery({
    queryKey: queryKeys.questEvidence(questId),
    queryFn: () =>
      request<QuestEvidenceList>(`/quests/${questId}/evidence/`),
    enabled: questId !== null,
  });
}

/**
 * Remove one completion photo.
 *
 * The reason is required by the API and is the point of the action: it is
 * audited, and an operator removing a participant's material has to say why.
 * The object is deleted from the bucket, so the listing is invalidated rather
 * than patched.
 */
export function useRemoveQuestEvidence(questId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      request(`/quests/${questId}/evidence/${id}/remove/`, {
        method: "POST",
        data: { reason },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questEvidence(questId),
      });
    },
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

/**
 * One account, as an Admin judging it sees it.
 *
 * Not restricted to reported accounts: the endpoint reads by id and refuses only
 * an id that does not exist, so the directory opens the same panel the queue does.
 */
export function useUserModeration(id: string | null) {
  return useQuery({
    queryKey: queryKeys.userModeration(id),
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

/**
 * E-64: restore operating access. Requires one of the five locked reason codes.
 *
 * `confirmVerified` is the contract's acknowledgement that a lift is not a
 * verification: the API refuses the request unless it is `true`, so the panel
 * gates the button on the operator ticking it rather than sending `true` on their
 * behalf. An acknowledgement this console invents is not one.
 */
export function useLiftSanction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      reason,
      reasonCode,
      confirmVerified,
    }: {
      id: string;
      reason: string;
      reasonCode: string;
      confirmVerified: boolean;
    }) =>
      request(`/admin/users/${id}/sanction/lift/`, {
        method: "POST",
        data: {
          reason,
          sanction_reason_code: reasonCode,
          confirm_verified: confirmVerified,
        },
      }),
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

// ----------------------------------------------------------------- audit log

/**
 * E-61: the log, newest first, page-numbered.
 *
 * Page numbers rather than a cursor because this is an operator's tool: an Admin
 * looking for one event wants to jump to a page, and the log is append-only so an
 * offset keeps meaning the same row.
 */
export function useAuditLogs(filters: AuditLogFilters) {
  return useQuery({
    queryKey: queryKeys.auditLogs(filters),
    queryFn: () =>
      request<Page<AuditLogRow>>("/admin/audit-logs/", {
        params: params({
          action: filters.action,
          object_type: filters.objectType,
          object_id: filters.objectId,
          actor_id: filters.actorId,
          page: filters.page,
        }),
      }),
  });
}

// ------------------------------------------------------------ user directory

/**
 * Accounts, searched by username or email, filtered by standing.
 *
 * `GET /admin/users/`, not the public `GET /users/`: this is `IsAdmin` and returns
 * `AdminAccountSerializer`, so a row carries the `account_status` and
 * `verification_status` the filters select on. The public listing is unchanged and
 * still returns the public shape — widening it is what the directory exists to
 * avoid.
 */
export function useUserDirectory(filters: DirectoryFilters) {
  return useQuery({
    queryKey: queryKeys.directory(filters),
    queryFn: () =>
      request<Page<AdminDirectoryRow>>("/admin/users/", {
        params: params({
          search: filters.search.trim(),
          account_status: filters.accountStatus,
          verification_status: filters.verificationStatus,
          page: filters.page,
        }),
      }),
  });
}

// --------------------------------------------------------------- withdrawals

/**
 * E-66: resolve a payout from the operator's evidence.
 *
 * Three inputs and no defaults. The server refuses a request without a provider
 * reference and a written reason, because a reconciliation is a money movement
 * whose justification is the point — so the form requires them rather than
 * filling anything in.
 */
export function useReconcileWithdrawal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      outcome,
      providerReference,
      reason,
    }: {
      id: string;
      outcome: ReconciliationOutcome;
      providerReference: string;
      reason: string;
    }) =>
      request<{ withdrawal: AdminWithdrawalRow; refunded: unknown }>(
        `/admin/withdrawals/${id}/reconcile/`,
        {
          method: "POST",
          data: {
            outcome,
            provider_reference: providerReference,
            reason,
          },
        },
      ),
    // A reconciliation changes the row, the owner's balance and the audit log, so
    // every admin query is invalidated rather than the queue alone.
    onSuccess: () => invalidate(queryClient, ["admin"]),
  });
}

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
