import { useQuery } from "@tanstack/react-query";

import { request } from "../api";
import type { Gamification } from "../types";
import { queryKeys } from "./keys";

/**
 * XP, level, Trust Score and badges, recomputed by the server on every read.
 *
 * Separate from `useMe()` because the user row's `level` is a cached column while
 * this is arithmetic over the caller's quests; showing the cached one next to a
 * badge derived from this would let the two disagree.
 */
export function useGamification() {
  return useQuery({
    queryKey: queryKeys.gamification,
    queryFn: () => request<Gamification>("/gamification/me/"),
    staleTime: 60_000,
  });
}
