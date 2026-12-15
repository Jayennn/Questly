import { useState } from "react";
import { Trash2Icon } from "lucide-react";
import { toast } from "sonner";

import { ReportedAccountsPanel } from "@/components/moderation/reported-accounts";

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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { fieldError } from "@/lib/errors";
import { formatDateTime, formatRupiah, humanize } from "@/lib/format";
import {
  useDeleteQuest,
  useForwardReport,
  useQuestEvidence,
  useRejectReport,
  useReleaseSuspendedAssignee,
  useRemoveQuestEvidence,
  useReportDetail,
  useReportQueue,
  useReportedQuest,
  useReportedQuests,
  type ReportFilters,
} from "@/lib/queries";
import type { ReportRow } from "@/lib/types";

/**
 * The moderation queue, in the three views the API serves.
 *
 * Reports, quests and accounts are separate endpoints because they are separate
 * decisions: triaging a complaint is not the same act as deleting the quest or
 * sanctioning the person. The tabs mirror that, rather than presenting one merged
 * feed the API does not have.
 *
 * The accounts tab lives in its own module (`users-panel.tsx`) because the
 * account panel is shared with the directory.
 */
export function ModerationRoute() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Moderation"
        description="Reports are triaged here; the decision itself belongs to the target's own panel, because that is the resource the audit trail names."
      />

      <Tabs defaultValue="reports" className="gap-4">
        <TabsList>
          <TabsTrigger value="reports">Reports</TabsTrigger>
          <TabsTrigger value="quests">Reported quests</TabsTrigger>
          <TabsTrigger value="accounts">Reported accounts</TabsTrigger>
        </TabsList>

        <TabsContent value="reports">
          <ReportsPanel />
        </TabsContent>
        <TabsContent value="quests">
          <QuestsPanel />
        </TabsContent>
        <TabsContent value="accounts">
          <ReportedAccountsPanel />
        </TabsContent>
      </Tabs>
    </div>
  );
}

// ------------------------------------------------------------------- reports

const REPORT_TABS = [
  { value: "open", label: "Open" },
  { value: "forwarded", label: "Forwarded" },
  { value: "resolved", label: "Resolved" },
  { value: "rejected", label: "Rejected" },
] as const;

function ReportsPanel() {
  const [filters, setFilters] = useState<ReportFilters>({ status: "open", page: 1 });
  const [selected, setSelected] = useState<string | null>(null);
  const queue = useReportQueue(filters);

  const counts = queue.data?.status_counts ?? {};
  const rows = queue.data?.results ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-1">
        {REPORT_TABS.map((tab) => (
          <Button
            key={tab.value}
            variant={filters.status === tab.value ? "secondary" : "ghost"}
            size="sm"
            onClick={() => {
              setSelected(null);
              setFilters({ status: tab.value, page: 1 });
            }}
          >
            {tab.label}
            {counts[tab.value] !== undefined ? (
              <Badge variant="outline" className="ml-1 tabular-nums">
                {counts[tab.value]}
              </Badge>
            ) : null}
          </Button>
        ))}
      </div>

      <DataState
        isPending={queue.isPending}
        isError={queue.isError}
        error={queue.error}
        isEmpty={rows.length === 0}
        loading="reports"
        empty="No reports with this status."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Target</TableHead>
                <TableHead>Category</TableHead>
                <TableHead className="hidden md:table-cell">Reporter</TableHead>
                <TableHead className="hidden lg:table-cell">Filed</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-24 text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <ReportTableRow
                  key={row.id}
                  row={row}
                  onOpen={() => setSelected(row.id)}
                />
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
          onChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      ) : null}

      <DetailSheet
        open={selected !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelected(null);
          }
        }}
        title="Triage report"
        description="Forwarding moves the report to the queue that can act on the target. It does not decide anything."
      >
        {selected !== null ? (
          <ReportPanel id={selected} onDecided={() => setSelected(null)} />
        ) : null}
      </DetailSheet>
    </div>
  );
}

