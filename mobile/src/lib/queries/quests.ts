import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { request } from "../api";
import type {
  ConfirmCompletionResult,
  EvidenceDraft,
  Quest,
  QuestApplicantList,
  QuestEvidence,
  QuestEvidenceList,
  QuestCategory,
  QuestPage,
  QuestRatings,
  SubmitRatingResult,
} from "../types";
import { queryKeys } from "./keys";
import { invalidateLedger } from "./ledger";

/**
 * Quests: the caller's history, the Guild, one quest, and applying.
 *
 * The history and the Guild are separate hooks rather than one with a `scope`
 * argument, because they are different requests: the Guild needs a position and a
 * radius, the history needs neither. A single hook with optional parameters would
 * have to lie about which of them is required.
 */

/** Which side of a quest the caller is on: the one who published it, or the one who ran it. */
export type QuestHistoryScope = "mine" | "assigned";

/** How many quests one page of the history holds. The server caps `page_size` at 100. */
const HISTORY_PAGE_SIZE = 20;

/**
 * The caller's quest history, newest first, a page at a time.
 *
 * Both scopes are the same listing endpoint with a different filter: `mine`
 * selects on `quest_giver`, `assigned` on the caller's accepted application — so
 * a quest appears here on both sides if they published it and somebody else ran
 * it. Every status is included, because the point of a history is what happened
 * to each quest, not only the ones that are still live.
 *
 * Paged rather than fetched whole: an account that publishes or completes quests
 * accumulates rows forever. The server's window is offset-based, so the count it
 * returns is what says whether another page exists — a page past the end is an
 * empty window, not a refusal.
 */
export function useQuestHistory(scope: QuestHistoryScope) {
  return useInfiniteQuery({
    queryKey: queryKeys.questHistory(scope),
    queryFn: ({ pageParam }) =>
      request<QuestPage>("/quests/", {
        params: {
          scope,
          page: pageParam,
          page_size: HISTORY_PAGE_SIZE,
        },
      }),
    initialPageParam: 1,
    getNextPageParam: (last) => {
      const seen = last.page * last.page_size;
      return seen < last.count ? last.page + 1 : undefined;
    },
    staleTime: 30_000,
  });
}

/**
 * The Guild: open quests within 2 km of a position.
 *
 * The position is part of the key, so moving re-queries instead of serving rows
 * measured from somewhere else. Disabled until a position exists, because the
 * endpoint answers 400 without one.
 *
 * `category` is a server-side filter: the listing accepts a comma-separated list
 * of category codes, and it belongs in the key for the same reason the position
 * does. There is no free-text parameter on the listing, so the search box on the
 * Guild filters the page it already holds — see `explore.tsx`.
 */
export function useGuild(
  position: { latitude: number; longitude: number } | null,
  category: QuestCategory | null = null,
) {
  return useQuery({
    queryKey: queryKeys.guild(
      position?.latitude ?? 0,
      position?.longitude ?? 0,
      category,
    ),
    queryFn: () =>
      request<QuestPage>("/quests/", {
        params: {
          latitude: position!.latitude,
          longitude: position!.longitude,
          ...(category ? { category } : {}),
        },
      }),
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
const LIVE_QUEST_STATUSES = new Set([
  "open",
  "applied",
  "accepted",
  "in_progress",
  "completed",
]);

export function useQuest(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.quest(id ?? ""),
    queryFn: () => request<Quest>(`/quests/${id}/`),
    enabled: Boolean(id),
    staleTime: 10_000,
    // Poll every 5s while the quest is live so both Quest Giver and Adventurer
    // see status transitions (apply, approve, start, complete, pay) without
    // having to close and reopen the sheet; stops automatically once terminal.
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && LIVE_QUEST_STATUSES.has(status) ? 5000 : false;
    },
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

/** What `POST /quests/<id>/start/` answers: the quest it moved to `in_progress`. */
export interface StartWorkResult {
  quest: { id: string; status: string; started_at: string };
}

/**
 * Start work on an accepted quest (E-31).
 *
 * Explicit rather than implied by opening the quest: the server keeps the
 * assignment `accepted` until the Adventurer says they began, because that is
 * the status under which they may still withdraw without losing their completion
 * record. Both sides' lists change, so the whole `["quests"]` prefix is
 * invalidated beside the detail.
 */
export function useStartWork(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<StartWorkResult>(`/quests/${questId}/start/`, {
        method: "POST",
        body: {},
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.quest(questId ?? "") });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
    },
  });
}

