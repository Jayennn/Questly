import { describe, expect, it } from "@jest/globals";

import {
  canConfirmCompletion,
  canStartWork,
  footerAction,
  isRunningQuest,
} from "@/lib/completion";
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

describe("isRunningQuest", () => {
  const NOW = Date.parse("2026-12-14T00:00:00Z");
  const future = "2026-12-17T22:23:22Z";
  const past = "2026-12-03T07:21:03Z";

  it("counts an accepted or in-progress quest with time left", () => {
    expect(
      isRunningQuest({ status: "accepted", expires_at: future }, NOW),
    ).toBe(true);
    expect(
      isRunningQuest({ status: "in_progress", expires_at: future }, NOW),
    ).toBe(true);
  });

  it("drops a quest whose deadline passed, whatever its status says", () => {
    // The expiry sweep is a cron: until it runs, an `accepted` quest can be
    // days past its deadline. The card must not call that a running mission.
    expect(isRunningQuest({ status: "accepted", expires_at: past }, NOW)).toBe(
      false,
    );
    expect(
      isRunningQuest({ status: "in_progress", expires_at: past }, NOW),
    ).toBe(false);
  });

  it("drops every settled status even with time left", () => {
    for (const status of ["open", "applied", "completed", "paid", "cancelled", "expired"] as const) {
      expect(isRunningQuest({ status, expires_at: future }, NOW)).toBe(false);
    }
  });

  it("treats a deadline it cannot read as over", () => {
    expect(
      isRunningQuest({ status: "accepted", expires_at: "not a date" }, NOW),
    ).toBe(false);
  });
});

describe("canStartWork", () => {
  it("offers the start to the Adventurer on an accepted quest", () => {
    expect(canStartWork(quest("accepted", "accepted_adventurer"))).toBe(true);
  });

  it("does not offer it before acceptance or after the work began", () => {
    for (const status of ["applied", "in_progress", "completed", "paid"] as const) {
      expect(canStartWork(quest(status, "accepted_adventurer"))).toBe(false);
    }
  });

  it("never offers it to the other side or to an outsider", () => {
    expect(canStartWork(quest("accepted", "quest_giver"))).toBe(false);
    expect(canStartWork(quest("accepted", "viewer"))).toBe(false);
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

  it("offers start on an accepted quest to its Adventurer", () => {
    expect(footerAction(quest("accepted", "accepted_adventurer"))).toEqual({
      label: "Start work",
      disabled: false,
    });
  });

  it("marks the Adventurer's own quest as taken once work began", () => {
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

  it("re-enables Apply after pending withdrawal and blocks after post-accept withdrawal", () => {
    expect(
      footerAction({
        ...quest("open", "applicant"),
        my_application: {
          id: "a1",
          status: "withdrawn_pending",
          applied_at: "2026-12-16T01:00:00Z",
        },
      }),
    ).toEqual({ label: "Apply to Help", disabled: false });

    expect(
      footerAction({
        ...quest("open", "applicant"),
        my_application: {
          id: "a2",
          status: "withdrawn",
          applied_at: "2026-12-16T01:00:00Z",
        },
      }),
    ).toEqual({ label: "Tidak dapat melamar kembali", disabled: true });
  });
});
