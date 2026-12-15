import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { RefreshControl } from "react-native";

import {
  Screen,
  SectionHeader,
  StatusBlock,
  SurfaceCard,
  TabHeader,
} from "@/components/layout";
import { useHeroSource } from "@/components/motion/hero-transition";
import { Stagger } from "@/components/motion/stagger";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { StyledImage, StyledLinearGradient } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { RollingNumber } from "@/components/ui/rolling-number";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { ACCOUNT_LABELS, VERIFICATION_LABELS, formatDate } from "@/lib/format";
import { useGamification, useMe } from "@/lib/queries";
import { RATING_SCORES } from "@/lib/ratings";
import { useSession } from "@/lib/session-provider";

/**
 * The caller's own profile.
 *
 * Two sources on purpose: `users/me` owns identity (name, phone, standing), while
 * `gamification/me` owns XP, level and badges, recomputed from the caller's
 * quests on every read. Rendering a level from the user row beside a badge from
 * the other would let one screen show two versions of the same fact.
 *
 * The design draws a role line under the name ("Quest Giver"). The API has no
 * such field — an account is never only one of the two, and `role` is the
 * administrative `user`/`admin` — so the line shows the Trust Score instead: the
 * one standing the platform actually computes about a person.
 */
export default function ProfileScreen() {
  const { signOut } = useSession();
  const me = useMe();
  const standing = useGamification();
  const { ref: avatarRef, openHero: openAvatarHero } = useHeroSource();

  const user = me.data;
  // `0.00` is the API's answer for an account nobody has rated; it is not a
  // score to print. Anything above it is an average of real ratings.
  const average = standing.data?.trust_score_components?.rating_average;
  const ratingAverage =
    average !== undefined && Number(average) > 0 ? average : null;
  const isPending = me.isPending || standing.isPending;
  const error = me.error ?? standing.error;
  const isRefreshing = me.isRefetching || standing.isRefetching;

  const refresh = () => {
    void me.refetch();
    void standing.refetch();
  };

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
      <TabHeader inset={false} title="Profile" />

      {isPending ? <StatusBlock variant="loading" /> : null}

      {error ? (
        <StatusBlock
          variant="error"
          inline
          title="Your profile could not be loaded"
          body={describeError(error)}
          retryLabel="Try again"
          onRetry={refresh}
        />
      ) : null}

      {!isPending && !error && !user ? (
        <StatusBlock
          variant="error"
          inline
          title="Your profile could not be loaded"
          body="Your profile could not be loaded."
          retryLabel="Try again"
          onRetry={refresh}
        />
      ) : null}

        {user ? (
          <>
            <Stagger index={0}>
              <StyledLinearGradient
                colors={[colors.primaryVariant, colors.primary, colors.primaryDark]}
                locations={[0, 0.55, 1]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 1 }}
                className="items-center gap-4 rounded-2xl p-5"
              >
                <Pressable
                  onPress={() =>
                    openAvatarHero(
                      {
                        kind: "avatar",
                        photoUrl: user.photo_url,
                        initial: user.username.slice(0, 1).toUpperCase(),
                      },
                      () => router.push("/my-profile"),
                    )
                  }
                  accessibilityRole="button"
                  accessibilityLabel="Edit your profile"
                  hitSlop={4}
                >
                  <Box
                    ref={avatarRef}
                    collapsable={false}
                    className="h-24 w-24"
                  >
                    {user.photo_url ? (
                      <StyledImage
                        source={{ uri: user.photo_url }}
                        className="h-24 w-24 rounded-full border-[3px] border-background bg-secondary"
                        contentFit="cover"
                        transition={150}
                        accessibilityLabel="Your profile photo"
                      />
                    ) : (
                      <Box className="h-24 w-24 items-center justify-center rounded-full border-[3px] border-background bg-background/20">
                        <Text size="4xl" bold className="text-primary-foreground">
                          {user.username.slice(0, 1).toUpperCase()}
                        </Text>
                      </Box>
                    )}
                    <Box className="absolute -bottom-1.5 items-center justify-center self-center rounded-full border border-primary-variant bg-background px-2.5 py-0.5">
                      <RollingNumber
                        value={standing.data?.level ?? user.level}
                        format={(level) => `Lv.${level}`}
                        size="2xs"
                        bold
                        className="text-[10px] text-primary"
                        accessibilityLabel={`Level ${
                          standing.data?.level ?? user.level
                        }`}
                      />
                    </Box>
                  </Box>
                </Pressable>

              <VStack space="xs" className="items-center">
                <Heading
                  size="2xl"
                  bold
                  className="text-center tracking-tight text-primary-foreground"
                  numberOfLines={1}
                >
                  {user.username}
                </Heading>
                <Text
                  size="xs"
                  className="text-center text-primary-foreground/85"
                  numberOfLines={1}
                >
                  {user.email}
                </Text>
              </VStack>

              <HStack className="flex-wrap items-center justify-center gap-2">
                {/*
                  The Trust Score is the platform's own verdict on an account,
                  which is what the design's role line is doing — naming who
                  somebody is to other users. It is a decimal string, so it is
                  printed as one rather than parsed into a float.
                */}
                <HStack className="items-center gap-1.5 rounded-full border border-background/35 bg-background/20 px-3 py-1.5">
                  <Ionicons
                    name="shield-checkmark-outline"
                    size={14}
                    color={colors.background}
                  />
                  <RollingNumber
                    value={Number(user.trust_score)}
                    format={(score) => `Trust ${score.toFixed(2)}`}
                    placeholder={`Trust ${user.trust_score}`}
                    size="xs"
                    className="text-primary-foreground"
                    accessibilityLabel={`Trust score ${user.trust_score}`}
                  />
                </HStack>
                <HStack className="items-center gap-1.5 rounded-full border border-background/35 bg-background/20 px-3 py-1.5">
                  <Ionicons name="flash-outline" size={14} color={colors.background} />
                  <RollingNumber
                    value={standing.data?.xp}
                    format={(xp) => `${xp.toLocaleString("id-ID")} XP`}
                    placeholder="— XP"
                    size="xs"
                    className="text-primary-foreground"
                    accessibilityLabel={
                      standing.data ? `${standing.data.xp} XP` : "XP unavailable"
                    }
                  />
                </HStack>
                {/*
                  The average of the ratings received (E-38), from the same
                  recomputation that produces the Trust Score. Hidden at `0.00`:
                  that is what the API reports for an account nobody has rated,
                  and "Rating 0.00" would read as a score somebody gave.
                */}
                {ratingAverage !== null ? (
                  <HStack className="items-center gap-1.5 rounded-full border border-background/35 bg-background/20 px-3 py-1.5">
                    <Ionicons name="star" size={14} color={colors.background} />
                    <Text size="xs" className="text-primary-foreground">
                      Rating {ratingAverage} / {RATING_SCORES.length}
                    </Text>
                  </HStack>
                ) : null}
              </HStack>
              </StyledLinearGradient>
            </Stagger>

            {/*
              Hidden while the read is in flight or has failed. Rendering the
              section empty in either case would state "no achievements" on the
              strength of a response the screen never got — and an empty state
              that is really a failed request is the one thing a user cannot tell
              apart from a genuine one.
            */}
            {standing.isPending || standing.error ? null : (
              <Stagger index={1}>
                <SurfaceCard>
                <SectionHeader title="Achievements" />

                {standing.data && standing.data.badges.length > 0 ? (
                  <HStack space="sm" className="flex-wrap">
                    {standing.data.badges.map((badge) => (
                      <HStack
                        key={badge}
                        space="sm"
                        className="items-center rounded-full bg-accent px-3 py-2"
                      >
                        <Ionicons
                          name="checkmark-circle-outline"
                          size={14}
                          color={colors.primary}
                        />
                        <Text size="2xs" bold className="text-accent-foreground">
                          {badge}
                        </Text>
                      </HStack>
                    ))}
                  </HStack>
                ) : (
                  /*
                    No badge catalogue exists yet — the API answers `badges: []`
                    rather than inventing awards, so the section states what is
                    actually true instead of drawing locked pills for criteria
                    nobody has defined.
                  */
                  <Text size="sm" className="leading-relaxed text-tertiary-foreground">
                    No achievements yet. Complete your first quest to earn one.
                  </Text>
                )}
                </SurfaceCard>
              </Stagger>
            )}

            <Stagger index={2}>
              <VStack className="gap-3">
              <SectionHeader title="Account navigation" />

              {/*
                A real destination now, so the chevron is back: the row promises
                the screen it opens.
              */}
              <SurfaceCard padded={false} className="px-4">
                <NavRow
                  icon="person-outline"
                  title="My Profile"
                  subtitle="Edit account information"
                  onPress={() => router.push("/my-profile")}
                />
                <Box className="h-px bg-border" />
                <NavRow
                  icon="id-card-outline"
                  title="Identity Verification"
                  subtitle={VERIFICATION_LABELS[user.verification_status]}
                  onPress={() => router.push("/verification")}
                />
                <Box className="h-px bg-border" />
                <NavRow
                  icon="receipt-outline"
                  title="Transaction History"
                  subtitle="Your transaction details"
                  onPress={() => router.push("/statement")}
                />
                <Box className="h-px bg-border" />
                <NavRow
                  icon="business-outline"
                  title="Withdrawal Bank Account"
                  subtitle="Your withdrawal bank account details"
                  onPress={() => router.push("/bank-accounts")}
                />
                </SurfaceCard>
              </VStack>
            </Stagger>

            <Stagger index={3}>
              <SurfaceCard>
              <Fact label="Account" value={ACCOUNT_LABELS[user.account_status]} />
              <Box className="h-px bg-border" />
              <Fact label="Phone" value={user.phone_number} />
              <Box className="h-px bg-border" />
              {/*
                An em dash, not a zero: a count the screen never received is
                unknown, and "0 quests completed" is a claim about the account
                that a failed read has no standing to make.
              */}
              <Fact
                label="Quests completed"
                value={
                  standing.data ? String(standing.data.completed_quests) : "—"
                }
              />
              <Box className="h-px bg-border" />
                <Fact label="Member since" value={formatDate(user.created_at)} />
              </SurfaceCard>
            </Stagger>

            {user.verification_status !== "verified" ? (
              <Stagger index={4}>
                <Text size="sm" className="leading-relaxed text-tertiary-foreground">
                  Publishing and applying require a verified account. Verification
                  is performed by an administrator.
                </Text>
              </Stagger>
            ) : null}

            <Pressable
              className="flex-row items-center justify-center gap-2 rounded-full border border-border bg-card py-3.5"
              onPress={() => void signOut()}
              accessibilityRole="button"
              accessibilityLabel="Sign out"
            >
              <Ionicons name="log-out-outline" size={18} color={colors.error} />
              <Text size="sm" bold className="text-destructive">
                Sign out
              </Text>
            </Pressable>
          </>
        ) : null}
    </Screen>
  );
}

