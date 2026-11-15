import { QueryClient } from "@tanstack/react-query";

/**
 * One QueryClient for the app.
 *
 * Defaults chosen for an admin console rather than a content app:
 *
 * - `staleTime` is short. An admin acting on a queue is looking at state that
 *   another admin may have just changed, so a minute-old list is misleading.
 * - `retry` is one attempt, not three. A 401 or a 403 will not succeed on the
 *   second try, and a console that hides a refusal behind four seconds of
 *   spinner reads as a broken page.
 * - `refetchOnWindowFocus` is on, because switching back to the tab is exactly
 *   when the operator expects fresh numbers.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
      refetchOnWindowFocus: true,
    },
    mutations: {
      // A mutation is a decision — approve, suspend, delete. Retrying it
      // automatically could apply the same decision twice.
      retry: false,
    },
  },
});
