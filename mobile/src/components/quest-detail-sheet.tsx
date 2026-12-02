import { QuestMiniMap } from "@/components/map/quest-mini-map";
import { QuestEvidenceSection } from "@/components/quest-evidence";
import { QuestRatingSection } from "@/components/quest-rating";
import { Fonts, colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { footerAction } from "@/lib/completion";
import { formatLocation, formatRupiah, formatSchedule } from "@/lib/format";
import { questMapTarget } from "@/lib/map";
import { useApplyToQuest, useQuest } from "@/lib/queries";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import {
  default as BottomSheet,
  BottomSheetScrollView,
} from "@expo/ui/community/bottom-sheet";
import {
  ActivityIndicator,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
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
  const { data: quest, isPending, error } = useQuest(questId);
  const apply = useApplyToQuest();
  const insets = useSafeAreaInsets();
  const action = quest ? footerAction(quest) : null;

  return (
    <BottomSheet
      index={0}
      snapPoints={SNAP_POINTS}
      enablePanDownToClose
      onClose={onClose}
      backgroundStyle={styles.sheetBackground}
    >
      <View style={styles.sheet}>
        <View style={styles.header}>
          <Text style={styles.headerTitle}>Quest Details</Text>
          <Pressable
            style={styles.closeButton}
            onPress={onClose}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel="Close quest details"
          >
            <Ionicons name="close-circle-outline" size={16} color="#ffffff" />
          </Pressable>
        </View>

        {isPending ? (
          <ActivityIndicator color={colors.primary} style={styles.spinner} />
        ) : null}

        {error ? <Text style={styles.error}>{describeError(error)}</Text> : null}

        {quest ? (
          <>
            <BottomSheetScrollView
              style={styles.body}
              contentContainerStyle={styles.bodyContent}
              showsVerticalScrollIndicator={false}
            >
              <View style={styles.titleBlock}>
                <Text style={styles.title}>{quest.title}</Text>
                <Text style={styles.requester}>
                  Requested by {quest.quest_giver.username}
                </Text>
              </View>

              {/*
                Quests carry no photograph yet — the API has no media field — so
                the frame reserves the space instead of showing an image that is
                not the quest's.
              */}
              <View style={styles.media}>
                <Ionicons
                  name="image-outline"
                  size={28}
                  color={colors.textSecondary}
                />
              </View>

              <View style={styles.descriptionBlock}>
                <Text style={styles.sectionLabel}>Description</Text>
                <Text style={styles.description}>{quest.description}</Text>
              </View>

              <View style={styles.tileRow}>
                <View style={[styles.tile, styles.tileHalf]}>
                  <Text style={styles.tileLabel}>Time</Text>
                  <Text style={styles.tileValue}>
                    {formatSchedule(quest.start_by)}
                  </Text>
                </View>

                {/*
                  The count is owner-only: to an applicant it would tell them how
                  many rivals they have. The row keeps one tile in that case
                  rather than inventing a number.
                */}
                {quest.application_count !== null ? (
                  <View style={[styles.tile, styles.tileHalf]}>
                    <Text style={styles.tileLabel}>Applicants</Text>
                    <Text style={styles.tileValue}>
                      {quest.application_count}
                    </Text>
                  </View>
                ) : null}
              </View>

              <View style={styles.tile}>
                <Text style={styles.tileLabel}>Apply By</Text>
                <Text style={styles.tileValue}>
                  {formatSchedule(quest.expires_at)}
                </Text>
              </View>

              <View style={styles.locationBlock}>
                <Text style={styles.sectionLabel}>Location</Text>

                {/*
                  The preview is read-only; the full-screen route view is where
                  panning and the route line live. Rendered only when the payload
                  carries a drawable point, which is the same condition the map
                  itself checks.
                */}
                {questMapTarget(quest) ? (
                  <QuestMiniMap
                    quest={quest}
                    onOpen={() => router.push(`/quest/${quest.id}/route`)}
                  />
                ) : null}

                <View style={styles.locationTile}>
                  <Ionicons name="location" size={20} color={colors.primary} />
                  <Text style={styles.locationText}>
                    {formatLocation(quest.location)}
                  </Text>
                </View>
              </View>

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

            <View
              style={[
                styles.footer,
                // The home indicator sits over this edge on a device, so the
                // button clears it; on a platform that reports no inset the
                // floor keeps the pill off the screen edge rather than flush.
                { paddingBottom: Math.max(insets.bottom, 16) },
              ]}
            >
              <Text style={styles.price}>
                {formatRupiah(quest.payment_amount)}
              </Text>

              <Pressable
                style={[
                  styles.applyButton,
                  action?.disabled && styles.applyButtonDisabled,
                ]}
                disabled={action?.disabled !== false || apply.isPending}
                onPress={() => apply.mutate({ id: quest.id })}
                accessibilityRole="button"
                accessibilityLabel={action?.label}
              >
                {apply.isPending ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text
                    style={[
                      styles.applyLabel,
                      action?.disabled && styles.applyLabelDisabled,
                    ]}
                  >
                    {action?.label}
                  </Text>
                )}
              </Pressable>

              {apply.error ? (
                <Text style={styles.error}>{describeError(apply.error)}</Text>
              ) : null}
            </View>
          </>
        ) : null}
      </View>
    </BottomSheet>
  );
}

const styles = StyleSheet.create({
  // The native sheet draws its own drag handle and corner radius, so the
  // background is only told to be the surface colour.
  sheetBackground: {
    backgroundColor: "#ffffff",
  },
  sheet: {
    flex: 1,
    paddingHorizontal: 24,
    gap: 16,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  headerTitle: {
    fontSize: 20,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  closeButton: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  spinner: {
    marginTop: 8,
  },
  body: {
    flex: 1,
  },
  bodyContent: {
    gap: 16,
    paddingBottom: 8,
  },
  titleBlock: {
    gap: 4,
  },
  title: {
    fontSize: 18,
    fontWeight: "500",
    lineHeight: 23,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  requester: {
    fontSize: 13,
    lineHeight: 18,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  media: {
    height: 136,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: "center",
    justifyContent: "center",
  },
  descriptionBlock: {
    gap: 6,
  },
  sectionLabel: {
    fontSize: 14,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  description: {
    fontSize: 14,
    lineHeight: 21,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  tileRow: {
    flexDirection: "row",
    gap: 12,
  },
  tile: {
    backgroundColor: colors.surface,
    borderRadius: 12,
    padding: 12,
    gap: 4,
  },
  tileHalf: {
    flex: 1,
  },
  tileLabel: {
    fontSize: 12,
    fontWeight: "500",
    lineHeight: 14,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  tileValue: {
    fontSize: 14,
    fontWeight: "500",
    lineHeight: 20,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  locationBlock: {
    gap: 8,
  },
  locationTile: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    backgroundColor: colors.surface,
    borderRadius: 12,
    padding: 12,
  },
  locationText: {
    flex: 1,
    fontSize: 14,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  footer: {
    gap: 12,
    paddingTop: 4,
  },
  price: {
    fontSize: 20,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  applyButton: {
    height: 46,
    borderRadius: 999,
    backgroundColor: colors.primary,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 24,
  },
  applyButtonDisabled: {
    backgroundColor: "#e0e1e6",
  },
  applyLabel: {
    fontSize: 14,
    fontWeight: "500",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  applyLabelDisabled: {
    color: colors.textSecondary,
  },
  error: {
    fontSize: 13,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
});
