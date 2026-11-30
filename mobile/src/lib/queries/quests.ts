import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type { Quest, QuestPage } from "../types";
import { queryKeys } from "./keys";

/**
 * Quests: the caller's own listing, the Guild, one quest, and applying.
 *
 * The two listings are separate hooks rather than one with a `scope` argument,
 * because they are different requests: the Guild needs a position and a radius,
 * `scope=mine` needs neither. A single hook with optional parameters would have to
 * lie about which of them is required.
 */

/**
 * The quests this account published, in every status.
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
