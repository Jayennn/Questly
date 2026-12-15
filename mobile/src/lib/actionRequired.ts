import type { Href } from "expo-router";

import { canConfirmCompletion, isRunningQuest } from "./completion";
import { formatRupiah } from "./format";
import type { Quest } from "./types";

export type ActionRole = "quest_giver" | "adventurer";

export type ActionKind =
  | "review_evidence"
  | "review_applicants"
  | "upload_evidence"
  | "start_quest";

export interface ActionItem {
  quest: Quest;
  role: ActionRole;
  kind: ActionKind;
  /** Higher number = higher urgency when pinning/sorting. */
  priority: number;
  pendingApplicants: number;
}

export interface ActionBannerModel {
  title: string;
  message: string;
  ctaLabel: string;
  target: Href;
  totalCount: number;
}

export interface ActionRequiredSummary {
  totalCount: number;
  giverCount: number;
  adventurerCount: number;
  pendingApplicantCount: number;
  evidenceReviewCount: number;
  activeGiverCount: number;
  giverItems: ActionItem[];
  adventurerItems: ActionItem[];
  activeGiverQuests: Quest[];
  banner: ActionBannerModel | null;
}

/**
 * Classify whether a single quest currently needs immediate action from the
 * signed-in user in the given role (`mine` = Quest Giver, `assigned` = Adventurer).
 */
export function getQuestActionKind(
  quest: Pick<Quest, "status" | "my_role" | "application_count" | "expires_at">,
  scope: "mine" | "assigned",
  now: number = Date.now(),
): ActionKind | null {
  if (scope === "mine") {
    if (
      canConfirmCompletion({
        status: quest.status,
        my_role: "quest_giver",
      })
    ) {
      return "review_evidence";
    }
    if (
      (quest.status === "open" || quest.status === "applied") &&
      (quest.application_count ?? 0) > 0
    ) {
      return "review_applicants";
    }
    return null;
  }

  if (!isRunningQuest(quest, now)) {
    return null;
  }
  return quest.status === "in_progress" ? "upload_evidence" : "start_quest";
}

function actionPriority(kind: ActionKind): number {
  switch (kind) {
    case "review_evidence":
      return 4;
    case "upload_evidence":
      return 3;
    case "review_applicants":
      return 2;
    case "start_quest":
      return 1;
  }
}

/**
 * Sort quests so items needing immediate action are pinned to the top, while
 * preserving the server's recency order within each tier.
 */
export function sortByActionPriority(
  quests: Quest[],
  scope: "mine" | "assigned",
  now: number = Date.now(),
): Quest[] {
  return [...quests].sort((a, b) => {
    const kindA = getQuestActionKind(a, scope, now);
    const kindB = getQuestActionKind(b, scope, now);
    const prioA = kindA ? actionPriority(kindA) : 0;
    const prioB = kindB ? actionPriority(kindB) : 0;
    return prioB - prioA;
  });
}

/**
 * Unified selector combining urgent Quest Giver and Adventurer items from the
 * signed-in user's cached `mine` and `assigned` quest lists.
 */
export function selectActionRequired(
  publishedQuests: Quest[],
  assignedQuests: Quest[],
  now: number = Date.now(),
): ActionRequiredSummary {
  const giverItems: ActionItem[] = [];
  const activeGiverQuests: Quest[] = [];
  let pendingApplicantCount = 0;
  let evidenceReviewCount = 0;

  for (const quest of publishedQuests) {
    if (isRunningQuest(quest, now)) {
      activeGiverQuests.push(quest);
    }
    const kind = getQuestActionKind(quest, "mine", now);
    if (!kind) {
      continue;
    }
    const pendingApplicants =
      kind === "review_applicants" ? (quest.application_count ?? 0) : 0;
    pendingApplicantCount += pendingApplicants;
    if (kind === "review_evidence") {
      evidenceReviewCount += 1;
    }
    giverItems.push({
      quest,
      role: "quest_giver",
      kind,
      priority: actionPriority(kind),
      pendingApplicants,
    });
  }

  giverItems.sort((a, b) => b.priority - a.priority);

  const adventurerItems: ActionItem[] = [];
  for (const quest of assignedQuests) {
    const kind = getQuestActionKind(quest, "assigned", now);
    if (!kind) {
      continue;
    }
    adventurerItems.push({
      quest,
      role: "adventurer",
      kind,
      priority: actionPriority(kind),
      pendingApplicants: 0,
    });
  }

  adventurerItems.sort((a, b) => b.priority - a.priority);

  const giverCount = giverItems.length;
  const adventurerCount = adventurerItems.length;
  const totalCount = giverCount + adventurerCount;

  const banner = buildActionBanner({
    totalCount,
    giverCount,
    adventurerCount,
    pendingApplicantCount,
    evidenceReviewCount,
    giverItems,
    adventurerItems,
    activeGiverQuests,
  });

  return {
    totalCount,
    giverCount,
    adventurerCount,
    pendingApplicantCount,
    evidenceReviewCount,
    activeGiverCount: activeGiverQuests.length,
    giverItems,
    adventurerItems,
    activeGiverQuests,
    banner,
  };
}

