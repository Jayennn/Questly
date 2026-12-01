import { useState } from "react";

import { AccountPanel } from "@/components/moderation/account-panel";
import { EmptyState, ErrorNotice, Pagination } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import { formatDateTime, humanize } from "@/lib/format";
import { useReportedUsers } from "@/lib/queries";

/**
 * Accounts with live reports.
 *
 * The decision itself lives in `AccountPanel`, which the directory reuses: the
 * queue is how an operator finds a reported account, not a different way of
 * judging one.
 */
export function UsersPanel() {
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const queue = useReportedUsers(page);

  return (
    <div className="flex flex-col gap-4">
      {queue.isError ? <ErrorNotice error={queue.error} /> : null}

      {queue.isPending ? (
        <EmptyState>Loading reported accounts…</EmptyState>
      ) : queue.data && queue.data.results.length === 0 ? (
        <EmptyState>No accounts have live reports.</EmptyState>
      ) : (
        <div className="flex flex-col gap-2">
          {(queue.data?.results ?? []).map((row) => (
            <button
              key={row.user.id}
              type="button"
              onClick={() =>
                setSelected(selected === row.user.id ? null : row.user.id)
              }
              className={`flex flex-col gap-1 rounded-lg border px-4 py-3 text-left text-sm transition-colors hover:bg-muted/50 ${
                selected === row.user.id ? "border-ring bg-muted/40" : ""
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{row.user.username}</span>
                <Badge variant="outline">{humanize(row.account_status)}</Badge>
                <Badge variant="secondary">
                  {humanize(row.verification_status)}
                </Badge>
                <Badge variant="destructive">
                  {row.report_count} {row.report_count === 1 ? "report" : "reports"}
                </Badge>
              </div>
              {row.latest_report ? (
                <span className="text-xs text-muted-foreground">
                  Latest: {humanize(row.latest_report.category)} on{" "}
                  {formatDateTime(row.latest_report.created_at)}
                </span>
              ) : null}
            </button>
          ))}
        </div>
      )}

      {queue.data ? (
        <Pagination
          page={queue.data.page}
          totalPages={queue.data.total_pages}
          busy={queue.isFetching}
          onChange={setPage}
        />
      ) : null}

      {selected !== null ? <AccountPanel key={selected} id={selected} /> : null}
    </div>
  );
}
