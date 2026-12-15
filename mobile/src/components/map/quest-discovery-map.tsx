import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { CATEGORY_SHORT_LABELS, formatRupiah } from "@/lib/format";
import {
  canSeeExactLocation,
  clusterQuestsForZoom,
  clusterZoomRegion,
  computeMapRegion,
  formatDistance,
  questMapTarget,
  shouldZoomIntoCluster,
  zoomFromRegion,
  type LatLng,
  type MapRegion,
  type QuestMapEntry,
} from "@/lib/map";
import type { Quest } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { type ComponentRef, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  View,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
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
 * Explore map with automatic co-located grouping (`< 15 m`).
 *
 * When 2+ quests sit at the same building/campus coordinates, they render as a
 * single numbered cluster pin (`2`, `3`, …). Tapping it opens a swipeable
 * bottom preview carousel so every quest at that spot stays reachable without
 * modifying any stored coordinates.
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
  emptyMessage = "Tidak ada quest dengan koordinat peta di area ini.",
}: QuestDiscoveryMapProps) {
  const entries = useMemo<QuestMapEntry[]>(
    () =>
      quests
        .map((quest) => ({ quest, target: questMapTarget(quest) }))
        .filter((entry): entry is QuestMapEntry => entry.target !== null),
    [quests],
  );

  const defaultRegion = useMemo<MapRegion>(
    () =>
      computeMapRegion(
        entries.map((entry) =>
          entry.target.mode === "exact"
            ? entry.target.point
            : entry.target.center,
        ),
        userLocation,
      ),
    [entries, userLocation],
  );

  // Live visible region updated on every pinch/pan (`onRegionChange`), plus an
  // explicit `focusRegion` when tapping a multi-point cluster to zoom in.
  const [viewRegion, setViewRegion] = useState<MapRegion | null>(null);
  const [focusRegion, setFocusRegion] = useState<MapRegion | null>(null);
  const activeRegion = viewRegion ?? focusRegion ?? defaultRegion;
  const currentZoom = useMemo(
    () => zoomFromRegion(activeRegion),
    [activeRegion],
  );

  const clusters = useMemo(
    () => clusterQuestsForZoom(entries, currentZoom),
    [entries, currentZoom],
  );

  const selectedCluster = useMemo(
    () =>
      selectedId === null
        ? null
        : (clusters.find(
            (cluster) =>
              cluster.id === selectedId ||
              cluster.items.some((item) => item.quest.id === selectedId),
          ) ?? null),
    [clusters, selectedId],
  );

  const markers = useMemo<MapMarker[]>(
    () =>
      clusters.map((cluster) => ({
        id: cluster.id,
        point: cluster.point,
        label:
          cluster.items.length > 1
            ? String(cluster.items.length)
            : formatRupiah(cluster.items[0].quest.payment_amount),
        clusterCount:
          cluster.items.length > 1 ? cluster.items.length : undefined,
        selected: selectedCluster?.id === cluster.id,
        approximate: cluster.approximate,
      })),
    [clusters, selectedCluster],
  );

  const circles = useMemo<MapCircle[]>(() => {
    const areas: MapCircle[] = clusters.flatMap((cluster) =>
      cluster.radiusM !== null
        ? [
            {
              id: `area-${cluster.id}`,
              center: cluster.point,
              radiusM: cluster.radiusM,
            },
          ]
        : [],
    );

    if (userLocation) {
      areas.push({
        id: "guild-radius",
        center: userLocation,
        radiusM: radiusKm * 1000,
        color: colors.textTertiary,
      });
    }
    return areas;
  }, [clusters, userLocation, radiusKm]);

  const region = focusRegion ?? defaultRegion;

  // Bumped on every press so the camera moves even when the fix — and therefore
  // the region — is exactly what the map already shows.
  const [cameraToken, setCameraToken] = useState(0);
  const [cardWidth, setCardWidth] = useState(320);
  const [activeIndex, setActiveIndex] = useState(0);
  const carouselRef = useRef<ComponentRef<typeof ScrollView>>(null);

  const clusterQuests = selectedCluster?.items.map((item) => item.quest) ?? [];
  const safeIndex =
    clusterQuests.length === 0
      ? 0
      : Math.min(activeIndex, clusterQuests.length - 1);

  const recenter = () => {
    setFocusRegion(null);
    setViewRegion(null);
    setCameraToken((token) => token + 1);
    onRecenter();
  };

  const handleMarkerPress = (markerId: string) => {
    const cluster = clusters.find((c) => c.id === markerId);
    if (cluster && shouldZoomIntoCluster(cluster, currentZoom)) {
      const nextRegion = clusterZoomRegion(cluster, currentZoom);
      setFocusRegion(nextRegion);
      setViewRegion(nextRegion);
      setCameraToken((token) => token + 1);
      onSelect(null);
      return;
    }
    setActiveIndex(0);
    carouselRef.current?.scrollTo({ x: 0, animated: false });
    onSelect(markerId);
  };

  const scrollToSlide = (nextIndex: number) => {
    if (nextIndex < 0 || nextIndex >= clusterQuests.length) {
      return;
    }
    setActiveIndex(nextIndex);
    carouselRef.current?.scrollTo({
      x: nextIndex * cardWidth,
      animated: true,
    });
  };

  const handleCarouselMomentumEnd = (
    event: NativeSyntheticEvent<NativeScrollEvent>,
  ) => {
    if (cardWidth <= 0) {
      return;
    }
    const index = Math.round(event.nativeEvent.contentOffset.x / cardWidth);
    const clamped = Math.max(0, Math.min(index, clusterQuests.length - 1));
    setActiveIndex(clamped);
  };

  return (
    <View
      className={`min-h-60 overflow-hidden rounded-2xl border border-border bg-accent ${
        height === undefined ? "flex-1" : ""
      }`}
      style={height !== undefined ? { height } : undefined}
    >
      <QuestMap
        region={region}
        cameraToken={cameraToken}
        markers={markers}
        circles={circles}
        userLocation={userLocation}
        onPress={() => onSelect(null)}
        onMarkerPress={handleMarkerPress}
        onRegionChange={setViewRegion}
      />

      <Box className="absolute top-2.5 right-2.5">
        <Pressable
          className="h-9 w-9 items-center justify-center rounded-full border border-border bg-background shadow-sm active:opacity-80"
          onPress={recenter}
          disabled={locating}
          accessibilityRole="button"
          accessibilityLabel="Pusatkan peta ke lokasi saya"
        >
          {locating ? (
            <ActivityIndicator size="small" color={colors.primary} />
          ) : (
            <Ionicons name="locate" size={18} color={colors.primary} />
          )}
        </Pressable>
      </Box>

      {locationNotice ? (
        <HStack className="absolute top-2.5 right-14 left-2.5 items-center gap-1.5 rounded-full bg-foreground/85 px-3 py-1.5">
          <Ionicons
            name="information-circle"
            size={14}
            color={colors.background}
          />
          <Text
            size="2xs"
            className="flex-1 text-background"
            numberOfLines={2}
          >
            {locationNotice}
          </Text>
          <Pressable
            onPress={recenter}
            disabled={locating}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="Coba ulang ambil lokasi"
          >
            <Text size="2xs" bold className="text-background underline">
              Coba lagi
            </Text>
          </Pressable>
          {onDismissNotice ? (
            <Pressable
              onPress={onDismissNotice}
              hitSlop={6}
              accessibilityRole="button"
              accessibilityLabel="Tutup pesan lokasi"
            >
              <Ionicons name="close" size={13} color={colors.background} />
            </Pressable>
          ) : null}
        </HStack>
      ) : null}

      {markers.length === 0 ? (
        <View
          className="absolute right-0 bottom-0 left-0 items-center justify-end p-3"
          pointerEvents="none"
        >
          <HStack className="items-center gap-2 rounded-2xl border border-border bg-background/95 px-3.5 py-3">
            <Ionicons
              name="map-outline"
              size={20}
              color={colors.textSecondary}
            />
            <Text size="xs" className="shrink text-muted-foreground">
              {emptyMessage}
            </Text>
          </HStack>
        </View>
      ) : null}

      {clusterQuests.length > 0 ? (
        <VStack
          className="absolute right-2.5 bottom-2.5 left-2.5 overflow-hidden rounded-2xl border border-border bg-background shadow-md"
          onLayout={(event) => {
            const w = Math.floor(event.nativeEvent.layout.width);
            if (w > 0 && w !== cardWidth) {
              setCardWidth(w);
            }
          }}
        >
          {clusterQuests.length > 1 ? (
            <HStack className="items-center justify-between border-b border-border bg-accent/60 px-3.5 py-2">
              <HStack className="items-center gap-1.5">
                <Box className="h-5 min-w-5 items-center justify-center rounded-full bg-primary px-1.5">
                  <Text size="2xs" bold className="text-primary-foreground">
                    {clusterQuests.length}
                  </Text>
                </Box>
                <Text size="xs" bold className="text-foreground">
                  {clusterQuests.length} quest di lokasi ini · {safeIndex + 1}/
                  {clusterQuests.length}
                </Text>
              </HStack>

              <HStack className="items-center gap-1">
                <Pressable
                  onPress={() => scrollToSlide(safeIndex - 1)}
                  disabled={safeIndex === 0}
                  className={`h-7 w-7 items-center justify-center rounded-full bg-background ${
                    safeIndex === 0 ? "opacity-40" : "active:opacity-75"
                  }`}
                  accessibilityRole="button"
                  accessibilityLabel="Quest sebelumnya di lokasi ini"
                >
                  <Ionicons
                    name="chevron-back"
                    size={15}
                    color={colors.primary}
                  />
                </Pressable>
                <Pressable
                  onPress={() => scrollToSlide(safeIndex + 1)}
                  disabled={safeIndex === clusterQuests.length - 1}
                  className={`h-7 w-7 items-center justify-center rounded-full bg-background ${
                    safeIndex === clusterQuests.length - 1
                      ? "opacity-40"
                      : "active:opacity-75"
                  }`}
                  accessibilityRole="button"
                  accessibilityLabel="Quest berikutnya di lokasi ini"
                >
                  <Ionicons
                    name="chevron-forward"
                    size={15}
                    color={colors.primary}
                  />
                </Pressable>
              </HStack>
            </HStack>
          ) : null}

          <ScrollView
            ref={carouselRef}
            horizontal
            pagingEnabled
            showsHorizontalScrollIndicator={false}
            onMomentumScrollEnd={handleCarouselMomentumEnd}
            scrollEnabled={clusterQuests.length > 1}
          >
            {clusterQuests.map((quest) => (
              <VStack
                key={quest.id}
                style={{ width: cardWidth }}
                className="gap-2 p-3.5"
              >
                <HStack className="items-center justify-between gap-2">
                  <Text
                    size="2xs"
                    bold
                    className="uppercase tracking-wide text-primary"
                  >
                    {CATEGORY_SHORT_LABELS[quest.category]}
                  </Text>
                  <Text size="sm" bold className="text-foreground">
                    {formatRupiah(quest.payment_amount)}
                  </Text>
                </HStack>

                <Text
                  size="md"
                  bold
                  className="leading-snug text-foreground"
                  numberOfLines={2}
                >
                  {quest.title}
                </Text>

                <HStack className="items-center gap-1.5">
                  <Ionicons
                    name="navigate-outline"
                    size={13}
                    color={colors.textTertiary}
                  />
                  <Text size="xs" className="text-muted-foreground">
                    {quest.distance_km === undefined
                      ? "Jarak tidak diketahui"
                      : formatDistance(quest.distance_km * 1000)}
                  </Text>
                  {!canSeeExactLocation(quest.my_role) ? (
                    <>
                      <Text size="xs" className="text-muted-foreground">
                        •
                      </Text>
                      <Text size="xs" className="text-muted-foreground">
                        Area perkiraan
                      </Text>
                    </>
                  ) : null}
                </HStack>

                <HStack className="mt-1 gap-2">
                  <Pressable
                    className="items-center justify-center rounded-full bg-secondary px-4 py-2.5 active:opacity-80"
                    onPress={() => onSelect(null)}
                    accessibilityRole="button"
                    accessibilityLabel="Tutup pratinjau"
                  >
                    <Text size="xs" bold className="text-muted-foreground">
                      Tutup
                    </Text>
                  </Pressable>
                  <Pressable
                    className="flex-1 items-center justify-center rounded-full bg-primary py-2.5 active:opacity-85"
                    onPress={() => onOpen(quest)}
                    accessibilityRole="button"
                    accessibilityLabel={`Lihat quest ${quest.title}`}
                  >
                    <Text size="xs" bold className="text-primary-foreground">
                      Lihat Quest
                    </Text>
                  </Pressable>
                </HStack>
              </VStack>
            ))}
          </ScrollView>

          {clusterQuests.length > 1 ? (
            <HStack className="items-center justify-center gap-1.5 pb-2.5">
              {clusterQuests.map((quest, index) => (
                <Box
                  key={quest.id}
                  className={`h-1.5 rounded-full ${
                    index === safeIndex ? "w-4 bg-primary" : "w-1.5 bg-border"
                  }`}
                />
              ))}
            </HStack>
          ) : null}
        </VStack>
      ) : null}
    </View>
  );
}
