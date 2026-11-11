import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "./api";
import type { User } from "./types";

/**
 * Server state, one hook per read or write.
 *
 * Query keys are centralised so an invalidation cannot miss a cache entry by
 * spelling the key differently — the usual way stale data survives a mutation.
 */

export const queryKeys = {
  me: ["users", "me"] as const,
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
