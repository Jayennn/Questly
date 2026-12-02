import { describe, expect, it } from "@jest/globals";

import {
  NOTIFICATION_PRESENTATION,
  TONE_COLORS,
  formatNotificationAge,
  notificationSummary,
  notificationTarget,
  unreadBadgeLabel,
} from "@/lib/notifications";
import type { NotificationType } from "@/lib/types";

/**
 * The inbox's decisions, as pure functions.
 *
 * The screen is thin over these: what the badge says, what a row is called, and
 * where a tap goes are all decided here, which is why they are tested here and
 * not through a renderer the project does not install.
 */

const QUEST_ID = "e77a0000-0000-4000-8000-000000000001";

function notification(
  type: NotificationType,
  payload: Record<string, string | number | boolean | null> = {},
) {
  return { type, payload };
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
  it("covers every type the contract fixes", () => {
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
  it("names the quest when the payload carries its title", () => {
    expect(
      notificationSummary(
        notification("application_approved", { quest_title: "Buy medicine" }),
      ),
    ).toBe("You were accepted for “Buy medicine”.");
  });

  it("still says something true without a title", () => {
    const summary = notificationSummary(notification("application_approved"));
    expect(summary).toBe("You were accepted for a quest.");
  });

  it("distinguishes who cancelled a quest", () => {
    const base = { quest_title: "Buy medicine" };

    expect(
      notificationSummary(
        notification("quest_cancelled", { ...base, cancelled_by: "quest_giver" }),
      ),
    ).toContain("cancelled by the Quest Giver");
    expect(
      notificationSummary(
        notification("quest_cancelled", { ...base, cancelled_by: "system_expiry" }),
      ),
    ).toContain("closed by the deadline");
    expect(
      notificationSummary(
        notification("quest_cancelled", { ...base, cancelled_by: "admin" }),
      ),
    ).toContain("removed by moderation");
  });

  it("formats the amounts the payload carries", () => {
    expect(
      notificationSummary(notification("funds_released", { adventurer_net: 45000 })),
    ).toBe("Rp 45.000 was paid to your wallet.");
    expect(
      notificationSummary(notification("withdrawal_failed", { amount: 100000 })),
    ).toBe("Rp 100.000 was returned to your wallet.");
    expect(
      notificationSummary(notification("quest_expired", { refunded_amount: 50000 })),
    ).toBe("The deadline passed. Rp 50.000 was returned.");
  });

  it("never invents an amount it was not sent", () => {
    expect(notificationSummary(notification("funds_released"))).toBe(
      "Your payout reached your wallet.",
    );
    expect(notificationSummary(notification("withdrawal_failed"))).toBe(
      "Your withdrawal failed and the funds were returned.",
    );
  });

  it("says a suspension survives an approval, because it does", () => {
    expect(
      notificationSummary(
        notification("verification_approved", { account_status: "suspended" }),
      ),
    ).toContain("suspension is still in force");
    expect(
      notificationSummary(
        notification("verification_approved", { account_status: "active" }),
      ),
    ).toContain("You can publish and withdraw.");
  });

  it("carries the rejection reason through", () => {
    expect(
      notificationSummary(
        notification("verification_rejected", {
          rejection_reason: "The photo was blurred.",
        }),
      ),
    ).toBe("Refused: The photo was blurred.");
  });
});

describe("formatNotificationAge", () => {
  const now = Date.parse("2026-12-02T12:00:00Z");
  const ago = (minutes: number) =>
    new Date(now - minutes * 60_000).toISOString();

  it("says just now under a minute", () => {
    expect(formatNotificationAge(ago(0), now)).toBe("Just now");
  });

  it("counts minutes, hours, then days", () => {
    expect(formatNotificationAge(ago(5), now)).toBe("5m");
    expect(formatNotificationAge(ago(59), now)).toBe("59m");
    expect(formatNotificationAge(ago(60), now)).toBe("1h");
    expect(formatNotificationAge(ago(60 * 23), now)).toBe("23h");
    expect(formatNotificationAge(ago(60 * 24), now)).toBe("1d");
    expect(formatNotificationAge(ago(60 * 24 * 3), now)).toBe("3d");
  });

  it("treats a future timestamp as just now, not a negative age", () => {
    // A device clock behind the server's is common; "-2m" would be nonsense.
    expect(formatNotificationAge(ago(-10), now)).toBe("Just now");
  });

  it("renders nothing for an unparseable timestamp", () => {
    expect(formatNotificationAge("not a date", now)).toBe("");
  });
});
