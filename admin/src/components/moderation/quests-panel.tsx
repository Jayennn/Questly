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
  useDeleteQuest,
  useQuestEvidence,
  useRemoveQuestEvidence,
  useReportedQuest,
  useReportedQuests,
} from "@/lib/queries";

/**
 * Quests with live reports.
 *
 * The list is grouped by quest, not by report: an operator decides what to do
 * about a quest, and five complaints about one quest are one decision. Deleting
 * is soft, and the refund is conditional on the escrow still being held — the
 * API decides that, and `deletion_effect` says which case this quest is in before
 * the button is pressed.
 */
export function QuestsPanel() {
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const queue = useReportedQuests(page);

  return (
    <div className="flex flex-col gap-4">
      {queue.isError ? <ErrorNotice error={queue.error} /> : null}

      {queue.isPending ? (
        <EmptyState>Loading reported quests…</EmptyState>
      ) : queue.data && queue.data.results.length === 0 ? (
        <EmptyState>No quests have live reports.</EmptyState>
      ) : (
        <div className="flex flex-col gap-2">
          {(queue.data?.results ?? []).map((row) => (
            <button
              key={row.quest.id}
              type="button"
              onClick={() =>
                setSelected(selected === row.quest.id ? null : row.quest.id)
              }
              className={`flex flex-col gap-1 rounded-lg border px-4 py-3 text-left text-sm transition-colors hover:bg-muted/50 ${
                selected === row.quest.id ? "border-ring bg-muted/40" : ""
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{row.quest.title}</span>
                <Badge variant="outline">{humanize(row.quest.status)}</Badge>
                <Badge variant="destructive">
                  {row.report_count} {row.report_count === 1 ? "report" : "reports"}
                </Badge>
                <span className="ml-auto text-xs text-muted-foreground">
                  {formatRupiah(row.quest.payment_amount)}
                </span>
              </div>
              <span className="text-xs text-muted-foreground">
                Published by {row.quest_giver.username} (
                {humanize(row.quest_giver.account_status)})
                {row.latest_report
                  ? ` · latest: ${humanize(row.latest_report.category)} on ${formatDateTime(
                      row.latest_report.created_at,
                    )}`
                  : ""}
              </span>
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

      {selected !== null ? (
        <QuestPanel key={selected} id={selected} onDeleted={() => setSelected(null)} />
      ) : null}
    </div>
  );
}

function QuestPanel({ id, onDeleted }: { id: string; onDeleted: () => void }) {
  const detail = useReportedQuest(id);
  const remove = useDeleteQuest();
  const [reason, setReason] = useState("");

  if (detail.isPending) {
    return <EmptyState>Loading the quest…</EmptyState>;
  }
  if (detail.isError) {
    return <ErrorNotice error={detail.error} />;
  }
  if (!detail.data) {
    return null;
  }

  const data = detail.data;
  const deleted = data.quest.deleted_at !== null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>{data.quest.title}</CardTitle>
        <CardDescription>
          {humanize(data.quest.status)} · {formatRupiah(data.quest.payment_amount)}{" "}
          · expires {formatDateTime(data.quest.expires_at)}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="whitespace-pre-wrap text-sm">{data.quest.description}</p>

        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          <Row
            label="Quest giver"
            value={`${data.quest_giver.username} (${humanize(
              data.quest_giver.account_status,
            )})`}
          />
          <Row
            label="Adventurer"
            value={
              data.adventurer
                ? `${data.adventurer.username} (${humanize(
                    data.adventurer.account_status,
                  )})`
                : "None assigned"
            }
          />
          <Row
            label="Escrow"
            value={`${humanize(data.escrow.status)}${
              data.escrow.amount ? ` · ${formatRupiah(data.escrow.amount)}` : ""
            }`}
          />
          <Row
            label="Fuzzy location"
            value={`${data.location.center.latitude}, ${data.location.center.longitude} (±${data.location.radius_m} m)`}
          />
        </dl>

        <p className="text-xs text-muted-foreground">
          {data.location_precision_note}
        </p>

        <EvidenceBlock questId={data.quest.id} />

        {data.reports.length > 0 ? (
          <div className="flex flex-col gap-1 text-sm">
            <span className="text-xs uppercase tracking-wide text-muted-foreground">
              Reports
            </span>
            <ul className="flex flex-col gap-1">
              {data.reports.map((report) => (
                <li key={report.id} className="text-muted-foreground">
                  {humanize(report.category)} · {humanize(report.status)} ·{" "}
                  {formatDateTime(report.created_at)}
                </li>
              ))}
            </ul>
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
              <FieldError errors={[{ message: fieldError(remove.error, "reason") }]} />
            </Field>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="destructive"
                onClick={() =>
                  remove.mutate(
                    { id: data.quest.id, reason },
                    { onSuccess: onDeleted },
                  )
                }
                disabled={remove.isPending}
              >
                {remove.isPending ? "Deleting…" : "Delete quest"}
              </Button>
              <span className="text-xs text-muted-foreground">
                Deleting is soft and refunds only when the escrow is still held
                ({humanize(data.deletion_effect)}).
              </span>
            </div>

            <ErrorNotice error={remove.error} />
          </FieldGroup>
        )}
      </CardContent>
    </Card>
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
    return <EmptyState>Loading completion photos…</EmptyState>;
  }
  if (listing.isError) {
    return <ErrorNotice error={listing.error} />;
  }

  const rows = listing.data?.results ?? [];
  const ready = reason.trim().length >= 10;

  return (
    <div className="flex flex-col gap-2 text-sm">
      <span className="text-xs uppercase tracking-wide text-muted-foreground">
        Completion photos
      </span>

      {rows.length === 0 ? (
        <p className="text-muted-foreground">
          No photos. The Adventurer has not shown the work on this quest.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((row) => (
            <li
              key={row.id}
              className={`flex items-center gap-3 rounded-lg border px-3 py-2 ${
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
                  className="h-12 w-12 rounded object-cover"
                />
              </a>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">
                    {humanize(row.moderation_status)}
                  </Badge>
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
        <FieldGroup>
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
            <FieldError
              errors={[{ message: fieldError(remove.error, "reason") }]}
            />
          </Field>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="destructive"
              onClick={() => {
                if (target === null) {
                  return;
                }
                remove.mutate(
                  { id: target, reason: reason.trim() },
                  {
                    onSuccess: () => {
                      setTarget(null);
                      setReason("");
                    },
                  },
                );
              }}
              disabled={!ready || remove.isPending}
            >
              {remove.isPending ? "Removing…" : "Remove photo"}
            </Button>
            <span className="text-xs text-muted-foreground">
              The object is deleted, not hidden, and the reason is audited. At
              least 10 characters.
            </span>
          </div>

          <ErrorNotice error={remove.error} />
        </FieldGroup>
      ) : null}
    </div>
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
