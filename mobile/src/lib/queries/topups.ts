import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type { TopUp } from "../types";
import { queryKeys } from "./keys";
import { invalidateLedger } from "./ledger";

/**
 * Money in: asking for a QRIS code, polling it, and the sandbox simulation.
 *
 * Nothing here credits a balance. The money appears only when the gateway tells
 * the backend it settled, so every hook either reads that state or invalidates
 * the ledger once it is known to have changed.
 */

/**
 * Ask for a payable QRIS code.
 *
 * The response is not money: it is a code to scan. The balance changes only when
 * the gateway tells the backend it settled, which is why nothing here touches the
 * wallet cache optimistically — a top-up shown as credited before it settled would
 * be a lie the user could act on.
 */
export function useCreateTopUp() {
  return useMutation({
    mutationFn: (amount: number) =>
      request<TopUp>("/wallet/top-ups/", {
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
      const topUp = await request<TopUp>(`/wallet/top-ups/${id}/`);
      if (topUp.status === "paid") {
        // The balance changed on the server; the cached one is now wrong.
        invalidateLedger(queryClient);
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
 *
 * The ledger is invalidated here rather than left to `useTopUpStatus`: the
 * simulation settles inside the request (the backend polls the gateway and posts
 * the credit before answering), and the screen holds the returned `paid` row, so
 * the poll is disabled the moment this resolves. Relying on it would leave the
 * balance and the statement showing the pre-top-up ledger.
 */
export function useSimulateTopUp() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      request<TopUp>(`/wallet/top-ups/${id}/simulate/`, { method: "POST" }),
    onSuccess: () => {
      invalidateLedger(queryClient);
    },
  });
}
