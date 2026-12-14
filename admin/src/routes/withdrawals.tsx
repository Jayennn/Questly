import { useState } from "react";
import { toast } from "sonner";

import {
  CopyId,
  DataState,
  DetailGrid,
  DetailRow,
  DetailSheet,
  ErrorNotice,
  PageHeader,
  Pagination,
} from "@/components/page";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { fieldError } from "@/lib/errors";
import { formatDateTime, formatRupiah } from "@/lib/format";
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
 * The row's age is the column that matters most: a payout still `processing`
 * after an hour is the one the sweep has not settled, and it is sorted oldest
 * first by the API for exactly that reason.
 */
export function WithdrawalsRoute() {
  const [filters, setFilters] = useState<WithdrawalFilters>({
    status: "processing",
    page: 1,
  });
  const [selected, setSelected] = useState<AdminWithdrawalRow | null>(null);
  const queue = useAdminWithdrawals(filters);
  const rows = queue.data?.results ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Withdrawals"
        description="Payouts the gateway has not resolved. Resolving one moves money, so it needs the provider reference and the reason an operator read it from — and it is refused for a payout that has already been resolved."
      />

      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={filters.status === "" ? "all" : filters.status}
          onValueChange={(value) => {
            setFilters({ status: value === "all" ? "" : value, page: 1 });
            setSelected(null);
          }}
        >
          <SelectTrigger size="sm" className="w-44">
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            {/*
             * `""` is "every row regardless of state", which is a different query
             * from an absent status — the endpoint defaults to `processing` when
             * the parameter is missing. The sentinel keeps Radix from seeing an
             * empty item value while the state keeps the API's word.
             */}
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="processing">In flight</SelectItem>
            <SelectItem value="succeeded">Succeeded</SelectItem>
            <SelectItem value="failed">Failed</SelectItem>
            <SelectItem value="reversed">Reversed</SelectItem>
          </SelectContent>
        </Select>

        {queue.isFetching && !queue.isPending ? (
          <Spinner className="text-muted-foreground" />
        ) : null}
      </div>

      <DataState
        isPending={queue.isPending}
        isError={queue.isError}
        error={queue.error}
        isEmpty={rows.length === 0}
        loading="the queue"
        empty="No payouts in this state."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Amount</TableHead>
                <TableHead>Owner</TableHead>
                <TableHead className="hidden lg:table-cell">Destination</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="hidden md:table-cell">Age</TableHead>
                <TableHead className="hidden lg:table-cell">
                  Provider ref
                </TableHead>
                <TableHead className="w-28 text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => {
                const resolved = row.status !== "processing";
                return (
                  <TableRow key={row.id}>
                    <TableCell className="font-medium whitespace-nowrap tabular-nums">
                      {formatRupiah(row.amount)}
                    </TableCell>
                    <TableCell>{row.owner.username}</TableCell>
                    <TableCell className="hidden text-muted-foreground lg:table-cell">
                      <span className="flex flex-col">
                        <span>
                          {row.bank_code} · {row.account_number}
                        </span>
                        <span className="text-xs">
                          {row.account_holder_name}
                        </span>
                      </span>
                    </TableCell>
                    <TableCell>
                      <div className="flex flex-col gap-1">
                        <StatusBadge value={row.status} />
                        {row.reconciliation ? (
                          <Badge variant="outline" className="self-start">
                            by hand
                          </Badge>
                        ) : null}
                      </div>
                    </TableCell>
                    <TableCell className="hidden whitespace-nowrap text-muted-foreground md:table-cell">
                      {humanizeAge(row.age_minutes)}
                    </TableCell>
                    <TableCell className="hidden lg:table-cell">
                      <CopyId value={row.provider_ref} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setSelected(row)}
                        disabled={resolved}
                      >
                        {resolved ? "Resolved" : "Reconcile"}
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </DataState>

      {queue.data ? (
        <Pagination
          page={queue.data.page}
          totalPages={queue.data.total_pages}
          busy={queue.isFetching}
          onChange={(page) => {
            setFilters((current) => ({ ...current, page }));
            setSelected(null);
          }}
        />
      ) : null}

      <DetailSheet
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelected(null);
          }
        }}
        title={
          selected ? `Reconcile ${formatRupiah(selected.amount)}` : "Reconcile"
        }
        description="Only a processing row can be resolved. The reference and the reason are stored on the row and written into the audit entry."
      >
        {selected !== null ? (
          <ReconcilePanel
            key={selected.id}
            row={selected}
            onDone={() => setSelected(null)}
          />
        ) : null}
      </DetailSheet>
    </div>
  );
}

