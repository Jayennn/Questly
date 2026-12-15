import { useState } from "react";
import { ExternalLinkIcon, IdCardIcon, ScanTextIcon } from "lucide-react";
import { toast } from "sonner";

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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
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
import { Spinner } from "@/components/ui/spinner";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { fieldError } from "@/lib/errors";
import { formatDateTime, humanize } from "@/lib/format";
import {
  useApproveVerification,
  useClaimVerification,
  useRejectVerification,
  useVerificationDetail,
  useVerificationQueue,
  type VerificationFilters,
} from "@/lib/queries";
import type { VerificationDetail, VerificationQueueRow } from "@/lib/types";

/**
 * The identity review queue.
 *
 * The order of operations is the API's, not this screen's: the queue carries no
 * identity number, `POST …/claim/` takes the exclusive lease, and only then does
 * `GET …/{id}/` answer with the number and a short-lived signed document URL. So
 * a row is not "selected and fetched" — it is claimed first, which is also what
 * stops two reviewers judging one identity in parallel.
 *
 * The table is the queue; the sheet is the decision. Keeping the rows visible
 * behind the panel matters here because an operator compares a submission
 * against the ones around it — an account's earlier submissions, its standing.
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
    setClaimError(null);
    if (selected === id) {
      return;
    }
    if (claim.isPending) {
      return;
    }
    claim.mutate(id, {
      onSuccess: () => setSelected(id),
      onError: (error) => setClaimError(error),
    });
  };

  const rows = queue.data?.results ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Verification queue"
        description="Oldest first, so a steady stream of new submissions cannot starve the ones already waiting. Opening a row claims it — the claim is what authorizes reading the document."
      />

      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={filters.status}
          onValueChange={(status) =>
            setFilters((current) => ({ ...current, status, page: 1 }))
          }
        >
          <SelectTrigger size="sm" className="w-40">
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="pending">Pending</SelectItem>
            <SelectItem value="approved">Approved</SelectItem>
            <SelectItem value="rejected">Rejected</SelectItem>
            <SelectItem value="expired">Expired</SelectItem>
          </SelectContent>
        </Select>

        {/*
         * `""` is the API's "both lists", and Radix refuses an empty item value,
         * so the control speaks in a sentinel and the state keeps the API's word.
         */}
        <Select
          value={filters.claimed === "" ? "all" : filters.claimed}
          onValueChange={(claimed) =>
            setFilters((current) => ({
              ...current,
              claimed: claimed === "all" ? "" : claimed,
              page: 1,
            }))
          }
        >
          <SelectTrigger size="sm" className="w-44">
            <SelectValue placeholder="Claim" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Any claim</SelectItem>
            <SelectItem value="false">Unclaimed</SelectItem>
            <SelectItem value="true">Claimed by me</SelectItem>
          </SelectContent>
        </Select>

        {queue.isFetching && !queue.isPending ? (
          <Spinner className="text-muted-foreground" />
        ) : null}
      </div>

      <ErrorNotice error={claimError} />

      <DataState
        isPending={queue.isPending}
        isError={queue.isError}
        error={queue.error}
        isEmpty={rows.length === 0}
        loading="the queue"
        empty="Nothing in this queue right now."
      >
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Applicant</TableHead>
                <TableHead className="hidden md:table-cell">Submitted</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="hidden lg:table-cell">Claim</TableHead>
                <TableHead className="w-28 text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <QueueTableRow
                  key={row.id}
                  row={row}
                  busy={claim.isPending && claim.variables === row.id}
                  onOpen={() => open(row.id)}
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
        title="Review submission"
        description="The document link is short-lived and audited on every issuance."
      >
        {selected !== null ? (
          <SubmissionPanel id={selected} onDecided={() => setSelected(null)} />
        ) : null}
      </DetailSheet>
    </div>
  );
}