function NavRow({
  icon,
  title,
  subtitle,
  onPress,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  title: string;
  subtitle: string;
  /** Omitted when the row is informational: no handler, no chevron. */
  onPress?: () => void;
}) {
  const body = (
    <>
      <Box className="h-10 w-10 items-center justify-center rounded-full bg-accent">
        <Ionicons name={icon} size={20} color={colors.primary} />
      </Box>
      <VStack space="xs" className="flex-1 px-1">
        <Text size="sm" bold className="tracking-tight text-foreground">
          {title}
        </Text>
        <Text size="2xs" className="text-tertiary-foreground" numberOfLines={1}>
          {subtitle}
        </Text>
      </VStack>
      {onPress ? (
        <Ionicons name="chevron-forward" size={16} color={colors.textTertiary} />
      ) : null}
    </>
  );

  if (!onPress) {
    return <HStack className="items-center gap-3 py-3.5">{body}</HStack>;
  }

  return (
    <Pressable
      className="flex-row items-center gap-3 py-3.5"
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={title}
    >
      {body}
    </Pressable>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <HStack className="justify-between gap-4">
      <Text size="sm" className="text-muted-foreground">
        {label}
      </Text>
      <Text size="sm" bold className="shrink text-right text-foreground" numberOfLines={1}>
        {value}
      </Text>
    </HStack>
  );
}
