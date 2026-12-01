import { useState } from "react";

import { EmptyState, ErrorNotice, PageHeader, Pagination } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { fieldError } from "@/lib/errors";
import { formatDateTime, formatRupiah, humanize } from "@/lib/format";
import {
  useAdminWithdrawals,
  useReconcileWithdrawal,
  type WithdrawalFilters,
} from "@/lib/queries";
import type { AdminWithdrawalRow, ReconciliationOutcome } from "@/lib/types";

/**
 * The withdrawal reconciliation queue, and E-66's resolve action.
 *
 * The queue answers "which payouts has the gateway not resolved". The action
 * answers the next question, which only a person can: having read the gateway's
 * dashboard, did the money leave?
 *
 * `external_id == provider_ref` is the row to look at first: it means no payout id
 * was ever learned, so a replay of that row is the request that would *create*
 * the payout rather than a duplicate of one.
 *
 * The form is inline rather than a modal, matching the moderation panels: a
 * dialog over a table hides the row it is deciding, and an operator reconciling
 * a payout is comparing it against the destination and the age.
 */
export function WithdrawalsRoute() {
  const [filters, setFilters] = useState<WithdrawalFilters>({
    status: "processing",
    page: 1,
  });
  const [selected, setSelected] = useState<AdminWithdrawalRow | null>(null);
  const queue = useAdminWithdrawals(filters);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Withdrawals"
        description="Payouts the gateway has not resolved. Resolving one moves money, so it needs the provider reference and the reason an operator read it from — and it is refused for a payout that has already been resolved."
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
            onClick={() => {
              setFilters({ status: tab.value, page: 1 });
              setSelected(null);
            }}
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
                <th className="py-2 pr-4 font-medium">Ledger</th>
                <th className="py-2 font-medium">Resolve</th>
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
                      {/*
                        Who decided, on what evidence. Shown only on rows a person
                        resolved: a callback-resolved row has a terminal status
                        too, and conflating the two would hide the fact that a
                        human made the call.
                      */}
                      {row.reconciliation ? (
                        <div className="mt-1 text-xs text-muted-foreground">
                          by {row.reconciliation.reconciled_by} ·{" "}
                          {formatDateTime(row.reconciliation.reconciled_at)}
                          {row.reconciliation.provider_reference ? (
                            <div className="font-mono">
                              {row.reconciliation.provider_reference}
                            </div>
                          ) : null}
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
                    <td className="py-3 pr-4 font-mono text-xs text-muted-foreground">
                      {row.ledger_transaction_id
                        ? row.ledger_transaction_id.slice(0, 8)
                        : "—"}
                    </td>
                    <td className="py-3">
                      {/*
                        Only an unresolved row can be reconciled; the server
                        refuses the rest with 409, and offering the button would
                        be offering a request that cannot succeed.
                      */}
                      {row.status === "processing" ? (
                        <Button
                          variant="outline"
                          onClick={() =>
                            setSelected(selected?.id === row.id ? null : row)
                          }
                        >
                          {selected?.id === row.id ? "Close" : "Reconcile"}
                        </Button>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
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
          onChange={(page) => {
            setFilters((f) => ({ ...f, page }));
            setSelected(null);
          }}
        />
      ) : null}

      {selected !== null ? (
        <ReconcilePanel
          key={selected.id}
          row={selected}
          onDone={() => setSelected(null)}
        />
      ) : null}
    </div>
  );
}

/**
 * Resolve one payout.
 *
 * The impact is spelled out before submission rather than left to be inferred
 * from the outcome name: "failed" refunds money, and an operator should read that
 * sentence next to the amount before pressing the button.
 */
function ReconcilePanel({
  row,
  onDone,
}: {
  row: AdminWithdrawalRow;
  onDone: () => void;
}) {
  const reconcile = useReconcileWithdrawal();
  const [outcome, setOutcome] = useState<ReconciliationOutcome>("succeeded");
  const [providerReference, setProviderReference] = useState(row.provider_ref);
  const [reason, setReason] = useState("");

  const impact =
    outcome === "failed"
      ? `Marks the payout failed and refunds ${formatRupiah(
          row.refundable,
        )} (the amount plus its fee) back to ${row.owner.username}.`
      : "Marks the payout settled. The money has already left the wallet — no balance change.";

  return (
    <Card>
      <CardHeader>
        <CardTitle>Reconcile {formatRupiah(row.amount)} to {row.owner.username}</CardTitle>
        <CardDescription>
          {row.bank_code} · {row.account_number} ·{" "}
          {row.account_holder_name} · requested{" "}
          {formatDateTime(row.created_at)}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="reconcile-outcome">Outcome</FieldLabel>
            <select
              id="reconcile-outcome"
              className="h-8 w-fit rounded-lg border bg-transparent px-2 text-sm"
              value={outcome}
              onChange={(event) =>
                setOutcome(event.target.value as ReconciliationOutcome)
              }
            >
              <option value="succeeded">Succeeded — the bank paid</option>
              <option value="failed">Failed — refund the wallet</option>
            </select>
            <FieldError errors={[{ message: fieldError(reconcile.error, "outcome") }]} />
          </Field>

          <Field>
            <FieldLabel htmlFor="reconcile-reference">
              Provider reference
            </FieldLabel>
            <Input
              id="reconcile-reference"
              className="font-mono"
              value={providerReference}
              onChange={(event) => setProviderReference(event.target.value)}
              placeholder="The id from the gateway dashboard"
              aria-invalid={Boolean(
                fieldError(reconcile.error, "provider_reference"),
              )}
            />
            <FieldError
              errors={[
                { message: fieldError(reconcile.error, "provider_reference") },
              ]}
            />
          </Field>

          <Field>
            <FieldLabel htmlFor="reconcile-reason">
              Why you concluded this
            </FieldLabel>
            <Textarea
              id="reconcile-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="At least 10 characters: this is the evidence the audit trail keeps."
            />
            <FieldError errors={[{ message: fieldError(reconcile.error, "reason") }]} />
          </Field>

          <p className="text-xs text-muted-foreground">{impact}</p>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant={outcome === "failed" ? "destructive" : "default"}
              disabled={reconcile.isPending}
              onClick={() =>
                reconcile.mutate(
                  {
                    id: row.id,
                    outcome,
                    providerReference,
                    reason,
                  },
                  { onSuccess: onDone },
                )
              }
            >
              {reconcile.isPending ? "Reconciling…" : "Confirm reconciliation"}
            </Button>
            <Button
              variant="outline"
              onClick={onDone}
              disabled={reconcile.isPending}
            >
              Cancel
            </Button>
          </div>

          <ErrorNotice error={reconcile.error} />
        </FieldGroup>
      </CardContent>
    </Card>
  );
}