function QueueTableRow({
  row,
  busy,
  onOpen,
}: {
  row: VerificationQueueRow;
  busy: boolean;
  onOpen: () => void;
}) {
  return (
    <TableRow>
      <TableCell>
        <div className="flex min-w-0 flex-col">
          <span className="truncate font-medium">{row.user.username}</span>
          <span
            className="truncate text-xs text-muted-foreground"
            title={row.user.email}
          >
            {row.user.email}
          </span>
        </div>
      </TableCell>
      <TableCell className="hidden text-muted-foreground md:table-cell">
        {formatDateTime(row.submitted_at)}
      </TableCell>
      <TableCell>
        <div className="flex flex-wrap items-center gap-1">
          <StatusBadge value={row.status} />
          {row.user.previous_submissions > 0 ? (
            <Badge variant="outline">
              {row.user.previous_submissions} earlier
            </Badge>
          ) : null}
        </div>
      </TableCell>
      <TableCell className="hidden lg:table-cell">
        {row.claimed_by === null ? (
          <span className="text-muted-foreground">Unclaimed</span>
        ) : (
          <span className="flex flex-col text-xs">
            <span className="truncate">{row.claimed_by.username}</span>
            <span className="text-muted-foreground">
              until {formatDateTime(row.claim_expires_at)}
            </span>
          </span>
        )}
      </TableCell>
      <TableCell className="text-right">
        <Button variant="outline" size="sm" onClick={onOpen} disabled={busy}>
          {busy ? (
            <>
              <Spinner />
              Claiming
            </>
          ) : (
            "Review"
          )}
        </Button>
      </TableCell>
    </TableRow>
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

  if (detail.isPending) {
    return (
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <Spinner />
        Loading the submission…
      </div>
    );
  }

  if (detail.isError) {
    return <ErrorNotice error={detail.error} />;
  }

  if (!detail.data) {
    return null;
  }

  return (
    <Decision
      submission={detail.data}
      onDecided={onDecided}
      onReload={() => void detail.refetch()}
      reloading={detail.isFetching}
    />
  );
}

const OCR_FLAG_LABELS: Record<string, string> = {
  blurry_or_unreadable: "Blurry or unreadable",
  nik_not_found: "NIK not found",
  nik_date_mismatch: "NIK / birth date mismatch",
  name_mismatch: "Name mismatch",
};

/**
 * What the local RapidOCR pass read off the card at submission time.
 *
 * Advisory only: the reviewer still decides against the photo. The match marks
 * compare the OCR read with what the user typed, which is the quickest way to
 * spot a card that does not belong to the account.
 */
function OcrSummary({ submission }: { submission: VerificationDetail }) {
  const ran = submission.ocr_confidence !== null;
  const nikMatches =
    submission.ocr_nik !== "" && submission.ocr_nik === submission.id_number;
  const flags = submission.ocr_flags ?? [];

  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ScanTextIcon className="size-4 text-muted-foreground" />
          RapidOCR extraction
        </CardTitle>
        <CardDescription>
          Read locally on the server at submission. Advisory — verify against the
          photo.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {!ran ? (
          <p className="text-sm text-muted-foreground">
            OCR did not run for this submission.
          </p>
        ) : (
          <>
            <DetailGrid>
              <DetailRow
                label="OCR NIK"
                mono
                value={
                  <span className="flex flex-wrap items-center gap-2">
                    {submission.ocr_nik || "—"}
                    {submission.ocr_nik ? (
                      <Badge variant={nikMatches ? "success" : "destructive"}>
                        {nikMatches ? "Matches typed" : "Differs from typed"}
                      </Badge>
                    ) : null}
                  </span>
                }
              />
              <DetailRow
                label="OCR full name"
                value={submission.ocr_full_name || "—"}
              />
              <DetailRow
                label="Confidence"
                value={`${Math.round((submission.ocr_confidence ?? 0) * 100)}%`}
              />
            </DetailGrid>
            <div className="flex flex-wrap items-center gap-1.5">
              {flags.length === 0 ? (
                <Badge variant="success">No OCR warnings</Badge>
              ) : (
                flags.map((flag) => (
                  <Badge key={flag} variant="warning">
                    {OCR_FLAG_LABELS[flag] ?? humanize(flag)}
                  </Badge>
                ))
              )}
            </div>
          </>
        )}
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
  const busy = approve.isPending || reject.isPending;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge value={submission.status} />
        <StatusBadge value={submission.current_verification_status} />
        <span className="text-xs text-muted-foreground">
          submitted {formatDateTime(submission.submitted_at)}
        </span>
      </div>

      <DetailGrid>
        <DetailRow label="Account" value={submission.username} />
        <DetailRow label="Email" value={submission.email} />
        <DetailRow label="Phone" value={submission.phone_number} mono />
        <DetailRow
          label="Account status"
          value={humanize(submission.account_status)}
        />
        <DetailRow label="Legal name" value={submission.legal_name} />
        <DetailRow label="Identity number" value={submission.id_number} mono />
        <DetailRow label="Date of birth" value={submission.birth_date ?? "—"} />
        <DetailRow
          label="Document"
          value={`${humanize(submission.document_type)} · ${humanize(
            submission.document_state,
          )}`}
        />
        <DetailRow
          label="Retention"
          value={
            submission.retention_until
              ? `until ${formatDateTime(submission.retention_until)}`
              : "—"
          }
        />
        <DetailRow label="Submission id" value={<CopyId value={submission.id} />} />
      </DetailGrid>

      <OcrSummary submission={submission} />

      {submission.document_url ? (
        <Card size="sm">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <IdCardIcon className="size-4 text-muted-foreground" />
              Identity document
            </CardTitle>
            <CardDescription>
              Link expires {formatDateTime(submission.document_url_expires_at)}.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {documentFailed ? (
              <div className="flex flex-col items-start gap-2 rounded-lg border border-dashed px-4 py-6 text-sm text-muted-foreground">
                <span>
                  The signed link expired, so the document did not load. Reload
                  to issue a new one — every issuance is audited.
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
                className="max-h-96 w-fit max-w-full rounded-lg border object-contain"
                // A signed URL fails with 403 once its minutes are up, and the
                // browser renders a broken-image icon with no reason attached.
                onError={() => setFailedUrl(submission.document_url)}
              />
            )}
            <Button variant="outline" size="sm" className="self-start" asChild>
              <a
                href={submission.document_url}
                target="_blank"
                rel="noreferrer"
              >
                <ExternalLinkIcon />
                Open in a new tab
              </a>
            </Button>
          </CardContent>
        </Card>
      ) : (
        <p className="text-sm break-words text-muted-foreground">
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
          {submission.rejection_reason
            ? ` Reason given: ${submission.rejection_reason}`
            : ""}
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
            <FieldError
              errors={[{ message: fieldError(reject.error, "reason") }]}
            />
            <FieldDescription>
              Approving asserts the legal name matches the document; the API
              refuses an approval that does not say so.
            </FieldDescription>
          </Field>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              onClick={() =>
                approve.mutate(submission.id, {
                  onSuccess: () => {
                    toast.success(`${submission.username} verified`);
                    onDecided();
                  },
                })
              }
              disabled={busy}
            >
              {approve.isPending ? (
                <>
                  <Spinner />
                  Approving…
                </>
              ) : (
                "Approve"
              )}
            </Button>
            <Button
              variant="destructive"
              onClick={() =>
                reject.mutate(
                  { id: submission.id, reason },
                  {
                    onSuccess: () => {
                      toast.success("Submission rejected");
                      onDecided();
                    },
                  },
                )
              }
              disabled={busy}
            >
              {reject.isPending ? (
                <>
                  <Spinner />
                  Rejecting…
                </>
              ) : (
                "Reject"
              )}
            </Button>
          </div>

          <ErrorNotice error={approve.error ?? reject.error} />
        </FieldGroup>
      )}
    </div>
  );
}
