import { describe, expect, it } from "@jest/globals";

import {
  getQuestActionKind,
  selectActionRequired,
  sortByActionPriority,
} from "@/lib/actionRequired";
import { unreadBadgeLabel } from "@/lib/notifications";
import type { Quest } from "@/lib/types";

const NOW = Date.parse("2026-12-15T12:00:00Z");
const FUTURE = "2026-12-16T12:00:00Z";
const PAST = "2026-12-14T12:00:00Z";

function makeQuest(overrides: Partial<Quest> & { id: string }): Quest {
  return {
    title: "Antar Dokumen",
    description: "",
    category: "deliver_or_collect",
    status: "open",
    location: {
      precision: "precise",
      label: null,
      point: { latitude: "-1.14", longitude: "116.86" },
    },
    payment_amount: 50_000,
    currency: "IDR",
    minimum_level: 1,
    quest_giver: {
      id: "u1",
      username: "Budi",
      level: 1,
      trust_score: "4.50",
    },
    application_count: 0,
    start_by: FUTURE,
    expires_at: FUTURE,
    created_at: "2026-12-15T08:00:00Z",
    my_application: null,
    my_role: "quest_giver",
    ...overrides,
  };
}

describe("selectActionRequired", () => {
  it("returns zero and null banner when no actions are pending", () => {
    const summary = selectActionRequired(
      [makeQuest({ id: "q1", status: "open", application_count: 0 })],
      [makeQuest({ id: "q2", status: "paid", my_role: "accepted_adventurer" })],
      NOW,
    );

    expect(summary.totalCount).toBe(0);
    expect(summary.banner).toBeNull();
    expect(unreadBadgeLabel(summary.totalCount)).toBe("");
  });

  it("detects Quest Giver pending applicants and builds a contextual banner", () => {
    const summary = selectActionRequired(
      [
        makeQuest({
          id: "q-app",
          title: "Bantu Angkut Galon",
          status: "open",
          application_count: 3,
        }),
      ],
      [],
      NOW,
    );

    expect(summary.totalCount).toBe(1);
    expect(summary.giverCount).toBe(1);
    expect(summary.pendingApplicantCount).toBe(3);
    expect(unreadBadgeLabel(summary.totalCount)).toBe("1");
    expect(summary.banner).toEqual({
      title: "Pelamar Menunggu",
      message: '3 pelamar menunggu persetujuan Anda untuk "Bantu Angkut Galon"',
      ctaLabel: "Tinjau",
      target: { pathname: "/quest/[id]", params: { id: "q-app" } },
      totalCount: 1,
    });
  });

  it("prioritizes Quest Giver evidence confirmation over applicant review", () => {
    const summary = selectActionRequired(
      [
        makeQuest({ id: "q1", status: "open", application_count: 2 }),
        makeQuest({
          id: "q2",
          title: "Bersihkan Teras",
          status: "completed",
          application_count: 1,
        }),
      ],
      [],
      NOW,
    );

    expect(summary.totalCount).toBe(2);
    expect(summary.evidenceReviewCount).toBe(1);
    expect(summary.giverItems[0].quest.id).toBe("q2");
    expect(summary.giverItems[0].kind).toBe("review_evidence");
    expect(summary.banner?.ctaLabel).toBe("Tinjau Bukti");
  });

  it("detects Adventurer active missions and ignores expired ones", () => {
    const summary = selectActionRequired(
      [],
      [
        makeQuest({
          id: "q-live",
          title: "Antar Paket",
          status: "in_progress",
          my_role: "accepted_adventurer",
          expires_at: FUTURE,
        }),
        makeQuest({
          id: "q-expired",
          title: "Sudah Lewat",
          status: "in_progress",
          my_role: "accepted_adventurer",
          expires_at: PAST,
        }),
      ],
      NOW,
    );

    expect(summary.totalCount).toBe(1);
    expect(summary.adventurerCount).toBe(1);
    expect(summary.banner).toEqual({
      title: "Quest Aktif",
      message: 'Quest aktif: "Antar Paket" — Segera selesaikan & unggah bukti',
      ctaLabel: "Lanjutkan",
      target: { pathname: "/quest/[id]", params: { id: "q-live" } },
      totalCount: 1,
    });
  });

  it("combines Quest Giver and Adventurer actions into a unified banner and tab badge", () => {
    const summary = selectActionRequired(
      [makeQuest({ id: "g1", status: "applied", application_count: 2 })],
      [
        makeQuest({
          id: "a1",
          status: "accepted",
          my_role: "accepted_adventurer",
          expires_at: FUTURE,
        }),
      ],
      NOW,
    );

    expect(summary.totalCount).toBe(2);
    expect(summary.giverCount).toBe(1);
    expect(summary.adventurerCount).toBe(1);
    expect(unreadBadgeLabel(summary.totalCount)).toBe("2");
    expect(summary.banner).toEqual({
      title: "Perlu Tindakan",
      message:
        "2 tugas menunggu tindakan (1 persetujuan pelamar, 1 quest aktif)",
      ctaLabel: "Tinjau",
      target: {
        pathname: "/(tabs)/history",
        params: { scope: "mine", filter: "action_required" },
      },
      totalCount: 2,
    });
  });

  it("surfaces a Quest Giver active execution banner when no urgent decisions are pending", () => {
    const summary = selectActionRequired(
      [
        makeQuest({
          id: "q-exec",
          title: "Antar Dokumen Kampus",
          status: "in_progress",
          payment_amount: 75000,
          expires_at: FUTURE,
          assigned_applicant: {
            application_id: "app-exec",
            id: "u-bagas",
            username: "bagas_setiawan",
            photo_url: null,
            level: 2,
            trust_score: "92.00",
            is_verified: true,
            message: "Siap",
            accepted_at: "2026-12-16T01:00:00Z",
          },
        }),
      ],
      [],
      NOW,
    );

    expect(summary.totalCount).toBe(0);
    expect(summary.activeGiverCount).toBe(1);
    expect(summary.banner).toEqual({
      title: "Quest Sedang Berjalan",
      message:
        "1 Quest sedang dikerjakan oleh @bagas_setiawan • Dana escrow Rp 75.000",
      ctaLabel: "Pantau",
      target: { pathname: "/quest/[id]", params: { id: "q-exec" } },
      totalCount: 1,
    });
  });

  it("pins urgent quests to the top via sortByActionPriority", () => {
    const sorted = sortByActionPriority(
      [
        makeQuest({ id: "paid", status: "paid", application_count: 1 }),
        makeQuest({ id: "open-no-app", status: "open", application_count: 0 }),
        makeQuest({ id: "open-app", status: "open", application_count: 2 }),
        makeQuest({ id: "completed", status: "completed", application_count: 1 }),
      ],
      "mine",
      NOW,
    );

    expect(sorted.map((q) => q.id)).toEqual([
      "completed",
      "open-app",
      "paid",
      "open-no-app",
    ]);
    expect(getQuestActionKind(sorted[0], "mine", NOW)).toBe("review_evidence");
    expect(getQuestActionKind(sorted[1], "mine", NOW)).toBe("review_applicants");
    expect(getQuestActionKind(sorted[2], "mine", NOW)).toBeNull();
  });
});
