import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Button } from "@/components/ui/button";
import { colors, Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  ACCOUNT_LABELS,
  VERIFICATION_LABELS,
  formatDate,
} from "@/lib/format";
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
    <SafeAreaView style={styles.container} edges={["top"]}>
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={isRefreshing}
            onRefresh={refresh}
            tintColor={colors.primary}
          />
        }
      >
        <Text style={styles.title}>Profile</Text>

        {isPending ? <ActivityIndicator color={colors.primary} /> : null}

        {error ? (
          <View style={styles.errorCard}>
            <Text style={styles.errorText}>{describeError(error)}</Text>
            <Button text="Try again" variant="outline" onPress={refresh} />
          </View>
        ) : null}

        {user ? (
          <>
            <View style={styles.hero}>
              <View style={styles.avatarContainer}>
                <View style={styles.avatar}>
                  <Text style={styles.avatarText}>
                    {user.username.slice(0, 1).toUpperCase()}
                  </Text>
                </View>
                <View style={styles.levelBadge}>
                  <Text style={styles.levelBadgeText}>
                    Lv.{standing.data?.level ?? user.level}
                  </Text>
                </View>
              </View>

              <View style={styles.identity}>
                <Text style={styles.name} numberOfLines={1}>
                  {user.username}
                </Text>
                <Text style={styles.email} numberOfLines={1}>
                  {user.email}
                </Text>
                {/*
                  The Trust Score is the platform's own verdict on an account,
                  which is what the design's role line is doing — naming who
                  somebody is to other users. It is a decimal string, so it is
                  printed as one rather than parsed into a float.
                */}
                <View style={styles.standingRow}>
                  <Ionicons name="star-outline" size={14} color={colors.primary} />
                  <Text style={styles.standingText}>
                    Trust {user.trust_score}
                  </Text>
                </View>
                {/*
                  The average of the ratings received (E-38), from the same
                  recomputation that produces the Trust Score. Hidden at `0.00`:
                  that is what the API reports for an account nobody has rated,
                  and "Rating 0.00" would read as a score somebody gave.
                */}
                {ratingAverage !== null ? (
                  <View style={styles.standingRow}>
                    <Ionicons name="star" size={14} color={colors.warning} />
                    <Text style={styles.standingText}>
                      Rating {ratingAverage} dari {RATING_SCORES.length}
                    </Text>
                  </View>
                ) : null}
              </View>
            </View>

            {/*
              Hidden while the read is in flight or has failed. Rendering the
              section empty in either case would state "no achievements" on the
              strength of a response the screen never got — and an empty state
              that is really a failed request is the one thing a user cannot tell
              apart from a genuine one.
            */}
            {standing.isPending || standing.error ? null : (
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Achievements</Text>

                {standing.data && standing.data.badges.length > 0 ? (
                  <View style={styles.badgeGrid}>
                    {standing.data.badges.map((badge) => (
                      <View key={badge} style={[styles.badge, styles.badgeEarned]}>
                        <Ionicons
                          name="checkmark-circle-outline"
                          size={14}
                          color="#ffffff"
                        />
                        <Text style={[styles.badgeText, styles.badgeTextEarned]}>
                          {badge}
                        </Text>
                      </View>
                    ))}
                  </View>
                ) : (
                  /*
                    No badge catalogue exists yet — the API answers `badges: []`
                    rather than inventing awards, so the section states what is
                    actually true instead of drawing locked pills for criteria
                    nobody has defined.
                  */
                  <Text style={styles.emptyNote}>
                    No achievements yet. Complete your first quest to earn one.
                  </Text>
                )}
              </View>
            )}

            <View style={styles.section}>
              <Text style={styles.sectionTitle}>Account navigation</Text>

              {/*
                A real destination now, so the chevron is back: the row promises
                the screen it opens.
              */}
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
                onPress={() => router.push("/withdraw")}
              />
            </View>

            <View style={styles.facts}>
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
            </View>

            {user.verification_status !== "verified" ? (
              <Text style={styles.note}>
                Publishing and applying require a verified account. Verification
                is performed by an administrator.
              </Text>
            ) : null}

            <Pressable
              style={styles.signOut}
              onPress={() => void signOut()}
              accessibilityRole="button"
              accessibilityLabel="Sign out"
            >
              <Ionicons name="log-out-outline" size={18} color={colors.error} />
              <Text style={styles.signOutText}>Sign out</Text>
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
      <View style={styles.navIcon}>
        <Ionicons name={icon} size={25} color={colors.primary} />
      </View>
      <View style={styles.navContent}>
        <Text style={styles.navTitle}>{title}</Text>
        <Text style={styles.navSubtitle} numberOfLines={1}>
          {subtitle}
        </Text>
      </View>
      {onPress ? (
        <Ionicons name="chevron-forward" size={16} color={colors.primary} />
      ) : null}
    </>
  );

  if (!onPress) {
    return <View style={styles.navRow}>{body}</View>;
  }

  return (
    <Pressable
      style={styles.navRow}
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
    <View style={styles.factRow}>
      <Text style={styles.factLabel}>{label}</Text>
      <Text style={styles.factValue} numberOfLines={1}>
        {value}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  content: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 32, gap: 24 },
  title: {
    fontSize: 20,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
  },
  hero: { alignItems: "center", gap: 16 },
  avatarContainer: { width: 120, height: 120 },
  avatar: {
    width: 120,
    height: 120,
    borderRadius: 60,
    backgroundColor: colors.primaryLight,
    borderWidth: 3,
    borderColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  avatarText: {
    fontSize: 44,
    fontWeight: "600",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
  // Sits on the avatar's lower edge, exactly as drawn: the badge overflows the
  // 120px container rather than being pushed inside it.
  levelBadge: {
    position: "absolute",
    bottom: -10,
    alignSelf: "center",
    width: 44,
    height: 20,
    borderRadius: 999,
    backgroundColor: colors.primary,
    borderWidth: 1.5,
    borderColor: colors.primaryVariant,
    alignItems: "center",
    justifyContent: "center",
  },
  levelBadgeText: {
    fontSize: 9,
    fontWeight: "700",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  identity: { alignItems: "center", gap: 4 },
  name: {
    fontSize: 22,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.88,
    textAlign: "center",
  },
  email: {
    fontSize: 13,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
    textAlign: "center",
  },
  standingRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  standingText: {
    fontSize: 12,
    color: colors.primary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.48,
  },
  section: { gap: 12 },
  sectionTitle: {
    fontSize: 16,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.64,
  },
  badgeGrid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  badge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderRadius: 9999,
  },
  badgeEarned: { backgroundColor: colors.primary },
  badgeText: {
    fontSize: 11,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.44,
  },
  badgeTextEarned: { color: "#ffffff" },
  emptyNote: {
    fontSize: 13,
    lineHeight: 19,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  navRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: "#e5e7ec",
  },
  navIcon: {
    width: 40,
    height: 40,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  navContent: { flex: 1, gap: 2, paddingHorizontal: 8 },
  navTitle: {
    fontSize: 12,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.48,
  },
  navSubtitle: {
    fontSize: 10,
    lineHeight: 15,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
  },
  facts: { gap: 8 },
  factRow: { flexDirection: "row", justifyContent: "space-between", gap: 16 },
  factLabel: {
    fontSize: 13,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  factValue: {
    flexShrink: 1,
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    textAlign: "right",
  },
  note: {
    fontSize: 13,
    lineHeight: 19,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  errorCard: {
    gap: 10,
    padding: 16,
    borderRadius: 16,
    backgroundColor: "#ffe6e5",
  },
  errorText: {
    fontSize: 13,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  signOut: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingVertical: 12,
  },
  signOutText: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
});
