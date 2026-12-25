import type { Href } from "expo-router";

import { formatRupiah } from "./format";
import type { NotificationItem, NotificationType } from "./types";

/**
 * What a notification looks like, how items group, and where tapping goes.
 *
 * Pure on purpose: the inbox screen renders this and nothing else decides. The
 * mapping is total over the contract's enum — adding a type to
 * `NotificationType` without adding it here is a compile error.
 */

export type NotificationTone = "info" | "success" | "warning" | "danger";

export interface NotificationPresentation {
  /** Short Indonesian title for what happened. */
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
    label: "Pelamar Baru",
    icon: "person-add-outline",
    tone: "info",
  },
  application_approved: {
    label: "Lamaran Diterima",
    icon: "checkmark-circle-outline",
    tone: "success",
  },
  application_rejected: {
    label: "Lamaran Ditolak",
    icon: "close-circle-outline",
    tone: "danger",
  },
  assignment_timed_out: {
    label: "Penugasan Kedaluwarsa",
    icon: "time-outline",
    tone: "warning",
  },
  quest_cancelled: {
    label: "Quest Dibatalkan",
    icon: "ban-outline",
    tone: "danger",
  },
  quest_reopened: {
    label: "Quest Dibuka Kembali",
    icon: "refresh-outline",
    tone: "info",
  },
  quest_expired: {
    label: "Quest Kedaluwarsa",
    icon: "hourglass-outline",
    tone: "warning",
  },
  evidence_uploaded: {
    label: "Bukti Kerja Diunggah",
    icon: "image-outline",
    tone: "info",
  },
  tip_received: { label: "Tip Diterima", icon: "gift-outline", tone: "success" },
  funds_released: {
    label: "Pembayaran Diterima",
    icon: "cash-outline",
    tone: "success",
  },
  new_rating: {
    label: "Rating Baru",
    icon: "star-outline",
    tone: "info",
  },
  verification_approved: {
    label: "Identitas Terverifikasi",
    icon: "shield-checkmark-outline",
    tone: "success",
  },
  verification_rejected: {
    label: "Verifikasi Ditolak",
    icon: "shield-outline",
    tone: "danger",
  },
  withdrawal_settled: {
    label: "Penarikan Dana Berhasil",
    icon: "arrow-up-circle-outline",
    tone: "success",
  },
  withdrawal_failed: {
    label: "Penarikan Dana Gagal",
    icon: "alert-circle-outline",
    tone: "danger",
  },
  sanction_lifted: {
    label: "Akun Dipulihkan",
    icon: "lock-open-outline",
    tone: "success",
  },
  new_message: {
    label: "Pesan Baru",
    icon: "chatbubble-outline",
    tone: "info",
  },
  message_removed: {
    label: "Pesan Dihapus",
    icon: "chatbubble-ellipses-outline",
    tone: "warning",
  },
};

/** The colour a tone maps to, from the app's palette (used only for Ionicons `color=`). */
export const TONE_COLORS: Record<NotificationTone, string> = {
  info: "#056dff",
  success: "#34c759",
  warning: "#fec149",
  danger: "#ff3b30",
};

/**
 * The badge label: empty at zero, `99+` past the width a dot can show.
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
    if (notification.type === "new_message" || notification.type === "message_removed") {
      // An old notification must not mark a replacement runner's messages read.
      const assignment = notification.payload.assignment_id;
      return {
        pathname: "/quest/[id]/chat",
        params: typeof assignment === "string" ? { id: questId, assignment } : { id: questId },
      };
    }
    return { pathname: "/quest/[id]", params: { id: questId } };
  }
  return null;
}

/**
 * Natural Indonesian body copy from the structured notification payload.
 */
