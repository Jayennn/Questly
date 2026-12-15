import { describe, expect, it } from "@jest/globals";

import {
  buildPublicProfileMetrics,
  evaluateApplicantEligibility,
  formatAverageRating,
  formatCompletionRate,
} from "@/lib/publicProfile";

describe("publicProfile helpers", () => {
  it("formats completion rate and returns em-dash for zero completed quests", () => {
    expect(formatCompletionRate("100.00", 4)).toBe("100%");
    expect(formatCompletionRate("85.50", 2)).toBe("85.5%");
    expect(formatCompletionRate("0.00", 0)).toBe("—");
  });

  it("formats average rating or shows Baru when no reviews exist", () => {
    expect(formatAverageRating("4.80", 5)).toBe("4.8");
    expect(formatAverageRating("0.00", 0)).toBe("Baru");
  });

  it("builds 3-column metrics with Indonesian labels and short category", () => {
    expect(
      buildPublicProfileMetrics({
        completed_quests_count: 6,
        completion_rate: "92.50",
        top_category: "deliver_or_collect",
      }),
    ).toEqual([
      { key: "completed", label: "Quest Selesai", value: "6" },
      { key: "success_rate", label: "Tingkat Sukses", value: "92.5%" },
      { key: "top_category", label: "Kategori Andalan", value: "Antar" },
    ]);

    expect(
      buildPublicProfileMetrics({
        completed_quests_count: 0,
        completion_rate: "0.00",
        top_category: null,
      }),
    ).toEqual([
      { key: "completed", label: "Quest Selesai", value: "0" },
      { key: "success_rate", label: "Tingkat Sukses", value: "—" },
      { key: "top_category", label: "Kategori Andalan", value: "Belum ada" },
    ]);
  });

  it("evaluates applicant eligibility for Approve/Reject actions", () => {
    expect(
      evaluateApplicantEligibility({
        account_status: "active",
        verification_status: "verified",
      }),
    ).toEqual({ eligible: true, reason: null });

    expect(
      evaluateApplicantEligibility({
        account_status: "suspended",
        verification_status: "verified",
      }).eligible,
    ).toBe(false);

    expect(
      evaluateApplicantEligibility({
        account_status: "active",
        verification_status: "unverified",
      }).eligible,
    ).toBe(false);
  });
});
