import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { request } from "../api";
import type { NotificationPage } from "../types";
import { queryKeys } from "./keys";

/**
 * The inbox, and the badge.
 *
 * Two reads rather than one: the list is paged and only refetched when the user
 * scrolls or pulls, while the badge is a single cheap poll (`limit=1`) that keeps
 * the bell honest while the app is open. The contract exposes `unread_count` on
 * the listing (E-47), so the badge costs one row — there is no separate
 * unread-count endpoint to call.
 *
 * ## Why the badge polls
 *
 * A notification arrives because somebody else acted. Nothing in this client
 * knows when that happens, and the contract has no server-push transport for
 * API state (polling only, §2). A minute is the interval the rest of the app
 * uses for slow-moving server state; a tighter one would be a request per
 * screen focus for a number that changes rarely.
 */
const BADGE_POLL_MS = 60_000;

/** How many notifications one page holds. The server caps `limit` at 100. */
const PAGE_SIZE = 20;

/**
 * The caller's notifications, newest first, a page at a time.
 *
 * `unreadOnly` is part of the key: the two views are different requests, and
 * sharing a cache entry between them would serve read rows under the Unread tab.
 * The cursor is opaque — it is passed back exactly as received and never parsed.
 */
export function useNotifications(unreadOnly: boolean) {
  return useInfiniteQuery({
    queryKey: queryKeys.notificationList(unreadOnly),
    queryFn: ({ pageParam }) =>
      request<NotificationPage>("/notifications/", {
        params: {
          limit: PAGE_SIZE,
          unread_only: unreadOnly,
          ...(pageParam ? { cursor: pageParam } : {}),
        },
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    staleTime: 15_000,
  });
}

/** What the bell needs, and nothing else. */
export interface UnreadBadge {
  unread_count: number;
  latest_seq: number;
}

/**
 * The unread count, polled while the screen that shows the bell is mounted.
 *
 * `limit=1` because the count is in the envelope, not in the rows. The page is
 * still returned, so the poll doubles as a cheap "is there anything newer than
 * what I have seen" check via `latest_seq`.
 */
export function useUnreadNotifications() {
  return useQuery({
    queryKey: queryKeys.notificationBadge,
    queryFn: () =>
      request<NotificationPage>("/notifications/", { params: { limit: 1 } }),
    select: (page): UnreadBadge => ({
      unread_count: page.unread_count,
      latest_seq: page.latest_seq,
    }),
    refetchInterval: BADGE_POLL_MS,
    staleTime: 15_000,
  });
}

/**
 * Mark one read.
 *
 * The badge drops immediately and the list is invalidated. The optimistic step
 * is a decrement rather than a recomputation: the server's answer is the
 * authority, and `onSettled` replaces the guess with it. Without the optimistic
 * step the bell would keep its number for the length of a round trip, which is
 * exactly when the user is looking at it.
 */
export function useMarkNotificationRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      request<{ id: string; read_at: string; unread_count: number }>(
        `/notifications/${id}/read/`,
        { method: "POST", body: {} },
      ),
    onMutate: async (id) => {
      await queryClient.cancelQueries({ queryKey: queryKeys.notificationBadge });
      const previous = queryClient.getQueryData<NotificationPage>(
        queryKeys.notificationBadge,
      );
      if (previous) {
        queryClient.setQueryData<NotificationPage>(queryKeys.notificationBadge, {
          ...previous,
          unread_count: Math.max(0, previous.unread_count - 1),
        });
      }
      return { previous, id };
    },
    onError: (_error, _id, context) => {
      if (context?.previous) {
        queryClient.setQueryData(queryKeys.notificationBadge, context.previous);
      }
    },
    onSettled: () => {
      // The row's `read_at` lives in the list, and the badge is now the server's
      // number rather than the guess.
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

/** Mark every unread notification read (E-49). */
export function useMarkAllNotificationsRead() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () =>
      request<{ marked_read: number; unread_count: number }>(
        "/notifications/read-all/",
        { method: "POST", body: {} },
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}
