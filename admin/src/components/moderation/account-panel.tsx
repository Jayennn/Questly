import { useState } from "react";

import { EmptyState, ErrorNotice } from "@/components/page";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { fieldError } from "@/lib/errors";
import { formatDateTime, formatRupiah, humanize } from "@/lib/format";
import {
  useBanUser,
  useLiftSanction,
  useSuspendUser,
  useUserModeration,
} from "@/lib/queries";

/**
 * One account, and the three decisions that can be taken on it.
 *
 * Shared by the reported-accounts queue and the directory because it is the same
 * resource: `GET /admin/users/{id}/moderation/` reads by id and has no notion of
 * whether a report exists, so an account nobody reported is judged by the same
 * panel, with the same trail, as one that was.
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

export function AccountPanel({ id }: { id: string }) {
  const detail = useUserModeration(id);
  const suspend = useSuspendUser();
  const ban = useBanUser();
  const lift = useLiftSanction();
  const [reason, setReason] = useState("");
  const [reasonCode, setReasonCode] = useState(LIFT_REASON_CODES[0]?.value ?? "");
  /**
   * The contract's acknowledgement, and the reason it is a checkbox rather than a
   * constant: the API refuses a lift unless `confirm_verified` is true, because a
   * lift is not a verification. Sending `true` from the console would be this
   * screen agreeing on the operator's behalf to something they never read.
   */
  const [liftAcknowledged, setLiftAcknowledged] = useState(false);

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
  const busy = suspend.isPending || ban.isPending || lift.isPending;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{data.user.username}</CardTitle>
        <CardDescription>
          {data.user.email} · {data.user.phone_number} ·{" "}
          {humanize(data.user.account_status)} ·{" "}
          {humanize(data.user.verification_status)} · joined{" "}
          {formatDateTime(data.user.created_at)}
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
            <>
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

              <label className="flex items-start gap-2 text-sm text-muted-foreground">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={liftAcknowledged}
                  onChange={(event) => setLiftAcknowledged(event.target.checked)}
                />
                <span>
                  I understand a lift restores account access only. It does not
                  verify the account, and an unverified account still cannot
                  transact.
                </span>
              </label>
            </>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={() =>
                suspend.mutate({ id: data.user.id, reason }, { onSuccess: () => setReason("") })
              }
              disabled={busy}
            >
              {suspend.isPending ? "Suspending…" : "Suspend"}
            </Button>
            <Button
              variant="destructive"
              onClick={() =>
                ban.mutate({ id: data.user.id, reason }, { onSuccess: () => setReason("") })
              }
              disabled={busy}
            >
              {ban.isPending ? "Banning…" : "Ban"}
            </Button>
            {sanctioned ? (
              <Button
                onClick={() =>
                  lift.mutate(
                    {
                      id: data.user.id,
                      reason,
                      reasonCode,
                      confirmVerified: liftAcknowledged,
                    },
                    {
                      onSuccess: () => {
                        setReason("");
                        setLiftAcknowledged(false);
                      },
                    },
                  )
                }
                // Both gates: the API refuses an unacknowledged lift, and the
                // checkbox is the only place that acknowledgement is given.
                disabled={busy || !liftAcknowledged}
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
