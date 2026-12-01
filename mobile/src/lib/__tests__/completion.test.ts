import { describe, expect, it } from "@jest/globals";

import { canConfirmCompletion, footerAction } from "@/lib/completion";
import type { QuestRole, QuestStatus } from "@/lib/types";

/**
 * The two decisions the quest sheet makes before it offers anything.
 *
 * Both are pure so they can be tested without a renderer, and both mirror a rule
 * the server enforces: `confirm/` is owner-only and acts on `completed` alone. A
 * helper that offered the action anywhere else would be offering a 409.
 */

function quest(status: QuestStatus, my_role: QuestRole) {
  return { status, my_role };
}

describe("canConfirmCompletion", () => {
  it("offers the payout to the Quest Giver on a completed quest", () => {
    expect(canConfirmCompletion(quest("completed", "quest_giver"))).toBe(true);
  });

  it("does not offer it before the work is done", () => {
    // `in_progress` has no payout to release yet; the Adventurer still has work
    // to finish and evidence to add.
    for (const status of ["open", "applied", "accepted", "in_progress"] as const) {
      expect(canConfirmCompletion(quest(status, "quest_giver"))).toBe(false);
    }
  });

  it("does not offer it once the payout has happened", () => {
    // A second confirm answers `409 QUEST_NOT_AWAITING_CONFIRMATION`.
    expect(canConfirmCompletion(quest("paid", "quest_giver"))).toBe(false);
    expect(canConfirmCompletion(quest("cancelled", "quest_giver"))).toBe(false);
    expect(canConfirmCompletion(quest("expired", "quest_giver"))).toBe(false);
  });

  it("never offers it to anyone but the owner", () => {
    // The Adventurer sees the proof they uploaded, not a button that pays them.
    expect(canConfirmCompletion(quest("completed", "accepted_adventurer"))).toBe(
      false,
    );
    expect(canConfirmCompletion(quest("completed", "applicant"))).toBe(false);
    expect(canConfirmCompletion(quest("completed", "viewer"))).toBe(false);
  });
});

describe("footerAction", () => {
  it("names the status once the giver's quest is settled", () => {
    // "Your quest" beside a paid quest reads as if nothing happened; the footer
    // has to agree with the status shown above it.
    expect(footerAction(quest("completed", "quest_giver"))).toEqual({
      label: "Completed",
      disabled: true,
    });
    expect(footerAction(quest("paid", "quest_giver"))).toEqual({
      label: "Paid",
      disabled: true,
    });
    expect(footerAction(quest("cancelled", "quest_giver")).label).toBe(
      "Cancelled",
    );
    expect(footerAction(quest("expired", "quest_giver")).label).toBe("Expired");
  });

  it("keeps 'Your quest' while the quest is still live", () => {
    for (const status of ["open", "applied", "accepted", "in_progress"] as const) {
      expect(footerAction(quest(status, "quest_giver"))).toEqual({
        label: "Your quest",
        disabled: true,
      });
    }
  });

  it("does not offer apply to a non-participant on a taken quest", () => {
    // The server would refuse; the button must not be there to press.
    expect(footerAction(quest("in_progress", "viewer"))).toEqual({
      label: "In progress",
      disabled: true,
    });
    expect(footerAction(quest("paid", "viewer")).label).toBe("Paid");
  });

  it("offers apply only on an open quest to a non-participant", () => {
    expect(footerAction(quest("open", "viewer"))).toEqual({
      label: "Apply to Help",
      disabled: false,
    });
  });

  it("marks the Adventurer's own quest as taken", () => {
    expect(footerAction(quest("in_progress", "accepted_adventurer"))).toEqual({
      label: "You are on this quest",
      disabled: true,
    });
  });

  it("stops claiming 'Application sent' once the decision landed", () => {
    // The server reports `applicant` for anyone whose assignment is no longer
    // live — including the Adventurer who just completed the work.
    expect(footerAction(quest("applied", "applicant"))).toEqual({
      label: "Application sent",
      disabled: true,
    });
    expect(footerAction(quest("completed", "applicant")).label).toBe(
      "Completed",
    );
    expect(footerAction(quest("paid", "applicant")).label).toBe("Paid");
  });
});
