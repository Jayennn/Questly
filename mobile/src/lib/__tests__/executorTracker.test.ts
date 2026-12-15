import { describe, expect, it } from "@jest/globals";

import {
  formatAcceptedAgo,
  isApplicantSuspended,
  isQuestOverdue,
  MISSION_PROGRESS_STAGES,
  missionProgressStep,
  orderApplicantsForGiver,
  payoutFooterLabel,
  shouldShowApplicationMeta,
  shouldShowExecutorCard,
} from "@/lib/executorTracker";
import type { AssignedApplicant, Quest, QuestApplicant } from "@/lib/types";

const EXECUTOR: AssignedApplicant = {
  application_id: "app-1",
  id: "user-adv",
  username: "bagas_setiawan",
  photo_url: null,
  level: 3,
  trust_score: "92.00",
  is_verified: true,
  message: "Siap dikerjakan segera",
  accepted_at: "2026-12-16T01:00:00Z",
};

const NOW = Date.parse("2026-12-16T02:00:00Z");

describe("executorTracker", () => {
  it("maps active and completed quest statuses to the 4-stage stepper", () => {
    expect(MISSION_PROGRESS_STAGES).toHaveLength(4);
    expect(missionProgressStep("open")).toBeNull();
    expect(missionProgressStep("applied")).toBeNull();
    expect(missionProgressStep("accepted")).toBe(0);
    expect(missionProgressStep("in_progress")).toBe(1);
    expect(missionProgressStep("completed")).toBe(2);
    expect(missionProgressStep("paid")).toBe(3);
    expect(missionProgressStep("cancelled")).toBeNull();
  });

  it("shows the executor card only to the Quest Giver once an Adventurer is accepted", () => {
    const base: Pick<Quest, "my_role" | "status" | "assigned_applicant"> = {
      my_role: "quest_giver",
      status: "accepted",
      assigned_applicant: EXECUTOR,
    };

    expect(shouldShowExecutorCard(base)).toBe(true);
    expect(shouldShowExecutorCard({ ...base, status: "in_progress" })).toBe(true);
    expect(shouldShowExecutorCard({ ...base, status: "completed" })).toBe(true);
    expect(shouldShowExecutorCard({ ...base, status: "paid" })).toBe(true);
    expect(shouldShowExecutorCard({ ...base, status: "open" })).toBe(false);
    expect(
      shouldShowExecutorCard({ ...base, assigned_applicant: null }),
    ).toBe(false);
    expect(
      shouldShowExecutorCard({ ...base, my_role: "accepted_adventurer" }),
    ).toBe(false);
  });

  it("flags overdue accepted or in-progress quests", () => {
    expect(
      isQuestOverdue(
        { status: "in_progress", expires_at: "2026-12-16T01:00:00Z" },
        NOW,
      ),
    ).toBe(true);
    expect(
      isQuestOverdue(
        { status: "in_progress", expires_at: "2026-12-16T05:00:00Z" },
        NOW,
      ),
    ).toBe(false);
    expect(
      isQuestOverdue(
        { status: "paid", expires_at: "2026-12-16T01:00:00Z" },
        NOW,
      ),
    ).toBe(false);
  });

  it("shows Applicants and Apply By metadata only when quest is open with no executor", () => {
    expect(
      shouldShowApplicationMeta({ status: "open", assigned_applicant: null }),
    ).toBe(true);
    expect(
      shouldShowApplicationMeta({
        status: "open",
        assigned_applicant: EXECUTOR,
      }),
    ).toBe(false);
    expect(
      shouldShowApplicationMeta({
        status: "accepted",
        assigned_applicant: EXECUTOR,
      }),
    ).toBe(false);
    expect(
      shouldShowApplicationMeta({
        status: "in_progress",
        assigned_applicant: EXECUTOR,
      }),
    ).toBe(false);
    expect(
      shouldShowApplicationMeta({
        status: "completed",
        assigned_applicant: EXECUTOR,
      }),
    ).toBe(false);
    expect(
      shouldShowApplicationMeta({
        status: "paid",
        assigned_applicant: EXECUTOR,
      }),
    ).toBe(false);
    expect(
      shouldShowApplicationMeta({
        status: "cancelled",
        assigned_applicant: null,
      }),
    ).toBe(false);
    expect(
      shouldShowApplicationMeta({
        status: "expired",
        assigned_applicant: null,
      }),
    ).toBe(false);
  });

  it("formats accepted relative time in consistent Indonesian and updates payout label", () => {
    expect(formatAcceptedAgo("2026-12-16T01:57:00Z", NOW)).toBe("3 menit lalu");
    expect(formatAcceptedAgo("2026-12-16T00:00:00Z", NOW)).toBe("2 jam lalu");
    expect(payoutFooterLabel("in_progress")).toBe(
      "Bayaran · diamankan di escrow",
    );
    expect(payoutFooterLabel("completed")).toBe(
      "Bayaran · telah dirilis ke pelaksana",
    );
    expect(payoutFooterLabel("paid")).toBe(
      "Bayaran · telah dirilis ke pelaksana",
    );
  });

  it("orders active applicants before suspended ones and excludes banned accounts", () => {
    const makeApp = (
      id: string,
      accountStatus: "active" | "suspended" | "banned",
      isSuspended?: boolean,
    ): QuestApplicant => ({
      id,
      quest_id: "q1",
      adventurer: {
        id: `u-${id}`,
        username: `user_${id}`,
        level: 2,
        trust_score: "90.00",
        account_status: accountStatus,
        verification_status: "verified",
      },
      status: "applied",
      is_suspended: isSuspended,
      message: "",
      applied_at: "2026-12-16T01:00:00Z",
      decided_at: null,
    });

    const ordered = orderApplicantsForGiver([
      makeApp("sus", "suspended", true),
      makeApp("ban", "banned", false),
      makeApp("act", "active", false),
    ]);

    expect(ordered.map((a) => a.id)).toEqual(["act", "sus"]);
    expect(isApplicantSuspended(ordered[0])).toBe(false);
    expect(isApplicantSuspended(ordered[1])).toBe(true);
  });
});
