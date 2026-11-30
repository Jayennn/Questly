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
import { formatDateTime, formatRupiah, humanize } from "@/lib/format";
import {
  useBanUser,
  useLiftSanction,
  useReportedUser,
  useReportedUsers,
  useSuspendUser,
} from "@/lib/queries";

/**
 * Accounts with live reports.
 *
 * The three sanctions are different decisions with different consequences, which
 * is why they are three endpoints and three buttons rather than one status field:
 * a suspension leaves the account's quests alone, a ban cancels and refunds them,
 * and a lift restores access without verifying anything.
 */

/** The five locked reason codes the lift endpoint accepts. */
const LIFT_REASON_CODES = [
  { value: "appeal_accepted", label: "Appeal accepted" },
  { value: "false_positive", label: "False positive" },
  { value: "sanction_period_completed", label: "Sanction period completed" },
  { value: "case_resolved", label: "Case resolved" },
  { value: "admin_error", label: "Admin error" },
];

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

      {selected !== null ? <UserPanel key={selected} id={selected} /> : null}
    </div>
  );
}

function UserPanel({ id }: { id: string }) {
  const detail = useReportedUser(id);
  const suspend = useSuspendUser();
  const ban = useBanUser();
  const lift = useLiftSanction();
  const [reason, setReason] = useState("");
  const [reasonCode, setReasonCode] = useState(LIFT_REASON_CODES[0]?.value ?? "");

  if (detail.isPending) {
    return <EmptyState>Loading the account…</EmptyState>;
  }
  if (detail.isError) {
    return <ErrorNotice error={detail.error} />;
  }
  if (!detail.data) {
    return null;
  }

  const data = detail.data;
  const sanctioned = data.user.account_status !== "active";

  return (
    <Card>
      <CardHeader>
        <CardTitle>{data.user.username}</CardTitle>
        <CardDescription>
          {data.user.email} · {data.user.phone_number} ·{" "}
          {humanize(data.user.account_status)} ·{" "}
          {humanize(data.user.verification_status)}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
          <Row label="Level" value={String(data.gamification.level)} />
          <Row label="XP" value={String(data.gamification.xp)} />
          <Row label="Trust score" value={data.gamification.trust_score} />
          <Row
            label="Completion rate"
            value={`${data.gamification.completion_rate}%`}
          />
          <Row
            label="Completed quests"
            value={String(data.gamification.completed_quests)}
          />
          <Row
            label="Cancelled after approval"
            value={String(data.gamification.cancelled_after_approval)}
          />
          <Row
            label="Available balance"
            value={formatRupiah(data.wallet.available_balance)}
          />
          <Row label="Held in escrow" value={formatRupiah(data.wallet.held_balance)} />
          <Row
            label="Reports"
            value={`${data.activity.reports_received} received · ${data.activity.reports_submitted} submitted`}
          />
        </dl>

        {data.activity.moderation_actions.length > 0 ? (
          <div className="flex flex-col gap-1 text-sm">
            <span className="text-xs uppercase tracking-wide text-muted-foreground">
              Prior decisions
            </span>
            <ul className="flex flex-col gap-1">
              {data.activity.moderation_actions.map((action, index) => (
                <li key={index} className="text-muted-foreground">
                  {humanize(action.action)} · {formatDateTime(action.created_at)}
                  {action.reason ? ` · ${action.reason}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="sanction-reason">Reason</FieldLabel>
            <Textarea
              id="sanction-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="At least 10 characters: this is what the audit trail keeps."
            />
            <FieldError
              errors={[
                { message: fieldError(suspend.error, "reason") },
                { message: fieldError(ban.error, "reason") },
                { message: fieldError(lift.error, "reason") },
              ]}
            />
          </Field>

          {sanctioned ? (
            <Field>
              <FieldLabel htmlFor="lift-reason-code">Lift reason code</FieldLabel>
              <select
                id="lift-reason-code"
                className="h-8 w-fit rounded-lg border bg-transparent px-2 text-sm"
                value={reasonCode}
                onChange={(event) => setReasonCode(event.target.value)}
              >
                {LIFT_REASON_CODES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </Field>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={() =>
                suspend.mutate({ id: data.user.id, reason }, { onSuccess: () => setReason("") })
              }
              disabled={suspend.isPending || ban.isPending || lift.isPending}
            >
              {suspend.isPending ? "Suspending…" : "Suspend"}
            </Button>
            <Button
              variant="destructive"
              onClick={() =>
                ban.mutate({ id: data.user.id, reason }, { onSuccess: () => setReason("") })
              }
              disabled={suspend.isPending || ban.isPending || lift.isPending}
            >
              {ban.isPending ? "Banning…" : "Ban"}
            </Button>
            {sanctioned ? (
              <Button
                onClick={() =>
                  lift.mutate(
                    { id: data.user.id, reason, reasonCode },
                    { onSuccess: () => setReason("") },
                  )
                }
                disabled={suspend.isPending || ban.isPending || lift.isPending}
              >
                {lift.isPending ? "Lifting…" : "Lift sanction"}
              </Button>
            ) : null}
          </div>

          <p className="text-xs text-muted-foreground">
            A suspension leaves quests and escrow untouched; a ban cancels and
            refunds them, releases held assignments and closes pending
            applications. A lift restores access and does not verify the account.
          </p>

          <ErrorNotice error={suspend.error ?? ban.error ?? lift.error} />
        </FieldGroup>
      </CardContent>
    </Card>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col">
      <dt className="text-xs uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="text-sm">{value}</dd>
    </div>
  );
}
