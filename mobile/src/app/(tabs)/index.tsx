import { ActionRequiredBanner } from "@/components/action-required-banner";
import {
  SectionHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
  TabHeader,
} from "@/components/layout";
import {
  enterFade,
  exitFade,
  layoutTransition,
} from "@/components/motion/animations";
import { NotificationBell } from "@/components/notification-bell";
import { QuestCard } from "@/components/quest-card";
import { RunningMissionCard } from "@/components/running-mission-card";
import { WalletBalance } from "@/components/wallet-balance";
import { Ionicons } from "@expo/vector-icons";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { RollingNumber } from "@/components/ui/rolling-number";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { isRunningQuest } from "@/lib/completion";
import {
  CATEGORY_LABELS,
  VERIFICATION_LABELS,
  formatRelative,
  formatRemaining,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { useMotionConfig } from "@/lib/motion";
import { switchTab } from "@/lib/navigation";
import { useGuild, useMe, useQuestHistory, useWallet } from "@/lib/queries";
import { useActionRequired } from "@/lib/use-action-required";
import { useCurrentLocation } from "@/lib/use-location";
import { router, useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef } from "react";
import { ActivityIndicator, RefreshControl } from "react-native";
import Animated from "react-native-reanimated";

/**
 * Home: who you are, what you are running, and what is nearby.
 *
 * Every value here comes from the API. The card shows `available_balance` rather
 * than the total, because held funds are committed to quests that have not
 * finished and cannot be spent. The notification affordance has no endpoint, so
 * it stays inert rather than showing an invented number.
 */
export default function HomeScreen() {
  const me = useMe();
  const working = useQuestHistory("assigned");
  const wallet = useWallet();
  const actionRequired = useActionRequired();
  const { reduced } = useMotionConfig();
  const { data: user } = me;
  const { data: walletData } = wallet;

  const { location, status, locating, notice, locate } = useCurrentLocation();

  // Keep latest location/status in a ref so the focus callback only fires when
  // Home actually regains focus (never looping if permission stays denied).
  const locationStateRef = useRef({ location, status });
  useEffect(() => {
    locationStateRef.current = { location, status };
  }, [location, status]);

  // If Home mounted before location permission was granted or before GPS warmed
  // up, retry once when returning to Home so it picks up the real device fix.
  useFocusEffect(
    useCallback(() => {
      const latest = locationStateRef.current;
      if (latest.location === null && latest.status !== "locating") {
        void locate();
      }
    }, [locate]),
  );

  // Use the real current location only: never query around a hardcoded fallback.
  const locationUnavailable = location === null && status !== "locating";
  const guild = useGuild(location);
  const guildLoading =
    status === "locating" || (location !== null && guild.isPending);

  const isRefreshing =
    me.isRefetching ||
    wallet.isRefetching ||
    working.isRefetching ||
    guild.isRefetching ||
    locating;

  const refresh = () => {
    void locate();
    void me.refetch();
    void wallet.refetch();
    void working.refetch();
    void guild.refetch();
  };

  /*
    A quest is "running" while it is accepted or in progress *and* its deadline has
    not passed — the status alone is not enough, because the expiry sweep may not
    have run yet. The card shows the one the caller is working on — `scope=assigned`,
    where the caller is the Adventurer.

    Not `scope=mine`: on that side `quest_giver` is the caller, so a card that
    names the other party would print the caller's own name. The payload carries no
    accepted-adventurer field, which is why the card names the Quest Giver and this
    reads the assigned side. The first page is enough: a quest in flight is recent
    by definition, and the card is a shortcut into the list rather than a full read
    of it.
  */
  const running = working.data?.pages[0]?.results.find((quest) =>
    isRunningQuest(quest),
  );

  const nearby = guild.data?.results ?? [];

  return (
    <Screen
      edges={["top"]}
      refreshControl={
        <RefreshControl
          refreshing={isRefreshing}
          onRefresh={refresh}
          tintColor={colors.primary}
        />
      }
    >
      <TabHeader
        inset={false}
        leading={
          <Pressable
            onPress={() => switchTab(router, "/(tabs)/profile")}
            accessibilityRole="button"
            accessibilityLabel="Open your profile"
            className="h-13 w-13 active:opacity-80"
          >
            {/*
              The photo when there is one, the initial otherwise — the same
              rule the Profile tab follows. The initial alone would mean an
              account that uploaded a picture still looks anonymous on the
              screen it opens into.
            */}
            {user?.photo_url ? (
              <StyledImage
                source={{ uri: user.photo_url }}
                className="h-13 w-13 rounded-full border-2 border-primary bg-secondary"
                contentFit="cover"
                transition={150}
                accessibilityLabel="Your profile photo"
              />
            ) : (
              <Box className="h-13 w-13 items-center justify-center rounded-full border-2 border-primary bg-primary">
                <Text className="text-xl font-bold text-primary-foreground">
                  {(user?.username ?? "?").slice(0, 1).toUpperCase()}
                </Text>
              </Box>
            )}
            {user ? (
              <Box className="absolute -right-0.5 -bottom-1 items-center justify-center rounded-full border border-primary-variant bg-primary px-1.5 py-px">
                <RollingNumber
                  value={user.level}
                  format={(level) => `Lv.${level}`}
                  size="2xs"
                  bold
                  className="text-[9px] text-primary-foreground"
                  accessibilityLabel={`Level ${user.level}`}
                />
              </Box>
            ) : null}
          </Pressable>
        }
        title={
          user?.username ??
          (me.isPending ? "Loading…" : "Account unavailable")
        }
        subtitle={
          user ? VERIFICATION_LABELS[user.verification_status] : undefined
        }
        right={<NotificationBell />}
      />

      {me.error || wallet.error || working.error ? (
        <Animated.View
          layout={layoutTransition(reduced)}
          entering={enterFade(reduced)}
          exiting={exitFade(reduced)}
        >
          <StatusBlock
            variant="error"
            inline
            title="Some of this screen could not load"
            error={me.error ?? wallet.error ?? working.error}
            retryLabel="Retry"
            onRetry={() => {
              void me.refetch();
              void wallet.refetch();
              void working.refetch();
            }}
          />
        </Animated.View>
      ) : null}

        <WalletBalance
          balance={
            walletData
              ? formatRupiah(Number(walletData.available_balance))
              : wallet.isPending
                ? "Loading…"
                : "—"
          }
          balanceValue={
            walletData ? Number(walletData.available_balance) : null
          }
          onTopUp={() => router.push("/top-up")}
          onWithdraw={() => router.push("/withdraw")}
          onHistory={() => router.push("/statement")}
        />

        <ActionRequiredBanner banner={actionRequired.banner} />

        {user && user.verification_status !== "verified" ? (
          <Pressable
            onPress={() => router.push("/verification")}
            accessibilityRole="button"
            accessibilityLabel="Verify your identity"
            className="active:opacity-80"
          >
            <SurfaceCard variant="accent" className="flex-row items-center gap-3">
              <Box className="h-10 w-10 items-center justify-center rounded-full bg-background">
                <Ionicons
                  name="shield-checkmark-outline"
                  size={20}
                  color={colors.primary}
                />
              </Box>
              <VStack className="flex-1 gap-0.5">
                <Text size="sm" bold className="text-foreground">
                  Verify your e-KTP
                </Text>
                <Text size="xs" className="text-accent-foreground">
                  Diperlukan sebelum membuat atau melamar quest.
                </Text>
              </VStack>
              <Ionicons
                name="chevron-forward"
                size={18}
                color={colors.primary}
              />
            </SurfaceCard>
          </Pressable>
        ) : null}

        <VStack className="gap-3">
          <SectionHeader
            title="Running Mission"
            actionLabel="History"
            onAction={() => switchTab(router, "/(tabs)/history")}
          />

          {running ? (
            <RunningMissionCard
              mission={{
                title: running.title,
                bounty: formatRupiah(running.payment_amount),
                questGiver: running.quest_giver.username,
                remainingTime: formatRemaining(running.expires_at),
              }}
              onDetails={() => router.push(`/quest/${running.id}`)}
            />
          ) : working.isPending ? (
            <EmptyCard>
              <ActivityIndicator color={colors.primary} />
            </EmptyCard>
          ) : (
            <Pressable
              onPress={() => switchTab(router, "/(tabs)/explore")}
              accessibilityRole="button"
              accessibilityLabel="Explore nearby quests"
              className="active:opacity-80"
            >
              <SurfaceCard variant="muted" className="flex-row items-center gap-3.5 py-4">
                <Box className="h-11 w-11 items-center justify-center rounded-2xl bg-background">
                  <Ionicons
                    name="compass-outline"
                    size={22}
                    color={colors.primary}
                  />
                </Box>
                <VStack className="flex-1 gap-0.5">
                  <Text size="sm" bold className="text-foreground">
                    No active mission
                  </Text>
                  <Text size="xs" className="text-muted-foreground">
                    Jelajahi quest terbuka di sekitarmu untuk mulai menghasilkan.
                  </Text>
                </VStack>
                <HStack className="items-center gap-0.5">
                  <Text size="xs" bold className="text-primary">
                    Explore
                  </Text>
                  <Ionicons
                    name="chevron-forward"
                    size={15}
                    color={colors.primary}
                  />
                </HStack>
              </SurfaceCard>
            </Pressable>
          )}
        </VStack>

        <VStack className="gap-3">
          <SectionHeader
            title="Quest Nearby"
            actionLabel="See all"
            onAction={() => switchTab(router, "/(tabs)/explore")}
          />

          {guildLoading ? (
            <EmptyCard>
              <ActivityIndicator color={colors.primary} />
            </EmptyCard>
          ) : null}

          {locationUnavailable ? (
            <StatusBlock
              variant="empty"
              inline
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
              inline
              title="Could not load nearby quests"
              error={guild.error}
              retryLabel="Retry"
              onRetry={() => void guild.refetch()}
            />
          ) : null}

          {!guildLoading &&
          !locationUnavailable &&
          !guild.error &&
          nearby.length === 0 ? (
            <EmptyCard text="Belum ada quest terbuka dalam radius 2 km darimu." />
          ) : null}

          {nearby.map((quest, index) => (
            <QuestCard
              key={quest.id}
              index={index}
              onPress={() => router.push(`/quest/${quest.id}`)}
              quest={{
                id: quest.id,
                title: quest.title,
                status: CATEGORY_LABELS[quest.category],
                postedAt: formatRelative(quest.created_at),
                creator: {
                  name: quest.quest_giver.username,
                  role: quest.my_role === "quest_giver" ? "Your quest" : "Quest Giver",
                  level: `Lv.${quest.quest_giver.level}`,
                  avatar: quest.quest_giver.photo_url ?? undefined,
                },
                // "0.0 km away" reads as a precise fix, but on the campus
                // fallback it only means "same point as the seed data". Below
                // 100 m the number is noise, so say so in words.
                location:
                  quest.distance_km === undefined
                    ? "Nearby"
                    : quest.distance_km < 0.1
                      ? "Under 100 m"
                      : `${quest.distance_km.toFixed(1)} km away`,
                scheduledTime: formatSchedule(quest.start_by),
                applicantsCount:
                  quest.application_count !== null
                    ? `${quest.application_count} applicants`
                    : "Open",
                bounty: formatRupiah(quest.payment_amount),
              }}
            />
          ))}
        </VStack>
    </Screen>
  );
}

/**
 * The placeholder a section shows when it has nothing to list. It accepts
 * children so the loading state can put a spinner in the same frame, which is
 * why it is not just a `text` prop.
 */
function EmptyCard({
  text,
  children,
}: {
  text?: string;
  children?: React.ReactNode;
}) {
  return (
    <SurfaceCard variant="muted" className="min-h-18 justify-center">
      {children ?? (
        <Text size="xs" className="text-center text-tertiary-foreground">
          {text}
        </Text>
      )}
    </SurfaceCard>
  );
}
