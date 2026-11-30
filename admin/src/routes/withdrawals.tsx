import { useState } from "react";

import { EmptyState, ErrorNotice, PageHeader, Pagination } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { formatDateTime, formatRupiah, humanize } from "@/lib/format";
import { useAdminWithdrawals, type WithdrawalFilters } from "@/lib/queries";

/**
 * The withdrawal reconciliation queue.
 *
 * Read-only, and deliberately so: the only route that resolves a payout is
 * `manage.py reconcile_withdrawals`, which reads the gateway rather than a
 * human's decision. The contract's `POST …/{id}/reconcile` is a money movement
 * that requires provider evidence, and the backend does not implement it — so
 * this screen shows what an operator needs to decide *whether* to run the
 * reconciliation, and offers no button that would move money without it.
 *
 * `external_id == provider_ref` is the row to look at first: it means no payout id
 * was ever learned, so a replay of that row is the request that would create the
 * payout rather than a duplicate of one.
 */
export function WithdrawalsRoute() {
  const [filters, setFilters] = useState<WithdrawalFilters>({
    status: "processing",
    page: 1,
  });
  const queue = useAdminWithdrawals(filters);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Withdrawals"
        description="Payouts the gateway has not resolved. The queue is read-only: resolving one is a money movement, and the only path that performs it is `manage.py reconcile_withdrawals`."
      />

      <div className="flex flex-wrap items-center gap-2 text-sm">
        {[
          { value: "processing", label: "In flight" },
          { value: "succeeded", label: "Succeeded" },
          { value: "failed", label: "Failed" },
          { value: "reversed", label: "Reversed" },
          { value: "", label: "All" },
        ].map((tab) => (
          <button
            key={tab.value}
            type="button"
            onClick={() => setFilters({ status: tab.value, page: 1 })}
            className={`rounded-lg border px-2.5 py-1 transition-colors ${
              filters.status === tab.value
                ? "bg-muted text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {queue.isError ? <ErrorNotice error={queue.error} /> : null}

      {queue.isPending ? (
        <EmptyState>Loading withdrawals…</EmptyState>
      ) : queue.data && queue.data.results.length === 0 ? (
        <EmptyState>Nothing in this queue.</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-3xl border-collapse text-sm">
            <thead>
              <tr className="border-b text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="py-2 pr-4 font-medium">Requested</th>
                <th className="py-2 pr-4 font-medium">Owner</th>
                <th className="py-2 pr-4 font-medium">Amount</th>
                <th className="py-2 pr-4 font-medium">Destination</th>
                <th className="py-2 pr-4 font-medium">Status</th>
                <th className="py-2 pr-4 font-medium">Gateway</th>
                <th className="py-2 font-medium">Ledger</th>
              </tr>
            </thead>
            <tbody>
              {(queue.data?.results ?? []).map((row) => {
                const unconfirmed = row.external_id === row.provider_ref;
                return (
                  <tr key={row.id} className="border-b align-top">
                    <td className="py-3 pr-4">
                      <div className="flex flex-col">
                        <span>{formatDateTime(row.created_at)}</span>
                        <span className="text-xs text-muted-foreground">
                          {row.age_minutes} min ago
                        </span>
                      </div>
                    </td>
                    <td className="py-3 pr-4">{row.owner.username}</td>
                    <td className="py-3 pr-4 font-mono">
                      {formatRupiah(row.amount)}
                    </td>
                    <td className="py-3 pr-4">
                      <div className="flex flex-col">
                        <span>{row.account_holder_name}</span>
                        <span className="text-xs text-muted-foreground">
                          {row.bank_code} · {row.account_number}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 pr-4">
                      <Badge variant="outline">{humanize(row.status)}</Badge>
                      {row.failure_code ? (
                        <div className="mt-1 text-xs text-muted-foreground">
                          {row.failure_code}
                        </div>
                      ) : null}
                    </td>
                    <td className="py-3 pr-4">
                      <div className="flex flex-col font-mono text-xs">
                        <span>{row.provider_ref}</span>
                        {unconfirmed ? (
                          <span className="text-muted-foreground">
                            no payout id learned
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="py-3 font-mono text-xs text-muted-foreground">
                      {row.ledger_transaction_id
                        ? row.ledger_transaction_id.slice(0, 8)
                        : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {queue.data ? (
        <Pagination
          page={queue.data.page}
          totalPages={queue.data.total_pages}
          busy={queue.isFetching}
          onChange={(page) => setFilters((f) => ({ ...f, page }))}
        />
      ) : null}
    </div>
  );
}
