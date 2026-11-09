import { QuestCard } from "@/components/quest-card";
import { RunningMissionCard } from "@/components/running-mission-card";
import { WalletBalance } from "@/components/wallet-balance";
import { Fonts } from "@/constants/theme";
import { Ionicons } from "@expo/vector-icons";
import { Image } from "expo-image";
import { router } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

export default function HomeScreen() {
  return (
    <SafeAreaView style={styles.safeArea} edges={["top"]}>
      <ScrollView
        style={styles.container}
        contentContainerStyle={styles.contentContainer}
        showsVerticalScrollIndicator={false}
      >
        {/* Top Header */}
        <View style={styles.header}>
          <View style={styles.userInfo}>
            <View style={styles.avatarWrapper}>
              <Image
                source={require("@/assets/images/avatar.png")}
                style={styles.avatar}
                contentFit="cover"
              />
              <View style={styles.levelBadge}>
                <Text style={styles.levelBadgeText}>Lv.4</Text>
              </View>
            </View>

            <View style={styles.userMeta}>
              <Text style={styles.userName} numberOfLines={1}>
                Gian Al Haritz Ueldy S.
              </Text>
              <View style={styles.roleTag}>
                <Text style={styles.roleText}>Quest Giver</Text>
              </View>
            </View>
          </View>

          <Pressable style={styles.notificationBtn} hitSlop={8}>
            <Ionicons name="notifications-outline" size={20} color="#1e1e1e" />
            <View style={styles.notificationDot} />
          </Pressable>
        </View>

        {/* Wallet Balance */}
        <WalletBalance onTopUp={() => router.push("/top-up")} />

        {/* Running Mission Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Running Mission</Text>
            <Pressable onPress={() => router.push("/history")}>
              <Text style={styles.sectionAction}>History</Text>
            </Pressable>
          </View>

          <RunningMissionCard />
        </View>

        {/* Quest Nearby Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeader}>
            <Text style={styles.sectionTitle}>Quest Nearby</Text>
            <Pressable onPress={() => router.push("/explore")}>
              <Text style={styles.sectionAction}>Maps</Text>
            </Pressable>
          </View>

          <QuestCard />
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  container: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  contentContainer: {
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 32,
    gap: 20,
  },
  // Top Header
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 4,
  },
  userInfo: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    flex: 1,
  },
  avatarWrapper: {
    position: "relative",
    width: 52,
    height: 52,
  },
  avatar: {
    width: 52,
    height: 52,
    borderRadius: 26,
    borderWidth: 2,
    borderColor: "#056DFF",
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
  userMeta: {
    flex: 1,
    gap: 2,
  },
  userName: {
    fontSize: 14,
    fontWeight: "600",
    color: "#1e1e1e",
    fontFamily: Fonts?.sans,
  },
  roleTag: {
    alignSelf: "flex-start",
  },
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
    position: "relative",
  },
  notificationDot: {
    position: "absolute",
    top: 9,
    right: 10,
    width: 7,
    height: 7,
    borderRadius: 4,
    backgroundColor: "#056DFF",
  },
  // Section common
  section: {
    gap: 12,
  },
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
});
