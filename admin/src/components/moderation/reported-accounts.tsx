import { useState } from "react";

import { AccountPanel } from "@/components/moderation/account-panel";
import { DataState, DetailSheet, Pagination } from "@/components/page";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDateTime, humanize } from "@/lib/format";
import { useReportedUsers } from "@/lib/queries";

/**
 * Accounts with live reports.
 *
 * The decision itself lives in `AccountPanel`, which the directory reuses: the
 * queue is how an operator finds a reported account, not a different way of
 * judging one.
 */
export function ReportedAccountsPanel() {
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const queue = useReportedUsers(page);
  const rows = queue.data?.results ?? [];

  return (
    <div className="flex flex-col gap-4">
      <DataState
        isPending={queue.isPending}
        isError={queue.isError}
        error={queue.error}
        isEmpty={rows.length === 0}
        loading="reported accounts"
        empty="No accounts have live reports."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Account</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="hidden md:table-cell">
                  Verification
                </TableHead>
                <TableHead>Reports</TableHead>
                <TableHead className="hidden lg:table-cell">Latest</TableHead>
                <TableHead className="w-24 text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row.user.id}>
                  <TableCell className="font-medium">
                    {row.user.username}
                  </TableCell>
                  <TableCell>
                    <StatusBadge value={row.account_status} />
                  </TableCell>
                  <TableCell className="hidden md:table-cell">
                    <StatusBadge value={row.verification_status} />
                  </TableCell>
                  <TableCell>
                    <Badge variant="destructive">{row.report_count}</Badge>
                  </TableCell>
                  <TableCell className="hidden text-muted-foreground lg:table-cell">
                    {row.latest_report
                      ? `${humanize(row.latest_report.category)} · ${formatDateTime(
                          row.latest_report.created_at,
                        )}`
                      : "—"}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setSelected(row.user.id)}
                    >
                      Open
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </DataState>

      {queue.data ? (
        <Pagination
          page={queue.data.page}
          totalPages={queue.data.total_pages}
          busy={queue.isFetching}
          onChange={setPage}
        />
      ) : null}

      <DetailSheet
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelected(null);
          }
        }}
        title="Account"
        description="Sanctions are taken here, with the same trail as one reached from the directory."
      >
        {selected !== null ? <AccountPanel key={selected} id={selected} /> : null}
      </DetailSheet>
    </div>
  );
}