/**
 * Publish a quest (E-21).
 *
 * The body is the create serializer's contract, nested `location` included, and
 * the coordinates go out as numbers — the server coerces them to `Decimal` at
 * six decimal places, so the picker rounds before it gets here.
 *
 * No optimistic update: publishing holds escrow, and a quest shown as open
 * before the ledger agrees would be a quest that cannot pay. Every list is
 * invalidated on success, because the new quest belongs in the caller's history
 * and in everyone else's Guild.
 */
export function usePublishQuest() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (draft: PublishQuestDraft) =>
      request<Quest>("/quests/", {
        method: "POST",
        body: {
          title: draft.title,
          description: draft.description,
          category: draft.category,
          location: {
            latitude: draft.location.latitude,
            longitude: draft.location.longitude,
          },
          payment_amount: draft.paymentAmount,
          minimum_level: draft.minimumLevel,
          start_by: draft.startBy,
          expires_at: draft.expiresAt,
        },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.wallet });
    },
  });
}

/** What the publish form collects, in the shape the screen holds it. */
export interface PublishQuestDraft {
  title: string;
  description: string;
  category: QuestCategory;
  location: { latitude: number; longitude: number };
  /** Whole rupiah. */
  paymentAmount: number;
  minimumLevel: number;
  /** ISO timestamps, as the serializer expects. */
  startBy: string;
  expiresAt: string;
}

/**
 * The quest's completion photos (E-35).
 *
 * A short `staleTime`: each read mints a fresh signed URL, and a cached response
 * would hand back one that has expired. The server issues them for
 * `PRESIGNED_URL_TTL_SECONDS` (ten minutes), so anything under that is safe to
 * reuse and a refocus re-signs.
 */
export function useQuestEvidence(questId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.evidence(questId ?? ""),
    queryFn: () => request<QuestEvidenceList>(`/quests/${questId}/evidence/`),
    enabled: Boolean(questId),
    staleTime: 15_000,
    // Poll every 5s while the evidence section is mounted so the Quest Giver
    // sees newly uploaded proof photos without reopening the quest sheet.
    refetchInterval: 5000,
  });
}

/**
 * Attach one photo to an in-progress quest (E-34).
 *
 * Multipart, like the KTP submission: the body is bytes, and base64 in JSON would
 * inflate it by a third. The server re-encodes the image, so the declared type is
 * a hint rather than the thing it trusts.
 */
export function useAddQuestEvidence(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (draft: EvidenceDraft) => {
      const form = new FormData();
      // Web hands over a real `File`; a device has only a URI, which React
      // Native's FormData understands and the browser's does not.
      if (draft.file) {
        form.append("file", draft.file);
      } else {
        form.append("file", {
          uri: draft.uri,
          name: draft.name,
          type: draft.type,
        } as unknown as Blob);
      }
      return request<{ evidence: QuestEvidence }>(
        `/quests/${questId}/evidence/`,
        { method: "POST", body: form },
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.evidence(questId ?? ""),
      });
    },
  });
}

/**
 * Mark the work done.
 *
 * Refused by the server while the quest carries no evidence (E-34), which is why
 * the screen gates the button on the listing rather than on a local flag: the
 * listing is the same fact the server checks.
 */
export function useCompleteWork(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<{ quest: { id: string; status: string } }>(
        `/quests/${questId}/complete/`,
        { method: "POST", body: {} },
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.quest(questId ?? "") });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
    },
  });
}

/**
 * Accept the completed work and release the escrow (E-36).
 *
 * No optimistic update: whether the payout may happen at all — ownership, the
 * quest being `completed`, not already paid — is decided by the server, and a
 * footer that says "Paid" before the ledger agrees is worse than the latency.
 * The response is what the success panel reads: the split, not just the status.
 *
 * Everything that changes is invalidated: the quest (its status and the
 * confirmation deadline), every list that carries it (history on both sides, the
 * Guild), and the ledger — the Quest Giver's held balance drops and the Adventurer
 * is credited, so the balance and the statement are both stale.
 */
export function useConfirmCompletion(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<ConfirmCompletionResult>(`/quests/${questId}/confirm/`, {
        method: "POST",
        body: {},
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
      });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
      invalidateLedger(queryClient);
    },
  });
}

/**
 * The ratings on one quest (E-38), with the window.
 *
 * Read only while the quest is `paid`: before that the server answers an empty
 * list and a null window, which is a true but useless answer, and after the
 * window closes the two ratings never change again.
 */
