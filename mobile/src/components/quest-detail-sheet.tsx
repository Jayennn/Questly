import { QuestMiniMap } from "@/components/map/quest-mini-map";
import { QuestEvidenceSection } from "@/components/quest-evidence";
import { QuestRatingSection } from "@/components/quest-rating";
import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { canStartWork, footerAction } from "@/lib/completion";
import { formatLocation, formatRupiah, formatSchedule } from "@/lib/format";
import { questMapTarget } from "@/lib/map";
import { useApplyToQuest, useQuest, useStartWork } from "@/lib/queries";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import {
  default as BottomSheet,
  BottomSheetScrollView,
} from "@expo/ui/community/bottom-sheet";
import { ActivityIndicator, Platform } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

export interface QuestDetailSheetProps {
  /** The quest to show. The sheet renders its empty state while this is unset. */
  questId: string | undefined;
  /** Called when the user drags the sheet down, taps the scrim, or presses close. */
  onClose: () => void;
}

/**
 * The heights the sheet can rest at.
 *
 * iOS and web honour the percentage: one detent at the height the design draws,
 * because a second, shorter one would only ever show the header — the tiles and
 * the price are the reason the sheet is open.
 *
 * Android cannot. `@expo/ui` maps this component onto Material3's
 * `ModalBottomSheet`, which has exactly two states — partially expanded (~50%)
 * and expanded (full) — and ignores the numbers. Worse, its wrapper sets
 * `skipPartiallyExpanded` whenever the list has a single entry, so one snap
 * point opens the sheet *full-screen* and hides the map it is supposed to sit
 * over. Listing two entries is what switches that off; the fractions are read
 * only as "first state" and "last state".
 */
const SNAP_POINTS = Platform.OS === "android" ? ["50%", "100%"] : ["83%"];

/**
 * One quest, as a drawer over whatever opened it.
 *
 * A native bottom sheet rather than a pushed screen: the design presents the
 * quest over the map, and the drawer keeps the map (or the board) visible behind
 * it instead of replacing the context the user was reading.
 *
 * Nothing here decides what the viewer may see. The payload already hides the
 * applicant count from everyone but the Quest Giver and coarsens the location
 * for anyone not on the quest, so the sheet renders what it was given and no
 * field is recomputed from a friendlier-looking default.
 */
export function QuestDetailSheet({ questId, onClose }: QuestDetailSheetProps) {
  const { data: quest, isPending, error, refetch } = useQuest(questId);
  const apply = useApplyToQuest();
  const start = useStartWork(questId);
  const insets = useSafeAreaInsets();
  const action = quest ? footerAction(quest) : null;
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

  return (
    <BottomSheet
      index={0}
      snapPoints={SNAP_POINTS}
      enablePanDownToClose
      onClose={onClose}
    >
      {/*
        The native sheet draws its own drag handle and corner radius, so the
        surface colour lives on this view; `backgroundStyle` is a native-only
        colour string and cannot take a className.
      */}
      <VStack className="flex-1 gap-4 bg-card px-6">
        <HStack className="items-center justify-between">
          <Heading size="lg" className="text-foreground">
            Quest Details
          </Heading>
          <Pressable
            className="h-8 w-8 items-center justify-center rounded-full bg-primary"
            onPress={onClose}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="Close quest details"
          >
            <Ionicons
              name="close-circle-outline"
              size={16}
              color={colors.background}
            />
          </Pressable>
        </HStack>

        {isPending ? (
          <VStack className="flex-1 items-center justify-center gap-2.5 p-6">
            <ActivityIndicator color={colors.primary} />
            <Text size="sm" className="text-tertiary-foreground">
              Loading quest…
            </Text>
          </VStack>
        ) : null}

        {error && !quest ? (
          <VStack className="flex-1 items-center justify-center gap-2.5 p-6">
            <Ionicons
              name="cloud-offline-outline"
              size={24}
              color={colors.textTertiary}
            />
            <Text size="sm" className="text-destructive">
              {describeError(error)}
            </Text>
            <Pressable
              className="rounded-full bg-secondary px-4 py-2.5"
              onPress={() => void refetch()}
              accessibilityRole="button"
            >
              <Text size="sm" bold className="text-primary">
                Try again
              </Text>
            </Pressable>
          </VStack>
        ) : null}

        {!isPending && !error && !quest ? (
          <VStack className="flex-1 items-center justify-center gap-2.5 p-6">
            <Ionicons
              name="help-circle-outline"
              size={24}
              color={colors.textTertiary}
            />
            <Text size="sm" className="text-destructive">
              This quest could not be found.
            </Text>
          </VStack>
        ) : null}

        {quest ? (
          <>
            <BottomSheetScrollView
              className="flex-1"
              contentContainerClassName="gap-4 pb-2"
              showsVerticalScrollIndicator={false}
            >
              <VStack className="gap-1">
                <Text size="lg" className="font-medium leading-snug text-foreground">
                  {quest.title}
                </Text>
                <Text className="text-[13px] leading-snug text-tertiary-foreground">
                  Requested by {quest.quest_giver.username}
                </Text>
              </VStack>

              {/*
                No photo frame: quests carry no media field, and a placeholder
                image reads as a broken photo rather than as an absent feature.
              */}
              <VStack className="gap-1.5">
                <Text size="sm" className="font-medium text-foreground">
                  Description
                </Text>
                <Text size="sm" className="leading-relaxed text-tertiary-foreground">
                  {quest.description}
                </Text>
              </VStack>

              <HStack className="gap-3">
                <VStack className="flex-1 gap-1 rounded-xl bg-secondary p-3">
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
                  The count is owner-only: to an applicant it would tell them how
                  many rivals they have. The row keeps one tile in that case
                  rather than inventing a number.
                */}
                {quest.application_count !== null ? (
                  <VStack className="flex-1 gap-1 rounded-xl bg-secondary p-3">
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
              </HStack>

              <VStack className="gap-1 rounded-xl bg-secondary p-3">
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

                <HStack className="items-center gap-3 rounded-xl bg-secondary p-3">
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

              {/*
                The loop closes here (E-37/E-38): on a paid quest each
                participant rates the other, once, inside the window. The
                component renders nothing for a quest that is not paid or for a
                viewer who is neither of the two people.
              */}
              <QuestRatingSection quest={quest} />
            </BottomSheetScrollView>

            <VStack
              className="gap-3 pt-1"
              // The home indicator sits over this edge on a device, so the
              // button clears it; on a platform that reports no inset the
              // floor keeps the pill off the screen edge rather than flush.
              style={{ paddingBottom: Math.max(insets.bottom, 16) }}
            >
              <Text size="xl" className="font-medium text-foreground">
                {formatRupiah(quest.payment_amount)}
              </Text>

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
                        ? "font-medium text-secondary-foreground"
                        : "font-medium text-primary-foreground"
                    }
                    numberOfLines={1}
                  >
                    {action?.label}
                  </Text>
                )}
              </Button>

              {footerError ? (
                <Text size="sm" className="text-destructive">
                  {describeError(footerError)}
                </Text>
              ) : null}
            </VStack>
          </>
        ) : null}
      </VStack>
    </BottomSheet>
  );
}
