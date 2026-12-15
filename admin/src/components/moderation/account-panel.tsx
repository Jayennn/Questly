import { useState } from "react";
import { BanIcon, ShieldCheckIcon, ShieldOffIcon, Undo2Icon } from "lucide-react";
import { toast } from "sonner";

import {
  CopyId,
  DetailGrid,
  DetailRow,
  ErrorNotice,
} from "@/components/page";
import { StatusBadge } from "@/components/status-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/lib/auth";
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
  const { user: currentAdmin } = useAuth();
  const detail = useUserModeration(id);
  const suspend = useSuspendUser();
  const ban = useBanUser();
  const lift = useLiftSanction();
  const [reason, setReason] = useState("");
  const [reasonCode, setReasonCode] = useState(
    LIFT_REASON_CODES[0]?.value ?? "",
  );
  /**
   * The contract's acknowledgement, and the reason it is a checkbox rather than a
   * constant: the API refuses a lift unless `confirm_verified` is true, because a
   * lift is not a verification. Sending `true` from the console would be this
   * screen agreeing on the operator's behalf to something they never read.
   */
  const [liftAcknowledged, setLiftAcknowledged] = useState(false);

  if (detail.isPending) {
    return (
      <div className="flex flex-col gap-3">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-4 w-64" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }
  if (detail.isError) {
    return <ErrorNotice error={detail.error} />;
  }
  if (!detail.data) {
    return null;
  }

  const data = detail.data;
  const isSelf = currentAdmin?.id === data.user.id;
  const isAdminAccount =
    data.user.is_superuser || data.user.is_staff || data.user.role === "admin";
  const isProtected = isSelf || isAdminAccount;
  const sanctioned = data.user.account_status !== "active";
  const busy = suspend.isPending || ban.isPending || lift.isPending;
  const resetReason = () => setReason("");

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <span className="text-base font-medium break-words">
          {data.user.username}
        </span>
        <span className="text-sm break-words text-muted-foreground">
          {data.user.email} · {data.user.phone_number}
        </span>
        <span className="mt-1 flex flex-wrap items-center gap-1.5">
          {isAdminAccount ? (
            <Badge variant="default">
              {data.user.is_superuser ? "Superuser" : "Admin"}
            </Badge>
          ) : null}
          <StatusBadge value={data.user.account_status} />
          <StatusBadge value={data.user.verification_status} />
          <span className="text-xs text-muted-foreground">
            joined {formatDateTime(data.user.created_at)}
          </span>
        </span>
      </div>

      <DetailGrid>
        <DetailRow label="Level" value={String(data.gamification.level)} />
        <DetailRow label="XP" value={String(data.gamification.xp)} />
        <DetailRow label="Trust score" value={data.gamification.trust_score} />
        <DetailRow
          label="Completion rate"
          value={`${data.gamification.completion_rate}%`}
        />
        <DetailRow
          label="Completed quests"
          value={String(data.gamification.completed_quests)}
        />
        <DetailRow
          label="Cancelled after approval"
          value={String(data.gamification.cancelled_after_approval)}
        />
        <DetailRow
          label="Available balance"
          value={formatRupiah(data.wallet.available_balance)}
        />
        <DetailRow
          label="Held in escrow"
          value={formatRupiah(data.wallet.held_balance)}
        />
        <DetailRow
          label="Reports"
          value={`${data.activity.reports_received} received · ${data.activity.reports_submitted} submitted`}
        />
        <DetailRow label="Account id" value={<CopyId value={data.user.id} />} />
      </DetailGrid>

      {data.recent_quests.length > 0 ? (
        <div className="flex flex-col gap-1">
          <span className="text-xs tracking-wide text-muted-foreground uppercase">
            Recent quests
          </span>
          <ul className="flex flex-col gap-1 text-sm">
            {data.recent_quests.map((quest) => (
              <li key={quest.id} className="flex min-w-0 items-center gap-2">
                <span className="truncate">{quest.title}</span>
                <StatusBadge value={quest.status} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {data.activity.moderation_actions.length > 0 ? (
        <div className="flex flex-col gap-1">
          <span className="text-xs tracking-wide text-muted-foreground uppercase">
            Prior decisions
          </span>
          <ul className="flex flex-col gap-1 text-sm">
            {data.activity.moderation_actions.map((action, index) => (
              <li key={index} className="break-words text-muted-foreground">
                {humanize(action.action)} · {formatDateTime(action.created_at)}
                {action.reason ? ` · ${action.reason}` : ""}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <Separator />

      {isProtected ? (
        <Alert>
          <ShieldCheckIcon />
          <AlertTitle>Protected administrator account</AlertTitle>
          <AlertDescription>
            {isSelf
              ? "You cannot suspend or ban your own account. Administrator accounts are protected from moderation sanctions."
              : "Administrator accounts are protected from moderation sanctions and cannot be suspended or banned."}
          </AlertDescription>
        </Alert>
      ) : (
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
              <Select value={reasonCode} onValueChange={setReasonCode}>
                <SelectTrigger id="lift-reason-code" className="w-64">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {LIFT_REASON_CODES.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>

            <Field orientation="horizontal">
              <Checkbox
                id="lift-acknowledged"
                checked={liftAcknowledged}
                onCheckedChange={(checked) =>
                  setLiftAcknowledged(checked === true)
                }
              />
              <FieldLabel htmlFor="lift-acknowledged" className="font-normal">
                I understand a lift restores account access only. It does not
                verify the account, and an unverified account still cannot
                transact.
              </FieldLabel>
            </Field>
          </>
        ) : null}

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            disabled={busy}
            onClick={() =>
              suspend.mutate(
                { id: data.user.id, reason },
                {
                  onSuccess: () => {
                    toast.success(`${data.user.username} suspended`);
                    resetReason();
                  },
                },
              )
            }
          >
            <ShieldOffIcon />
            {suspend.isPending ? "Suspending…" : "Suspend"}
          </Button>

          <BanAccountButton
            username={data.user.username}
            pending={ban.isPending}
            disabled={busy}
            onConfirm={() =>
              ban.mutate(
                { id: data.user.id, reason },
                {
                  onSuccess: () => {
                    toast.success(`${data.user.username} banned`);
                    resetReason();
                  },
                },
              )
            }
          />

          {sanctioned ? (
            <Button
              disabled={busy || !liftAcknowledged}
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
                      toast.success("Sanction lifted");
                      resetReason();
                      setLiftAcknowledged(false);
                    },
                  },
                )
              }
            >
              <Undo2Icon />
              {lift.isPending ? "Lifting…" : "Lift sanction"}
            </Button>
          ) : null}
        </div>

        <FieldDescription>
          A suspension leaves quests and escrow untouched; a ban cancels and
          refunds them, releases held assignments and closes pending
          applications. A lift restores access and does not verify the account.
        </FieldDescription>

        <ErrorNotice error={suspend.error ?? ban.error ?? lift.error} />
      </FieldGroup>
      )}
    </div>
  );
}

/**
 * The confirmation in front of a ban.
 *
 * A ban is the one decision here that moves money on somebody else's behalf —
 * it refunds their escrow and cancels their quests — so it asks once, in a
 * dialog that says what it will do, rather than on a click next to the reason
 * field.
 */
function BanAccountButton({
  username,
  pending,
  disabled,
  onConfirm,
}: {
  username: string;
  pending: boolean;
  disabled: boolean;
  onConfirm: () => void;
}) {
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="destructive" disabled={disabled}>
          <BanIcon />
          {pending ? "Banning…" : "Ban"}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle className="break-words">
            Ban {username}?
          </AlertDialogTitle>
          <AlertDialogDescription>
            The account is closed. Its quests are cancelled and refunded, held
            assignments are released and pending applications are closed. The
            reason you entered is written to the audit log.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={onConfirm}>
            Ban account
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
