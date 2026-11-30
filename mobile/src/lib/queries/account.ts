import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type { User } from "../types";
import { queryKeys } from "./keys";

/**
 * The account behind the session, and the one field it may change.
 *
 * `useMe` is separate from `useGamification` because the two answer different
 * questions: this row's `level` is a cached column, while the gamification read is
 * arithmetic over the caller's quests. Showing the cached one beside a badge
 * derived from the other would let the two disagree.
 */

export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => request<User>("/users/me/"),
    // The session provider seeds this on sign-in, and nothing else in the app
    // changes it, so a refetch on every mount would be waste.
    staleTime: 60_000,
  });
}

/** The two fields `PATCH /users/me/` accepts. Email is the login identifier. */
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
