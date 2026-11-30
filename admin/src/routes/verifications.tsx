import { useState } from "react";

import { EmptyState, ErrorNotice, PageHeader, Pagination } from "@/components/page";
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
import {
  useApproveVerification,
  useClaimVerification,
  useRejectVerification,
  useVerificationDetail,
  useVerificationQueue,
  type VerificationFilters,
} from "@/lib/queries";
import { fieldError } from "@/lib/errors";
import { formatDateTime, humanize } from "@/lib/format";
import type { VerificationDetail, VerificationQueueRow } from "@/lib/types";

/**
 * The identity review queue.
 *
 * The order of operations is the API's, not this screen's: the queue carries no
 * identity number, `POST …/claim/` takes the exclusive lease, and only then does
 * `GET …/{id}/` answer with the number and a short-lived signed document URL. So
 * a row is not "selected and fetched" — it is claimed first, which is also what
 * stops two reviewers judging one identity in parallel.
 */
export function VerificationQueueRoute() {
  const [filters, setFilters] = useState<VerificationFilters>({
    status: "pending",
    claimed: "",
    page: 1,
  });
  const [selected, setSelected] = useState<string | null>(null);
  const [claimError, setClaimError] = useState<unknown>(null);

  const queue = useVerificationQueue(filters);
  const claim = useClaimVerification();

  /**
   * Open a submission, taking the lease first.
   *
   * Claiming here rather than inside the panel keeps the mutation out of render:
   * the panel mounts only once the claim exists, which is also the only state in
   * which its detail read can succeed.
   */
  const open = (id: string) => {
    if (selected === id) {
      setSelected(null);
      return;
    }
    setClaimError(null);
    claim.mutate(id, {
      onSuccess: () => setSelected(id),
      onError: (error) => setClaimError(error),
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Verification queue"
        description="Oldest first, so a steady stream of new submissions cannot starve the ones already waiting. Claiming a submission is what authorizes reading its document."
      />

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Filter
          label="Status"
          value={filters.status}
          options={[
            { value: "pending", label: "Pending" },
            { value: "approved", label: "Approved" },
            { value: "rejected", label: "Rejected" },
            { value: "expired", label: "Expired" },
          ]}
          onChange={(status) => setFilters((f) => ({ ...f, status, page: 1 }))}
        />
        <Filter
          label="Claim"
          value={filters.claimed}
          options={[
            { value: "", label: "All" },
            { value: "false", label: "Unclaimed" },
            { value: "true", label: "Claimed by me" },
          ]}
          onChange={(claimed) => setFilters((f) => ({ ...f, claimed, page: 1 }))}
        />
      </div>

      {queue.isError ? <ErrorNotice error={queue.error} /> : null}
      <ErrorNotice error={claimError} />

      {queue.isPending ? (
        <EmptyState>Loading the queue…</EmptyState>
      ) : queue.data && queue.data.results.length === 0 ? (
        <EmptyState>Nothing in this queue right now.</EmptyState>
      ) : (
        <div className="flex flex-col gap-3">
          {(queue.data?.results ?? []).map((row) => (
            <QueueRow
              key={row.id}
              row={row}
              selected={selected === row.id}
              busy={claim.isPending && claim.variables === row.id}
              onSelect={() => open(row.id)}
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
        <SubmissionPanel
          key={selected}
          id={selected}
          onDecided={() => setSelected(null)}
        />
      ) : null}
    </div>
  );
}

function Filter({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-muted-foreground">
      {label}
      <select
        className="h-8 rounded-lg border bg-transparent px-2 text-sm text-foreground"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function QueueRow({
  row,
  selected,
  busy,
  onSelect,
}: {
  row: VerificationQueueRow;
  selected: boolean;
  busy: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={busy}
      className={`flex flex-col gap-2 rounded-lg border px-4 py-3 text-left text-sm transition-colors hover:bg-muted/50 disabled:opacity-60 ${
        selected ? "border-ring bg-muted/40" : ""
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{row.user.username}</span>
        <span className="text-muted-foreground">{row.user.email}</span>
        <Badge variant="outline">{humanize(row.status)}</Badge>
        <Badge variant="secondary">{humanize(row.user.verification_status)}</Badge>
        {row.user.previous_submissions > 0 ? (
          <Badge variant="outline">{row.user.previous_submissions} earlier</Badge>
        ) : null}
        {busy ? <Badge variant="outline">Claiming…</Badge> : null}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span>Submitted {formatDateTime(row.submitted_at)}</span>
        <span>
          {row.claimed_by === null
            ? "Unclaimed"
            : `Claimed until ${formatDateTime(row.claim_expires_at)}`}
        </span>
      </div>
    </button>
  );
}

/**
 * One submission, already claimed by the caller.
 *
 * The parent claims before mounting this, because the detail read is refused
 * without the lease: a panel that rendered first and offered "claim" would show
 * a refusal it could have avoided.
 */
function SubmissionPanel({ id, onDecided }: { id: string; onDecided: () => void }) {
  const detail = useVerificationDetail(id);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Review submission</CardTitle>
        <CardDescription>
          The document URL is short-lived and audited on every issuance.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ErrorNotice error={detail.error} />

        {detail.isPending ? (
          <EmptyState>Loading the submission…</EmptyState>
        ) : detail.data ? (
          <Decision
            submission={detail.data}
            onDecided={onDecided}
            onReload={() => void detail.refetch()}
            reloading={detail.isFetching}
          />
        ) : null}
      </CardContent>
    </Card>
  );
}

function Decision({
  submission,
  onDecided,
  onReload,
  reloading,
}: {
  submission: VerificationDetail;
  onDecided: () => void;
  onReload: () => void;
  reloading: boolean;
}) {
  const approve = useApproveVerification();
  const reject = useRejectVerification();
  const [reason, setReason] = useState("");

  /**
   * The URL whose image failed to load, if any.
   *
   * Keyed by the URL rather than a boolean: a reload issues a *new* signed URL,
   * and a bare flag would keep the error showing over a document that now loads.
   * The link is a bearer token that expires in minutes, so an operator who leaves
   * the panel open gets a broken image — which, with no explanation, reads as a
   * missing document rather than an expired link.
   */
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const documentFailed =
    submission.document_url !== null && failedUrl === submission.document_url;

  const decided = submission.status !== "pending";

  return (
    <div className="flex flex-col gap-4">
      <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <Row label="Account" value={submission.username} />
        <Row label="Email" value={submission.email} />
        <Row label="Phone" value={submission.phone_number} />
        <Row label="Account status" value={humanize(submission.account_status)} />
        <Row label="Legal name" value={submission.legal_name} />
        <Row label="Identity number" value={submission.id_number} />
        <Row label="Date of birth" value={submission.birth_date ?? "—"} />
        <Row label="Submitted" value={formatDateTime(submission.submitted_at)} />
        <Row label="Document state" value={humanize(submission.document_state)} />
        <Row
          label="Retention"
          value={
            submission.retention_until
              ? `until ${formatDateTime(submission.retention_until)}`
              : "—"
          }
        />
      </dl>

      {submission.document_url ? (
        <div className="flex flex-col gap-2">
          <a
            href={submission.document_url}
            target="_blank"
            rel="noreferrer"
            className="text-sm underline underline-offset-4"
          >
            Open the identity document
          </a>
          <p className="text-xs text-muted-foreground">
            Link expires {formatDateTime(submission.document_url_expires_at)}.
          </p>

          {documentFailed ? (
            <div className="flex flex-col items-start gap-2 rounded-lg border border-dashed px-4 py-6 text-sm text-muted-foreground">
              <span>
                The signed link expired, so the document did not load. Reload to
                issue a new one — every issuance is audited.
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={onReload}
                disabled={reloading}
              >
                {reloading ? "Reloading…" : "Reload document"}
              </Button>
            </div>
          ) : (
            <img
              src={submission.document_url}
              alt={`Identity document for ${submission.username}`}
              className="max-h-96 w-fit rounded-lg border object-contain"
              // A signed URL fails with 403 once its ten minutes are up, and the
              // browser renders a broken-image icon with no reason attached.
              // Recorded by URL so the reload below clears it.
              onError={() => setFailedUrl(submission.document_url)}
            />
          )}
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          {submission.document_url_note ??
            "This submission has no stored document to review."}
        </p>
      )}

      {decided ? (
        <p className="text-sm text-muted-foreground">
          This submission was already decided
          {submission.reviewed_at
            ? ` on ${formatDateTime(submission.reviewed_at)}`
            : ""}
          . Rejections record a reason the account holder can act on.
        </p>
      ) : (
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor="rejection-reason">Rejection reason</FieldLabel>
            <Textarea
              id="rejection-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="What was wrong, in words the account holder can act on."
            />
            <FieldError errors={[{ message: fieldError(reject.error, "reason") }]} />
          </Field>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              onClick={() =>
                approve.mutate(submission.id, { onSuccess: onDecided })
              }
              disabled={approve.isPending || reject.isPending}
            >
              {approve.isPending ? "Approving…" : "Approve"}
            </Button>
            <Button
              variant="destructive"
              onClick={() =>
                reject.mutate(
                  { id: submission.id, reason },
                  { onSuccess: onDecided },
                )
              }
              disabled={approve.isPending || reject.isPending}
            >
              {reject.isPending ? "Rejecting…" : "Reject"}
            </Button>
            <span className="text-xs text-muted-foreground">
              Approving asserts the legal name matches the document; the API
              refuses an approval that does not say so.
            </span>
          </div>

          <ErrorNotice error={approve.error ?? reject.error} />
        </FieldGroup>
      )}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col">
      <dt className="text-xs uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="font-mono text-sm">{value}</dd>
    </div>
  );
}
