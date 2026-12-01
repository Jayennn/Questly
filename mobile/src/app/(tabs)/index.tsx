import { QuestCard } from "@/components/quest-card";
import { RunningMissionCard } from "@/components/running-mission-card";
import { WalletBalance } from "@/components/wallet-balance";
import { Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  CATEGORY_LABELS,
  VERIFICATION_LABELS,
  formatRelative,
  formatRemaining,
  formatRupiah,
  formatSchedule,
} from "@/lib/format";
import { currentPosition } from "@/lib/location";
import { useGuild, useMe, useQuestHistory, useWallet } from "@/lib/queries";
import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

/**
 * Home: who you are, what you are running, and what is nearby.
 *
 * Every value here comes from the API. The card shows `available_balance` rather
 * than the total, because held funds are committed to quests that have not
 * finished and cannot be spent. The notification affordance has no endpoint, so
 * it stays inert rather than showing an invented number.
 */
export default function HomeScreen() {
  const { data: me } = useMe();
  const { data: working } = useQuestHistory("assigned");
  const { data: wallet } = useWallet();

  const [position, setPosition] = useState<{
    latitude: number;
    longitude: number;
    source: "device" | "fallback";
  } | null>(null);

  // The Guild answers 400 without coordinates, so the query waits for a position
  // rather than firing and failing once.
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

  const guild = useGuild(position);

  /*
    A quest is "running" while it is accepted but not yet paid, and the card shows
    the one the caller is working on — `scope=assigned`, where the caller is the
    Adventurer.

    Not `scope=mine`: on that side `quest_giver` is the caller, so a card that
    names the other party would print the caller's own name. The payload carries no
    accepted-adventurer field, which is why the card names the Quest Giver and this
    reads the assigned side. The first page is enough: a quest in flight is recent
    by definition, and the card is a shortcut into the list rather than a full read
    of it.
  */
  const running = working?.pages[0]?.results.find(
    (quest) => quest.status === "accepted" || quest.status === "in_progress",
  );

  const nearby = guild.data?.results ?? [];

  return (
    <SafeAreaView style={styles.safeArea} edges={["top"]}>
      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.contentContainer}
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.header}>
          <View style={styles.userInfo}>
            <View style={styles.avatarWrapper}>
              <View style={styles.avatar}>
                <Text style={styles.avatarText}>
                  {(me?.username ?? "?").slice(0, 1).toUpperCase()}
                </Text>
              </View>
              {me ? (
                <View style={styles.levelBadge}>
                  <Text style={styles.levelBadgeText}>Lv.{me.level}</Text>
                </View>
              ) : null}
            </View>

            <View style={styles.userMeta}>
              <Text style={styles.userName} numberOfLines={1}>
                {me?.username ?? "Loading…"}
              </Text>
              {me ? (
                <View style={styles.roleTag}>
                  <Text style={styles.roleText}>
                    {VERIFICATION_LABELS[me.verification_status]}
                  </Text>
                </View>
              ) : null}
            </View>
          </View>

          <Pressable style={styles.notificationBtn} hitSlop={8}>
            <Ionicons name="notifications-outline" size={20} color="#1e1e1e" />
          </Pressable>
        </View>

        <WalletBalance
          balance={wallet ? formatRupiah(Number(wallet.available_balance)) : "—"}
          onTopUp={() => router.push("/top-up")}
          onWithdraw={() => router.push("/withdraw")}
        />

        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Running Mission</Text>
            <Pressable onPress={() => router.push("/history")}>
              <Text style={styles.sectionAction}>History</Text>
            </Pressable>
          </View>

          {running ? (
            <RunningMissionCard
              mission={{
                title: running.title,
                bounty: formatRupiah(running.payment_amount),
                questGiver: running.quest_giver.username,
                remainingTime: formatRemaining(running.expires_at),
              }}
            />
          ) : (
            <EmptyCard text="Nothing running right now." />
          )}
        </View>

        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Quest Nearby</Text>
            <Pressable onPress={() => router.push("/explore")}>
              <Text style={styles.sectionAction}>See all</Text>
            </Pressable>
          </View>

          {guild.isPending ? (
            <ActivityIndicator color="#056DFF" style={styles.spinner} />
          ) : null}

          {guild.error ? (
            <EmptyCard text={describeError(guild.error)} />
          ) : null}

          {!guild.isPending && !guild.error && nearby.length === 0 ? (
            <EmptyCard
              text={
                position?.source === "fallback"
                  ? "No open quests within 2 km of campus."
                  : "No open quests within 2 km of you."
              }
            />
          ) : null}

          {nearby.map((quest) => (
            <QuestCard
              key={quest.id}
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
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function EmptyCard({ text }: { text: string }) {
  return (
    <View style={styles.emptyCard}>
      <Text style={styles.emptyText}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: "#ffffff" },
  container: { flex: 1, backgroundColor: "#ffffff" },
  contentContainer: {
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 32,
    gap: 20,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 4,
  },
  userInfo: { flexDirection: "row", alignItems: "center", gap: 12, flex: 1 },
  avatarWrapper: { position: "relative", width: 52, height: 52 },
  avatar: {
    width: 52,
    height: 52,
    borderRadius: 26,
    borderWidth: 2,
    borderColor: "#056DFF",
    backgroundColor: "#056DFF",
    alignItems: "center",
    justifyContent: "center",
  },
  avatarText: {
    color: "#ffffff",
    fontSize: 20,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  levelBadge: {
    position: "absolute",
    bottom: -3,
    right: -2,
    backgroundColor: "#056DFF",
    borderWidth: 1.5,
    borderColor: "#3884FF",
    borderRadius: 999,
    paddingHorizontal: 6,
    paddingVertical: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  levelBadgeText: {
    color: "#ffffff",
    fontSize: 9,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  userMeta: { flex: 1, gap: 2 },
  userName: {
    fontSize: 14,
    fontWeight: "600",
    color: "#1e1e1e",
    fontFamily: Fonts?.sans,
  },
  roleTag: { alignSelf: "flex-start" },
  roleText: {
    fontSize: 11,
    fontWeight: "600",
    color: "#056DFF",
    fontFamily: Fonts?.sans,
  },
  notificationBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: "#f5f5f7",
    alignItems: "center",
    justifyContent: "center",
  },
  section: { gap: 12 },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  sectionTitle: {
    fontSize: 17,
    fontWeight: "600",
    color: "#1e1e1e",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.3,
  },
  sectionAction: {
    fontSize: 14,
    fontWeight: "600",
    color: "#056DFF",
    fontFamily: Fonts?.sans,
  },
  spinner: { marginVertical: 12 },
  emptyCard: {
    borderRadius: 18,
    borderWidth: 1,
    borderColor: "#ededed",
    padding: 20,
    backgroundColor: "#fafafa",
  },
  emptyText: {
    fontSize: 13,
    color: "#8e8e93",
    fontFamily: Fonts?.sans,
    textAlign: "center",
  },
});
