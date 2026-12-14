import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { ActivityIndicator, RefreshControl, ScrollView } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Box } from "@/components/ui/box";
import { StyledImage } from "@/components/ui/interop";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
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
    <SafeAreaView className="flex-1 bg-background" edges={["top"]}>
      <ScrollView
        contentContainerClassName="gap-6 px-5 pt-2 pb-8"
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={isRefreshing}
            onRefresh={refresh}
            tintColor={colors.primary}
          />
        }
      >
        <Text size="2xl" bold className="tracking-tight text-foreground">
          Profile
        </Text>

        {isPending ? <ActivityIndicator color={colors.primary} /> : null}

        {error ? (
          <VStack space="sm" className="rounded-2xl bg-destructive/10 p-4">
            <Text size="sm" className="text-destructive">
              {describeError(error)}
            </Text>
            <Button text="Try again" variant="outline" onPress={refresh} />
          </VStack>
        ) : null}

        {!isPending && !error && !user ? (
          <VStack space="sm" className="rounded-2xl bg-destructive/10 p-4">
            <Text size="sm" className="text-destructive">
              Your profile could not be loaded.
            </Text>
            <Button text="Try again" variant="outline" onPress={refresh} />
          </VStack>
        ) : null}

        {user ? (
          <>
            <VStack space="lg" className="items-center">
              <Box className="h-30 w-30">
                {user.photo_url ? (
                  <StyledImage
                    source={{ uri: user.photo_url }}
                    className="h-30 w-30 rounded-full border-[3px] border-primary bg-secondary"
                    contentFit="cover"
                    transition={150}
                    accessibilityLabel="Your profile photo"
                  />
                ) : (
                  <Box className="h-30 w-30 items-center justify-center rounded-full border-[3px] border-primary bg-accent">
                    <Text size="4xl" bold className="text-primary">
                      {user.username.slice(0, 1).toUpperCase()}
                    </Text>
                  </Box>
                )}
                <Box className="absolute -bottom-2.5 h-5 w-11 items-center justify-center self-center rounded-full border border-primary-variant bg-primary">
                  <Text className="text-[9px] font-bold text-primary-foreground">
                    Lv.{standing.data?.level ?? user.level}
                  </Text>
                </Box>
              </Box>

              <VStack space="xs" className="items-center">
                <Text
                  size="2xl"
                  bold
                  className="text-center tracking-tight text-foreground"
                  numberOfLines={1}
                >
                  {user.username}
                </Text>
                <Text size="sm" className="text-center text-muted-foreground" numberOfLines={1}>
                  {user.email}
                </Text>
                {/*
                  The Trust Score is the platform's own verdict on an account,
                  which is what the design's role line is doing — naming who
                  somebody is to other users. It is a decimal string, so it is
                  printed as one rather than parsed into a float.
                */}
                <HStack space="sm" className="items-center">
                  <Ionicons name="star-outline" size={14} color={colors.primary} />
                  <Text size="xs" className="text-primary">
                    Trust {user.trust_score}
                  </Text>
                </HStack>
                {/*
                  The average of the ratings received (E-38), from the same
                  recomputation that produces the Trust Score. Hidden at `0.00`:
                  that is what the API reports for an account nobody has rated,
                  and "Rating 0.00" would read as a score somebody gave.
                */}
                {ratingAverage !== null ? (
                  <HStack space="sm" className="items-center">
                    <Ionicons name="star" size={14} color={colors.warning} />
                    <Text size="xs" className="text-primary">
                      Rating {ratingAverage} dari {RATING_SCORES.length}
                    </Text>
                  </HStack>
                ) : null}
              </VStack>
            </VStack>

            {/*
              Hidden while the read is in flight or has failed. Rendering the
              section empty in either case would state "no achievements" on the
              strength of a response the screen never got — and an empty state
              that is really a failed request is the one thing a user cannot tell
              apart from a genuine one.
            */}
            {standing.isPending || standing.error ? null : (
              <VStack space="md">
                <Text size="md" className="tracking-tight text-foreground">
                  Achievements
                </Text>

                {standing.data && standing.data.badges.length > 0 ? (
                  <HStack space="md" className="flex-wrap">
                    {standing.data.badges.map((badge) => (
                      <HStack
                        key={badge}
                        space="sm"
                        className="items-center rounded-full bg-primary px-3 py-2.5"
                      >
                        <Ionicons
                          name="checkmark-circle-outline"
                          size={14}
                          color="#ffffff"
                        />
                        <Text size="2xs" className="text-primary-foreground">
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
              </VStack>
            )}

            <VStack space="md">
              <Text size="md" className="tracking-tight text-foreground">
                Account navigation
              </Text>

              {/*
                A real destination now, so the chevron is back: the row promises
                the screen it opens.
              */}
              <NavRow
                icon="person-outline"
                title="My Profile"
                subtitle="Edit account information"
                onPress={() => router.push("/my-profile")}
              />
              <NavRow
                icon="id-card-outline"
                title="Identity Verification"
                subtitle={VERIFICATION_LABELS[user.verification_status]}
                onPress={() => router.push("/verification")}
              />
              <NavRow
                icon="receipt-outline"
                title="Transaction History"
                subtitle="Your transaction details"
                onPress={() => router.push("/statement")}
              />
              <NavRow
                icon="business-outline"
                title="Withdrawal Bank Account"
                subtitle="Your withdrawal bank account details"
                onPress={() => router.push("/bank-accounts")}
              />
            </VStack>

            <VStack space="sm">
              <Fact label="Account" value={ACCOUNT_LABELS[user.account_status]} />
              <Fact label="Phone" value={user.phone_number} />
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
              <Fact label="Member since" value={formatDate(user.created_at)} />
            </VStack>

            {user.verification_status !== "verified" ? (
              <Text size="sm" className="leading-relaxed text-tertiary-foreground">
                Publishing and applying require a verified account. Verification
                is performed by an administrator.
              </Text>
            ) : null}

            <Pressable
              className="flex-row items-center justify-center gap-2 py-3"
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
      </ScrollView>
    </SafeAreaView>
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
      <Box className="h-10 w-10 items-center justify-center rounded-xl bg-accent">
        <Ionicons name={icon} size={25} color={colors.primary} />
      </Box>
      <VStack space="xs" className="flex-1 px-2">
        <Text size="sm" bold className="tracking-tight text-foreground">
          {title}
        </Text>
        <Text size="2xs" className="text-tertiary-foreground" numberOfLines={1}>
          {subtitle}
        </Text>
      </VStack>
      {onPress ? (
        <Ionicons name="chevron-forward" size={16} color={colors.primary} />
      ) : null}
    </>
  );

  if (!onPress) {
    return (
      <HStack className="items-center gap-3 border-b border-input py-2.5">
        {body}
      </HStack>
    );
  }

  return (
    <Pressable
      className="flex-row items-center gap-3 border-b border-input py-2.5"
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
