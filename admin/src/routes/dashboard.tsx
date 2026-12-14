import { Link } from "react-router";
import {
  BadgeCheckIcon,
  CircleAlertIcon,
  ShieldAlertIcon,
  UsersIcon,
  WalletIcon,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { DataState, PageHeader } from "@/components/page";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { actionLabel, objectTypeLabel } from "@/lib/audit";
import { describeError } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { useAdminCounts, useHealth, useRecentActivity } from "@/lib/queries";

/**
 * Dashboard.
 *
 * The three questions an operator opens the console with: is the API answering,
 * how much work is waiting, and what has been decided lately. Every number here
 * is the same query the sidebar reads, so the two cannot disagree.
 */
export function DashboardRoute() {
  const health = useHealth();
  const counts = useAdminCounts();
  const activity = useRecentActivity(8);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Dashboard"
        description="Decisions taken in this console are audited. Every queue below opens on the rows that need a person."
        actions={
          <HealthBadge
            status={health.data?.status}
            error={health.isError ? health.error : null}
            pending={health.isPending}
          />
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          to="/verifications"
          label="Verifications waiting"
          value={counts.data?.pendingVerifications}
          icon={BadgeCheckIcon}
          hint="Pending identity submissions"
        />
        <StatCard
          to="/moderation"
          label="Open reports"
          value={counts.data?.openReports}
          icon={ShieldAlertIcon}
          hint="Complaints not yet triaged"
        />
        <StatCard
          to="/withdrawals"
          label="Unresolved payouts"
          value={counts.data?.pendingWithdrawals}
          icon={WalletIcon}
          hint="In flight at the gateway"
        />
        <StatCard
          to="/users"
          label="Accounts"
          value={counts.data?.accounts}
          icon={UsersIcon}
          hint="Everyone with a row"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent decisions</CardTitle>
          <CardDescription>
            The newest entries in the audit log — the last eight things anybody
            did here, or the system did on their behalf.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <DataState
            isPending={activity.isPending}
            isError={activity.isError}
            error={activity.error}
            isEmpty={activity.data?.results.length === 0}
            loading="the audit log"
            empty="Nothing has been recorded yet."
            skeletonRows={4}
          >
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-45">When</TableHead>
                  <TableHead className="w-45">Actor</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead className="hidden md:table-cell">Target</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(activity.data?.results ?? []).map((row) => (
                  <TableRow key={row.id}>
                    <TableCell className="text-muted-foreground">
                      {formatDateTime(row.created_at)}
                    </TableCell>
                    <TableCell>
                      <span className="flex flex-col">
                        <span className="truncate">{row.actor.username}</span>
                        {row.actor.id === null ? (
                          <span className="text-xs text-muted-foreground">
                            no human actor
                          </span>
                        ) : null}
                      </span>
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline">{actionLabel(row.action)}</Badge>
                    </TableCell>
                    <TableCell className="hidden md:table-cell">
                      <span className="text-muted-foreground">
                        {objectTypeLabel(row.object_type)}
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </DataState>
        </CardContent>
      </Card>
    </div>
  );
}

function StatCard({
  to,
  label,
  value,
  icon: Icon,
  hint,
}: {
  to: string;
  label: string;
  value: number | undefined;
  icon: LucideIcon;
  hint: string;
}) {
  return (
    <Link to={to} className="group">
      <Card className="h-full transition-colors group-hover:bg-muted/40">
        <CardHeader>
          <div className="flex items-center justify-between gap-2">
            <CardDescription>{label}</CardDescription>
            <Icon className="size-4 text-muted-foreground" />
          </div>
          {value === undefined ? (
            <Skeleton className="h-8 w-16" />
          ) : (
            <CardTitle className="text-3xl tabular-nums">
              {value.toLocaleString()}
            </CardTitle>
          )}
        </CardHeader>
        <CardContent className="text-xs text-muted-foreground">{hint}</CardContent>
      </Card>
    </Link>
  );
}

function HealthBadge({
  status,
  error,
  pending,
}: {
  status: string | undefined;
  error: unknown;
  pending: boolean;
}) {
  if (pending) {
    return <Badge variant="outline">Checking the API…</Badge>;
  }

  if (error) {
    return (
      <Badge variant="destructive" title={describeError(error)}>
        <CircleAlertIcon />
        API unreachable
      </Badge>
    );
  }

  return <Badge variant="success">API {status ?? "ok"}</Badge>;
}
