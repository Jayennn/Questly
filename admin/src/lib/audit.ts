/**
 * The audit log's closed vocabularies, and how they read on screen.
 *
 * Mirrors `AuditAction` and `OBJECT_TYPES` in the backend
 * (`apps/audit/models/log.py`, `apps/audit/services.py`). The endpoint refuses a
 * value outside them, so a stale entry here fails loudly with the API's own
 * "must be one of …" rather than silently filtering to nothing. That is the reason
 * to keep the list here at all: a free-text action box would let a typo look like
 * an event that never happened.
 *
 * The labels are also what a row prints. `humanize` would turn
 * `ktp_document_viewed` into "Ktp document viewed", and KTP is an initialism — the
 * catalogue is already the place that knows the right words, so it is the place
 * that supplies them.
 */

export interface CatalogueEntry {
  value: string;
  label: string;
}

export const AUDIT_ACTIONS: CatalogueEntry[] = [
  { value: "message_deleted", label: "Chat message removed" },
  { value: "quest_deleted", label: "Quest deleted" },
  { value: "quest_delete_refused", label: "Quest delete refused" },
  { value: "quest_evidence_added", label: "Quest evidence added" },
  { value: "quest_evidence_removed", label: "Quest evidence removed" },
  { value: "report_forwarded", label: "Report forwarded" },
  { value: "report_rejected", label: "Report rejected" },
  { value: "user_suspended", label: "User suspended" },
  { value: "user_banned", label: "User banned" },
  { value: "sanction_lifted", label: "Sanction lifted" },
  { value: "verification_approved", label: "Verification approved" },
  { value: "verification_rejected", label: "Verification rejected" },
  { value: "verification_review_claimed", label: "Verification review claimed" },
  { value: "verification_expired", label: "Verification expired" },
  { value: "ktp_document_viewed", label: "KTP document viewed" },
  { value: "ktp_document_purged", label: "KTP document purged" },
  { value: "escrow_held", label: "Escrow held" },
  { value: "escrow_released", label: "Escrow released" },
  { value: "tip_sent", label: "Tip sent" },
  { value: "escrow_refunded", label: "Escrow refunded" },
  { value: "withdrawal_reserved", label: "Withdrawal reserved" },
  { value: "withdrawal_settled", label: "Withdrawal settled" },
  { value: "withdrawal_failed", label: "Withdrawal failed" },
  { value: "withdrawal_reconciled", label: "Withdrawal reconciled" },
  { value: "assignment_cancelled", label: "Assignment cancelled" },
];

export const OBJECT_TYPES: CatalogueEntry[] = [
  { value: "quest", label: "Quest" },
  { value: "user", label: "User" },
  { value: "user_verification", label: "User verification" },
  { value: "report", label: "Report" },
  { value: "payment_transaction", label: "Payment transaction" },
  { value: "withdrawal", label: "Withdrawal" },
  { value: "ledger_transaction", label: "Ledger transaction" },
  { value: "message", label: "Message" },
];

const ACTION_LABELS = new Map(AUDIT_ACTIONS.map((entry) => [entry.value, entry.label]));
const OBJECT_TYPE_LABELS = new Map(
  OBJECT_TYPES.map((entry) => [entry.value, entry.label]),
);

/** An action's label, or the raw identifier for one this console has not learned. */
export function actionLabel(value: string): string {
  return ACTION_LABELS.get(value) ?? value;
}

/** A target type's label, or the raw identifier. */
export function objectTypeLabel(value: string): string {
  return OBJECT_TYPE_LABELS.get(value) ?? value;
}
