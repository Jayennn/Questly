import { Fonts, colors } from "@/constants/theme";
import { CATEGORY_LABELS, formatRupiah } from "@/lib/format";
import {
  canSeeExactLocation,
  computeMapRegion,
  formatDistance,
  questMapTarget,
  type LatLng,
  type MapRegion,
  type QuestMapTarget,
} from "@/lib/map";
import type { Quest } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";

import { QuestMap } from "./quest-map";
import type { MapCircle, MapMarker } from "./types";

export interface QuestDiscoveryMapProps {
  quests: Quest[];
  /** The caller's own fix, or `null` when there is none. */
  userLocation: LatLng | null;
  /** The Guild radius, drawn as a ring so "nearby" is visible. */
  radiusKm: number;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onOpen: (quest: Quest) => void;
  /** Ask for a fix again, and re-request permission if it was refused. */
  onRecenter: () => void;
  locating?: boolean;
  /** Why the last attempt produced no fix, if it produced none. */
  locationNotice?: string | null;
  /** Hide the notice until the next attempt. */
  onDismissNotice?: () => void;
  /**
   * Fixed height, or omitted to fill the flex parent. The Explore screen omits
   * it: a fixed 420px map overflows a small phone once the header and chips are
   * drawn above it.
   */
  height?: number;
  /** What the empty overlay says, so a filter miss is not called "this area". */
  emptyMessage?: string;
}

/**
 * The Guild, as pins on a map.
 *
 * What each pin shows is decided by the payload, not by this component: a quest
 * the caller published (or is running) carries `precision: "precise"` and gets a
 * solid pin at the door; every other quest carries a fuzzy centre and a stated
 * radius, so it gets a hollow pin plus the 150 m ring the backend promises. The
 * map never has the true coordinate to leak — the server already rounded it.
 *
 * The preview card is drawn over the map rather than in a second screen: tapping
 * a pin is a way of reading the board, and pushing a route for it would lose the
 * pins behind it.
 */
