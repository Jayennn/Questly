import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  ScrollView,
} from "react-native";

import { Screen, StatusBlock, TabHeader } from "@/components/layout";
import { NotificationBell } from "@/components/notification-bell";
import { QuestTip } from "@/components/quest-tip";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
import {
  getQuestActionKind,
  sortByActionPriority,
  type ActionKind,
} from "@/lib/actionRequired";
import { describeError } from "@/lib/api";
import {
  CATEGORY_SHORT_LABELS,
  STATUS_LABELS,
  formatDate,
  formatRemaining,
  formatRupiah,
} from "@/lib/format";
import { switchTab } from "@/lib/navigation";
import { useQuestHistory, type QuestHistoryScope } from "@/lib/queries";
import type { Quest, QuestStatus } from "@/lib/types";

type StatusFilter = "all" | "action_required" | Tone;

/**
 * Both sides of the same history: quests published as Quest Giver (`mine`) and
 * quests worked on as Adventurer (`assigned`), with urgent "Perlu Tindakan"
 * items pinned to the top and equipped with direct quick actions.
 */
export default function HistoryScreen() {
  const params = useLocalSearchParams<{ scope?: string; filter?: string }>();
  const paramScope: QuestHistoryScope =
    params.scope === "assigned" ? "assigned" : "mine";
  const paramFilter: StatusFilter =
    params.filter === "action_required" ? "action_required" : "all";
  const paramKey = `${params.scope ?? ""}:${params.filter ?? ""}`;

  // Derive active tab/filter from URL params whenever a new deep link arrives,
  // while letting user taps override within the same param key without an effect.
  const [override, setOverride] = useState<{
    key: string;
    scope: QuestHistoryScope;
    filter: StatusFilter;
  } | null>(null);

  const scope = override?.key === paramKey ? override.scope : paramScope;
  const statusFilter =
    override?.key === paramKey ? override.filter : paramFilter;

  const setStatusFilter = (next: StatusFilter) =>
    setOverride({ key: paramKey, scope, filter: next });

  const {
    data,
    isPending,
    error,
    refetch,
    isRefetching,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useQuestHistory(scope);

  const quests = useMemo(
    () => data?.pages.flatMap((page) => page.results) ?? [],
    [data],
  );
  const sortedQuests = useMemo(
    () => sortByActionPriority(quests, scope),
    [quests, scope],
  );
  const actionRequiredCount = useMemo(
    () =>
      quests.filter((quest) => getQuestActionKind(quest, scope) !== null)
        .length,
    [quests, scope],
  );
  const filteredQuests = useMemo(() => {
    if (statusFilter === "all") {
      return sortedQuests;
    }
    if (statusFilter === "action_required") {
      return sortedQuests.filter(
        (quest) => getQuestActionKind(quest, scope) !== null,
      );
    }
    return sortedQuests.filter(
      (quest) => statusTone(quest.status) === statusFilter,
    );
  }, [scope, sortedQuests, statusFilter]);

  const total = data?.pages[0]?.count ?? 0;
  const copy = SCOPE_COPY[scope];

  const statusFilters: { value: StatusFilter; label: string }[] = [
    { value: "all", label: "Semua" },
    {
      value: "action_required",
      label:
        actionRequiredCount > 0
          ? `Perlu Tindakan (${actionRequiredCount})`
          : "Perlu Tindakan",
    },
    { value: "live", label: "Aktif" },
    { value: "paid", label: "Selesai" },
    { value: "ended", label: "Berakhir" },
  ];

  const handleScopeChange = (next: QuestHistoryScope) => {
    setOverride({ key: paramKey, scope: next, filter: "all" });
  };

  return (
    <Screen edges={["top"]} scroll={false}>
      <TabHeader
        title="Mission History"
        subtitle={
          total > 0
            ? `${total} quest ${scope === "mine" ? "dibuat" : "dikerjakan"}`
            : "Pantau seluruh riwayat quest kamu"
        }
        right={
          <>
            <NotificationBell />
            <Pressable
              className="flex-row items-center gap-1.5 rounded-2xl bg-primary px-3.5 py-2.5 active:opacity-85"
              onPress={() => router.push("/publish")}
              accessibilityRole="button"
              accessibilityLabel="Buat quest baru"
            >
              <Ionicons name="add" size={18} color={colors.background} />
              <Text size="sm" bold className="text-primary-foreground">
                Publish
              </Text>
            </Pressable>
          </>
        }
      />

      <VStack className="gap-3 px-5 pb-2">
        <SegmentedControl
          value={scope}
          onChange={handleScopeChange}
          accessibilityLabel="History scope"
          fullWidth
          options={SCOPES}
        />

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerClassName="gap-2"
          className="grow-0"
        >
          {statusFilters.map((item) => {
            const active = statusFilter === item.value;
            const isUrgentChip =
              item.value === "action_required" && actionRequiredCount > 0;
            return (
              <Pressable
                key={item.value}
                onPress={() => setStatusFilter(item.value)}
                className={
                  active
                    ? "flex-row items-center gap-1.5 rounded-full border border-primary bg-primary px-4 py-1.5 active:opacity-85"
                    : isUrgentChip
                      ? "flex-row items-center gap-1.5 rounded-full border border-primary/30 bg-accent px-4 py-1.5 active:opacity-75"
                      : "flex-row items-center gap-1.5 rounded-full border border-border bg-background px-4 py-1.5 active:opacity-75"
                }
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
              >
                {isUrgentChip ? (
                  <Box
                    className={`h-1.5 w-1.5 rounded-full ${
                      active ? "bg-primary-foreground" : "bg-primary"
                    }`}
                  />
                ) : null}
                <Text
                  size="xs"
                  bold
                  className={
                    active
                      ? "text-primary-foreground"
                      : isUrgentChip
                        ? "text-primary"
                        : "text-muted-foreground"
                  }
                >
                  {item.label}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </VStack>

      <FlatList
        className="flex-1"
        key={scope}
        data={filteredQuests}
        keyExtractor={(quest) => quest.id}
        contentContainerClassName={
          filteredQuests.length === 0
            ? LAYOUT.listContentEmpty
            : LAYOUT.listContent
        }
        showsVerticalScrollIndicator={false}
        renderItem={({ item }) => <QuestRow quest={item} scope={scope} />}
        ListEmptyComponent={
          isPending ? (
            <StatusBlock variant="loading" label="Memuat riwayat quest…" />
          ) : error ? (
            <StatusBlock
              variant="error"
              error={error}
              title="Could not load your history"
              onRetry={() => void refetch()}
            />
          ) : statusFilter !== "all" && quests.length > 0 ? (
            <StatusBlock
              variant="empty"
              icon={
                statusFilter === "action_required"
                  ? "checkmark-done-outline"
                  : "filter-outline"
              }
              title={
                statusFilter === "action_required"
                  ? "Tidak ada yang perlu tindakan"
                  : "Tidak ada quest di status ini"
              }
              body={
                statusFilter === "action_required"
                  ? "Semua tugas pada tab ini sudah beres untuk saat ini."
                  : "Coba pilih filter status lain untuk melihat seluruh riwayat quest kamu."
              }
              actionLabel="Tampilkan semua"
              onAction={() => setStatusFilter("all")}
            />
          ) : (
            <StatusBlock
              variant="empty"
              icon={scope === "mine" ? "create-outline" : "compass-outline"}
              title={copy.emptyTitle}
              body={copy.emptyBody}
              actionLabel={copy.emptyAction}
              onAction={() => {
                if (scope === "mine") {
                  router.push("/publish");
                } else {
                  switchTab(router, "/(tabs)/explore");
                }
              }}
            />
          )
        }
        ListFooterComponent={
          isFetchingNextPage ? (
            <ActivityIndicator color={colors.primary} className="mt-4" />
          ) : error && quests.length > 0 ? (
            <Text size="xs" className="mt-4 text-center text-destructive">
              {describeError(error)}
            </Text>
          ) : !hasNextPage && filteredQuests.length > 0 ? (
            <Text size="xs" className="mt-4 text-center text-muted-foreground">
              {copy.end}
            </Text>
          ) : undefined
        }
        onEndReachedThreshold={0.4}
        onEndReached={() => {
          if (hasNextPage && !isFetchingNextPage) {
            void fetchNextPage();
          }
        }}
        refreshControl={
          <RefreshControl
            refreshing={isRefetching}
            onRefresh={() => void refetch()}
            tintColor={colors.primary}
          />
        }
      />
    </Screen>
  );
}

const SCOPES = [
  { value: "mine", label: "Sebagai Quest Giver" },
  { value: "assigned", label: "Sebagai Adventurer" },
] as const;

const SCOPE_COPY: Record<
  QuestHistoryScope,
  { emptyTitle: string; emptyBody: string; emptyAction: string; end: string }
> = {
  mine: {
    emptyTitle: "No quests published",
    emptyBody:
      "Quest yang kamu buat akan muncul di sini beserta status dan riwayat pembayarannya.",
    emptyAction: "Buat Quest",
    end: "Semua quest yang pernah kamu buat sudah ditampilkan.",
  },
  assigned: {
    emptyTitle: "No quests worked on",
    emptyBody:
      "Quest yang lamaranmu diterima akan muncul di sini, dari proses pengerjaan hingga dibayar.",
    emptyAction: "Jelajahi Quest",
    end: "Semua quest yang pernah kamu kerjakan sudah ditampilkan.",
  },
};

function quickActionLabel(kind: ActionKind): string {
  switch (kind) {
    case "review_evidence":
      return "Tinjau Bukti";
    case "review_applicants":
      return "Tinjau Pelamar";
    case "upload_evidence":
      return "Unggah Bukti";
    case "start_quest":
      return "Lihat Detail";
  }
}

/** One quest: status, title, clean inline metadata, action bar when urgent, and reward. */
function QuestRow({ quest, scope }: { quest: Quest; scope: QuestHistoryScope }) {
  const toneKey = statusTone(quest.status);
  const tone = STATUS_TONE[toneKey];
  const actionKind = getQuestActionKind(quest, scope);
  const openQuest = () => router.push(`/quest/${quest.id}`);
  const applicants = quest.application_count ?? 0;
  const executor = scope === "mine" ? quest.assigned_applicant : null;
  const isActiveExecution =
    quest.status === "accepted" || quest.status === "in_progress";

  const details = (
    <Pressable
      onPress={openQuest}
      className="gap-3 active:opacity-85"
      accessibilityRole="button"
      accessibilityLabel={`${quest.title}, ${STATUS_LABELS[quest.status]}`}
    >
      {/* Top Row: Status Pill + Urgent Badge / Chevron */}
      <HStack className="items-center justify-between gap-2">
        <HStack className="items-center gap-2">
          <HStack
            className={`items-center gap-1.5 rounded-full px-3 py-1 ${tone.pill}`}
          >
            <Box className={`h-1.5 w-1.5 rounded-full ${tone.dot}`} />
            <Text size="xs" bold className={tone.text}>
              {STATUS_LABELS[quest.status]}
            </Text>
          </HStack>

          {actionKind ? (
            <Box className="rounded-full bg-primary px-2.5 py-1">
              <Text size="2xs" bold className="text-primary-foreground">
                Perlu Tindakan
              </Text>
            </Box>
          ) : null}
        </HStack>

        <Ionicons
          name="chevron-forward"
          size={16}
          color={actionKind ? colors.primary : colors.textTertiary}
        />
      </HStack>

      {/* Primary Anchor: Quest Title */}
      <Text
        size="lg"
        bold
        className="leading-snug tracking-tight text-foreground"
        numberOfLines={2}
      >
        {quest.title}
      </Text>

      {/* Clean Inline Metadata */}
      <HStack className="flex-wrap items-center gap-x-4 gap-y-1">
        <HStack className="items-center gap-1.5">
          <Ionicons
            name="pricetag-outline"
            size={13}
            color={colors.textSecondary}
          />
          <Text size="xs" className="font-medium text-muted-foreground">
            {CATEGORY_SHORT_LABELS[quest.category]}
          </Text>
        </HStack>

        <HStack className="items-center gap-1.5">
          <Ionicons
            name={
              actionKind === "upload_evidence" ||
              actionKind === "start_quest" ||
              (scope === "mine" && isActiveExecution)
                ? "time-outline"
                : "calendar-outline"
            }
            size={13}
            color={
              actionKind === "upload_evidence" ||
              actionKind === "start_quest" ||
              (scope === "mine" && isActiveExecution)
                ? colors.primary
                : colors.textSecondary
            }
          />
          <Text
            size="xs"
            bold={
              actionKind === "upload_evidence" ||
              actionKind === "start_quest" ||
              (scope === "mine" && isActiveExecution)
            }
            className={
              actionKind === "upload_evidence" ||
              actionKind === "start_quest" ||
              (scope === "mine" && isActiveExecution)
                ? "text-primary"
                : "text-muted-foreground"
            }
          >
            {actionKind === "upload_evidence" ||
            actionKind === "start_quest" ||
            (scope === "mine" && isActiveExecution)
              ? `Sisa ${formatRemaining(quest.expires_at)}`
              : formatDate(quest.created_at)}
          </Text>
        </HStack>
      </HStack>

      {/* Assigned Executor Strip for Quest Giver */}
      {executor && isActiveExecution ? (
        <HStack className="items-center justify-between gap-2.5 rounded-2xl border border-primary/20 bg-accent/50 px-3 py-2">
          <HStack className="min-w-0 flex-1 items-center gap-2.5">
            {executor.photo_url ? (
              <StyledImage
                source={{ uri: executor.photo_url }}
                className="h-7 w-7 rounded-full bg-secondary"
                contentFit="cover"
              />
            ) : (
              <Box className="h-7 w-7 items-center justify-center rounded-full bg-background">
                <Text size="xs" bold className="text-primary">
                  {executor.username.slice(0, 1).toUpperCase()}
                </Text>
              </Box>
            )}
            <VStack className="min-w-0 flex-1">
              <HStack className="items-center gap-1">
                <Text
                  size="xs"
                  bold
                  className="text-foreground"
                  numberOfLines={1}
                >
                  Pelaksana: @{executor.username}
                </Text>
                {executor.is_verified ? (
                  <Ionicons
                    name="shield-checkmark"
                    size={12}
                    color={colors.success}
                  />
                ) : null}
              </HStack>
              <Text size="2xs" className="text-muted-foreground">
                Trust {Math.round(Number(executor.trust_score))} · Escrow tertahan
              </Text>
            </VStack>
          </HStack>
          <Text size="2xs" bold className="text-primary">
            Pantau →
          </Text>
        </HStack>
      ) : null}

      {/* Role-specific Action Context & Quick CTA */}
      {actionKind ? (
        <HStack className="items-center justify-between gap-3 rounded-2xl border border-primary/20 bg-background px-3.5 py-2.5">
          <HStack className="min-w-0 flex-1 items-center gap-2.5">
            <Box className="h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent">
              <Ionicons
                name={
                  actionKind === "review_applicants"
                    ? "people-outline"
                    : actionKind === "review_evidence"
                      ? "checkmark-circle-outline"
                      : "cloud-upload-outline"
                }
                size={16}
                color={colors.primary}
              />
            </Box>
            <Text
              size="xs"
              bold
              className="min-w-0 flex-1 text-foreground"
              numberOfLines={2}
            >
              {actionKind === "review_applicants"
                ? applicants === 1
                  ? "1 pelamar menunggu persetujuan Anda"
                  : `${applicants} pelamar menunggu persetujuan Anda`
                : actionKind === "review_evidence"
                  ? "Bukti kerja siap diverifikasi"
                  : actionKind === "upload_evidence"
                    ? "Segera selesaikan & unggah bukti kerja"
                    : "Lamaran diterima — siap dimulai"}
            </Text>
          </HStack>

          <Pressable
            onPress={openQuest}
            className="shrink-0 rounded-full bg-primary px-3.5 py-1.5 active:opacity-85"
            accessibilityRole="button"
            accessibilityLabel={quickActionLabel(actionKind)}
          >
            <Text size="xs" bold className="text-primary-foreground">
              {quickActionLabel(actionKind)}
            </Text>
          </Pressable>
        </HStack>
      ) : null}

      {/* Footer: Context + Prominent Reward */}
      <HStack className="items-center justify-between gap-3 border-t border-border pt-3">
        <Text
          size="xs"
          className="min-w-0 flex-1 text-muted-foreground"
          numberOfLines={1}
        >
          {scope === "assigned"
            ? `Quest Giver: @${quest.quest_giver.username}`
            : quest.application_count !== null
              ? `${quest.application_count} pelamar`
              : "Quest yang kamu buat"}
        </Text>

        <Text
          size="md"
          bold
          className={
            toneKey === "ended"
              ? "shrink-0 tracking-tight text-muted-foreground line-through"
              : toneKey === "paid"
                ? "shrink-0 tracking-tight text-success"
                : "shrink-0 tracking-tight text-primary"
          }
        >
          {formatRupiah(quest.payment_amount)}
        </Text>
      </HStack>
    </Pressable>
  );

  return (
    <VStack
      className={`gap-3 rounded-3xl border p-4 ${
        actionKind
          ? "border-primary/30 bg-accent/35"
          : "border-border bg-card"
      }`}
    >
      {details}
      <QuestTip quest={quest} />
    </VStack>
  );
}

type Tone = "paid" | "ended" | "live";

function statusTone(status: QuestStatus): Tone {
  if (status === "paid" || status === "completed") {
    return "paid";
  }
  if (status === "cancelled" || status === "expired") {
    return "ended";
  }
  return "live";
}

const STATUS_TONE: Record<Tone, { pill: string; dot: string; text: string }> = {
  paid: { pill: "bg-success/15", dot: "bg-success", text: "text-success" },
  ended: {
    pill: "bg-muted",
    dot: "bg-muted-foreground",
    text: "text-muted-foreground",
  },
  live: { pill: "bg-accent", dot: "bg-primary", text: "text-primary" },
};
