import { STATUS_LABELS } from "@/lib/format";
import type { Quest, QuestStatus } from "@/lib/types";

/**
 * Confirming completed work (E-36), as the quest screen reasons about it.
 *
 * The server decides all of this: `confirm/` is owner-only, acts on a `completed`
 * quest and nothing else, and refuses a second call with
 * `QUEST_NOT_AWAITING_CONFIRMATION`. These helpers exist so the screen does not
 * *offer* a request the server will refuse — the same rule the evidence upload
 * follows — and so the footer never claims a state the server does not report.
 */

/** The one status E-36 acts on: the work is done and the payout is pending. */
export const CONFIRMABLE_STATUS: QuestStatus = "completed";

/**
 * Whether to offer the confirm action.
 *
 * Owner plus `completed`, and nothing else. Not "the giver and any status after
 * the work started": an `in_progress` quest has no payout to release yet, and a
 * `paid` one has already released it — offering the button in either case would
 * be offering a 409.
 */
export function canConfirmCompletion(
  quest: Pick<Quest, "status" | "my_role">,
): boolean {
  return quest.my_role === "quest_giver" && quest.status === CONFIRMABLE_STATUS;
}

export interface FooterAction {
  label: string;
  disabled: boolean;
}

/**
 * Whether a quest is still in flight, as the Home card understands it.
 *
 * The status alone is not enough. An `accepted` or `in_progress` quest whose
 * deadline passed stays in that status until the expiry sweep runs, and a card
 * that trusted the status alone would advertise a quest that is already over —
 * "Remaining: Expired" over a live-looking mission. The card judges by the same
 * deadline it prints, so the two cannot disagree.
 */
export function isRunningQuest(
  quest: Pick<Quest, "status" | "expires_at">,
  now: number = Date.now(),
): boolean {
  if (quest.status !== "accepted" && quest.status !== "in_progress") {
    return false;
  }
  const deadline = Date.parse(quest.expires_at);
  // A deadline that cannot be read is not evidence the quest is alive.
  return Number.isNaN(deadline) ? false : deadline > now;
}

/**
 * Whether to offer E-31.
 *
 * The server refuses `start/` to anyone but the assigned Adventurer and only on
 * `accepted`; the footer offers it under exactly that pair. `in_progress` is not
 * offered because there is nothing left to start — the evidence section takes
 * over from there.
 */
export function canStartWork(
  quest: Pick<Quest, "status" | "my_role">,
): boolean {
  return quest.my_role === "accepted_adventurer" && quest.status === "accepted";
}

/**
 * What the sheet's footer button says, and whether it does anything.
 *
 * Derived from the viewer's role and the quest's status rather than from a local
 * "I pressed apply" flag: the server is the one that decides who may act, and a
 * button that stays enabled after the quest moved on is a button that fails.
 *
 * The footer never carries the confirm action — that lives beside the evidence,
 * where the Quest Giver is looking at the proof they are being asked to accept.
 * What it does here is stop saying "Your quest" once the quest has reached a
 * terminal state, so the footer agrees with the status shown above it.
 */
export function footerAction(
  quest: Pick<Quest, "status" | "my_role"> &
    Partial<Pick<Quest, "my_application">>,
): FooterAction {
  if (quest.my_role === "quest_giver") {
    if (
      quest.status === "completed" ||
      quest.status === "paid" ||
      quest.status === "cancelled" ||
      quest.status === "expired"
    ) {
      return { label: STATUS_LABELS[quest.status], disabled: true };
    }
    return { label: "Your quest", disabled: true };
  }

  if (quest.my_role === "accepted_adventurer") {
    // `accepted` is the one status where the Adventurer has an action left
    // before the work: say so, rather than a label that reads like a dead end.
    if (quest.status === "accepted") {
      return { label: "Start work", disabled: false };
    }
    return { label: "You are on this quest", disabled: true };
  }

  // "Application sent" is only true while the application is still undecided
  // (`applied`). A pending withdrawal (`withdrawn_pending`) lets the Adventurer
  // re-apply (up to the server's 1x cap), whereas a post-accept withdrawal
  // (`withdrawn`) permanently blocks re-applying to the same quest.
  if (
    quest.my_role === "applicant" &&
    (quest.status === "open" || quest.status === "applied")
  ) {
    const appStatus = quest.my_application?.status;
    if (appStatus === "withdrawn") {
      return { label: "Tidak dapat melamar kembali", disabled: true };
    }
    if (appStatus === undefined || appStatus === "applied") {
      return { label: "Application sent", disabled: true };
    }
    return { label: "Apply to Help", disabled: false };
  }

  if (quest.status !== "open" && quest.status !== "applied") {
    return { label: STATUS_LABELS[quest.status], disabled: true };
  }

  return { label: "Apply to Help", disabled: false };
}