/** `age_minutes` in the unit an operator thinks in. */
function humanizeAge(minutes: number): string {
  if (minutes < 60) {
    return `${minutes} min`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 48) {
    return `${hours} h`;
  }
  return `${Math.floor(hours / 24)} d`;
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
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge value={row.status} />
        <Badge variant="outline">{humanizeAge(row.age_minutes)} old</Badge>
        <span className="text-xs text-muted-foreground">
          requested {formatDateTime(row.created_at)}
        </span>
      </div>

      <DetailGrid>
        <DetailRow label="Owner" value={row.owner.username} />
        <DetailRow label="Amount" value={formatRupiah(row.amount)} />
        <DetailRow
          label="Refundable"
          value={`${formatRupiah(row.refundable)} (amount + fee)`}
        />
        <DetailRow
          label="Destination"
          value={`${row.bank_code} · ${row.account_number}`}
        />
        <DetailRow label="Account holder" value={row.account_holder_name} />
        <DetailRow label="Provider ref" value={<CopyId value={row.provider_ref} />} />
        <DetailRow label="External id" value={<CopyId value={row.external_id} />} />
        <DetailRow
          label="Ledger transaction"
          value={<CopyId value={row.ledger_transaction_id} />}
        />
        {row.failure_code ? (
          <DetailRow label="Failure code" value={row.failure_code} mono />
        ) : null}
      </DetailGrid>

      {row.reconciliation ? (
        <div className="flex flex-col gap-1 rounded-lg border p-3">
          <span className="text-xs tracking-wide text-muted-foreground uppercase">
            Already reconciled by hand
          </span>
          <span className="text-sm break-words">
            {formatDateTime(row.reconciliation.reconciled_at)} ·{" "}
            {row.reconciliation.reconciled_by}
          </span>
          {row.reconciliation.provider_reference ? (
            <span className="font-mono text-xs break-all text-muted-foreground">
              {row.reconciliation.provider_reference}
            </span>
          ) : null}
          {row.reconciliation.note ? (
            <span className="text-sm break-words text-muted-foreground">
              {row.reconciliation.note}
            </span>
          ) : null}
        </div>
      ) : null}

      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="reconcile-outcome">Outcome</FieldLabel>
          <Select
            value={outcome}
            onValueChange={(value) =>
              setOutcome(value as ReconciliationOutcome)
            }
          >
            <SelectTrigger id="reconcile-outcome" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="succeeded">Succeeded — the bank paid</SelectItem>
              <SelectItem value="failed">Failed — refund the wallet</SelectItem>
            </SelectContent>
          </Select>
          <FieldError
            errors={[{ message: fieldError(reconcile.error, "outcome") }]}
          />
        </Field>

        <Field>
          <FieldLabel htmlFor="reconcile-reference">Provider reference</FieldLabel>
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
          <FieldError
            errors={[{ message: fieldError(reconcile.error, "reason") }]}
          />
          <FieldDescription>{impact}</FieldDescription>
        </Field>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={outcome === "failed" ? "destructive" : "default"}
            disabled={reconcile.isPending}
            onClick={() =>
              reconcile.mutate(
                { id: row.id, outcome, providerReference, reason },
                {
                  onSuccess: () => {
                    toast.success(
                      outcome === "failed"
                        ? "Payout failed; the wallet was refunded"
                        : "Payout marked settled",
                    );
                    onDone();
                  },
                },
              )
            }
          >
            {reconcile.isPending ? (
              <>
                <Spinner />
                Reconciling…
              </>
            ) : (
              "Confirm reconciliation"
            )}
          </Button>
          <Button variant="outline" onClick={onDone} disabled={reconcile.isPending}>
            Cancel
          </Button>
        </div>

        <ErrorNotice error={reconcile.error} />
      </FieldGroup>
    </div>
  );
}
