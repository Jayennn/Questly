import type { Quest, QuestRating, QuestRatings } from "@/lib/types";

/**
 * Ratings on a paid quest (E-37 / E-38), as the quest screen reasons about it.
 *
 * The server is the authority on all of this — it refuses a rating from anyone
 * but a participant, only inside the window, and only once. These helpers exist
 * so the screen does not *offer* a request the server will refuse, and so the
 * read-only state after submission is derived from the same facts the form was
 * gated on rather than from a local "I pressed submit" flag.
 */

/** The scale. Mirrors `MIN_SCORE`/`MAX_SCORE` on the backend. */
export const RATING_MIN_SCORE = 1;
export const RATING_MAX_SCORE = 5;
export const RATING_SCORES = [1, 2, 3, 4, 5] as const;

/** Mirrors `MAX_REVIEW_LENGTH`. The server refuses anything longer, not trims it. */
export const MAX_REVIEW_LENGTH = 500;

/**
 * Whose work this viewer is rating, and what to call them.
 *
 * `null` for a non-participant: there is nobody for them to rate, and a label
 * with no reviewee behind it would be a form that cannot be submitted.
 *
 * The Adventurer is identified by their **application**, not by `my_role`. The
 * server reports `accepted_adventurer` only while the work is live (`accepted`
 * or `in_progress`), and a quest becomes rateable exactly when it stops being
 * live — so on a `paid` quest the Adventurer's `my_role` is `applicant`, and
 * reading only the role would show them no form at all. Their accepted
 * application is what survives the payout.
 */
export function ratingTarget(
  quest: Pick<Quest, "my_role" | "my_application">,
): { label: string; subject: string } | null {
  if (quest.my_role === "quest_giver") {
    return { label: "Rate your Adventurer", subject: "Adventurer" };
  }
  if (
    quest.my_role === "accepted_adventurer" ||
    quest.my_application?.status === "accepted"
  ) {
    return { label: "Rate your Quest Giver", subject: "Quest Giver" };
  }
  return null;
}

/**
 * Whether to offer the rating form.
 *
 * Participant, quest `paid`, window open, and this viewer has not rated yet.
 * Every one of those is a server fact: `window.is_open` and
 * `window.my_rating_submitted` come from the read, not from arithmetic on this
 * device's clock.
 */
export function canRateQuest(
  quest: Pick<Quest, "status" | "my_role" | "my_application">,
  window: QuestRatings["window"],
): boolean {
  if (quest.status !== "paid") {
    return false;
  }
  if (ratingTarget(quest) === null) {
    return false;
  }
  if (window === null || !window.is_open) {
    return false;
  }
  return !window.my_rating_submitted;
}

/** The rating this viewer submitted, if any. */
export function myRating(
  ratings: QuestRating[],
  userId: string | undefined,
): QuestRating | null {
  if (!userId) {
    return null;
  }
  return ratings.find((rating) => rating.reviewer.id === userId) ?? null;
}

/**
 * The rating this viewer received, if any.
 *
 * A rating whose reviewer is not the caller is the counterparty's, and on a
 * two-participant quest that is the only other one there can be.
 */
export function receivedRating(
  ratings: QuestRating[],
  userId: string | undefined,
): QuestRating | null {
  if (!userId) {
    return null;
  }
  return ratings.find((rating) => rating.reviewer.id !== userId) ?? null;
}

export interface ReviewLength {
  length: number;
  max: number;
  remaining: number;
  tooLong: boolean;
}

/**
 * The comment's length against the server's bound.
 *
 * Measured on the trimmed value, because that is what the server stores: a
 * review of 500 characters plus trailing spaces is accepted, and a counter that
 * said otherwise would refuse a comment the API would take.
 */
export function reviewLength(review: string): ReviewLength {
  const length = review.trim().length;
  return {
    length,
    max: MAX_REVIEW_LENGTH,
    remaining: Math.max(0, MAX_REVIEW_LENGTH - length),
    tooLong: length > MAX_REVIEW_LENGTH,
  };
}

/**
 * Why the form cannot be submitted yet, or null when it can.
 *
 * The score is the only required field: the contract makes the comment optional,
 * so an empty review is a valid rating rather than an unfinished one.
 */
export function ratingFormError(score: number, review: string): string | null {
  if (
    !Number.isInteger(score) ||
    score < RATING_MIN_SCORE ||
    score > RATING_MAX_SCORE
  ) {
    return "Pilih 1 sampai 5 bintang dulu.";
  }
  if (reviewLength(review).tooLong) {
    return `Ulasan maksimal ${MAX_REVIEW_LENGTH} karakter.`;
  }
  return null;
}

/** A score as stars and a number: `4/5`. Used by the read-only card. */
export function formatScore(score: number): string {
  return `${score}/${RATING_MAX_SCORE}`;
}
