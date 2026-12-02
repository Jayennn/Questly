import { Fonts, colors } from "@/constants/theme";
import {
  computeMapRegion,
  fetchRoute,
  formatDistance,
  formatDuration,
  questMapTarget,
  type LatLng,
  type RouteGeometry,
} from "@/lib/map";
import type { Quest } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { QuestMap } from "./quest-map";
import type { MapCircle, MapMarker } from "./types";

export interface QuestRouteViewProps {
  quest: Quest;
  /** The caller's own fix, or `null` while it is unknown. */
  userLocation: LatLng | null;
  locating: boolean;
  /** Why the last locate attempt produced no fix, if it produced none. */
  locationNotice: string | null;
  onLocate: () => void;
  onClose: () => void;
  externalMapsUrl: string | null;
}

/**
 * One quest, at full screen: where it is, and how to get there.
 *
 * Two things this screen deliberately does not do.
 *
 * 1. **It does not decide the precision.** The pin comes from
 *    `questMapTarget(quest)`, which reads what the server sent. A fuzzy payload
 *    produces the published centre and its 150 m ring; a precise one produces
 *    the door. Rendering the route only for the precise case is the same rule
 *    seen from the other side: there is no address to route *to* when the
 *    server withheld it.
 * 2. **It does not hide a failed route.** When OSRM is unreachable the drawn
 *    line is a straight segment and the card says so, with the Haversine
 *    distance. A silent fallback would present a guess as a road.
 */
