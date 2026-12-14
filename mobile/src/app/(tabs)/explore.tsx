import { NotificationBell } from "@/components/notification-bell";
import { QuestCard } from "@/components/quest-card";
import { QuestDiscoveryMap } from "@/components/map/quest-discovery-map";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  CATEGORY_LABELS,
  formatRelative,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { CAMPUS_POSITION } from "@/lib/location";
import { useGuild } from "@/lib/queries";
import type { Quest, QuestCategory } from "@/lib/types";
import { useCurrentLocation } from "@/lib/use-location";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  ScrollView,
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
 * One location source, deliberately. The Guild answers 400 without a position,
 * so the list needs *a* centre; the map needs the *real* one, and the nearby
 * query must be measured from the same point the pins are drawn around. Both
 * come from `useCurrentLocation`: the query waits while a fix is in flight,
 * uses the fix when it arrives (the query key carries the coordinates, so the
 * list re-reads instead of staying pinned to the fallback), and falls back to
 * campus only after the attempt has failed — with the reason shown on the map.
 */
export default function ExploreScreen() {
  const [mode, setMode] = useState<ViewMode>("list");
  const [category, setCategory] = useState<QuestCategory | null>(null);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { location, status, locating, notice, locate, dismissNotice } =
    useCurrentLocation();

  // `null` while locating: the query is disabled rather than measured from a
  // guess, so the first page that renders is the one around the user.
  const position = location ?? (status === "locating" ? null : CAMPUS_POSITION);
  const onCampus = position !== null && location === null;

  const guild = useGuild(position, category);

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
    <SafeAreaView className="flex-1 bg-background" edges={["top"]}>
      <HStack space="md" className="items-center px-5 pt-2 pb-3">
        <Box className="flex-1">
          <Text size="2xl" bold className="tracking-tight text-foreground">
            Guild
          </Text>
          <Text size="xs" className="text-tertiary-foreground">
            Open quests within {GUILD_RADIUS_KM} km
            {onCampus ? " of campus" : ""}
          </Text>
        </Box>

        <HStack space="sm" className="shrink-0 items-center">
          <NotificationBell />
          <Pressable
            className="flex-row items-center gap-1 rounded-full bg-primary px-3 py-2"
            onPress={() => router.push("/publish")}
            accessibilityRole="button"
            accessibilityLabel="Publish a quest"
          >
            <Ionicons name="add" size={18} color={colors.background} />
            <Text size="xs" bold className="text-primary-foreground">
              Publish
            </Text>
          </Pressable>
        </HStack>
      </HStack>

      <HStack space="md" className="items-center px-5">
        <HStack className="flex-row gap-0.5 rounded-full bg-secondary p-[3px]">
          {(["list", "map"] as const).map((value) => (
            <Pressable
              key={value}
              onPress={() => setMode(value)}
              className={
                mode === value
                  ? "flex-row items-center gap-1 rounded-full bg-primary px-3 py-1.5"
                  : "flex-row items-center gap-1 rounded-full px-3 py-1.5"
              }
              accessibilityRole="button"
              accessibilityState={{ selected: mode === value }}
            >
              <Ionicons
                name={value === "list" ? "list" : "map"}
                size={14}
                color={mode === value ? colors.background : colors.textTertiary}
              />
              <Text
                size="xs"
                bold
                className={
                  mode === value
                    ? "text-primary-foreground"
                    : "text-tertiary-foreground"
                }
              >
                {value === "list" ? "List" : "Map"}
              </Text>
            </Pressable>
          ))}
        </HStack>

        <HStack
          space="sm"
          className="flex-1 items-center rounded-full bg-secondary px-3 py-2"
        >
          <Ionicons name="search" size={15} color={colors.textSecondary} />
          <TextInput
            className="flex-1 p-0 text-[13px] text-foreground"
            value={search}
            onChangeText={setSearch}
            placeholder="Search on this page"
            placeholderTextColor="rgba(30,30,30,0.35)"
            returnKeyType="search"
            accessibilityLabel="Search quests on this page"
          />
          {search ? (
            <Pressable onPress={() => setSearch("")} hitSlop={8}>
              <Ionicons
                name="close-circle"
                size={15}
                color={colors.textSecondary}
              />
            </Pressable>
          ) : null}
        </HStack>
      </HStack>

      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerClassName="gap-2 px-5 py-3"
        className="grow-0"
      >
        <Pressable
          onPress={() => setCategory(null)}
          className={
            category === null
              ? "rounded-full border border-primary bg-accent px-3 py-1.5"
              : "rounded-full border border-border bg-background px-3 py-1.5"
          }
        >
          <Text
            size="xs"
            bold
            className={category === null ? "text-primary" : "text-tertiary-foreground"}
          >
            All
          </Text>
        </Pressable>
        {CATEGORIES.map((code) => (
          <Pressable
            key={code}
            onPress={() => setCategory(category === code ? null : code)}
            className={
              category === code
                ? "rounded-full border border-primary bg-accent px-3 py-1.5"
                : "rounded-full border border-border bg-background px-3 py-1.5"
            }
          >
            <Text
              size="xs"
              bold
              className={category === code ? "text-primary" : "text-tertiary-foreground"}
            >
              {CATEGORY_LABELS[code]}
            </Text>
          </Pressable>
        ))}
      </ScrollView>

      {/*
        The list has no map to carry the location state, so it carries the same
        notice itself. Without this a failed fix silently changed the centre to
        campus and the only evidence was the subtitle's "of campus".
      */}
      {mode === "list" && notice ? (
        <HStack
          space="sm"
          className="mx-5 mb-1 items-center rounded-xl bg-foreground px-3 py-2"
        >
          <Ionicons name="information-circle" size={14} color={colors.background} />
          <Text size="2xs" className="flex-1 text-background">
            {notice}
          </Text>
          <Pressable
            onPress={() => void locate()}
            disabled={locating}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="Retry getting my location"
          >
            <Text size="2xs" bold className="text-background">
              Retry
            </Text>
          </Pressable>
          <Pressable
            onPress={dismissNotice}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="Dismiss the location notice"
          >
            <Ionicons name="close" size={13} color={colors.background} />
          </Pressable>
        </HStack>
      ) : null}

      {guild.isPending ? (
        <Box className="min-h-40 flex-1 items-center justify-center gap-2.5 p-6">
          <ActivityIndicator color={colors.primary} />
          <Text size="sm" className="text-center text-tertiary-foreground">
            Finding quests near you…
          </Text>
        </Box>
      ) : null}

      {guild.error ? (
        <Box className="min-h-40 flex-1 items-center justify-center gap-2.5 p-6">
          <Ionicons
            name="cloud-offline-outline"
            size={28}
            color={colors.textSecondary}
          />
          <Text size="sm" className="text-center text-tertiary-foreground">
            {describeError(guild.error)}
          </Text>
          <Pressable
            className="rounded-full bg-primary px-4 py-2"
            onPress={() => void guild.refetch()}
            accessibilityRole="button"
          >
            <Text size="xs" bold className="text-primary-foreground">
              Try again
            </Text>
          </Pressable>
        </Box>
      ) : null}

      {!guild.isPending && !guild.error && mode === "map" ? (
        <Box className="flex-1 gap-2.5 px-5 pt-3 pb-5">
          <QuestDiscoveryMap
            quests={visible}
            userLocation={location}
            radiusKm={GUILD_RADIUS_KM}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onOpen={openQuest}
            onRecenter={() => void locate()}
            locating={locating}
            locationNotice={notice}
            onDismissNotice={dismissNotice}
            emptyMessage={
              search || category
                ? "No quests match these filters."
                : onCampus
                  ? `No open quests within ${GUILD_RADIUS_KM} km of campus.`
                  : `No open quests within ${GUILD_RADIUS_KM} km of you.`
            }
          />
          {visible.length === 0 && (search || category) ? (
            <Pressable
              className="self-center rounded-full bg-primary px-4 py-2"
              onPress={() => {
                setCategory(null);
                setSearch("");
                setMode("list");
              }}
              accessibilityRole="button"
            >
              <Text size="xs" bold className="text-primary-foreground">
                Clear filters and use List
              </Text>
            </Pressable>
          ) : null}
        </Box>
      ) : null}

      {!guild.isPending && !guild.error && mode === "list" ? (
        <FlatList
          className="flex-1"
          data={visible}
          keyExtractor={(quest) => quest.id}
          contentContainerClassName="gap-3 p-5"
          showsVerticalScrollIndicator={false}
          onRefresh={() => void guild.refetch()}
          refreshing={guild.isFetching && !guild.isPending}
          /*
            A `View`, not a `Box`. VirtualizedList clones the empty component
            with `style={[inversionStyle, previous]}`, and on web the gluestack
            layout primitives render a raw `div`, which cannot take an RN style
            array — React then throws "Failed to set an indexed property".
          */
          ListEmptyComponent={
            <View className="min-h-40 flex-1 items-center justify-center gap-2.5 p-6">
              <Ionicons
                name="search-outline"
                size={28}
                color={colors.textTertiary}
              />
              <Text size="sm" className="text-center text-tertiary-foreground">
                {search || category
                  ? "No quests match these filters on this page."
                  : onCampus
                    ? `No open quests within ${GUILD_RADIUS_KM} km of campus.`
                    : `No open quests within ${GUILD_RADIUS_KM} km of you.`}
              </Text>
              {search || category ? (
                <Pressable
                  className="rounded-full bg-primary px-4 py-2"
                  onPress={() => {
                    setCategory(null);
                    setSearch("");
                  }}
                  accessibilityRole="button"
                >
                  <Text size="xs" bold className="text-primary-foreground">
                    Clear filters
                  </Text>
                </Pressable>
              ) : null}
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
