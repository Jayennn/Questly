import { SubmitError } from "@/components/feedback";
import { StatusBlock } from "@/components/layout";
import { QuestMiniMap } from "@/components/map/quest-mini-map";
import { QuestApplicantsSection } from "@/components/quest-applicants";
import { QuestCancellationSection } from "@/components/quest-cancellation";
import { QuestEvidenceSection } from "@/components/quest-evidence";
import { QuestExecutorCard } from "@/components/quest-executor-card";
import { QuestRatingSection } from "@/components/quest-rating";
import { QuestReportSection } from "@/components/quest-report";
import { QuestTip } from "@/components/quest-tip";
import { AppBottomSheet } from "@/components/ui/app-bottom-sheet";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { chatAssignment } from "@/lib/chat";
import { canStartWork, footerAction } from "@/lib/completion";
import {
  payoutFooterLabel,
  shouldShowApplicationMeta,
} from "@/lib/executorTracker";
import {
  CATEGORY_LABELS,
  formatLocation,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { questMapTarget } from "@/lib/map";
import {
  useApplyToQuest,
  useQuest,
  useReleaseSuspendedAssignee,
  useStartWork,
} from "@/lib/queries";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, ScrollView } from "react-native";

export interface QuestDetailSheetProps {
  /** The quest to show. The sheet renders its empty state while this is unset. */
  questId: string | undefined;
  /** Called when the user drags the sheet down, taps the scrim, or presses close. */
  onClose: () => void;
}

/**
 * One quest, presented in the app's unified near-full-screen `AppBottomSheet`.
 *
 * Rendered inline inside the `transparentModal` route (`quest/[id].tsx`) so
 * there is a single translucent brand-blue scrim, smooth spring entrance and
 * drag-down dismissal, keyboard avoidance for inline forms (report / rating),
 * and no Android Material3 dark surface or 50% height clamping.
 */
