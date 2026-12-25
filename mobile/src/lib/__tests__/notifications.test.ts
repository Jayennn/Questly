import { describe, expect, it, jest } from "@jest/globals";

import {
  NOTIFICATION_PRESENTATION,
  TONE_COLORS,
  buildNotificationSections,
  formatNotificationAge,
  notificationSummary,
  notificationTarget,
  notificationTimeBucket,
  openNotificationEntry,
  unreadBadgeLabel,
} from "@/lib/notifications";
import type { NotificationItem, NotificationType } from "@/lib/types";

const QUEST_ID = "e77a0000-0000-4000-8000-000000000001";

function notification(
  type: NotificationType,
  payload: Record<string, string | number | boolean | null> = {},
) {
  return { type, payload };
}

function makeItem(
  overrides: Partial<NotificationItem> & { id: string; type: NotificationType },
): NotificationItem {
  return {
    seq: 1,
    payload: {},
    read_at: null,
    created_at: "2026-12-02T10:00:00Z",
    ...overrides,
  };
}

describe("unreadBadgeLabel", () => {
  it("hides the badge at zero", () => {
    expect(unreadBadgeLabel(0)).toBe("");
    expect(unreadBadgeLabel(-3)).toBe("");
  });

  it("shows a count up to two digits", () => {
    expect(unreadBadgeLabel(1)).toBe("1");
    expect(unreadBadgeLabel(9)).toBe("9");
    expect(unreadBadgeLabel(99)).toBe("99");
  });

  it("caps the label rather than widening the badge", () => {
    expect(unreadBadgeLabel(100)).toBe("99+");
    expect(unreadBadgeLabel(4321)).toBe("99+");
  });

  it("treats a non-finite count as nothing to show", () => {
    expect(unreadBadgeLabel(Number.NaN)).toBe("");
    expect(unreadBadgeLabel(Number.POSITIVE_INFINITY)).toBe("");
  });
});

