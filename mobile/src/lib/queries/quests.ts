import {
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
  QuestEvidence,
  QuestEvidenceList,
  QuestPage,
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
    staleTime: 5 * 60_000,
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