export function QuestDiscoveryMap({
  quests,
  userLocation,
  radiusKm,
  selectedId,
  onSelect,
  onOpen,
  onRecenter,
  locating = false,
  locationNotice = null,
  onDismissNotice,
  height,
  emptyMessage = "No quests with map coordinates in this area.",
}: QuestDiscoveryMapProps) {
  const targets = useMemo(
    () =>
      quests
        .map((quest) => ({ quest, target: questMapTarget(quest) }))
        .filter(
          (
            entry,
          ): entry is { quest: Quest; target: QuestMapTarget } =>
            entry.target !== null,
        ),
    [quests],
  );

  const markers = useMemo<MapMarker[]>(
    () =>
      targets.map(({ quest, target }) => ({
        id: quest.id,
        point: target.mode === "exact" ? target.point : target.center,
        label: formatRupiah(quest.payment_amount),
        selected: quest.id === selectedId,
        approximate: target.mode === "area",
      })),
    [targets, selectedId],
  );

  const circles = useMemo<MapCircle[]>(() => {
    const areas: MapCircle[] = targets.flatMap(({ quest, target }) =>
      target.mode === "area"
        ? [
            {
              id: `area-${quest.id}`,
              center: target.center,
              radiusM: target.radiusM,
            },
          ]
        : [],
    );

    // The search radius belongs on the map: without it "within 2 km" is a claim
    // the picture does not support.
    if (userLocation) {
      areas.push({
        id: "guild-radius",
        center: userLocation,
        radiusM: radiusKm * 1000,
        color: "#8e8e93",
      });
    }
    return areas;
  }, [targets, userLocation, radiusKm]);

  const region = useMemo<MapRegion>(
    () =>
      computeMapRegion(
        markers.map((marker) => marker.point),
        userLocation,
      ),
    [markers, userLocation],
  );

  const selected = quests.find((quest) => quest.id === selectedId) ?? null;

  // Bumped on every press so the camera moves even when the fix — and therefore
  // the region — is exactly what the map already shows. Without it, "Locate me"
  // after a pan is a button that does nothing.
  const [cameraToken, setCameraToken] = useState(0);

  const recenter = () => {
    setCameraToken((token) => token + 1);
    onRecenter();
  };

  return (
    <View style={[styles.container, height === undefined ? styles.fill : { height }]}>
      <QuestMap
        region={region}
        cameraToken={cameraToken}
        markers={markers}
        circles={circles}
        userLocation={userLocation}
        onPress={() => onSelect(null)}
        onMarkerPress={onSelect}
      />

      <View style={styles.controls}>
        <Pressable
          style={styles.controlButton}
          onPress={recenter}
          disabled={locating}
          accessibilityRole="button"
          accessibilityLabel="Center the map on my location"
        >
          {locating ? (
            <ActivityIndicator size="small" color={colors.primary} />
          ) : (
            <Ionicons name="locate" size={18} color={colors.primary} />
          )}
        </Pressable>
      </View>

      {locationNotice ? (
        <View style={styles.notice}>
          <Ionicons name="information-circle" size={14} color="#ffffff" />
          <Text style={styles.noticeText}>{locationNotice}</Text>
          <Pressable
            onPress={recenter}
            disabled={locating}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="Retry getting my location"
          >
            <Text style={styles.noticeAction}>Retry</Text>
          </Pressable>
          {onDismissNotice ? (
            <Pressable
              onPress={onDismissNotice}
              hitSlop={6}
              accessibilityRole="button"
              accessibilityLabel="Dismiss the location notice"
            >
              <Ionicons name="close" size={13} color="#ffffff" />
            </Pressable>
          ) : null}
        </View>
      ) : null}

      {markers.length === 0 ? (
        <View style={styles.emptyOverlay} pointerEvents="none">
          <View style={styles.emptyCard}>
            <Ionicons
              name="map-outline"
              size={20}
              color={colors.textSecondary}
            />
            <Text style={styles.emptyText}>{emptyMessage}</Text>
          </View>
        </View>
      ) : null}

      {selected ? (
        <View style={styles.preview}>
          <View style={styles.previewHeader}>
            <Text style={styles.previewCategory}>
              {CATEGORY_LABELS[selected.category]}
            </Text>
            <Text style={styles.previewBounty}>
              {formatRupiah(selected.payment_amount)}
            </Text>
          </View>

          <Text style={styles.previewTitle} numberOfLines={2}>
            {selected.title}
          </Text>

          <View style={styles.previewMeta}>
            <Ionicons name="navigate-outline" size={13} color={colors.textTertiary} />
            <Text style={styles.previewMetaText}>
              {selected.distance_km === undefined
                ? "Distance unknown"
                : formatDistance(selected.distance_km * 1000)}
            </Text>
            {!canSeeExactLocation(selected.my_role) ? (
              <>
                <Text style={styles.previewDot}>•</Text>
                <Text style={styles.previewMetaText}>
                  Approximate area
                </Text>
              </>
            ) : null}
          </View>

          <View style={styles.previewActions}>
            <Pressable
              style={styles.secondaryAction}
              onPress={() => onSelect(null)}
              accessibilityRole="button"
            >
              <Text style={styles.secondaryActionText}>Close</Text>
            </Pressable>
            <Pressable
              style={styles.primaryAction}
              onPress={() => onOpen(selected)}
              accessibilityRole="button"
            >
              <Text style={styles.primaryActionText}>View quest</Text>
            </Pressable>
          </View>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderRadius: 18,
    overflow: "hidden",
    backgroundColor: "#e8eef5",
    borderWidth: 1,
    borderColor: colors.border,
    minHeight: 240,
  },
  fill: { flex: 1 },
  controls: { position: "absolute", top: 10, right: 10 },
  controlButton: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000000",
    shadowOpacity: 0.12,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 3,
  },
  notice: {
    position: "absolute",
    top: 10,
    left: 10,
    right: 56,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "rgba(30,30,30,0.82)",
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  noticeText: {
    flex: 1,
    color: "#ffffff",
    fontSize: 11,
    fontFamily: Fonts?.sans,
  },
  noticeAction: {
    color: "#ffffff",
    fontSize: 11,
    fontWeight: "700",
    textDecorationLine: "underline",
    fontFamily: Fonts?.sans,
  },
  // Bottom-aligned, not centred: with no pins the caller's own dot sits at the
  // centre of the frame, and a card over it hides the one marker the map does
  // have. Nothing else occupies the bottom in that state — a preview needs a
  // selected quest, and a selection needs a pin.
  emptyOverlay: {
    position: "absolute",
    right: 0,
    bottom: 0,
    left: 0,
    alignItems: "center",
    justifyContent: "flex-end",
    padding: 12,
  },
  emptyCard: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: "rgba(255,255,255,0.94)",
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  emptyText: {
    flexShrink: 1,
    fontSize: 12,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  preview: {
    position: "absolute",
    left: 10,
    right: 10,
    bottom: 10,
    backgroundColor: "#ffffff",
    borderRadius: 16,
    padding: 14,
    gap: 6,
    shadowColor: "#000000",
    shadowOpacity: 0.16,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  previewHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  previewCategory: {
    fontSize: 11,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
    textTransform: "uppercase",
    letterSpacing: 0.4,
  },
  previewBounty: {
    fontSize: 13,
    fontWeight: "700",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  previewTitle: {
    fontSize: 15,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  previewMeta: { flexDirection: "row", alignItems: "center", gap: 4 },
  previewMetaText: {
    fontSize: 12,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  previewDot: { color: colors.textSecondary, fontSize: 12 },
  previewActions: { flexDirection: "row", gap: 8, marginTop: 2 },
  secondaryAction: {
    paddingVertical: 9,
    paddingHorizontal: 14,
    borderRadius: 999,
    backgroundColor: colors.surface,
  },
  secondaryActionText: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  primaryAction: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 9,
    borderRadius: 999,
    backgroundColor: colors.primary,
  },
  primaryActionText: {
    fontSize: 13,
    fontWeight: "700",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
});
