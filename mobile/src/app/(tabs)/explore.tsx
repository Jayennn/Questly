import { ActionRequiredBanner } from "@/components/action-required-banner";
import {
  Screen,
  StatusBlock,
  TabHeader,
} from "@/components/layout";
import { layoutTransition } from "@/components/motion/animations";
import { QuestDiscoveryMap } from "@/components/map/quest-discovery-map";
import { NotificationBell } from "@/components/notification-bell";
import { QuestCard } from "@/components/quest-card";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Text } from "@/components/ui/text";
import { colors, LAYOUT } from "@/constants/theme";
import {
  CATEGORY_LABELS,
  CATEGORY_SHORT_LABELS,
  formatRelative,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { useMotionConfig } from "@/lib/motion";
import { useGuild } from "@/lib/queries";
import type { Quest, QuestCategory } from "@/lib/types";
import { useActionRequired } from "@/lib/use-action-required";
import { useCurrentLocation } from "@/lib/use-location";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useMemo, useState } from "react";
import { ScrollView, TextInput } from "react-native";
import Animated from "react-native-reanimated";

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
  const { reduced } = useMotionConfig();

  const { location, status, locating, notice, locate, dismissNotice } =
    useCurrentLocation();
  const actionRequired = useActionRequired();

  // Use the real device location only — never fall back to a hardcoded point.
  const locationUnavailable = location === null && status !== "locating";
  const guild = useGuild(location, category);
  const guildLoading =
    status === "locating" || (location !== null && guild.isPending);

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
    <Screen edges={["top"]} scroll={false}>
      <TabHeader
        title="Explore"
        subtitle={
          !guildLoading && !locationUnavailable && !guild.error
            ? `${visible.length} quest terbuka dalam radius ${GUILD_RADIUS_KM} km`
            : `Temukan quest dalam radius ${GUILD_RADIUS_KM} km darimu`
        }
        right={
          <>
            <NotificationBell />
            <Pressable
              className="flex-row items-center gap-1.5 rounded-2xl bg-primary px-3.5 py-2.5 active:opacity-85"
              onPress={() => router.push("/publish")}
              accessibilityRole="button"
              accessibilityLabel="Publish a quest"
            >
              <Ionicons name="add" size={18} color={colors.background} />
              <Text size="sm" bold className="text-primary-foreground">
                Publish
              </Text>
            </Pressable>
          </>
        }
      />

      <Box className="gap-3 px-5">
        <HStack className="h-12 items-center gap-2.5 rounded-2xl border-[1.5px] border-input bg-background px-3.5">
          <Ionicons name="search" size={18} color={colors.primary} />
          <TextInput
            className="flex-1 p-0 text-sm text-foreground"
            value={search}
            onChangeText={setSearch}
            placeholder="Cari quest di sekitarmu…"
            placeholderTextColor={colors.textTertiary}
            returnKeyType="search"
            accessibilityLabel="Search quests nearby"
          />
          {search ? (
            <Pressable onPress={() => setSearch("")} hitSlop={8}>
              <Ionicons
                name="close-circle"
                size={18}
                color={colors.textSecondary}
              />
            </Pressable>
          ) : null}
        </HStack>

        <HStack className="items-center justify-between gap-3">
          <SegmentedControl
            value={mode}
            onChange={setMode}
            accessibilityLabel="Quest view"
            options={[
              { value: "list", label: "List", icon: "list" },
              { value: "map", label: "Map", icon: "map" },
            ]}
          />

          <HStack className="items-center gap-2">
            {category !== null || search.trim().length > 0 ? (
              <Pressable
                onPress={() => {
                  setCategory(null);
                  setSearch("");
                }}
                hitSlop={6}
                accessibilityRole="button"
                accessibilityLabel="Clear filters"
                className="rounded-full bg-secondary px-3 py-1.5 active:opacity-75"
              >
                <Text size="xs" bold className="text-muted-foreground">
                  Reset
                </Text>
              </Pressable>
            ) : null}

            <HStack
              className="items-center gap-1.5 rounded-full border border-primary/25 bg-accent px-3 py-1.5"
              accessibilityLabel={`Search radius ${GUILD_RADIUS_KM} kilometers`}
            >
              <Ionicons name="locate-outline" size={14} color={colors.primary} />
              <Text size="xs" bold className="text-primary">
                {GUILD_RADIUS_KM} km
              </Text>
            </HStack>
          </HStack>
        </HStack>
      </Box>

      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        contentContainerClassName="gap-2 px-5 py-3"
        className="grow-0"
      >
        <Animated.View layout={layoutTransition(reduced)}>
          <Pressable
            onPress={() => setCategory(null)}
            className={
              category === null
                ? "rounded-full border border-primary bg-primary px-4 py-2 active:opacity-85"
                : "rounded-full border border-border bg-background px-4 py-2 active:opacity-75"
            }
          >
            <Text
              size="xs"
              bold
              className={
                category === null ? "text-primary-foreground" : "text-muted-foreground"
              }
            >
              Semua
            </Text>
          </Pressable>
        </Animated.View>
        {CATEGORIES.map((code) => (
          <Animated.View key={code} layout={layoutTransition(reduced)}>
            <Pressable
              onPress={() => setCategory(category === code ? null : code)}
              className={
                category === code
                  ? "rounded-full border border-primary bg-primary px-4 py-2 active:opacity-85"
                  : "rounded-full border border-border bg-background px-4 py-2 active:opacity-75"
              }
            >
              <Text
                size="xs"
                bold
                className={
                  category === code
                    ? "text-primary-foreground"
                    : "text-muted-foreground"
                }
              >
                {CATEGORY_SHORT_LABELS[code]}
              </Text>
            </Pressable>
          </Animated.View>
        ))}
      </ScrollView>

      <ActionRequiredBanner
        banner={actionRequired.banner}
        className="mx-5 mb-2"
      />

      {/*
        The list has no map to carry the location state, so it carries the same
        notice itself in the brand-blue accent palette.
      */}
      {mode === "list" && notice && !locationUnavailable ? (
        <HStack className="mx-5 mb-2 items-center gap-2.5 rounded-2xl border border-primary/20 bg-accent px-4 py-3">
          <Ionicons name="information-circle" size={18} color={colors.primary} />
          <Text size="xs" className="flex-1 text-foreground">
            {notice}
          </Text>
          <Pressable
            onPress={() => void locate()}
            disabled={locating}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="Retry getting my location"
          >
            <Text size="xs" bold className="text-primary">
              Retry
            </Text>
          </Pressable>
          <Pressable
            onPress={dismissNotice}
            hitSlop={6}
            accessibilityRole="button"
            accessibilityLabel="Dismiss the location notice"
          >
            <Ionicons name="close" size={16} color={colors.textSecondary} />
          </Pressable>
        </HStack>
      ) : null}

      {guildLoading ? (
        <StatusBlock variant="loading" label="Mencari quest di sekitarmu…" />
      ) : null}

      {!guildLoading && locationUnavailable && mode === "list" ? (
        <StatusBlock
          variant="empty"
          icon="location-outline"
          title="Location required"
          body={
            notice ??
            "Aktifkan akses lokasi untuk melihat quest terbuka di sekitarmu."
          }
          actionLabel="Retry location"
          onAction={() => void locate()}
        />
      ) : null}

      {!locationUnavailable && guild.error ? (
        <StatusBlock
          variant="error"
          title="Could not load nearby quests"
          error={guild.error}
          onRetry={() => void guild.refetch()}
        />
      ) : null}

      {!guildLoading && !guild.error && mode === "map" ? (
        <Box className="flex-1 gap-3 px-5 pt-2 pb-8">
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
                ? "Tidak ada quest yang sesuai dengan filter ini."
                : locationUnavailable
                  ? "Aktifkan akses lokasi untuk menemukan quest di sekitarmu."
                  : `Belum ada quest terbuka dalam radius ${GUILD_RADIUS_KM} km darimu.`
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

      {!guildLoading && !locationUnavailable && !guild.error && mode === "list" ? (
        <Animated.FlatList
          className="flex-1"
          data={visible}
          keyExtractor={(quest) => quest.id}
          itemLayoutAnimation={layoutTransition(reduced)}
          contentContainerClassName={
            visible.length === 0 ? LAYOUT.listContentEmpty : LAYOUT.listContent
          }
          showsVerticalScrollIndicator={false}
          onRefresh={() => {
            void locate();
            void guild.refetch();
          }}
          refreshing={(guild.isFetching && !guild.isPending) || locating}
          /*
            A `View`, not a `Box`. VirtualizedList clones the empty component
            with `style={[inversionStyle, previous]}`, and on web the gluestack
            layout primitives render a raw `div`, which cannot take an RN style
            array — React then throws "Failed to set an indexed property".
          */
          ListEmptyComponent={
            search || category ? (
              <StatusBlock
                variant="empty"
                icon="search-outline"
                title="No matching quests"
                body="Tidak ada quest yang sesuai dengan filter di halaman ini."
                actionLabel="Clear filters"
                onAction={() => {
                  setCategory(null);
                  setSearch("");
                }}
              />
            ) : (
              <StatusBlock
                variant="empty"
                icon="compass-outline"
                title="No open quests nearby"
                body={`Belum ada quest terbuka dalam radius ${GUILD_RADIUS_KM} km darimu. Jadilah yang pertama membuat quest di sekitarmu.`}
                actionLabel="Publish a quest"
                onAction={() => router.push("/publish")}
              />
            )
          }
          renderItem={({ item, index }: { item: Quest; index: number }) => (
            <QuestCard
              index={index}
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
                  avatar: item.quest_giver.photo_url ?? undefined,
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
    </Screen>
  );
}