export function useQuestRatings(questId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.questRatings(questId ?? ""),
    queryFn: () => request<QuestRatings>(`/quests/${questId}/ratings/`),
    enabled: Boolean(questId),
    staleTime: 30_000,
    // Poll while the rating window is open and no rating has arrived yet, then
    // stop automatically once submitted or closed.
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data?.window?.is_open) {
        return false;
      }
      return data.results.length === 0 ? 10_000 : false;
    },
  });
}

/** What the rating form sends. The reviewee is never named — the server derives it. */
export interface RatingSubmission {
  score: number;
  review: string;
}

/**
 * Rate the counterparty on a paid quest (E-37).
 *
 * No optimistic update: the server decides eligibility — ownership, the window,
 * one rating per reviewer — and it also moves the reviewee's Trust Score, which
 * the caller cannot compute. A locally inserted rating would be a claim about
 * money-adjacent reputation that the server has not made.
 *
 * The invalidation set is the point: the ratings list (so the form becomes the
 * read-only state), the quest (its detail is what the sheet renders), the whole
 * `["quests"]` prefix (history on both sides), `gamification` (the caller's own
 * trust components are unchanged, but the reviewee's are not and the profile is
 * shared code), and `me` (the trust_score column is written back server-side).
 */
export function useSubmitRating(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ score, review }: RatingSubmission) =>
      request<SubmitRatingResult>(`/quests/${questId}/rating/`, {
        method: "POST",
        body: { score, review },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questRatings(questId ?? ""),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
      });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.gamification });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

/**
 * Undo an accidental applicant acceptance within the 15-minute grace period
 * (`POST /quests/<id>/reassign/`). Escrow stays held; peers return to pending.
 */
