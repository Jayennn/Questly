import { describe, expect, it } from "@jest/globals";

import {
  canRateQuest,
  formatScore,
  MAX_REVIEW_LENGTH,
  myRating,
  ratingFormError,
  ratingTarget,
  receivedRating,
  reviewLength,
} from "@/lib/ratings";
import type { QuestRating, QuestRole, QuestStatus, QuestRatings } from "@/lib/types";

/**
 * The decisions the quest sheet makes before it offers a rating.
 *
 * Each mirrors a server rule: participant-only, `paid`-only, inside the window,
 * one rating per reviewer. A helper that offered the form anywhere else would be
 * offering a 403, a 409 or a 410.
 */

function quest(
  status: QuestStatus,
  my_role: QuestRole,
  application: "accepted" | "applied" | "rejected" | null = null,
) {
  return {
    status,
    my_role,
    my_application:
      application === null
        ? null
        : { id: "app-1", status: application, applied_at: "2026-01-01T00:00:00Z" },
  };
}

const openWindow: QuestRatings["window"] = {
  opens_at: "2026-01-01T00:00:00Z",
  closes_at: "2026-01-04T00:00:00Z",
  is_open: true,
  my_rating_submitted: false,
};

const closedWindow: QuestRatings["window"] = { ...openWindow, is_open: false };
const submittedWindow: QuestRatings["window"] = {
  ...openWindow,
  my_rating_submitted: true,
};

function rating(reviewerId: string, score = 5): QuestRating {
  return {
    id: `rating-${reviewerId}`,
    reviewer: { id: reviewerId, username: `user-${reviewerId}` },
    score,
    review: "",
    created_at: "2026-01-02T00:00:00Z",
  };
}

describe("ratingTarget", () => {
  it("names the counterparty each side rates", () => {
    // The reviewee is implied by who is calling, so the label has to be too.
    expect(ratingTarget(quest("paid", "quest_giver"))?.label).toBe(
      "Rate your Adventurer",
    );
    expect(
      ratingTarget(quest("in_progress", "accepted_adventurer"))?.label,
    ).toBe("Rate your Quest Giver");
  });

  it("finds the Adventurer by their accepted application on a paid quest", () => {
    // The regression this pins: the server reports `accepted_adventurer` only
    // while the work is live, and a quest becomes rateable exactly when it stops
    // being live. Reading `my_role` alone would show the Adventurer no form.
    expect(ratingTarget(quest("paid", "applicant", "accepted"))?.label).toBe(
      "Rate your Quest Giver",
    );
  });

  it("has nobody for a non-participant", () => {
    expect(ratingTarget(quest("paid", "applicant", "applied"))).toBeNull();
    expect(ratingTarget(quest("paid", "applicant", "rejected"))).toBeNull();
    expect(ratingTarget(quest("paid", "viewer"))).toBeNull();
  });
});

describe("canRateQuest", () => {
  it("offers the form to a participant on a paid quest with an open window", () => {
    expect(canRateQuest(quest("paid", "quest_giver"), openWindow)).toBe(true);
    expect(
      canRateQuest(quest("paid", "applicant", "accepted"), openWindow),
    ).toBe(true);
  });

  it("does not offer it before the payout", () => {
    // An unpaid quest has no rating window at all; the server answers 403.
    for (const status of ["completed", "in_progress", "open"] as const) {
      expect(canRateQuest(quest(status, "quest_giver"), openWindow)).toBe(false);
    }
  });

  it("does not offer it once this viewer has rated", () => {
    // A second submission is a 409, not an edit.
    expect(canRateQuest(quest("paid", "quest_giver"), submittedWindow)).toBe(
      false,
    );
  });

  it("does not offer it after the window closes", () => {
    // The server answers 410 and keeps the absence on record.
    expect(canRateQuest(quest("paid", "quest_giver"), closedWindow)).toBe(false);
  });

  it("does not offer it without a window", () => {
    expect(canRateQuest(quest("paid", "quest_giver"), null)).toBe(false);
  });

  it("does not offer it to a non-participant", () => {
    expect(canRateQuest(quest("paid", "viewer"), openWindow)).toBe(false);
    expect(canRateQuest(quest("paid", "applicant", "applied"), openWindow)).toBe(
      false,
    );
  });
});

describe("myRating and receivedRating", () => {
  const ratings = [rating("me", 4), rating("them", 5)];

  it("separates the caller's rating from the one they received", () => {
    expect(myRating(ratings, "me")?.score).toBe(4);
    expect(receivedRating(ratings, "me")?.score).toBe(5);
  });

  it("returns null before either direction exists", () => {
    expect(myRating([], "me")).toBeNull();
    expect(receivedRating([], "me")).toBeNull();
  });

  it("does not mistake a received rating for a submitted one", () => {
    // One direction only: the counterparty rated, this viewer has not.
    expect(myRating([rating("them")], "me")).toBeNull();
    expect(receivedRating([rating("them")], "me")?.score).toBe(5);
  });

  it("returns null without an id to match on", () => {
    expect(myRating(ratings, undefined)).toBeNull();
    expect(receivedRating(ratings, undefined)).toBeNull();
  });
});

describe("reviewLength", () => {
  it("counts the trimmed value, because that is what the server stores", () => {
    expect(reviewLength("  good work  ").length).toBe(9);
  });

  it("reports what is left of the bound", () => {
    const state = reviewLength("x".repeat(MAX_REVIEW_LENGTH - 10));
    expect(state.remaining).toBe(10);
    expect(state.tooLong).toBe(false);
  });

  it("flags one character over", () => {
    expect(reviewLength("x".repeat(MAX_REVIEW_LENGTH + 1)).tooLong).toBe(true);
  });
});

describe("ratingFormError", () => {
  it("accepts a score with no comment", () => {
    // The contract makes the review optional.
    expect(ratingFormError(3, "")).toBeNull();
  });

  it("requires a score on the scale", () => {
    for (const score of [0, 6, 2.5, Number.NaN]) {
      expect(ratingFormError(score, "")).not.toBeNull();
    }
  });

  it("refuses a review the server would refuse", () => {
    expect(ratingFormError(5, "x".repeat(MAX_REVIEW_LENGTH + 1))).not.toBeNull();
  });
});

describe("formatScore", () => {
  it("prints the score against the scale", () => {
    expect(formatScore(5)).toBe("5/5");
    expect(formatScore(1)).toBe("1/5");
  });
});
