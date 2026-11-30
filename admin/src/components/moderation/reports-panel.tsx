import { useState } from "react";

import { EmptyState, ErrorNotice, Pagination } from "@/components/page";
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
import { Textarea } from "@/components/ui/textarea";
import { fieldError } from "@/lib/errors";
import { formatDateTime, humanize } from "@/lib/format";
import {
  useForwardReport,
  useRejectReport,
  useReportDetail,
  useReportQueue,
  type ReportFilters,
} from "@/lib/queries";
import type { ReportRow } from "@/lib/types";

/**
 * The report queue: what people complained about, and the two triage decisions.
 *
 * A report is triaged, not judged here. Forwarding routes it to the flow that can
 * decide (quest or account moderation), and rejecting records that there was no
 * violation. The decision itself — deleting a quest, sanctioning an account —
 * lives on the target's own panel, because that is the resource the decision is
 * about and the one the audit trail names.
 */
export function ReportsPanel() {
  const [filters, setFilters] = useState<ReportFilters>({ status: "open", page: 1 });
  const [selected, setSelected] = useState<string | null>(null);
  const queue = useReportQueue(filters);

  const counts = queue.data?.status_counts ?? {};

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {[
          { value: "open", label: "Open" },
          { value: "forwarded", label: "Forwarded" },
          { value: "resolved", label: "Resolved" },
          { value: "rejected", label: "Rejected" },
        ].map((tab) => (
          <button
            key={tab.value}
            type="button"
            onClick={() => {
              setSelected(null);
              setFilters({ status: tab.value, page: 1 });
            }}
            className={`rounded-lg border px-2.5 py-1 transition-colors ${
              filters.status === tab.value
                ? "bg-muted text-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            {tab.label}
            {counts[tab.value] !== undefined ? (
              <span className="ml-1.5 text-xs text-muted-foreground">
                {counts[tab.value]}
              </span>
            ) : null}
          </button>
        ))}
      </div>

      {queue.isError ? <ErrorNotice error={queue.error} /> : null}

      {queue.isPending ? (
        <EmptyState>Loading reports…</EmptyState>
      ) : queue.data && queue.data.results.length === 0 ? (
        <EmptyState>No reports with this status.</EmptyState>
      ) : (
        <div className="flex flex-col gap-2">
          {(queue.data?.results ?? []).map((row) => (
            <ReportRowButton
              key={row.id}
              row={row}
              selected={selected === row.id}
              onSelect={() => setSelected(selected === row.id ? null : row.id)}
            />
          ))}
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

      {selected !== null ? (
        <ReportPanel key={selected} id={selected} onDecided={() => setSelected(null)} />
      ) : null}
    </div>
  );
}

function ReportRowButton({
  row,
  selected,
  onSelect,
}: {
  row: ReportRow;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`flex flex-col gap-1 rounded-lg border px-4 py-3 text-left text-sm transition-colors hover:bg-muted/50 ${
        selected ? "border-ring bg-muted/40" : ""
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline">{humanize(row.target_type)}</Badge>
        <Badge variant="secondary">{humanize(row.category)}</Badge>
        <span className="font-mono text-xs text-muted-foreground">
          {row.target_id}
        </span>
        <span className="ml-auto text-xs text-muted-foreground">
          {formatDateTime(row.created_at)}
        </span>
      </div>
      <span className="line-clamp-2 text-muted-foreground">
        {row.reason ?? "No reason recorded."}
      </span>
      <span className="text-xs text-muted-foreground">
        Filed by {row.reporter.username}
      </span>
    </button>
  );
}

function ReportPanel({ id, onDecided }: { id: string; onDecided: () => void }) {
  const detail = useReportDetail(id);
  const forward = useForwardReport();
  const reject = useRejectReport();
  const [reason, setReason] = useState("");

  if (detail.isPending) {
    return <EmptyState>Loading the report…</EmptyState>;
  }
  if (detail.isError) {
    return <ErrorNotice error={detail.error} />;
  }
  if (!detail.data) {
    return null;
  }

  const report = detail.data;
  const handled = report.status === "resolved" || report.status === "rejected";
  // The destination is not a choice: the API refuses a forward whose destination
  // does not match the target type, so the report's own target names it.
  const destination =
    report.target_type === "quest" ? "quest_moderation" : "user_moderation";

  return (
    <Card>
      <CardHeader>
        <CardTitle>Report {report.id.slice(0, 8)}</CardTitle>
        <CardDescription>
          Filed by {report.reporter.username} · {report.reporter.reports_submitted}{" "}
          submitted, {report.reporter.reports_upheld} upheld · account{" "}
          {humanize(report.reporter.account_status)}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-1 text-sm">
          <span className="text-xs uppercase tracking-wide text-muted-foreground">
            Reporter&apos;s words
          </span>
          <p className="whitespace-pre-wrap">{report.reason ?? "—"}</p>
        </div>

        <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
          <span>Target {report.target_id}</span>
          <span>Status {humanize(report.status)}</span>
          {report.resolution ? <span>Resolution {humanize(report.resolution)}</span> : null}
        </div>

        {report.moderation_actions.length > 0 ? (
          <div className="flex flex-col gap-1 text-sm">
            <span className="text-xs uppercase tracking-wide text-muted-foreground">
              Decisions so far
            </span>
            <ul className="flex flex-col gap-1">
              {report.moderation_actions.map((action) => (
                <li key={action.id} className="text-muted-foreground">
                  {humanize(action.action)} · {formatDateTime(action.created_at)}
                  {action.reason ? ` · ${action.reason}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {handled ? (
          <p className="text-sm text-muted-foreground">
            This report has already been handled.
          </p>
        ) : (
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="report-reason">Reason</FieldLabel>
              <Textarea
                id="report-reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Why this report is being rejected, or a note for the flow it is forwarded to."
              />
              <FieldError errors={[{ message: fieldError(reject.error, "reason") }]} />
            </Field>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                onClick={() =>
                  forward.mutate(
                    { id: report.id, destination, note: reason },
                    { onSuccess: onDecided },
                  )
                }
                disabled={forward.isPending || reject.isPending}
              >
                {forward.isPending
                  ? "Forwarding…"
                  : `Forward to ${humanize(destination)}`}
              </Button>
              <Button
                variant="destructive"
                onClick={() =>
                  reject.mutate(
                    { id: report.id, reason },
                    { onSuccess: onDecided },
                  )
                }
                disabled={forward.isPending || reject.isPending}
              >
                {reject.isPending ? "Rejecting…" : "Reject as unfounded"}
              </Button>
            </div>

            <ErrorNotice error={forward.error ?? reject.error} />
            <p className="text-xs text-muted-foreground">
              Forwarding does not decide anything: it moves the report to the
              queue whose decision can act on the target.
            </p>
          </FieldGroup>
        )}
      </CardContent>
    </Card>
  );
}