function ReportTableRow({ row, onOpen }: { row: ReportRow; onOpen: () => void }) {
  return (
    <TableRow>
      <TableCell>
        <div className="flex min-w-0 flex-col">
          <Badge variant="secondary" className="self-start">
            {humanize(row.target_type)}
          </Badge>
          <CopyId value={row.target_id} className="mt-0.5" />
        </div>
      </TableCell>
      <TableCell>
        <div className="flex min-w-0 flex-col">
          <span className="truncate">{humanize(row.category)}</span>
          <span
            className="line-clamp-1 max-w-72 text-xs text-muted-foreground"
            title={row.reason ?? undefined}
          >
            {row.reason ?? "No reason recorded."}
          </span>
        </div>
      </TableCell>
      <TableCell className="hidden md:table-cell">
        {row.reporter.username}
      </TableCell>
      <TableCell className="hidden text-muted-foreground lg:table-cell">
        {formatDateTime(row.created_at)}
      </TableCell>
      <TableCell>
        <StatusBadge value={row.status} />
      </TableCell>
      <TableCell className="text-right">
        <Button variant="outline" size="sm" onClick={onOpen}>
          Open
        </Button>
      </TableCell>
    </TableRow>
  );
}

function ReportPanel({ id, onDecided }: { id: string; onDecided: () => void }) {
  const detail = useReportDetail(id);
  const forward = useForwardReport();
  const reject = useRejectReport();
  const releaseSuspended = useReleaseSuspendedAssignee();
  const [reason, setReason] = useState("");

  if (detail.isPending) {
    return <p className="text-sm text-muted-foreground">Loading the report…</p>;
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
  const busy =
    forward.isPending || reject.isPending || releaseSuspended.isPending;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge value={report.status} />
        <Badge variant="secondary">{humanize(report.target_type)}</Badge>
        <Badge variant="outline">{humanize(report.category)}</Badge>
      </div>

      <div className="flex flex-col gap-1">
        <span className="text-xs tracking-wide text-muted-foreground uppercase">
          Reporter&apos;s words
        </span>
        <p className="text-sm break-words whitespace-pre-wrap">
          {report.reason ?? "—"}
        </p>
      </div>

      <DetailGrid>
        <DetailRow label="Reporter" value={report.reporter.username} />
        <DetailRow
          label="Reporter standing"
          value={`${humanize(report.reporter.account_status)} · ${report.reporter.reports_submitted} filed, ${report.reporter.reports_upheld} upheld`}
        />
        <DetailRow label="Target" value={<CopyId value={report.target_id} />} />
        <DetailRow label="Filed" value={formatDateTime(report.created_at)} />
        {report.resolution ? (
          <DetailRow label="Resolution" value={humanize(report.resolution)} />
        ) : null}
      </DetailGrid>

      {report.moderation_actions.length > 0 ? (
        <div className="flex flex-col gap-1">
          <span className="text-xs tracking-wide text-muted-foreground uppercase">
            Decisions so far
          </span>
          <ul className="flex flex-col gap-1 text-sm">
            {report.moderation_actions.map((action) => (
              <li key={action.id} className="break-words text-muted-foreground">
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
            <FieldLabel htmlFor="report-reason">Note or rejection reason</FieldLabel>
            <Textarea
              id="report-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="Why this report is being rejected, or a note for the flow it is forwarded to."
            />
            <FieldError
              errors={[{ message: fieldError(reject.error, "reason") }]}
            />
            <FieldDescription>
              At least 10 characters. The API refuses a rejection without one,
              and the text is what the audit trail keeps.
            </FieldDescription>
          </Field>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              onClick={() =>
                forward.mutate(
                  { id: report.id, destination, note: reason },
                  {
                    onSuccess: () => {
                      toast.success(
                        `Forwarded to ${humanize(destination)}`,
                      );
                      onDecided();
                    },
                  },
                )
              }
              disabled={busy}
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
                  {
                    onSuccess: () => {
                      toast.success("Report rejected as unfounded");
                      onDecided();
                    },
                  },
                )
              }
              disabled={busy}
            >
              {reject.isPending ? "Rejecting…" : "Reject as unfounded"}
            </Button>
            {report.target_type === "quest" ? (
              <Button
                variant="outline"
                onClick={() =>
                  releaseSuspended.mutate(report.target_id, {
                    onSuccess: () => {
                      toast.success(
                        "Pelaksana dilepas & quest dibuka ulang ke status open",
                      );
                      onDecided();
                    },
                  })
                }
                disabled={busy}
              >
                {releaseSuspended.isPending
                  ? "Membuka ulang…"
                  : "Buka Ulang Quest"}
              </Button>
            ) : null}
          </div>

          <ErrorNotice
            error={forward.error ?? reject.error ?? releaseSuspended.error}
          />
        </FieldGroup>
      )}
    </div>
  );
}

// -------------------------------------------------------------------- quests

/**
 * Quests with live reports.
 *
 * The list is grouped by quest, not by report: an operator decides what to do
 * about a quest, and five complaints about one quest are one decision. Deleting
 * is soft, and the refund is conditional on the escrow still being held — the API
 * decides that, and `deletion_effect` says which case this quest is in before the
 * button is pressed.
 */
function QuestsPanel() {
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const queue = useReportedQuests(page);
  const rows = queue.data?.results ?? [];

  return (
    <div className="flex flex-col gap-4">
      <DataState
        isPending={queue.isPending}
        isError={queue.isError}
        error={queue.error}
        isEmpty={rows.length === 0}
        loading="reported quests"
        empty="No quests have live reports."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Quest</TableHead>
                <TableHead className="hidden md:table-cell">Quest giver</TableHead>
                <TableHead>Reports</TableHead>
                <TableHead className="hidden lg:table-cell">Latest</TableHead>
                <TableHead className="text-right">Amount</TableHead>
                <TableHead className="w-24 text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row.quest.id}>
                  <TableCell>
                    <div className="flex min-w-0 flex-col">
                      <span className="truncate font-medium">
                        {row.quest.title}
                      </span>
                      <StatusBadge
                        value={row.quest.status}
                        className="mt-0.5 self-start"
                      />
                    </div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell">
                    <div className="flex min-w-0 flex-col">
                      <span className="truncate">{row.quest_giver.username}</span>
                      <span className="text-xs text-muted-foreground">
                        {humanize(row.quest_giver.account_status)}
                      </span>
                    </div>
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
                  <TableCell className="text-right whitespace-nowrap tabular-nums">
                    {formatRupiah(row.quest.payment_amount)}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setSelected(row.quest.id)}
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
        title="Moderate quest"
        description="Deleting is soft. The refund happens only when the escrow is still held."
      >
        {selected !== null ? (
          <QuestPanel
            id={selected}
            onDeleted={() => setSelected(null)}
          />
        ) : null}
      </DetailSheet>
    </div>
  );
}

