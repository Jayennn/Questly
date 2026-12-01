import type { EvidenceModeration, Quest } from "@/lib/types";

/**
 * Completion evidence, as the quest screen reasons about it.
 *
 * The server is the authority on all of this — it refuses an upload from anyone
 * but the assigned Adventurer, and only while the quest is in progress. These
 * helpers exist so the screen does not *offer* a request the server will refuse:
 * a button that fails is worse than no button, and the empty states read
 * differently depending on which side of the quest the viewer is on.
 */

/** How many photos one quest may carry. Mirrors `EVIDENCE_MAX_ITEMS`. */
export const EVIDENCE_MAX_ITEMS = 5;

export function canAddEvidence(
  quest: Pick<Quest, "status" | "my_role">,
  existing: number,
): boolean {
  return (
    quest.my_role === "accepted_adventurer" &&
    quest.status === "in_progress" &&
    existing < EVIDENCE_MAX_ITEMS
  );
}

export function evidenceSlotsLeft(existing: number): number {
  return Math.max(0, EVIDENCE_MAX_ITEMS - existing);
}

/**
 * What to say about a photo's moderation state, or nothing.
 *
 * An approved photo needs no label — it is what the participants expect. A
 * flagged one shows the moderator's reason, because the uploader deserves to know
 * why their proof is marked. A removed one is filtered out of the listing by the
 * server, so this branch only renders from a stale cached payload.
 */
export function describeModeration(
  status: EvidenceModeration,
  reason: string | null,
): string | null {
  if (status === "approved") {
    return null;
  }
  if (status === "removed") {
    return "This photo was removed by a moderator.";
  }
  return reason ?? "This photo was flagged for review.";
}

/** A byte count as a person reads it: `512 B`, `2.0 KB`, `5.0 MB`. */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
