import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "./api";
import type { QuestPage, TopUp, User, Wallet } from "./types";

/**
 * Server state, one hook per read or write.
 *
 * Query keys are centralised so an invalidation cannot miss a cache entry by
 * spelling the key differently — the usual way stale data survives a mutation.
 */

export const queryKeys = {
  me: ["users", "me"] as const,
  // Deliberately not `["wallet"]`: invalidation matches by prefix, so a bare
  // `["wallet"]` would also invalidate every top-up query — and since the poll
  // invalidates the balance when it sees `paid`, that would make each poll
  // trigger the next one, forever.
  wallet: ["wallet", "balance"] as const,
  topUp: (id: string) => ["wallet", "top-ups", id] as const,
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

/**
 * The caller's balance, derived from the ledger server-side.
 *
 * `held_balance` is money committed to quests that have not finished, so the
 * card shows `available_balance`: the figure a user can actually spend.
 */
export function useWallet() {
  return useQuery({
    queryKey: queryKeys.wallet,
    queryFn: () => request<Wallet>("/api/wallet/"),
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
      request<TopUp>("/api/wallet/top-ups/", {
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
      const topUp = await request<TopUp>(`/api/wallet/top-ups/${id}/`);
      if (topUp.status === "paid") {
        // The balance changed on the server; the cached one is now wrong.
        void queryClient.invalidateQueries({ queryKey: queryKeys.wallet });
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
 */
export function useSimulateTopUp() {
  return useMutation({
    mutationFn: (id: string) =>
      request<TopUp>(`/api/wallet/top-ups/${id}/simulate/`, { method: "POST" }),
  });
}
