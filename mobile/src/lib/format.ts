import type {
  AccountStatus,
  QuestCategory,
  QuestStatus,
  VerificationStatus,
} from "./types";

/**
 * Display formatting for quest data.
 *
 * Kept out of the screens so the same value cannot be rendered two ways in two
 * places — the usual cause of a bounty showing "Rp 50.000" in one card and
 * "Rp50000" in another.
 */

/**
 * Label maps, exported as data rather than wrapped in accessor functions.
 *
 * Both are `Record<Union, string>`, so indexing is exhaustive by construction and
 * a new category fails the type check here instead of rendering a raw enum value.
 */
export const CATEGORY_LABELS: Record<QuestCategory, string> = {
  deliver_or_collect: "Deliver or collect",
  buy_on_behalf: "Buy on behalf",
  light_physical_assistance: "Light physical help",
  queue_or_wait: "Queue or wait",
  tutoring: "Tutoring",
  cleaning: "Cleaning",
  light_technical_assistance: "Light technical help",
};

export const STATUS_LABELS: Record<QuestStatus, string> = {
  open: "Open",
  applied: "Applied",
  accepted: "Accepted",
  in_progress: "In progress",
  completed: "Completed",
  paid: "Paid",
  cancelled: "Cancelled",
  expired: "Expired",
};

/**
 * Account standing and verification state, as a person reads them.
 *
 * The API returns snake_case enum values; a badge that renders `pending_review`
 * raw is showing an implementation detail. `pending_review` is spelled out
 * rather than shortened to "Pending" because the submission row has its own
 * `pending`, and the two mean different things.
 */
export const VERIFICATION_LABELS: Record<VerificationStatus, string> = {
  verified: "Verified",
  pending_review: "Pending review",
  unverified: "Not verified",
  rejected: "Rejected",
};

export const ACCOUNT_LABELS: Record<AccountStatus, string> = {
  active: "Active",
  suspended: "Suspended",
  banned: "Banned",
};

/** Whole rupiah with Indonesian separators: 50000 -> "Rp 50.000". */
export function formatRupiah(amount: number): string {
  return `Rp ${amount.toLocaleString("id-ID")}`;
}

/** "Posted 2h ago" — coarse on purpose; a quest board does not need seconds. */
export function formatRelative(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) {
    return "";
  }

  const minutes = Math.floor((Date.now() - then) / 60_000);
  if (minutes < 1) {
    return "Posted just now";
  }
  if (minutes < 60) {
    return `Posted ${minutes}m ago`;
  }

  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return `Posted ${hours}h ago`;
  }

  const days = Math.floor(hours / 24);
  return `Posted ${days}d ago`;
}

/**
 * A start window as a short local time: "Today, 4:00 PM" or "21 Oct, 4:00 PM".
 *
 * The day is named only when it is today or tomorrow, because "Tomorrow" is
 * what a person is actually looking for when deciding whether to accept work.
 */
export function formatSchedule(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "";
  }

  const time = date.toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });

  const startOfDay = (value: Date) =>
    new Date(value.getFullYear(), value.getMonth(), value.getDate()).getTime();
  const days = Math.round(
    (startOfDay(date) - startOfDay(new Date())) / 86_400_000,
  );

  if (days === 0) {
    return `Today, ${time}`;
  }
  if (days === 1) {
    return `Tomorrow, ${time}`;
  }

  const day = date.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
  });
  return `${day}, ${time}`;
}

/** A countdown to a deadline: "3h 20m" or "expired". */
export function formatRemaining(iso: string): string {
  const deadline = new Date(iso).getTime();
  if (Number.isNaN(deadline)) {
    return "";
  }

  const remaining = deadline - Date.now();
  if (remaining <= 0) {
    return "Expired";
  }

  const totalMinutes = Math.floor(remaining / 60_000);
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const minutes = totalMinutes % 60;

  if (days > 0) {
    return `${days}d ${hours}h`;
  }
  if (hours > 0) {
    return `${hours}h ${minutes}m`;
  }
  return `${minutes}m`;
}