export function useReassignApplicant(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<{
        quest: { id: string; status: string; reassign_count: number };
        restored_applications: number;
      }>(`/quests/${questId}/reassign/`, {
        method: "POST",
        body: {},
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questApplicants(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: ["quests"],
        refetchType: "all",
      });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}


/**
 * The applicants on one of the caller's quests (E-27).
 *
 * Quest Giver only, and the server is the one that enforces it: the hook takes
 * `enabled` because the sheet calls it unconditionally for every quest and only
 * a quest the caller published should issue the read. A short `staleTime`
 * because the list changes while the sheet is open — someone else may apply or
 * withdraw.
 */
export function useQuestApplicants(
  questId: string | undefined,
  enabled: boolean,
) {
  return useQuery({
    queryKey: queryKeys.questApplicants(questId ?? ""),
    queryFn: () => request<QuestApplicantList>(`/quests/${questId}/applicants/`),
    enabled: Boolean(questId) && enabled,
    staleTime: 10_000,
    // Already gated on `enabled` (Quest Giver while quest is `open`/`applied`),
    // so polling stops automatically once someone is accepted.
    refetchInterval: 5000,
  });
}

/** What `POST /quests/<id>/approve/` answers (E-28). */
export interface ApproveApplicantResult {
  quest: { id: string; status: string };
  application: { id: string; status: string; decided_at: string | null };
  rejected_application_count: number;
}

/**
 * Accept one applicant and auto-reject the rest (E-28).
 *
 * No optimistic update: approval locks the quest and every application row, and
 * may fail with `APPLICANT_ACCOUNT_INACTIVE` / `APPLICANT_NOT_VERIFIED` if the
 * candidate was sanctioned since applying. A locally shown "accepted" would be a
 * state the server refused. On success the quest moves to `accepted`, so the
 * detail, the applicant list, every quest list, and the inbox (the approval and
 * rejection notifications) are invalidated.
 */
export function useApproveApplicant(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (applicationId: string) =>
      request<ApproveApplicantResult>(`/quests/${questId}/approve/`, {
        method: "POST",
        body: { application_id: applicationId },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questApplicants(questId ?? ""),
      });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}


/** What `POST /quests/<id>/reject/` answers (E-29). */
export interface RejectApplicantResult {
  quest: { id: string; status: string; reopened: boolean };
  application: { id: string; status: string; decided_at: string | null };
  remaining_applications: number;
}

/**
 * Reject one applicant (E-29).
 *
 * The quest may reopen (`open`) when the last undecided application is turned
 * down, which is why the whole `["quests"]` prefix is invalidated: the Guild
 * listing gains the quest back and the history changes its status.
 */
export function useRejectApplicant(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (applicationId: string) =>
      request<RejectApplicantResult>(`/quests/${questId}/reject/`, {
        method: "POST",
        body: { application_id: applicationId },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questApplicants(questId ?? ""),
      });
      void queryClient.invalidateQueries({ queryKey: ["quests"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}


export type ReportCategory =
  | "fraud"
  | "harassment"
  | "prohibited_content"
  | "spam"
  | "false_information"
  | "other";

export interface ReportQuestInput {
  category: ReportCategory;
  reason: string;
}

/**
 * File a moderation report on a quest (E-41: `POST /api/v1/reports/`).
 *
 * Available to any non-owner who can see the quest. The report enters the
 * Admin moderation queue without notifying the Quest Giver.
 */
export function useReportQuest(questId: string | undefined) {
  return useMutation({
    mutationFn: ({ category, reason }: ReportQuestInput) =>
      request<{ report: { id: string; status: string } }>("/reports/", {
        method: "POST",
        body: {
          target_type: "quest",
          target_id: questId,
          category,
          reason,
        },
      }),
  });
}

/**
 * Cancel a quest before any Adventurer is accepted (E-25).
 *
 * Refunds the held escrow back to the Quest Giver's available balance, so the
 * ledger cache is invalidated alongside the quest and applicant caches.
 */
export function useCancelQuest(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (reason: string) =>
      request<{
        quest: { id: string; status: string; cancelled_at: string | null };
        closed_applications: number;
      }>(`/quests/${questId}/cancel/`, {
        method: "POST",
        body: { reason },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questApplicants(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: ["quests"],
        refetchType: "all",
      });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
      invalidateLedger(queryClient);
    },
  });
}

/**
 * Withdraw from an accepted quest assignment (E-30).
 *
 * Reopens the quest for the Quest Giver and recomputes the Adventurer's
 * completion rate / Trust Score, so gamification and `me` are invalidated too.
 */
export function useWithdrawAssignment(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (reason: string) =>
      request<{
        quest: { id: string; status: string };
      }>(`/quests/${questId}/application/cancel/`, {
        method: "POST",
        body: { reason },
      }),
    onSuccess: () => {
      // Remove the withdrawn quest from the assigned-history cache immediately
      // so Home's Running Mission card clears without waiting for a refocus.
      if (questId) {
        queryClient.setQueryData<{
          pages: QuestPage[];
          pageParams: unknown[];
        }>(queryKeys.questHistory("assigned"), (current) => {
          if (!current) {
            return current;
          }
          return {
            ...current,
            pages: current.pages.map((page) => ({
              ...page,
              results: page.results.filter((q) => q.id !== questId),
            })),
          };
        });
      }
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: ["quests"],
        refetchType: "all",
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.gamification });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

/**
 * Request evidence revision on a completed quest (EC-17, max 2x per quest).
 */
export function useRequestRevision(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (reason: string) =>
      request<{
        quest: {
          id: string;
          status: string;
          revision_count: number;
          revision_note: string;
        };
      }>(`/quests/${questId}/revision/`, {
        method: "POST",
        body: { reason },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: ["quests"],
        refetchType: "all",
      });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

/**
 * Release a suspended Adventurer and reopen the quest to `open` without
 * releasing escrow (`POST /quests/<id>/release-suspended-assignee/`).
 */
export function useReleaseSuspendedAssignee(questId: string | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<{
        quest: { id: string; status: string };
        resolved_reports: number;
      }>(`/quests/${questId}/release-suspended-assignee/`, {
        method: "POST",
        body: {},
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.quest(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.questApplicants(questId ?? ""),
        refetchType: "all",
      });
      void queryClient.invalidateQueries({
        queryKey: ["quests"],
        refetchType: "all",
      });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useSendTip(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { amount: number; note: string }) =>
      request<{ amount: number; quest_id: string; created_at: string; note: string }>(
        `/quests/${id}/tip/`,
        // One tip per quest, including retries after a lost response or app restart.
        { method: "POST", body, idempotencyKey: `tip:${id}` },
      ),
    onSuccess: ({ amount }) => {
      const update = (quest: Quest) =>
        quest.id === id ? { ...quest, tip_amount: amount } : quest;
      client.setQueryData<Quest>(queryKeys.quest(id), (old) => old && update(old));
      client.setQueryData<InfiniteData<QuestPage>>(queryKeys.questHistory("mine"), (old) =>
        old && {
          ...old,
          pages: old.pages.map((page) => ({ ...page, results: page.results.map(update) })),
        },
      );
    },
    onSettled: () => {
      invalidateLedger(client);
      void client.invalidateQueries({ queryKey: queryKeys.quest(id) });
      void client.invalidateQueries({ queryKey: queryKeys.questHistory("mine") });
    },
  });
}
