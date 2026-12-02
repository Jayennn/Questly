import type { Href } from "expo-router";

import { formatRupiah } from "./format";
import type { NotificationItem, NotificationType } from "./types";

/**
 * What a notification looks like, and where tapping it goes.
 *
 * Pure on purpose: the inbox screen renders this and nothing else decides. The
 * mapping is total over the contract's enum — a type with no entry would be a
 * row the screen could not draw, and adding a type to `NotificationType` without
 * adding it here is a compile error rather than a blank card.
 */

export type NotificationTone = "info" | "success" | "warning" | "danger";

export interface NotificationPresentation {
  /** The card's title. The payload usually carries a quest title too; this is
   *  what happened, and that is what it happened to. */
  label: string;
  /** An Ionicons glyph name. */
  icon: string;
  tone: NotificationTone;
}

export const NOTIFICATION_PRESENTATION: Record<
  NotificationType,
  NotificationPresentation
> = {
  new_application: {
    label: "New applicant",
    icon: "person-add-outline",
    tone: "info",
  },
  application_approved: {
    label: "Application approved",
    icon: "checkmark-circle-outline",
    tone: "success",
  },
  application_rejected: {
    label: "Application rejected",
    icon: "close-circle-outline",
    tone: "danger",
  },
  assignment_timed_out: {
    label: "Assignment timed out",
    icon: "time-outline",
    tone: "warning",
  },
  quest_cancelled: {
    label: "Quest cancelled",
    icon: "ban-outline",
    tone: "danger",
  },
  quest_reopened: {
    label: "Quest reopened",
    icon: "refresh-outline",
    tone: "info",
  },
  quest_expired: {
    label: "Quest expired",
    icon: "hourglass-outline",
    tone: "warning",
  },
  evidence_uploaded: {
    label: "Proof uploaded",
    icon: "image-outline",
    tone: "info",
  },
  funds_released: {
    label: "Payment released",
    icon: "cash-outline",
    tone: "success",
  },
  new_rating: {
    label: "New rating",
    icon: "star-outline",
    tone: "info",
  },
  verification_approved: {
    label: "Identity verified",
    icon: "shield-checkmark-outline",
    tone: "success",
  },
  verification_rejected: {
    label: "Verification rejected",
    icon: "shield-outline",
    tone: "danger",
  },
  withdrawal_settled: {
    label: "Withdrawal sent",
    icon: "arrow-up-circle-outline",
    tone: "success",
  },
  withdrawal_failed: {
    label: "Withdrawal failed",
    icon: "alert-circle-outline",
    tone: "danger",
  },
  sanction_lifted: {
    label: "Account restored",
    icon: "unlock-outline",
    tone: "success",
  },
  new_message: {
    label: "New message",
    icon: "chatbubble-outline",
    tone: "info",
  },
  message_removed: {
    label: "Message removed",
    icon: "chatbubble-ellipses-outline",
    tone: "warning",
  },
};

/** The colour a tone maps to, from the app's palette. */
export const TONE_COLORS: Record<NotificationTone, string> = {
  info: "#056dff",
  success: "#34c759",
  warning: "#fec149",
  danger: "#ff3b30",
};

/**
 * The badge label: empty at zero, `99+` past the width a dot can show.
 *
 * `0` returns `""` rather than `"0"` so a caller can render the string and let
 * an empty one hide the badge — a badge that says "0" is a badge that says
 * nothing loudly.
 */
export function unreadBadgeLabel(count: number): string {
  if (!Number.isFinite(count) || count <= 0) {
    return "";
  }
  const whole = Math.floor(count);
  return whole > 99 ? "99+" : String(whole);
}

/**
 * Where a notification points, or `null` when there is nowhere useful to go.
 *
 * The quest sheet is the destination for anything about a quest: it is the one
 * screen that shows the quest's state, the action available, and — for a
 * participant — the precise location. Wallet and identity notifications go to
 * the screen that explains them.
 *
 * A payload without the id it needs yields `null` rather than a broken link: a
 * notification written by an older emitter must not crash the inbox.
 */
