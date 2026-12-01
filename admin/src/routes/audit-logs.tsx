import { useState } from "react";

import { EmptyState, ErrorNotice, PageHeader, Pagination } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { fieldError } from "@/lib/errors";
import { formatDateTime, humanize } from "@/lib/format";
import { useAuditLogs, type AuditLogFilters } from "@/lib/queries";
import type { AuditLogRow } from "@/lib/types";

/**
 * The audit log: every decision an Admin — or the system acting for one — wrote.
 *
 * Read-only, and there is no screen that edits an entry: the log is append-only in
 * the backend, so a console that offered an edit would be offering something the
 * API refuses. The filters are the endpoint's own — actor, action, object type and
 * object id — because a filter the reader invents is a query that answers a
 * question the log does not record.
 *
 * The action and object-type catalogues below mirror `AuditAction` and
 * `OBJECT_TYPES` in the backend (`apps/audit/models/log.py`,
 * `apps/audit/services.py`). They are closed lists there and the endpoint refuses
 * a value outside them, so a stale entry here fails loudly with the API's own
 * "must be one of …" rather than silently filtering to nothing. That is the
 * reason to keep them here at all: a free-text action box would let a typo look
 * like an event that never happened.
 */
const AUDIT_ACTIONS = [
  { value: "quest_deleted", label: "Quest deleted" },
  { value: "quest_delete_refused", label: "Quest delete refused" },
  { value: "report_forwarded", label: "Report forwarded" },
  { value: "report_rejected", label: "Report rejected" },
  { value: "user_suspended", label: "User suspended" },
  { value: "user_banned", label: "User banned" },
  { value: "sanction_lifted", label: "Sanction lifted" },
  { value: "verification_approved", label: "Verification approved" },
  { value: "verification_rejected", label: "Verification rejected" },
  { value: "verification_review_claimed", label: "Verification review claimed" },
  { value: "verification_expired", label: "Verification expired" },
  { value: "ktp_document_viewed", label: "KTP document viewed" },
  { value: "ktp_document_purged", label: "KTP document purged" },
  { value: "escrow_held", label: "Escrow held" },
  { value: "escrow_released", label: "Escrow released" },
  { value: "escrow_refunded", label: "Escrow refunded" },
  { value: "withdrawal_reserved", label: "Withdrawal reserved" },
  { value: "withdrawal_settled", label: "Withdrawal settled" },
  { value: "withdrawal_failed", label: "Withdrawal failed" },
  { value: "assignment_cancelled", label: "Assignment cancelled" },
];

const OBJECT_TYPES = [
  { value: "quest", label: "Quest" },
  { value: "user", label: "User" },
  { value: "user_verification", label: "User verification" },
  { value: "report", label: "Report" },
  { value: "payment_transaction", label: "Payment transaction" },
  { value: "withdrawal", label: "Withdrawal" },
  { value: "ledger_transaction", label: "Ledger transaction" },
  { value: "message", label: "Message" },
];

const NO_FILTERS: AuditLogFilters = {
  action: "",
  objectType: "",
  objectId: "",
  actorId: "",
  page: 1,
};

/** Whether a set of filters narrows anything — the page number alone does not. */
function isBlank(filters: AuditLogFilters): boolean {
  return (
    filters.action === "" &&
    filters.objectType === "" &&
    filters.objectId.trim() === "" &&
    filters.actorId.trim() === ""
  );
}

