import type { Quest, QuestApplicant, QuestStatus } from "@/lib/types";

export interface MissionProgressStage {
  key: "accepted" | "in_progress" | "completed" | "paid";
  label: string;
}

export const MISSION_PROGRESS_STAGES: readonly MissionProgressStage[] = [
  { key: "accepted", label: "Diterima" },
  { key: "in_progress", label: "Dikerjakan" },
  { key: "completed", label: "Tinjauan Bukti" },
  { key: "paid", label: "Selesai" },
] as const;

/**
 * Current stage index (0..3) in the Quest Giver's mission progress tracker,
 * or null when the quest has no active/finished execution stage.
 */
export function missionProgressStep(status: QuestStatus): number | null {
  switch (status) {
    case "accepted":
      return 0;
    case "in_progress":
      return 1;
    case "completed":
      return 2;
    case "paid":
      return 3;
    default:
      return null;
  }
}

/**
 * Whether the Quest Giver's `Quest Detail` screen should display the prominent
 * "Pelaksana Quest (Adventurer Terpilih)" card & progress stepper.
 */
export function shouldShowExecutorCard(
  quest: Pick<Quest, "my_role" | "status" | "assigned_applicant">,
): boolean {
  return (
    quest.my_role === "quest_giver" &&
    quest.assigned_applicant != null &&
    missionProgressStep(quest.status) !== null
  );
}

/**
 * Whether an accepted or in-progress quest has already passed its deadline.
 */
export function isQuestOverdue(
  quest: Pick<Quest, "status" | "expires_at">,
  now: number = Date.now(),
): boolean {
  if (quest.status !== "accepted" && quest.status !== "in_progress") {
    return false;
  }
  const expiresAt = Date.parse(quest.expires_at);
  return Number.isFinite(expiresAt) && expiresAt < now;
}

/**
 * Metadata boxes `Applicants` and `Apply By` are only relevant while a quest is
 * still `open` with no selected executor. Once accepted, in progress, completed,
 * paid, cancelled, or expired, hiding them avoids misleading `Applicants: 0`.
 */
export function shouldShowApplicationMeta(
  quest: Pick<Quest, "status" | "assigned_applicant">,
): boolean {
  return quest.status === "open" && quest.assigned_applicant == null;
}

/**
 * Indonesian relative time for when an executor was accepted, without the
 * English `"Posted ..."` prefix used on discovery cards.
 */
export function formatAcceptedAgo(
  iso: string,
  now: number = Date.now(),
): string {
  const then = Date.parse(iso);
  if (!Number.isFinite(then)) {
    return "baru saja";
  }
  const minutes = Math.max(0, Math.floor((now - then) / 60_000));
  if (minutes < 1) {
    return "baru saja";
  }
  if (minutes < 60) {
    return `${minutes} menit lalu`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return `${hours} jam lalu`;
  }
  const days = Math.floor(hours / 24);
  return `${days} hari lalu`;
}

/** Footer sublabel above the payout amount in `QuestDetailSheet`. */
export function payoutFooterLabel(status: QuestStatus): string {
  if (status === "paid" || status === "completed") {
    return "Bayaran · telah dirilis ke pelaksana";
  }
  if (status === "cancelled" || status === "expired") {
    return "Bayaran · dikembalikan ke saldo";
  }
  return "Bayaran · diamankan di escrow";
}

/** Whether an applicant's account is currently suspended. */
export function isApplicantSuspended(applicant: QuestApplicant): boolean {
  return (
    applicant.is_suspended === true ||
    applicant.adventurer.account_status === "suspended"
  );
}

/**
 * Order applicants for the Quest Giver: active candidates first, suspended
 * candidates below them, and banned accounts filtered out.
 */
export function orderApplicantsForGiver(
  applicants: QuestApplicant[],
): QuestApplicant[] {
  const visible = applicants.filter(
    (row) => row.adventurer.account_status !== "banned",
  );
  return [...visible].sort(
    (a, b) => Number(isApplicantSuspended(a)) - Number(isApplicantSuspended(b)),
  );
}