export function notificationTarget(
  notification: Pick<NotificationItem, "type" | "payload">,
): Href | null {
  const questId = notification.payload.quest_id;

  switch (notification.type) {
    case "verification_approved":
    case "verification_rejected":
      return "/verification";
    case "withdrawal_settled":
    case "withdrawal_failed":
      return "/statement";
    case "sanction_lifted":
      return "/profile";
    default:
      break;
  }

  if (typeof questId === "string" && questId.length > 0) {
    return { pathname: "/quest/[id]", params: { id: questId } };
  }
  return null;
}

/**
 * A one-line body for the card, from what the payload actually carries.
 *
 * Deliberately short and never invented: a field the emitter did not send is
 * omitted rather than replaced with a guess, so the card cannot claim an amount
 * or a title the server did not state.
 */
export function notificationSummary(
  notification: Pick<NotificationItem, "type" | "payload">,
): string {
  const { payload, type } = notification;
  const title = typeof payload.quest_title === "string" ? payload.quest_title : null;

  switch (type) {
    case "quest_cancelled": {
      const by = payload.cancelled_by;
      if (by === "system_expiry") {
        return title
          ? `${title} — closed by the deadline.`
          : "A quest you applied to was closed by the deadline.";
      }
      if (by === "admin") {
        return title
          ? `${title} — removed by moderation.`
          : "A quest you applied to was removed by moderation.";
      }
      return title
        ? `${title} — cancelled by the Quest Giver.`
        : "A quest you applied to was cancelled.";
    }
    case "application_approved":
      return title
        ? `You were accepted for “${title}”.`
        : "You were accepted for a quest.";
    case "application_rejected":
      return title
        ? `“${title}” went to another Adventurer.`
        : "A quest you applied to went to another Adventurer.";
    case "new_application":
      return title
        ? `Someone applied to “${title}”.`
        : "Someone applied to your quest.";
    case "assignment_timed_out":
      return title
        ? `“${title}” was not started in time.`
        : "An assignment was not started in time.";
    case "quest_reopened":
      return title ? `“${title}” is open again.` : "A quest is open again.";
    case "quest_expired": {
      const refunded = payload.refunded_amount;
      return typeof refunded === "number"
        ? `The deadline passed. ${formatRupiah(refunded)} was returned.`
        : "The deadline passed and the hold was returned.";
    }
    case "evidence_uploaded":
      return title
        ? `Proof was uploaded for “${title}”.`
        : "Proof was uploaded for your quest.";
    case "funds_released": {
      const net = payload.adventurer_net;
      return typeof net === "number"
        ? `${formatRupiah(net)} was paid to your wallet.`
        : "Your payout reached your wallet.";
    }
    case "new_rating": {
      const score = payload.score;
      return typeof score === "number"
        ? `You received ${score}/5.`
        : "You received a rating.";
    }
    case "verification_approved": {
      const suspended = payload.account_status !== "active";
      return suspended
        ? "Your identity was approved. Your suspension is still in force."
        : "Your identity was approved. You can publish and withdraw.";
    }
    case "verification_rejected": {
      const reason = payload.rejection_reason;
      return typeof reason === "string" && reason.length > 0
        ? `Refused: ${reason}`
        : "Your identity submission was refused.";
    }
    case "withdrawal_settled": {
      const amount = payload.amount;
      return typeof amount === "number"
        ? `${formatRupiah(amount)} left for your bank account.`
        : "Your withdrawal was sent.";
    }
    case "withdrawal_failed": {
      const amount = payload.amount;
      return typeof amount === "number"
        ? `${formatRupiah(amount)} was returned to your wallet.`
        : "Your withdrawal failed and the funds were returned.";
    }
    case "sanction_lifted":
      return "Your account can transact again.";
    case "new_message":
      return "You have a new message.";
    case "message_removed":
      return "A message was removed by moderation.";
  }
}

/**
 * How long ago, in the app's short form: `Just now`, `5m`, `3h`, `2d`.
 *
 * Takes `now` so a test can pin the clock rather than race it. A timestamp in
 * the future — a device whose clock is behind the server's — reads as "Just now"
 * instead of a negative age.
 */
export function formatNotificationAge(iso: string, now: number = Date.now()): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) {
    return "";
  }
  const minutes = Math.floor((now - then) / 60_000);
  if (minutes < 1) {
    return "Just now";
  }
  if (minutes < 60) {
    return `${minutes}m`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return `${hours}h`;
  }
  return `${Math.floor(hours / 24)}d`;
}
