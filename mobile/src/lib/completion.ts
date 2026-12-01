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
export function footerAction(quest: Pick<Quest, "status" | "my_role">): FooterAction {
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
    return { label: "You are on this quest", disabled: true };
  }

  // "Application sent" is only true while the application is still undecided.
  // The server reports `applicant` for anyone who applied whose assignment is
  // no longer live — including the Adventurer who just completed the work — so
  // past that point the quest's own status is the honest label.
  if (
    quest.my_role === "applicant" &&
    (quest.status === "open" || quest.status === "applied")
  ) {
    return { label: "Application sent", disabled: true };
  }

  if (quest.status !== "open") {
    return { label: STATUS_LABELS[quest.status], disabled: true };
  }

  return { label: "Apply to Help", disabled: false };
}