export function QuestRouteView({
  quest,
  userLocation,
  locating,
  locationNotice,
  onLocate,
  onClose,
  externalMapsUrl,
}: QuestRouteViewProps) {
  const target = useMemo(() => questMapTarget(quest), [quest]);
  const destination = target === null ? null : target.mode === "exact" ? target.point : target.center;

  /*
    Routing is only meaningful between two real points, and only when the server
    disclosed the exact destination. The pair is keyed as a string so the effect
    depends on the values rather than on two objects rebuilt every render, and
    the result carries the key it was fetched for — a route that arrives for a
    previous destination is simply not the current one.
  */
  const routeKey =
    userLocation && destination && target?.mode === "exact"
      ? `${userLocation.latitude},${userLocation.longitude}->${destination.latitude},${destination.longitude}`
      : null;

  const [routed, setRouted] = useState<{ key: string; route: RouteGeometry } | null>(
    null,
  );

  useEffect(() => {
    if (!routeKey || !userLocation || !destination) {
      return;
    }

    const controller = new AbortController();
    let cancelled = false;

    void fetchRoute(userLocation, destination, { signal: controller.signal }).then(
      (result) => {
        if (!cancelled) {
          setRouted({ key: routeKey, route: result });
        }
      },
    );

    return () => {
      cancelled = true;
      controller.abort();
    };
    // `routeKey` is the pair; the objects are re-created on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [routeKey]);

  const route = routed !== null && routed.key === routeKey ? routed.route : null;
  const loading = routeKey !== null && route === null;

  const markers = useMemo<MapMarker[]>(() => {
    if (!target) {
      return [];
    }
    return target.mode === "exact"
      ? [{ id: "quest", point: target.point, label: "Quest", selected: true }]
      : [
          {
            id: "quest-area",
            point: target.center,
            label: "Approximate area",
            approximate: true,
          },
        ];
  }, [target]);

  const circles = useMemo<MapCircle[]>(
    () =>
      target?.mode === "area"
        ? [{ id: "quest-radius", center: target.center, radiusM: target.radiusM }]
        : [],
    [target],
  );

  const region = useMemo(
    () =>
      computeMapRegion(
        markers.map((marker) => marker.point),
        userLocation,
        destination ?? undefined,
      ),
    [markers, userLocation, destination],
  );

  return (
    <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
      <View style={styles.header}>
        <Pressable
          style={styles.headerButton}
          onPress={onClose}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Close the map"
        >
          <Ionicons name="chevron-down" size={20} color={colors.textPrimary} />
        </Pressable>
        <View style={styles.headerText}>
          <Text style={styles.headerTitle} numberOfLines={1}>
            {quest.title}
          </Text>
          <Text style={styles.headerSubtitle}>
            {target?.mode === "exact" ? "Exact destination" : "Approximate area"}
          </Text>
        </View>
        <Pressable
          style={styles.headerButton}
          onPress={onLocate}
          hitSlop={8}
          disabled={locating}
          accessibilityRole="button"
          accessibilityLabel="Center the map on my location"
        >
          {locating ? (
            <ActivityIndicator size="small" color={colors.primary} />
          ) : (
            <Ionicons name="locate" size={20} color={colors.primary} />
          )}
        </Pressable>
      </View>

      {locationNotice ? (
        <View style={styles.notice}>
          <Ionicons name="information-circle" size={14} color="#ffffff" />
          <Text style={styles.noticeText}>{locationNotice}</Text>
        </View>
      ) : null}

      <View style={styles.mapWrap}>
        {target === null ? (
          <View style={styles.unavailable}>
            <Ionicons name="map-outline" size={28} color={colors.textSecondary} />
            <Text style={styles.unavailableText}>
              This quest has no drawable coordinates.
            </Text>
          </View>
        ) : (
          <QuestMap
            region={region}
            markers={markers}
            circles={circles}
            polyline={route?.coordinates ?? null}
            userLocation={userLocation}
          />
        )}
      </View>

      <View style={styles.footer}>
        {target?.mode === "area" ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Approximate location</Text>
            <Text style={styles.cardBody}>
              You will see the exact destination and the route once you are the
              accepted Adventurer on this quest.
            </Text>
          </View>
        ) : null}

        {target?.mode === "exact" ? (
          <View style={styles.card}>
            <View style={styles.cardRow}>
              <View style={styles.cardMetric}>
                <Text style={styles.cardMetricValue}>
                  {route ? formatDistance(route.distanceMeters) : "—"}
                </Text>
                <Text style={styles.cardMetricLabel}>Distance</Text>
              </View>
              <View style={styles.cardDivider} />
              <View style={styles.cardMetric}>
                <Text style={styles.cardMetricValue}>
                  {route ? formatDuration(route.durationSeconds) : "—"}
                </Text>
                <Text style={styles.cardMetricLabel}>Estimate</Text>
              </View>
            </View>

            <Text style={styles.cardBody}>
              {!userLocation
                ? "Waiting for your location to draw a route."
                : loading
                  ? "Finding the best route…"
                  : route?.source === "straight"
                    ? "Direct line: the routing service did not answer, so this is the straight-line distance."
                    : "Route by road, from the public OSRM router."}
            </Text>
          </View>
        ) : null}

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.actions}
        >
          <Pressable
            style={styles.actionButton}
            onPress={onLocate}
            disabled={locating}
            accessibilityRole="button"
          >
            <Ionicons name="locate-outline" size={16} color={colors.primary} />
            <Text style={styles.actionText}>My location</Text>
          </Pressable>

          {externalMapsUrl ? (
            <Pressable
              style={styles.actionButton}
              onPress={() => {
                void Linking.openURL(externalMapsUrl);
              }}
              accessibilityRole="button"
            >
              <Ionicons name="navigate-outline" size={16} color={colors.primary} />
              <Text style={styles.actionText}>Voice navigation</Text>
            </Pressable>
          ) : null}
        </ScrollView>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  header: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  headerButton: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.surface,
    alignItems: "center",
    justifyContent: "center",
  },
  headerText: { flex: 1, gap: 2 },
  headerTitle: {
    fontSize: 15,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  headerSubtitle: {
    fontSize: 12,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  notice: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginHorizontal: 16,
    marginBottom: 8,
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
  mapWrap: { flex: 1, overflow: "hidden" },
  unavailable: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    backgroundColor: colors.surface,
  },
  unavailableText: {
    fontSize: 13,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  footer: { padding: 16, gap: 10 },
  card: {
    backgroundColor: colors.surface,
    borderRadius: 16,
    padding: 14,
    gap: 8,
  },
  cardTitle: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  cardRow: { flexDirection: "row", alignItems: "center" },
  cardMetric: { flex: 1, gap: 2 },
  cardDivider: {
    width: 1,
    alignSelf: "stretch",
    backgroundColor: colors.border,
    marginHorizontal: 12,
  },
  cardMetricValue: {
    fontSize: 20,
    fontWeight: "700",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  cardMetricLabel: {
    fontSize: 11,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  cardBody: {
    fontSize: 12,
    lineHeight: 18,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  actions: { flexDirection: "row", gap: 8 },
  actionButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
  },
  actionText: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
});