describe("NOTIFICATION_PRESENTATION", () => {
  it("covers every type the contract fixes with Indonesian labels", () => {
    const types: NotificationType[] = [
      "new_application",
      "application_approved",
      "application_rejected",
      "assignment_timed_out",
      "quest_cancelled",
      "quest_reopened",
      "quest_expired",
      "evidence_uploaded",
      "funds_released",
      "tip_received",
      "new_rating",
      "verification_approved",
      "verification_rejected",
      "withdrawal_settled",
      "withdrawal_failed",
      "sanction_lifted",
      "new_message",
      "message_removed",
    ];

    for (const type of types) {
      const entry = NOTIFICATION_PRESENTATION[type];
      expect(entry).toBeDefined();
      expect(entry.label.length).toBeGreaterThan(0);
      expect(entry.icon.length).toBeGreaterThan(0);
      expect(TONE_COLORS[entry.tone]).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });
});

describe("notificationTarget", () => {
  it("opens the quest sheet for anything carrying a quest id", () => {
    expect(
      notificationTarget(
        notification("new_application", { quest_id: QUEST_ID }),
      ),
    ).toEqual({ pathname: "/quest/[id]", params: { id: QUEST_ID } });
  });

  it("sends identity decisions to the verification screen", () => {
    expect(notificationTarget(notification("verification_approved"))).toBe(
      "/verification",
    );
    expect(notificationTarget(notification("verification_rejected"))).toBe(
      "/verification",
    );
  });

  it("sends money-out decisions to the statement", () => {
    expect(notificationTarget(notification("withdrawal_settled"))).toBe(
      "/statement",
    );
    expect(notificationTarget(notification("withdrawal_failed"))).toBe(
      "/statement",
    );
  });

  it("sends a lifted sanction to the profile", () => {
    expect(notificationTarget(notification("sanction_lifted"))).toBe("/profile");
  });

  it("returns null when the payload has no usable id", () => {
    expect(notificationTarget(notification("new_application"))).toBeNull();
    expect(
      notificationTarget(notification("new_application", { quest_id: "" })),
    ).toBeNull();
    expect(
      notificationTarget(notification("new_application", { quest_id: 42 })),
    ).toBeNull();
  });
});

describe("notificationSummary", () => {
  it("names the quest and applicant in natural Indonesian", () => {
    expect(
      notificationSummary(
        notification("application_approved", { quest_title: "Beli Obat" }),
      ),
    ).toBe('Selamat! Lamaran Anda untuk quest "Beli Obat" telah diterima.');

    expect(
      notificationSummary(
        notification("new_application", {
          applicant_name: "Budi",
          quest_title: "Antar Dokumen",
        }),
      ),
    ).toBe('Budi melamar pada quest "Antar Dokumen".');
  });

  it("still says something true without a title", () => {
    expect(notificationSummary(notification("application_approved"))).toBe(
      "Selamat! Lamaran Anda untuk sebuah quest telah diterima.",
    );
  });

  it("distinguishes who cancelled a quest", () => {
    const base = { quest_title: "Beli Obat" };

    expect(
      notificationSummary(
        notification("quest_cancelled", { ...base, cancelled_by: "quest_giver" }),
      ),
    ).toContain("dibatalkan oleh pembuat quest");
    expect(
      notificationSummary(
        notification("quest_cancelled", { ...base, cancelled_by: "system_expiry" }),
      ),
    ).toContain("batas waktu berakhir");
    expect(
      notificationSummary(
        notification("quest_cancelled", { ...base, cancelled_by: "admin" }),
      ),
    ).toContain("tim moderasi");
  });

  it("shows the tip amount and optional thanks", () => {
    const tip = notification("tip_received", { amount: 5000, note: "Terima kasih!" });
    expect(notificationSummary(tip)).toContain("Rp 5.000");
    expect(notificationSummary(tip)).toContain("Terima kasih!");
  });

  it("formats the amounts the payload carries", () => {
    expect(
      notificationSummary(notification("funds_released", { adventurer_net: 45000 })),
    ).toBe("Rp 45.000 telah masuk ke saldo dompet Anda.");
    expect(
      notificationSummary(notification("withdrawal_settled", { amount: 250000 })),
    ).toBe("Rp 250.000 sedang diproses ke rekening bank Anda.");
    expect(
      notificationSummary(notification("withdrawal_failed", { amount: 100000 })),
    ).toBe("Rp 100.000 gagal dikirim dan telah dikembalikan ke saldo Anda.");
    expect(
      notificationSummary(notification("quest_expired", { refunded_amount: 50000 })),
    ).toBe("Batas waktu berakhir. Dana Rp 50.000 telah dikembalikan ke saldo Anda.");
  });

  it("says a suspension survives an approval, because it does", () => {
    expect(
      notificationSummary(
        notification("verification_approved", { account_status: "suspended" }),
      ),
    ).toContain("pembatasan akun masih berlaku");
    expect(
      notificationSummary(
        notification("verification_approved", { account_status: "active" }),
      ),
    ).toContain("Akun Anda siap digunakan");
  });

  it("carries the rejection reason through", () => {
    expect(
      notificationSummary(
        notification("verification_rejected", {
          rejection_reason: "Foto buram.",
        }),
      ),
    ).toBe("Ditolak: Foto buram.");
  });
});

describe("formatNotificationAge", () => {
  const now = Date.parse("2026-12-02T12:00:00Z");
  const ago = (minutes: number) =>
    new Date(now - minutes * 60_000).toISOString();

  it("says Baru saja under a minute", () => {
    expect(formatNotificationAge(ago(0), now)).toBe("Baru saja");
  });

  it("counts minutes, hours, then days in Indonesian", () => {
    expect(formatNotificationAge(ago(5), now)).toBe("5 mnt");
    expect(formatNotificationAge(ago(59), now)).toBe("59 mnt");
    expect(formatNotificationAge(ago(60), now)).toBe("1 jam");
    expect(formatNotificationAge(ago(60 * 23), now)).toBe("23 jam");
    expect(formatNotificationAge(ago(60 * 24), now)).toBe("1 hr");
    expect(formatNotificationAge(ago(60 * 24 * 3), now)).toBe("3 hr");
  });

  it("treats a future timestamp as Baru saja", () => {
    expect(formatNotificationAge(ago(-10), now)).toBe("Baru saja");
  });

  it("renders nothing for an unparseable timestamp", () => {
    expect(formatNotificationAge("not a date", now)).toBe("");
  });
});

describe("buildNotificationSections & openNotificationEntry", () => {
  const now = new Date(2026, 11, 15, 15, 0, 0).getTime();
  const todayIso = new Date(2026, 11, 15, 12, 0, 0).toISOString();
  const yesterdayIso = new Date(2026, 11, 14, 18, 0, 0).toISOString();
  const earlierIso = new Date(2026, 11, 10, 9, 0, 0).toISOString();

  it("classifies timestamps into today, yesterday, and earlier", () => {
    expect(notificationTimeBucket(todayIso, now)).toBe("today");
    expect(notificationTimeBucket(yesterdayIso, now)).toBe("yesterday");
    expect(notificationTimeBucket(earlierIso, now)).toBe("earlier");
  });

  it("groups sections by time and collapses multiple new_application items on the same quest", () => {
    const items: NotificationItem[] = [
      makeItem({
        id: "n1",
        type: "new_application",
        payload: { quest_id: QUEST_ID, quest_title: "Antar Dokumen" },
        created_at: todayIso,
        read_at: null,
      }),
      makeItem({
        id: "n2",
        type: "new_application",
        payload: { quest_id: QUEST_ID, quest_title: "Antar Dokumen" },
        created_at: todayIso,
        read_at: null,
      }),
      makeItem({
        id: "n3",
        type: "withdrawal_settled",
        payload: { amount: 250000 },
        created_at: yesterdayIso,
        read_at: yesterdayIso,
      }),
      makeItem({
        id: "n4",
        type: "verification_approved",
        payload: { account_status: "active" },
        created_at: earlierIso,
        read_at: earlierIso,
      }),
    ];

    const sections = buildNotificationSections(items, now);
    expect(sections.map((s) => s.title)).toEqual([
      "Hari Ini",
      "Kemarin",
      "Sebelumnya",
    ]);
    expect(sections[0].data).toHaveLength(1);
    expect(sections[0].data[0].count).toBe(2);
    expect(sections[0].data[0].unreadIds).toEqual(["n1", "n2"]);
    expect(sections[0].data[0].summary).toBe(
      '2 pelamar baru melamar pada quest "Antar Dokumen".',
    );
  });

  it("marks all unread IDs in a tapped entry as read and navigates to its target", () => {
    const markRead = jest.fn();
    const navigate = jest.fn();
    const sections = buildNotificationSections(
      [
        makeItem({
          id: "a1",
          type: "new_application",
          payload: { quest_id: QUEST_ID, quest_title: "Antar Dokumen" },
          created_at: todayIso,
          read_at: null,
        }),
        makeItem({
          id: "a2",
          type: "new_application",
          payload: { quest_id: QUEST_ID, quest_title: "Antar Dokumen" },
          created_at: todayIso,
          read_at: null,
        }),
      ],
      now,
    );

    openNotificationEntry(sections[0].data[0], { markRead, navigate });

    expect(markRead).toHaveBeenNthCalledWith(1, "a1");
    expect(markRead).toHaveBeenNthCalledWith(2, "a2");
    expect(navigate).toHaveBeenCalledWith({
      pathname: "/quest/[id]",
      params: { id: QUEST_ID },
    });
  });

  it("skips markRead for already-read entries while still navigating", () => {
    const markRead = jest.fn();
    const navigate = jest.fn();
    const sections = buildNotificationSections(
      [
        makeItem({
          id: "r1",
          type: "withdrawal_settled",
          payload: { amount: 50000 },
          created_at: yesterdayIso,
          read_at: yesterdayIso,
        }),
      ],
      now,
    );

    openNotificationEntry(sections[0].data[0], { markRead, navigate });

    expect(markRead).not.toHaveBeenCalled();
    expect(navigate).toHaveBeenCalledWith("/statement");
  });
});