export function AuditLogRoute() {
  // Two states on purpose: the form holds what the operator is typing, the query
  // holds what was submitted. One state would re-query the log on every keystroke
  // of a UUID, which is both a request per character and a list that changes under
  // the cursor.
  const [draft, setDraft] = useState<AuditLogFilters>(NO_FILTERS);
  const [applied, setApplied] = useState<AuditLogFilters>(NO_FILTERS);
  const log = useAuditLogs(applied);

  const rows = log.data?.results ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Audit log"
        description="Append-only: every entry was written by the endpoint that took the decision. Newest first, and the filters are the ones the log can actually answer."
      />

      <form
        className="flex flex-wrap items-end gap-3 text-sm"
        onSubmit={(event) => {
          event.preventDefault();
          setApplied({ ...draft, page: 1 });
        }}
      >
        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Action
          </span>
          <select
            className="h-8 rounded-lg border bg-transparent px-2 text-sm"
            value={draft.action}
            onChange={(event) =>
              setDraft((current) => ({ ...current, action: event.target.value }))
            }
          >
            <option value="">Any action</option>
            {AUDIT_ACTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Target type
          </span>
          <select
            className="h-8 rounded-lg border bg-transparent px-2 text-sm"
            value={draft.objectType}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                objectType: event.target.value,
              }))
            }
          >
            <option value="">Any target</option>
            {OBJECT_TYPES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Target id
          </span>
          <Input
            className="w-64 font-mono"
            placeholder="UUID"
            value={draft.objectId}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                objectId: event.target.value,
              }))
            }
            aria-invalid={Boolean(fieldError(log.error, "object_id"))}
          />
          {fieldError(log.error, "object_id") ? (
            <span className="text-xs text-destructive">
              {fieldError(log.error, "object_id")}
            </span>
          ) : null}
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Actor id
          </span>
          <Input
            className="w-64 font-mono"
            placeholder="UUID"
            value={draft.actorId}
            onChange={(event) =>
              setDraft((current) => ({ ...current, actorId: event.target.value }))
            }
            aria-invalid={Boolean(fieldError(log.error, "actor_id"))}
          />
          {fieldError(log.error, "actor_id") ? (
            <span className="text-xs text-destructive">
              {fieldError(log.error, "actor_id")}
            </span>
          ) : null}
        </label>

        <div className="flex items-center gap-2">
          <Button type="submit">Apply filters</Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setDraft(NO_FILTERS);
              setApplied(NO_FILTERS);
            }}
            disabled={isBlank(draft) && isBlank(applied)}
          >
            Clear
          </Button>
        </div>
      </form>

      <ErrorNotice error={log.error} />

      {log.isPending ? (
        <EmptyState>Loading the log…</EmptyState>
      ) : log.isError ? null : rows.length === 0 ? (
        <EmptyState>No entries match these filters.</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-3xl border-collapse text-sm">
            <thead>
              <tr className="border-b text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="py-2 pr-4 font-medium">When</th>
                <th className="py-2 pr-4 font-medium">Actor</th>
                <th className="py-2 pr-4 font-medium">Action</th>
                <th className="py-2 pr-4 font-medium">Target</th>
                <th className="py-2 font-medium">Metadata</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <LogRow key={row.id} row={row} />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {log.data ? (
        <Pagination
          page={log.data.page}
          totalPages={log.data.total_pages}
          busy={log.isFetching}
          onChange={(page) => setApplied((current) => ({ ...current, page }))}
        />
      ) : null}
    </div>
  );
}

function LogRow({ row }: { row: AuditLogRow }) {
  return (
    <tr className="border-b align-top">
      <td className="py-3 pr-4 whitespace-nowrap">
        {formatDateTime(row.created_at)}
      </td>
      <td className="py-3 pr-4">
        <div className="flex flex-col">
          <span>{row.actor.username}</span>
          {/*
            A null id is an entry no human wrote — a sweep or a gateway callback —
            and the username is the label the writer recorded for itself. Saying so
            keeps "system" from reading like an account named system.
          */}
          {row.actor.id === null ? (
            <span className="text-xs text-muted-foreground">no human actor</span>
          ) : (
            <span className="font-mono text-xs text-muted-foreground">
              {row.actor.id}
            </span>
          )}
        </div>
      </td>
      <td className="py-3 pr-4">
        <Badge variant="outline">{humanize(row.action)}</Badge>
      </td>
      <td className="py-3 pr-4">
        <div className="flex flex-col gap-1">
          <Badge variant="secondary">{humanize(row.object_type)}</Badge>
          <span className="font-mono text-xs text-muted-foreground">
            {row.object_id ?? "—"}
          </span>
        </div>
      </td>
      <td className="py-3">
        <Metadata value={row.metadata} />
      </td>
    </tr>
  );
}

/**
 * The entry's recorded detail, as key/value lines.
 *
 * Rendered generically rather than per action: the backend writes a different
 * metadata shape for each event, and a screen that knew them all would need a
 * branch per writer — the next writer would then be invisible here. Values that
 * are not scalars are shown as JSON, which is what they are.
 */
function Metadata({ value }: { value: Record<string, unknown> }) {
  const entries = Object.entries(value);
  if (entries.length === 0) {
    return <span className="text-xs text-muted-foreground">—</span>;
  }

  return (
    <dl className="flex flex-col gap-0.5 text-xs">
      {entries.map(([key, entry]) => (
        <div key={key} className="flex gap-1.5">
          <dt className="shrink-0 text-muted-foreground">{humanize(key)}</dt>
          <dd className="break-all font-mono">{renderMetadataValue(entry)}</dd>
        </div>
      ))}
    </dl>
  );
}

function renderMetadataValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
}
