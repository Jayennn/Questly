import { NotificationBell } from "@/components/notification-bell";
import { QuestCard } from "@/components/quest-card";
import { QuestDiscoveryMap } from "@/components/map/quest-discovery-map";
import { colors, Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  CATEGORY_LABELS,
  formatRelative,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { currentPosition } from "@/lib/location";
import { useCurrentLocation } from "@/lib/use-location";
import { useGuild } from "@/lib/queries";
import type { Quest, QuestCategory } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

/** The Guild's radius. A product constant: the API refuses any other value. */
const GUILD_RADIUS_KM = 2;

const CATEGORIES = Object.keys(CATEGORY_LABELS) as QuestCategory[];

type ViewMode = "list" | "map";

/**
 * Explore: the Guild, as a list or as a map.
 *
 * Both views read the same query, so switching does not re-fetch and a pin is
 * the same quest as the card beside it. What differs is what each can say: a
 * card carries the distance the server measured, a pin carries the coordinate
 * the server was willing to disclose.
 *
 * ## Filters
 *
 * - **Category** is a server filter. The listing takes `category` as a
 *   comma-separated list, so the chips re-query.
 * - **Radius** is not a filter. `GUILD_RADIUS_KM` is fixed at 2 km server-side
 *   and a different value is a 400, so the screen states the radius instead of
 *   pretending to offer a choice.
 * - **Search** is local. The listing has no free-text parameter, so the box
 *   filters the page already fetched. That is honest for 20 rows and wrong for
 *   a thousand; the copy says "on this page" rather than implying a search of
 *   the whole Guild.
 *
 * The position comes from `currentPosition()` — the same call the home screen
 * makes — because the Guild answers 400 without one. The map's own recenter uses
 * `useCurrentLocation`, which reports a real fix and never substitutes campus.
 */
export default function ExploreScreen() {
  const [mode, setMode] = useState<ViewMode>("list");
  const [category, setCategory] = useState<QuestCategory | null>(null);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const [position, setPosition] = useState<{
    latitude: number;
    longitude: number;
    source: "device" | "fallback";
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    void currentPosition().then((next) => {
      if (!cancelled) {
        setPosition(next);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const guild = useGuild(position, category);
  const { location, locating, notice, locate } = useCurrentLocation();

  const visible = useMemo(() => {
    const results = guild.data?.results ?? [];
    const term = search.trim().toLowerCase();
    if (!term) {
      return results;
    }
    return results.filter(
      (quest) =>
        quest.title.toLowerCase().includes(term) ||
        quest.description.toLowerCase().includes(term),
    );
  }, [guild.data, search]);

  const openQuest = (quest: Quest) => router.push(`/quest/${quest.id}`);

  return (
    <SafeAreaView style={styles.safeArea} edges={["top"]}>
      <View style={styles.header}>
        <View style={styles.headerText}>
          <Text style={styles.title}>Guild</Text>
          <Text style={styles.subtitle}>
            Open quests within {GUILD_RADIUS_KM} km
            {position?.source === "fallback" ? " of campus" : ""}
          </Text>
        </View>

        <View style={styles.headerActions}>
          <NotificationBell />
          <Pressable
            style={styles.publishButton}
            onPress={() => router.push("/publish")}
            accessibilityRole="button"
            accessibilityLabel="Publish a quest"
          >
            <Ionicons name="add" size={18} color="#ffffff" />
            <Text style={styles.publishText}>Publish</Text>
          </Pressable>
        </View>
      </View>

      <View style={styles.toolbar}>
        <View style={styles.segmented}>
          {(["list", "map"] as const).map((value) => (
            <Pressable
              key={value}
              onPress={() => setMode(value)}
              style={[styles.segment, mode === value && styles.segmentActive]}
              accessibilityRole="button"
              accessibilityState={{ selected: mode === value }}
            >
              <Ionicons
                name={value === "list" ? "list" : "map"}
                size={14}
                color={mode === value ? "#ffffff" : colors.textTertiary}
              />
              <Text
                style={[
                  styles.segmentText,
                  mode === value && styles.segmentTextActive,
                ]}
              >
                {value === "list" ? "List" : "Map"}
              </Text>
            </Pressable>
          ))}
        </View>

        <View style={styles.searchBox}>
          <Ionicons name="search" size={15} color={colors.textSecondary} />
          <TextInput
            style={styles.searchInput}
            value={search}
            onChangeText={setSearch}
            placeholder="Search on this page"
            placeholderTextColor="rgba(30,30,30,0.35)"
            returnKeyType="search"
            accessibilityLabel="Search quests on this page"
          />
          {search ? (
            <Pressable onPress={() => setSearch("")} hitSlop={8}>
              <Ionicons name="close-circle" size={15} color={colors.textSecondary} />
            </Pressable>
          ) : null}
        </View>
      </View>

      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerStyle={styles.chips}
        style={styles.chipRow}
      >
        <Pressable
          onPress={() => setCategory(null)}
          style={[styles.chip, category === null && styles.chipActive]}
        >
          <Text
            style={[styles.chipText, category === null && styles.chipTextActive]}
          >
            All
          </Text>
        </Pressable>
        {CATEGORIES.map((code) => (
          <Pressable
            key={code}
            onPress={() => setCategory(category === code ? null : code)}
            style={[styles.chip, category === code && styles.chipActive]}
          >
            <Text
              style={[styles.chipText, category === code && styles.chipTextActive]}
            >
              {CATEGORY_LABELS[code]}
            </Text>
          </Pressable>
        ))}
      </ScrollView>

      {guild.isPending ? (
        <View style={styles.centered}>
          <ActivityIndicator color={colors.primary} />
        </View>
      ) : null}

      {guild.error ? (
        <View style={styles.centered}>
          <Text style={styles.message}>{describeError(guild.error)}</Text>
        </View>
      ) : null}

      {!guild.isPending && !guild.error && mode === "map" ? (
        <View style={styles.mapSection}>
          <QuestDiscoveryMap
            quests={visible}
            userLocation={location ?? (position?.source === "device" ? position : null)}
            radiusKm={GUILD_RADIUS_KM}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onOpen={openQuest}
            onRecenter={() => void locate()}
            locating={locating}
            locationNotice={notice}
            height={420}
          />
          {visible.length === 0 ? (
            <Pressable
              style={styles.emptyAction}
              onPress={() => {
                setCategory(null);
                setSearch("");
                setMode("list");
              }}
            >
              <Text style={styles.emptyActionText}>Clear filters and use List</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}

      {!guild.isPending && !guild.error && mode === "list" ? (
        <FlatList
          style={styles.flex}
          data={visible}
          keyExtractor={(quest) => quest.id}
          contentContainerStyle={styles.list}
          showsVerticalScrollIndicator={false}
          onRefresh={() => void guild.refetch()}
          refreshing={guild.isFetching && !guild.isPending}
          ListEmptyComponent={
            <View style={styles.centered}>
              <Text style={styles.message}>
                {search || category
                  ? "No quests match these filters on this page."
                  : position?.source === "fallback"
                    ? `No open quests within ${GUILD_RADIUS_KM} km of campus.`
                    : `No open quests within ${GUILD_RADIUS_KM} km of you.`}
              </Text>
            </View>
          }
          renderItem={({ item }) => (
            <QuestCard
              onPress={() => openQuest(item)}
              quest={{
                id: item.id,
                title: item.title,
                status: CATEGORY_LABELS[item.category],
                postedAt: formatRelative(item.created_at),
                creator: {
                  name: item.quest_giver.username,
                  role: item.my_role === "quest_giver" ? "Your quest" : "Quest Giver",
                  level: `Lv.${item.quest_giver.level}`,
                },
                location:
                  item.distance_km === undefined
                    ? "Nearby"
                    : item.distance_km < 0.1
                      ? "Under 100 m"
                      : `${item.distance_km.toFixed(1)} km away`,
                scheduledTime: formatSchedule(item.start_by),
                applicantsCount:
                  item.application_count !== null
                    ? `${item.application_count} applicants`
                    : "Open",
                bounty: formatRupiah(item.payment_amount),
              }}
            />
          )}
        />
      ) : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  flex: { flex: 1 },
  header: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 12,
  },
  headerText: { flex: 1, gap: 2 },
  title: {
    fontSize: 22,
    fontWeight: "700",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
  },
  subtitle: {
    fontSize: 12,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  headerActions: { flexDirection: "row", alignItems: "center", gap: 8 },
  publishButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: colors.primary,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  publishText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  toolbar: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 20,
  },
  segmented: {
    flexDirection: "row",
    backgroundColor: colors.surface,
    borderRadius: 999,
    padding: 3,
    gap: 2,
  },
  segment: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 999,
  },
  segmentActive: { backgroundColor: colors.primary },
  segmentText: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  segmentTextActive: { color: "#ffffff" },
  searchBox: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: colors.surface,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  searchInput: {
    flex: 1,
    fontSize: 13,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    padding: 0,
  },
  chipRow: { flexGrow: 0, marginTop: 12 },
  chips: { paddingHorizontal: 20, gap: 8 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
  },
  chipActive: { backgroundColor: colors.primaryLight, borderColor: colors.primary },
  chipText: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  chipTextActive: { color: colors.primary },
  list: { padding: 20, gap: 12 },
  mapSection: { flex: 1, padding: 20, gap: 10 },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
    minHeight: 120,
  },
  message: {
    fontSize: 13,
    textAlign: "center",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  emptyAction: {
    alignSelf: "center",
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 999,
    backgroundColor: colors.surface,
  },
  emptyActionText: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
});