export function notificationSummary(
  notification: Pick<NotificationItem, "type" | "payload">,
): string {
  const { payload, type } = notification;
  const title =
    typeof payload.quest_title === "string" && payload.quest_title.trim()
      ? payload.quest_title.trim()
      : null;
  const applicant =
    typeof payload.applicant_name === "string" && payload.applicant_name.trim()
      ? payload.applicant_name.trim()
      : typeof payload.username === "string" && payload.username.trim()
        ? payload.username.trim()
        : null;

  switch (type) {
    case "quest_cancelled": {
      const by = payload.cancelled_by;
      if (by === "system_expiry") {
        return title
          ? `Quest "${title}" ditutup otomatis karena batas waktu berakhir.`
          : "Quest yang Anda lamar ditutup karena melewati batas waktu.";
      }
      if (by === "admin") {
        return title
          ? `Quest "${title}" dihapus oleh tim moderasi.`
          : "Quest yang Anda lamar dihapus oleh tim moderasi.";
      }
      return title
        ? `Quest "${title}" dibatalkan oleh pembuat quest.`
        : "Quest yang Anda lamar dibatalkan oleh pembuat quest.";
    }
    case "application_approved":
      return title
        ? `Selamat! Lamaran Anda untuk quest "${title}" telah diterima.`
        : "Selamat! Lamaran Anda untuk sebuah quest telah diterima.";
    case "application_rejected":
      return title
        ? `Quest "${title}" telah diberikan kepada Adventurer lain.`
        : "Quest yang Anda lamar telah diberikan kepada Adventurer lain.";
    case "new_application":
      if (applicant && title) {
        return `${applicant} melamar pada quest "${title}".`;
      }
      if (title) {
        return `Ada pelamar baru pada quest "${title}".`;
      }
      return "Ada pelamar baru pada quest Anda.";
    case "assignment_timed_out":
      return title
        ? `Quest "${title}" tidak dimulai tepat waktu.`
        : "Penugasan quest tidak dimulai tepat waktu.";
    case "quest_reopened":
      return title
        ? `Quest "${title}" kembali dibuka untuk pelamar.`
        : "Sebuah quest kembali dibuka untuk pelamar.";
    case "quest_expired": {
      const refunded = payload.refunded_amount;
      return typeof refunded === "number"
        ? `Batas waktu berakhir. Dana ${formatRupiah(refunded)} telah dikembalikan ke saldo Anda.`
        : "Batas waktu berakhir dan dana escrow telah dikembalikan.";
    }
    case "evidence_uploaded":
      return title
        ? `Bukti pekerjaan telah diunggah untuk quest "${title}".`
        : "Bukti pekerjaan telah diunggah untuk quest Anda.";
    case "tip_received": {
      const amount = typeof payload.amount === "number" ? formatRupiah(payload.amount) : "";
      const note = typeof payload.note === "string" ? ` “${payload.note}”` : "";
      return `Tip ${amount} telah masuk ke dompet Anda.${note}`;
    }
    case "funds_released": {
      const net = payload.adventurer_net;
      return typeof net === "number"
        ? `${formatRupiah(net)} telah masuk ke saldo dompet Anda.`
        : "Pembayaran quest telah masuk ke saldo dompet Anda.";
    }
    case "new_rating": {
      const score = payload.score;
      return typeof score === "number"
        ? `Anda menerima penilaian ${score}/5 dari pembuat quest.`
        : "Anda menerima penilaian baru.";
    }
    case "verification_approved": {
      const suspended = payload.account_status !== "active";
      return suspended
        ? "Identitas Anda disetujui, namun pembatasan akun masih berlaku."
        : "Akun Anda siap digunakan untuk mengambil quest, membuat quest, dan menarik dana.";
    }
    case "verification_rejected": {
      const reason = payload.rejection_reason;
      return typeof reason === "string" && reason.length > 0
        ? `Ditolak: ${reason}`
        : "Pengajuan verifikasi identitas Anda ditolak. Silakan ajukan ulang.";
    }
    case "withdrawal_settled": {
      const amount = payload.amount;
      return typeof amount === "number"
        ? `${formatRupiah(amount)} sedang diproses ke rekening bank Anda.`
        : "Penarikan dana Anda telah berhasil diproses ke rekening bank.";
    }
    case "withdrawal_failed": {
      const amount = payload.amount;
      return typeof amount === "number"
        ? `${formatRupiah(amount)} gagal dikirim dan telah dikembalikan ke saldo Anda.`
        : "Penarikan dana gagal diproses dan dana telah dikembalikan ke saldo Anda.";
    }
    case "sanction_lifted":
      return "Akun Anda kembali aktif dan dapat bertransaksi seperti biasa.";
    case "new_message":
      return "Anda menerima pesan baru.";
    case "message_removed":
      return "Sebuah pesan telah dihapus oleh tim moderasi.";
  }
}

/**
 * Short Indonesian relative age: `Baru saja`, `5 mnt`, `3 jam`, `2 hr`.
 */