function QuestPanel({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const detail = useReportedQuest(id);
  const remove = useDeleteQuest();
  const releaseSuspended = useReleaseSuspendedAssignee();
  const [reason, setReason] = useState("");

  if (detail.isPending) {
    return <p className="text-sm text-muted-foreground">Loading the quest…</p>;
  }
  if (detail.isError) {
    return <ErrorNotice error={detail.error} />;
  }
  if (!detail.data) {
    return null;
  }

  const data = detail.data;
  const deleted = data.quest.deleted_at !== null;
  const canReleaseSuspended =
    !deleted &&
    data.adventurer?.account_status === "suspended" &&
    (data.quest.status === "accepted" || data.quest.status === "in_progress");

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <span className="text-base font-medium break-words">
          {data.quest.title}
        </span>
        <p className="text-sm break-words whitespace-pre-wrap text-muted-foreground">
          {data.quest.description}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge value={data.quest.status} />
        <Badge variant="outline">
          {formatRupiah(data.quest.payment_amount)}
        </Badge>
        <span className="text-xs text-muted-foreground">
          expires {formatDateTime(data.quest.expires_at)}
        </span>
      </div>

      <DetailGrid>
        <DetailRow
          label="Quest giver"
          value={`${data.quest_giver.username} (${humanize(
            data.quest_giver.account_status,
          )})`}
        />
        <DetailRow
          label="Adventurer"
          value={
            data.adventurer
              ? `${data.adventurer.username} (${humanize(
                  data.adventurer.account_status,
                )})`
              : "None assigned"
          }
        />
        {/*
         * Escrow is read here and never moved from here. There is no
         * force-release route: the contract puts one explicitly out of scope, and
         * release happens on the Quest Giver's `POST /quests/{id}/confirm/` or the
         * auto-release sweep. Deleting a quest is the only money movement this
         * console can cause, and only as a refund.
         */}
        <DetailRow
          label="Escrow"
          value={`${humanize(data.escrow.status)}${
            data.escrow.amount ? ` · ${formatRupiah(data.escrow.amount)}` : ""
          }${
            data.escrow.released_at
              ? ` · settled ${formatDateTime(data.escrow.released_at)}`
              : ""
          }`}
        />
        <DetailRow
          label="Fuzzy location"
          value={`${data.location.center.latitude}, ${data.location.center.longitude} (±${data.location.radius_m} m)`}
          mono
        />
        <DetailRow label="Quest id" value={<CopyId value={data.quest.id} />} />
      </DetailGrid>

      <p className="text-xs text-muted-foreground">
        {data.location_precision_note}
      </p>

      <EvidenceBlock questId={data.quest.id} />

      {data.reports.length > 0 ? (
        <div className="flex flex-col gap-1">
          <span className="text-xs tracking-wide text-muted-foreground uppercase">
            Reports
          </span>
          <ul className="flex flex-col gap-1 text-sm">
            {data.reports.map((report) => (
              <li key={report.id} className="break-words text-muted-foreground">
                {humanize(report.category)} · {humanize(report.status)} ·{" "}
                {formatDateTime(report.created_at)}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {canReleaseSuspended ? (
        <div className="flex flex-col gap-2 rounded-lg border bg-muted/40 p-3">
          <p className="text-sm font-medium">
            Pelaksana quest sedang ditangguhkan ({data.adventurer?.username})
          </p>
          <p className="text-xs text-muted-foreground">
            Lepas pelaksana ini dan buka ulang quest ke status open tanpa
            melepas dana escrow.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              disabled={releaseSuspended.isPending || remove.isPending}
              onClick={() =>
                releaseSuspended.mutate(data.quest.id, {
                  onSuccess: () => {
                    toast.success(
                      "Pelaksana dilepas & quest dibuka ulang ke status open",
                    );
                    onDeleted();
                  },
                })
              }
            >
              {releaseSuspended.isPending
                ? "Membuka ulang…"
                : "Buka Ulang Quest"}
            </Button>
          </div>
          <ErrorNotice error={releaseSuspended.error} />
        </div>
      ) : null}

      {deleted ? (
        <p className="text-sm text-muted-foreground">
          This quest was deleted on {formatDateTime(data.quest.deleted_at)}.
        </p>
      ) : !data.deletable ? (
        <p className="text-sm text-muted-foreground">
          This quest cannot be deleted in its current state; the API refuses
          rather than moving money it should not.
        </p>
      ) : (
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="deletion-reason">Deletion reason</FieldLabel>
            <Textarea
              id="deletion-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="What violates policy, in the words the audit trail will keep."
            />
            <FieldError
              errors={[{ message: fieldError(remove.error, "reason") }]}
            />
            <FieldDescription>
              Deleting is soft and refunds only when the escrow is still held (
              {humanize(data.deletion_effect)}).
            </FieldDescription>
          </Field>

          <DeleteQuestButton
            title={`Delete “${data.quest.title}”?`}
            effect={data.deletion_effect}
            pending={remove.isPending}
            onConfirm={() =>
              remove.mutate(
                { id: data.quest.id, reason },
                {
                  onSuccess: () => {
                    toast.success("Quest deleted");
                    onDeleted();
                  },
                },
              )
            }
          />

          <ErrorNotice error={remove.error} />
        </FieldGroup>
      )}
    </div>
  );
}

/**
 * The confirmation for a deletion.
 *
 * A destructive action on someone else's content asks once, in a dialog that
 * states the money consequence: the button itself already sits beside the reason
 * the operator typed, and the dialog is where they read what it will do.
 */
function DeleteQuestButton({
  title,
  effect,
  pending,
  onConfirm,
}: {
  title: string;
  effect: string;
  pending: boolean;
  onConfirm: () => void;
}) {
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="destructive" className="self-start" disabled={pending}>
          <Trash2Icon />
          {pending ? "Deleting…" : "Delete quest"}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle className="break-words">{title}</AlertDialogTitle>
          <AlertDialogDescription>
            The quest is soft-deleted and its reports are closed.{" "}
            {humanize(effect)}. This is recorded in the audit log with the reason
            you entered.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={onConfirm}>
            Delete quest
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/**
 * The quest's completion photos, and the one way to remove one.
 *
 * Shown beside the reports because that is why an operator opens a quest at all:
 * a photo of the finished work is the evidence the payout rested on, and it is
 * also the thing a complaint is most often about. The signed URL is a grant that
 * expires in ten minutes, so it is rendered as the API sent it and the listing is
 * refetched rather than cached.
 */
function EvidenceBlock({ questId }: { questId: string }) {
  const listing = useQuestEvidence(questId);
  const remove = useRemoveQuestEvidence(questId);
  const [reason, setReason] = useState("");
  const [target, setTarget] = useState<string | null>(null);

  if (listing.isPending) {
    return (
      <p className="text-sm text-muted-foreground">Loading completion photos…</p>
    );
  }
  if (listing.isError) {
    return <ErrorNotice error={listing.error} />;
  }

  const rows = listing.data?.results ?? [];
  const ready = reason.trim().length >= 10;

  return (
    <div className="flex flex-col gap-2">
      <span className="text-xs tracking-wide text-muted-foreground uppercase">
        Completion photos
      </span>

      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No photos. The Adventurer has not shown the work on this quest.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((row) => (
            <li
              key={row.id}
              className={`flex min-w-0 items-center gap-3 rounded-lg border px-3 py-2 ${
                target === row.id ? "border-ring bg-muted/40" : ""
              }`}
            >
              {/*
                The URL is a short-lived signature, not a public address: it is
                used as given and never rebuilt from an object key.
              */}
              <a href={row.url} target="_blank" rel="noreferrer">
                <img
                  src={row.url}
                  alt={`Completion photo, ${row.width}x${row.height}`}
                  className="size-12 rounded object-cover"
                />
              </a>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="flex flex-wrap items-center gap-2">
                  <StatusBadge value={row.moderation_status} />
                  <span className="text-xs text-muted-foreground">
                    {formatDateTime(row.created_at)} · {row.width}x{row.height}
                  </span>
                </span>
                {row.moderation_reason ? (
                  <span className="truncate text-xs text-muted-foreground">
                    {row.moderation_reason}
                  </span>
                ) : null}
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setTarget(target === row.id ? null : row.id)}
              >
                {target === row.id ? "Cancel" : "Remove"}
              </Button>
            </li>
          ))}
        </ul>
      )}

      {target !== null ? (
        <FieldGroup className="rounded-lg border p-3">
          <Field>
            <FieldLabel htmlFor="evidence-removal-reason">
              Removal reason
            </FieldLabel>
            <Textarea
              id="evidence-removal-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="Why this photo must not be served. The audit trail keeps this."
            />
            <FieldError errors={[{ message: fieldError(remove.error, "reason") }]} />
            <FieldDescription>
              The object is deleted, not hidden, and the reason is audited. At
              least 10 characters.
            </FieldDescription>
          </Field>

          <Button
            variant="destructive"
            className="self-start"
            onClick={() => {
              if (target === null) {
                return;
              }
              remove.mutate(
                { id: target, reason: reason.trim() },
                {
                  onSuccess: () => {
                    toast.success("Photo removed");
                    setTarget(null);
                    setReason("");
                  },
                },
              );
            }}
            disabled={!ready || remove.isPending}
          >
            <Trash2Icon />
            {remove.isPending ? "Removing…" : "Remove photo"}
          </Button>

          <ErrorNotice error={remove.error} />
        </FieldGroup>
      ) : null}
    </div>
  );
}

