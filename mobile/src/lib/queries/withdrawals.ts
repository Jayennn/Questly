import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { request } from "../api";
import type {
  BankAccount,
  BankAccountList,
  BankDirectoryEntry,
  Withdrawal,
} from "../types";
import { queryKeys } from "./keys";
import { invalidateLedger } from "./ledger";

/**
 * Money out: saved destinations, the payout request, and its poll.
 *
 * A withdrawal is two fields — an amount and a saved account — because a
 * destination the platform has already checked cannot be mistyped in a hurry.
 * That is why the account hooks are here rather than in a settings module: the
 * two are one flow.
 */

/** What a withdrawal needs from the caller. The server re-validates both. */
export interface WithdrawalRequest {
  amount: number;
  /**
   * A saved destination, never an inline one.
   *
   * The account was checked when it was saved, so the request cannot carry a
   * number the platform has never seen — which is what a mistyped inline body is.
   */
  bank_account_id: string;
}

/** What saving a destination needs. The server compares the name to the KTP. */
export interface BankAccountRequest {
  bank_code: string;
  account_number: string;
  account_holder_name: string;
}

/**
 * The caller's saved destinations.
 *
 * No polling: nothing in the app changes this except the two mutations below,
 * which invalidate it. Unpaginated on the server because a person saves a
 * handful.
 */
export function useBankAccounts() {
  return useQuery({
    queryKey: queryKeys.bankAccounts,
    queryFn: () => request<BankAccountList>("/wallet/bank-accounts/"),
    staleTime: 60_000,
  });
}

/**
 * Save a destination, checked against the verified legal name.
 *
 * A name that does not match is refused here rather than at withdrawal time, so
 * the user finds out while they can still correct it — instead of after the funds
 * have been reserved and the gateway has been asked.
 */
export function useCreateBankAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (body: BankAccountRequest) =>
      request<BankAccount>("/wallet/bank-accounts/", {
        method: "POST",
        body,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.bankAccounts });
      void queryClient.invalidateQueries({ queryKey: queryKeys.wallet });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

/**
 * The banks the platform can pay out to.
 *
 * The server owns the list: it is the same closed set the payout validates
 * against, so a bank the picker offers cannot be one the save would refuse. A
 * catalogue changes only when the platform adds a bank, which is why it is not
 * re-read on every visit.
 */
export function useBanks() {
  return useQuery({
    queryKey: queryKeys.banks,
    queryFn: () =>
      request<{ results: BankDirectoryEntry[] }>("/wallet/banks/"),
    staleTime: 24 * 60 * 60_000,
  });
}

/**
 * Name one saved destination the default, or take that name away.
 *
 * `is_default: false` is the switch's off position: the account stays saved and
 * simply stops being where the withdrawal screen starts. The server keeps at
 * most one default per user, so turning one on unsets the previous one.
 */
export function useSetDefaultBankAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, isDefault }: { id: string; isDefault: boolean }) =>
      request<BankAccount>(`/wallet/bank-accounts/${id}/default/`, {
        method: "PATCH",
        body: { is_default: isDefault },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.bankAccounts });
      void queryClient.invalidateQueries({ queryKey: queryKeys.wallet });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

/**
 * Remove a saved destination.
 *
 * Safe at any time: a payout copied the destination onto itself when it was
 * created, so deleting the saved account cannot rewrite where money went.
 */
export function useDeleteBankAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: string) =>
      request<{ id: string }>(`/wallet/bank-accounts/${id}/`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.bankAccounts });
      void queryClient.invalidateQueries({ queryKey: queryKeys.wallet });
      void queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
  });
}

/**
 * Ask the bank to put money in an account.
 *
 * The server reserves the funds before it talks to the gateway, so a successful
 * response has already moved the balance into clearing. The wallet cache is
 * therefore stale whatever happens next, which is why it is invalidated on success
 * rather than waiting for the payout to settle.
 */
export function useCreateWithdrawal() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (body: WithdrawalRequest) =>
      request<Withdrawal>("/wallet/withdrawals/", {
        method: "POST",
        body,
      }),
    onSuccess: () => {
      // The reserve posting is already in the ledger, so the statement is stale
      // for the same reason the balance is.
      invalidateLedger(queryClient);
    },
  });
}

/**
 * Poll one withdrawal until the bank has answered.
 *
 * The same shape as the top-up poll: `processing` is the only non-terminal state,
 * and `succeeded`, `failed` and `reversed` all mean the money is no longer in
 * flight — two of them because it came back.
 */
export function useWithdrawalStatus(id: string | null) {
  const queryClient = useQueryClient();

  return useQuery({
    queryKey: queryKeys.withdrawal(id ?? ""),
    queryFn: async () => {
      const withdrawal = await request<Withdrawal>(`/wallet/withdrawals/${id}/`);
      if (withdrawal.status !== "processing") {
        // The reversal or settle posting changed the balance.
        invalidateLedger(queryClient);
      }
      return withdrawal;
    },
    enabled: id !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === undefined || status === "processing" ? 2000 : false;
    },
  });
}

/**
 * Finish a withdrawal without a real payout. Sandbox only.
 *
 * The sandbox account has no domestic bank payout channel, so a payout asked for
 * there never settles on its own. The backend refuses this outside test mode and
 * answers 404, and `Withdrawal.simulatable` says which mode the server is in.
 */
export function useSimulateWithdrawal() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      outcome,
    }: {
      id: string;
      outcome: "succeed" | "fail";
    }) =>
      request<Withdrawal>(`/wallet/withdrawals/${id}/simulate/`, {
        method: "POST",
        body: { outcome },
      }),
    onSuccess: (withdrawal) => {
      // A failure gives the money back, and the screen stops polling once the row
      // it holds is terminal — so the balance refresh has to happen here rather
      // than in the poll.
      queryClient.setQueryData(queryKeys.withdrawal(withdrawal.id), withdrawal);
      invalidateLedger(queryClient);
    },
  });
}
