import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "./api";
import type { QuestPage, User } from "./types";

/**
 * Server state, one hook per read or write.
 *
 * Query keys are centralised so an invalidation cannot miss a cache entry by
 * spelling the key differently — the usual way stale data survives a mutation.
 */

export const queryKeys = {
  me: ["users", "me"] as const,
  myQuests: ["quests", "mine"] as const,
  guild: (latitude: number, longitude: number) =>
    ["quests", "guild", latitude, longitude] as const,
};

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => request<User>("/api/users/me/"),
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
    queryFn: () => request<QuestPage>("/api/quests/?scope=mine"),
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
        `/api/quests/?latitude=${position!.latitude}&longitude=${position!.longitude}`,
      ),
    enabled: position !== null,
    staleTime: 30_000,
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
      request<User>("/api/users/me/", { method: "PATCH", body: changes }),
    onSuccess: (user) => {
      // The response is the updated profile, so it can replace the cache entry
      // directly instead of triggering a second read.
      queryClient.setQueryData(queryKeys.me, user);
    },
  });
}