export function QuestDetailSheet({ questId, onClose }: QuestDetailSheetProps) {
  const { data: quest, isPending, error, refetch } = useQuest(questId);
  const apply = useApplyToQuest();
  const start = useStartWork(questId);
  const releaseSuspended = useReleaseSuspendedAssignee(questId);
  const [confirmingRelease, setConfirmingRelease] = useState(false);
  const assignment = quest && chatAssignment(quest);
  const action = quest ? footerAction(quest) : null;
  const isSuspendedGiverView =
    quest?.my_role === "quest_giver" && Boolean(quest.is_participant_suspended);
  const canReleaseSuspended =
    isSuspendedGiverView && Boolean(quest?.can_release_suspended_assignee);
  // E-31 and E-22 share one footer control: only one of them can apply to the
  // quest as it stands, so the button asks the decision, not the status.
  const canStart = quest ? canStartWork(quest) : false;
  const footerPending = canStart ? start.isPending : apply.isPending;
  const footerError = canStart ? start.error : apply.error;

  const runFooterAction = () => {
    if (!quest) {
      return;
    }
    if (canStart) {
      start.mutate();
      return;
    }
    if (action?.disabled === false) {
      apply.mutate({ id: quest.id });
    }
  };

  const footer = quest ? (
    <VStack className="gap-3">
      <HStack className="items-center justify-between gap-3">
        <VStack className="gap-0.5">
          <Text size="xs" className="text-muted-foreground">
            {payoutFooterLabel(quest.status)}
          </Text>
          <Text
            size="2xl"
            bold
            className="tracking-tight text-primary"
          >
            {formatRupiah(quest.payment_amount)}
          </Text>
        </VStack>
        {assignment ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Chat"
            onPress={() => router.replace({
              pathname: "/quest/[id]/chat",
              params: { id: quest.id, assignment },
            })}
            className="flex-row items-center gap-2 rounded-full bg-accent px-5 py-3 active:opacity-75"
          >
            <Ionicons name="chatbubble-ellipses-outline" color={colors.primary} size={19} />
            <Text bold className="text-primary">Chat</Text>
          </Pressable>
        ) : null}
      </HStack>

      {isSuspendedGiverView ? (
        canReleaseSuspended ? (
          confirmingRelease ? (
            <VStack className="gap-2.5 rounded-2xl border border-primary/25 bg-accent p-3.5">
              <Text size="xs" bold className="text-foreground">
                Lepas Pelaksana & Cari Pengganti?
              </Text>
              <Text size="xs" className="leading-snug text-muted-foreground">
                Dana escrow {formatRupiah(quest.payment_amount)} tetap aktif
                dan aman. Quest akan dibuka kembali ke status terbuka agar
                pelamar baru dapat segera mendaftar.
              </Text>
              <HStack className="gap-2">
                <Box className="flex-1">
                  <Button
                    text="Batal"
                    variant="outline"
                    disabled={releaseSuspended.isPending}
                    onPress={() => {
                      setConfirmingRelease(false);
                      releaseSuspended.reset();
                    }}
                  />
                </Box>
                <Box className="flex-1">
                  <Button
                    text={
                      releaseSuspended.isPending ? undefined : "Ya, Buka Ulang"
                    }
                    disabled={releaseSuspended.isPending}
                    onPress={() =>
                      releaseSuspended.mutate(undefined, {
                        onSuccess: () => setConfirmingRelease(false),
                      })
                    }
                    icon={
                      releaseSuspended.isPending ? (
                        <ActivityIndicator color={colors.background} />
                      ) : undefined
                    }
                  />
                </Box>
              </HStack>
              {releaseSuspended.error ? (
                <SubmitError message={describeError(releaseSuspended.error)} />
              ) : null}
            </VStack>
          ) : (
            <Button
              text="Lepas Pelaksana & Cari Pengganti"
              disabled={releaseSuspended.isPending}
              onPress={() => setConfirmingRelease(true)}
              accessibilityRole="button"
              accessibilityLabel="Lepas pelaksana yang ditangguhkan dan cari pengganti"
            />
          )
        ) : (
          <Button
            variant="secondary"
            disabled
            text="Menunggu Keputusan Moderator"
            onPress={() => undefined}
            accessibilityRole="button"
            accessibilityLabel="Menunggu keputusan moderator"
          />
        )
      ) : (
        <Button
          variant={action?.disabled ? "secondary" : "primary"}
          disabled={action?.disabled !== false || footerPending}
          onPress={runFooterAction}
          accessibilityRole="button"
          accessibilityLabel={action?.label}
          icon={
            footerPending ? (
              <ActivityIndicator color={colors.background} />
            ) : undefined
          }
        >
          {footerPending ? null : (
            <Text
              size="sm"
              className={
                action?.disabled
                  ? "font-semibold text-secondary-foreground"
                  : "font-semibold text-primary-foreground"
              }
              numberOfLines={1}
            >
              {action?.label}
            </Text>
          )}
        </Button>
      )}

      {footerError ? (
        <SubmitError message={describeError(footerError)} />
      ) : null}
    </VStack>
  ) : undefined;

  return (
    <AppBottomSheet
      visible
      presentation="inline"
      heightRatio={0.9}
      title="Quest Details"
      subtitle={quest ? CATEGORY_LABELS[quest.category] : undefined}
      closeLabel="Close quest details"
      onClose={onClose}
      footer={footer}
    >
      <VStack className="flex-1 px-5">
        {isPending ? (
          <StatusBlock variant="loading" label="Memuat quest…" />
        ) : null}

        {error && !quest ? (
          <StatusBlock
            variant="error"
            error={error}
            title="Could not load this quest"
            onRetry={() => void refetch()}
          />
        ) : null}

        {!isPending && !error && !quest ? (
          <StatusBlock
            variant="empty"
            icon="help-circle-outline"
            title="Quest not found"
            body="Quest ini tidak dapat ditemukan."
          />
        ) : null}

        {quest ? (
          <ScrollView
            className="flex-1"
            contentContainerClassName="gap-4 py-4"
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
          >
              <VStack className="gap-1">
                <Text size="lg" className="font-medium leading-snug text-foreground">
                  {quest.title}
                </Text>
                {quest.my_role !== "quest_giver" ? (
                  <Pressable
                    onPress={() =>
                      router.replace({
                        pathname: "/users/[id]",
                        params: { id: quest.quest_giver.id },
                      })
                    }
                    className="self-start active:opacity-70"
                    accessibilityRole="button"
                    accessibilityLabel={`Lihat profil ${quest.quest_giver.username}`}
                  >
                    <HStack className="items-center gap-1">
                      <Text className="text-[13px] font-medium leading-snug text-primary">
                        Dibuat oleh @{quest.quest_giver.username}
                      </Text>
                      <Ionicons
                        name="chevron-forward"
                        size={13}
                        color={colors.primary}
                      />
                    </HStack>
                  </Pressable>
                ) : (
                  <Text className="text-[13px] leading-snug text-tertiary-foreground">
                    Dibuat oleh @{quest.quest_giver.username}
                  </Text>
                )}
              </VStack>

              {/*
                No photo frame: quests carry no media field, and a placeholder
                image reads as a broken photo rather than as an absent feature.
              */}
              {quest.description.trim().length > 0 ? (
                <VStack className="gap-1.5">
                  <Text size="sm" className="font-medium text-foreground">
                    Description
                  </Text>
                  <Text size="sm" className="leading-relaxed text-tertiary-foreground">
                    {quest.description}
                  </Text>
                </VStack>
              ) : null}

              <VStack className="gap-3">
                <VStack className="gap-1 rounded-2xl border border-border bg-muted/50 p-3">
                  <Text
                    size="xs"
                    className="font-medium leading-tight text-tertiary-foreground"
                  >
                    Time
                  </Text>
                  <Text size="sm" className="font-medium text-foreground">
                    {formatSchedule(quest.start_by)}
                  </Text>
                </VStack>

                {/*
                  `Applicants` and `Apply By` are only shown while the quest is
                  still `open` with no selected executor.
                */}
                {shouldShowApplicationMeta(quest) &&
                quest.application_count !== null ? (
                  <VStack className="gap-1 rounded-2xl border border-border bg-muted/50 p-3">
                    <Text
                      size="xs"
                      className="font-medium leading-tight text-tertiary-foreground"
                    >
                      Applicants
                    </Text>
                    <Text size="sm" className="font-medium text-foreground">
                      {quest.application_count}
                    </Text>
                  </VStack>
                ) : null}

                {shouldShowApplicationMeta(quest) ? (
                  <VStack className="gap-1 rounded-2xl border border-border bg-muted/50 p-3">
                    <Text
                      size="xs"
                      className="font-medium leading-tight text-tertiary-foreground"
                    >
                      Apply By
                    </Text>
                    <Text size="sm" className="font-medium text-foreground">
                      {formatSchedule(quest.expires_at)}
                    </Text>
                  </VStack>
                ) : null}
              </VStack>

              {/*
                E-27 / E-28 / E-29. The Quest Giver's applicant list and the
                approve / reject decisions, while the quest is still waiting on
                one. Renders nothing for anyone else, or once the quest has
                moved past `open`/`applied`.
              */}
              <QuestApplicantsSection quest={quest} />

              {/*
                Assigned executor card + 4-stage mission progress tracker for the
                Quest Giver once an Adventurer has been accepted.
              */}
              <QuestExecutorCard quest={quest} />

              <VStack className="gap-2">
                <Text size="sm" className="font-medium text-foreground">
                  Location
                </Text>

                {/*
                  The preview is read-only; the full-screen route view is where
                  panning and the route line live. Rendered only when the payload
                  carries a drawable point, which is the same condition the map
                  itself checks.
                */}
                {questMapTarget(quest) ? (
                  <QuestMiniMap
                    quest={quest}
                    onOpen={() => {
                      // Replace, not push. On Android this sheet is a
                      // Material3 dialog window, and a pushed screen mounts
                      // in the Activity underneath it: the map opened behind
                      // the sheet and closing the sheet popped it away. A
                      // replacement unmounts the dialog before the route
                      // screen mounts, so the map is the screen the user is
                      // actually looking at on every platform.
                      router.replace(`/quest/${quest.id}/route`);
                    }}
                  />
                ) : null}

                <HStack className="items-center gap-3 rounded-2xl border border-border bg-muted/50 p-3">
                  <Ionicons name="location" size={20} color={colors.primary} />
                  <Text size="sm" className="flex-1 text-foreground">
                    {formatLocation(quest.location)}
                  </Text>
                </HStack>
              </VStack>

              {/*
                Proof of work, for the two people it is between (E-34/E-35).
                Rendered only once the work has begun: before that there is
                nothing to show and nothing to prove, and the section would be an
                empty box on every open quest.
              */}
              {quest.status === "in_progress" ||
              quest.status === "completed" ||
              quest.status === "paid" ? (
                <QuestEvidenceSection quest={quest} />
              ) : null}

              <QuestTip key={quest.id} quest={quest} />

              {/*
                One-way performance rating (E-37/E-38): Quest Giver rates the
                Adventurer's work on a paid quest; the Adventurer sees the
                rating they received.
              */}
              <QuestRatingSection quest={quest} />

              {/*
                Quest report (E-41): Adventurers and non-owner viewers can
                report suspicious or inaccurate quest data directly to Admin
                moderation.
              */}
              <QuestReportSection quest={quest} />

              {/*
                Cancellation controls: Quest Giver can cancel before acceptance
                (E-25, refunds escrow); accepted Adventurer can withdraw (E-30).
              */}
              <QuestCancellationSection quest={quest} />
          </ScrollView>
        ) : null}
      </VStack>
    </AppBottomSheet>
  );
}