export function formatNotificationAge(
  iso: string,
  now: number = Date.now(),
): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) {
    return "";
  }
  const minutes = Math.floor((now - then) / 60_000);
  if (minutes < 1) {
    return "Baru saja";
  }
  if (minutes < 60) {
    return `${minutes} mnt`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return `${hours} jam`;
  }
  return `${Math.floor(hours / 24)} hr`;
}

export type TimeBucketKey = "today" | "yesterday" | "earlier";

export const TIME_BUCKET_LABELS: Record<TimeBucketKey, string> = {
  today: "Hari Ini",
  yesterday: "Kemarin",
  earlier: "Sebelumnya",
};

/** Classify an ISO timestamp into Today / Yesterday / Earlier in local time. */
export function notificationTimeBucket(
  iso: string,
  now: number = Date.now(),
): TimeBucketKey {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) {
    return "earlier";
  }
  const ref = new Date(now);
  const startOfToday = new Date(
    ref.getFullYear(),
    ref.getMonth(),
    ref.getDate(),
  ).getTime();
  const startOfYesterday = startOfToday - 86_400_000;
  const ts = then.getTime();
  if (ts >= startOfToday) {
    return "today";
  }
  if (ts >= startOfYesterday) {
    return "yesterday";
  }
  return "earlier";
}

export interface NotificationDisplayEntry {
  /** Stable key for lists (lead notification's id). */
  key: string;
  /** Newest notification in this row (or the only one). */
  primary: NotificationItem;
  /** Number of collapsed notifications (1 when ungrouped). */
  count: number;
  /** IDs of unread notifications represented by this row. */
  unreadIds: string[];
  /** Human-readable body copy (smart summary when `count > 1`). */
  summary: string;
}

export interface NotificationSection {
  key: TimeBucketKey;
  title: string;
  data: NotificationDisplayEntry[];
}

/**
 * Group notifications into Today / Yesterday / Earlier sections and collapse
 * repeated `new_application` rows for the same quest within the same day bucket
 * so the inbox stays scannable instead of repeating identical lines.
 */
export function buildNotificationSections(
  items: NotificationItem[],
  now: number = Date.now(),
): NotificationSection[] {
  const buckets: Record<TimeBucketKey, NotificationDisplayEntry[]> = {
    today: [],
    yesterday: [],
    earlier: [],
  };

  for (const item of items) {
    const bucketKey = notificationTimeBucket(item.created_at, now);
    const list = buckets[bucketKey];
    const questId =
      item.type === "new_application" &&
      typeof item.payload.quest_id === "string" &&
      item.payload.quest_id.length > 0
        ? item.payload.quest_id
        : null;

    if (questId) {
      const existing = list.find(
        (entry) =>
          entry.primary.type === "new_application" &&
          entry.primary.payload.quest_id === questId,
      );
      if (existing) {
        existing.count += 1;
        if (item.read_at === null) {
          existing.unreadIds.push(item.id);
        }
        const questTitle =
          typeof existing.primary.payload.quest_title === "string" &&
          existing.primary.payload.quest_title.trim()
            ? existing.primary.payload.quest_title.trim()
            : null;
        existing.summary = questTitle
          ? `${existing.count} pelamar baru melamar pada quest "${questTitle}".`
          : `${existing.count} pelamar baru melamar pada quest Anda.`;
        continue;
      }
    }

    list.push({
      key: item.id,
      primary: item,
      count: 1,
      unreadIds: item.read_at === null ? [item.id] : [],
      summary: notificationSummary(item),
    });
  }

  const order: TimeBucketKey[] = ["today", "yesterday", "earlier"];
  return order
    .filter((key) => buckets[key].length > 0)
    .map((key) => ({
      key,
      title: TIME_BUCKET_LABELS[key],
      data: buckets[key],
    }));
}

/**
 * Handle tapping a notification row: mark all unread IDs in the row as read
 * immediately and navigate to its deep-link target when one exists.
 */
export function openNotificationEntry(
  entry: NotificationDisplayEntry,
  actions: {
    markRead: (id: string) => void;
    navigate: (target: Href) => void;
  },
): void {
  for (const id of entry.unreadIds) {
    actions.markRead(id);
  }
  const target = notificationTarget(entry.primary);
  if (target) {
    actions.navigate(target);
  }
}
