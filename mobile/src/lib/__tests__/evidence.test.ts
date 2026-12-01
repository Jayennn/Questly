import { describe, expect, it } from "@jest/globals";

import {
  canAddEvidence,
  describeModeration,
  EVIDENCE_MAX_ITEMS,
  evidenceSlotsLeft,
  formatFileSize,
} from "@/lib/evidence";
import type { QuestRole, QuestStatus } from "@/lib/types";

/**
 * The evidence helpers the quest screen renders from.
 *
 * These are pure on purpose: whether a button is enabled is derived from the
 * server's payload and the count already on the quest, so a screen cannot show
 * "Add photo" on a quest that has no room and then fail a request.
 */

describe("canAddEvidence", () => {
  it("allows a photo on an in-progress quest the caller is running", () => {
    expect(
      canAddEvidence({ status: "in_progress", my_role: "accepted_adventurer" }, 0),
    ).toBe(true);
  });

  it("refuses before the work has started", () => {
    // `accepted` means the assignment exists but the Adventurer has not begun;
    // the server refuses this too, and the button must not offer it.
    expect(
      canAddEvidence({ status: "accepted", my_role: "accepted_adventurer" }, 0),
    ).toBe(false);
  });

  it("refuses once the work is submitted", () => {
    // Adding to a submitted completion would change what the Quest Giver is
    // being asked to accept.
    for (const status of ["completed", "paid", "cancelled", "expired"] as const) {
      expect(
        canAddEvidence({ status: status as QuestStatus, my_role: "accepted_adventurer" }, 0),
      ).toBe(false);
    }
  });

  it("refuses a viewer who is not the assigned adventurer", () => {
    for (const my_role of ["quest_giver", "applicant", "viewer"] as const) {
      expect(
        canAddEvidence({ status: "in_progress", my_role: my_role as QuestRole }, 0),
      ).toBe(false);
    }
  });

  it("refuses when the quest already holds the maximum", () => {
    expect(
      canAddEvidence(
        { status: "in_progress", my_role: "accepted_adventurer" },
        EVIDENCE_MAX_ITEMS,
      ),
    ).toBe(false);
  });
});

describe("evidenceSlotsLeft", () => {
  it("counts down from the maximum", () => {
    expect(evidenceSlotsLeft(0)).toBe(EVIDENCE_MAX_ITEMS);
    expect(evidenceSlotsLeft(2)).toBe(EVIDENCE_MAX_ITEMS - 2);
  });

  it("never goes negative", () => {
    // A quest whose limit was lowered after photos were added must not report
    // "-2 slots left".
    expect(evidenceSlotsLeft(EVIDENCE_MAX_ITEMS + 3)).toBe(0);
  });
});

describe("describeModeration", () => {
  it("says nothing for an approved photo", () => {
    expect(describeModeration("approved", null)).toBeNull();
  });

  it("passes the moderator's reason through for a flagged photo", () => {
    expect(describeModeration("flagged", "Low resolution.")).toBe(
      "Low resolution.",
    );
  });

  it("falls back to a sentence when a flag carries no reason", () => {
    expect(describeModeration("flagged", null)).toContain("flagged");
  });

  it("explains a removed photo rather than showing it", () => {
    // Removed items are filtered out of the listing, so this only renders for a
    // cached payload — but it must not look like a normal photo.
    expect(describeModeration("removed", null)).toContain("removed");
  });
});

describe("formatFileSize", () => {
  it("renders bytes below a kilobyte", () => {
    expect(formatFileSize(512)).toBe("512 B");
  });

  it("renders kilobytes and megabytes to one decimal", () => {
    expect(formatFileSize(2048)).toBe("2.0 KB");
    expect(formatFileSize(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("refuses to invent a size for an unreadable value", () => {
    expect(formatFileSize(Number.NaN)).toBe("—");
    expect(formatFileSize(-1)).toBe("—");
  });
});