function buildActionBanner(input: {
  totalCount: number;
  giverCount: number;
  adventurerCount: number;
  pendingApplicantCount: number;
  evidenceReviewCount: number;
  giverItems: ActionItem[];
  adventurerItems: ActionItem[];
  activeGiverQuests: Quest[];
}): ActionBannerModel | null {
  const {
    totalCount,
    giverCount,
    adventurerCount,
    pendingApplicantCount,
    evidenceReviewCount,
    giverItems,
    adventurerItems,
    activeGiverQuests,
  } = input;

  if (totalCount === 0) {
    if (activeGiverQuests.length === 0) {
      return null;
    }
    const lead = activeGiverQuests[0];
    const totalEscrow = activeGiverQuests.reduce(
      (sum, q) => sum + q.payment_amount,
      0,
    );
    const executorName = lead.assigned_applicant?.username;
    return {
      title: "Quest Sedang Berjalan",
      message:
        activeGiverQuests.length === 1
          ? executorName
            ? `1 Quest sedang dikerjakan oleh @${executorName} • Dana escrow ${formatRupiah(lead.payment_amount)}`
            : `1 Quest sedang berjalan ("${lead.title}") • Dana escrow ${formatRupiah(lead.payment_amount)}`
          : `${activeGiverQuests.length} Quest sedang aktif dikerjakan • Total escrow ${formatRupiah(totalEscrow)}`,
      ctaLabel: "Pantau",
      target:
        activeGiverQuests.length === 1
          ? { pathname: "/quest/[id]", params: { id: lead.id } }
          : { pathname: "/(tabs)/history", params: { scope: "mine" } },
      totalCount: activeGiverQuests.length,
    };
  }

  // Both roles need attention simultaneously -> combined summary to History.
  if (giverCount > 0 && adventurerCount > 0) {
    const giverPart =
      evidenceReviewCount > 0
        ? `${giverCount} tinjauan quest`
        : `${giverCount} persetujuan pelamar`;
    const adventurerPart = `${adventurerCount} quest aktif`;
    return {
      title: "Perlu Tindakan",
      message: `${totalCount} tugas menunggu tindakan (${giverPart}, ${adventurerPart})`,
      ctaLabel: "Tinjau",
      target: {
        pathname: "/(tabs)/history",
        params: { scope: "mine", filter: "action_required" },
      },
      totalCount,
    };
  }

  // Quest Giver only
  if (giverCount > 0) {
    const lead = giverItems[0];
    if (lead.kind === "review_evidence") {
      return {
        title: "Bukti Siap Ditinjau",
        message:
          giverCount === 1
            ? `Bukti kerja untuk "${lead.quest.title}" menunggu verifikasi & rilis escrow`
            : `${evidenceReviewCount} bukti pekerjaan menunggu verifikasi Anda`,
        ctaLabel: "Tinjau Bukti",
        target:
          giverCount === 1
            ? { pathname: "/quest/[id]", params: { id: lead.quest.id } }
            : {
                pathname: "/(tabs)/history",
                params: { scope: "mine", filter: "action_required" },
              },
        totalCount,
      };
    }

    return {
      title: "Pelamar Menunggu",
      message:
        giverCount === 1
          ? `${pendingApplicantCount} pelamar menunggu persetujuan Anda untuk "${lead.quest.title}"`
          : `${pendingApplicantCount} pelamar menunggu persetujuan Anda di ${giverCount} quest`,
      ctaLabel: "Tinjau",
      target:
        giverCount === 1
          ? { pathname: "/quest/[id]", params: { id: lead.quest.id } }
          : {
              pathname: "/(tabs)/history",
              params: { scope: "mine", filter: "action_required" },
            },
      totalCount,
    };
  }

  // Adventurer only
  const lead = adventurerItems[0];
  return {
    title: "Quest Aktif",
    message:
      adventurerCount === 1
        ? `Quest aktif: "${lead.quest.title}" — Segera selesaikan & unggah bukti`
        : `${adventurerCount} quest aktif menunggu penyelesaian & unggah bukti`,
    ctaLabel: "Lanjutkan",
    target:
      adventurerCount === 1
        ? { pathname: "/quest/[id]", params: { id: lead.quest.id } }
        : {
            pathname: "/(tabs)/history",
            params: { scope: "assigned", filter: "action_required" },
          },
    totalCount,
  };
}
