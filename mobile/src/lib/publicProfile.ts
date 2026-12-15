import { CATEGORY_SHORT_LABELS } from "./format";
import type { PublicProfile, QuestApplicant } from "./types";

export interface PublicMetricTile {
  key: "completed" | "success_rate" | "top_category";
  label: string;
  value: string;
}

/** Format a 0–100 completion rate string (e.g. `"100.00"` -> `"100%"`, `"0.00"` -> `"—"` when 0 quests). */
export function formatCompletionRate(
  rate: string | number,
  completedCount: number,
): string {
  if (completedCount <= 0) {
    return "—";
  }
  const value = Number(rate);
  if (!Number.isFinite(value)) {
    return "—";
  }
  return Number.isInteger(value) ? `${value}%` : `${value.toFixed(1)}%`;
}

/** Format a 1–5 rating average (e.g. `"4.80"` -> `"4.8"`, or `"Baru"` when no reviews exist). */
export function formatAverageRating(
  average: string | number,
  reviewsCount: number,
): string {
  if (reviewsCount <= 0) {
    return "Baru";
  }
  const value = Number(average);
  if (!Number.isFinite(value) || value <= 0) {
    return "Baru";
  }
  return value.toFixed(1);
}

/** Build the 3-column performance metrics shown on PublicProfileView. */
export function buildPublicProfileMetrics(
  profile: Pick<
    PublicProfile,
    "completed_quests_count" | "completion_rate" | "top_category"
  >,
): PublicMetricTile[] {
  return [
    {
      key: "completed",
      label: "Quest Selesai",
      value: String(profile.completed_quests_count),
    },
    {
      key: "success_rate",
      label: "Tingkat Sukses",
      value: formatCompletionRate(
        profile.completion_rate,
        profile.completed_quests_count,
      ),
    },
    {
      key: "top_category",
      label: "Kategori Andalan",
      value: profile.top_category
        ? CATEGORY_SHORT_LABELS[profile.top_category]
        : "Belum ada",
    },
  ];
}

/** Whether a Quest Giver may approve an applicant based on server eligibility rules. */
export function evaluateApplicantEligibility(
  adventurer: Pick<
    QuestApplicant["adventurer"],
    "account_status" | "verification_status"
  >,
): { eligible: boolean; reason: string | null } {
  if (adventurer.account_status !== "active") {
    return {
      eligible: false,
      reason: "Akun pelamar ini sudah tidak aktif sehingga tidak dapat diterima.",
    };
  }
  if (adventurer.verification_status !== "verified") {
    return {
      eligible: false,
      reason:
        "Pelamar ini belum terverifikasi e-KTP sehingga tidak dapat diterima.",
    };
  }
  return { eligible: true, reason: null };
}
