import { Fonts } from "@/constants/theme";
import { Ionicons } from "@expo/vector-icons";
import { Image } from "expo-image";
import { Pressable, StyleSheet, Text, View } from "react-native";

export interface QuestCreator {
  name: string;
  role: string;
  level?: string;
  avatar?: any;
}

export interface QuestItem {
  id?: string;
  title: string;
  status?: string;
  postedAt?: string;
  creator: QuestCreator;
  location: string;
  scheduledTime: string;
  applicantsCount: number | string;
  bounty: string;
}

export interface QuestCardProps {
  quest?: QuestItem;
  onPress?: () => void;
  onOptionsPress?: () => void;
}

const DEFAULT_QUEST: QuestItem = {
  title: "Angkatin Galon",
  status: "Active",
  postedAt: "Posted 2h ago",
  creator: {
    name: "Gian Al Haritz Ueldy S.",
    role: "Quest Giver",
    level: "Lv.4",
  },
  location: "Karang Joang",
  scheduledTime: "Hari ini, 4:00 PM",
  applicantsCount: "12 applicants",
  bounty: "Rp 50.000",
};

export function QuestCard({
  quest = DEFAULT_QUEST,
  onPress,
  onOptionsPress,
}: QuestCardProps) {
  const avatarSource =
    quest.creator.avatar || require("@/assets/images/avatar.png");

  return (
    <Pressable style={styles.card} onPress={onPress}>
      {/* Card Header Status */}
      <View style={styles.cardHeader}>
        <View style={styles.statusGroup}>
          <View style={styles.activeBadge}>
            <View style={styles.activeDot} />
            <Text style={styles.activeText}>{quest.status || "Active"}</Text>
          </View>
          {quest.postedAt ? (
            <Text style={styles.postedTime}>{quest.postedAt}</Text>
          ) : null}
        </View>

        <Pressable hitSlop={8} onPress={onOptionsPress}>
          <Ionicons name="ellipsis-horizontal" size={18} color="#8e8e93" />
        </Pressable>
      </View>

      {/* Quest Description */}
      <Text style={styles.questTitle}>{quest.title}</Text>

      {/* Creator Row */}
      <View style={styles.creatorRow}>
        <View style={styles.miniAvatarWrapper}>
          <Image
            source={avatarSource}
            style={styles.miniAvatar}
            contentFit="cover"
          />
          {quest.creator.level ? (
            <View style={styles.miniLevelBadge}>
              <Text style={styles.miniLevelText}>{quest.creator.level}</Text>
            </View>
          ) : null}
        </View>

        <View style={styles.creatorMeta}>
          <Text style={styles.creatorName}>{quest.creator.name}</Text>
          <Text style={styles.creatorRole}>{quest.creator.role}</Text>
        </View>
      </View>

      {/* Location & Time Info */}
      <View style={styles.metaRow}>
        <View style={styles.metaItem}>
          <Ionicons name="location-sharp" size={14} color="#056DFF" />
          <Text style={styles.locationText}>{quest.location}</Text>
        </View>

        <View style={styles.metaItem}>
          <Ionicons name="time-outline" size={14} color="#8e8e93" />
          <Text style={styles.timeText}>{quest.scheduledTime}</Text>
        </View>
      </View>

      {/* Card Footer: Applicants & Bounty */}
      <View style={styles.cardFooter}>
        <View style={styles.applicantsGroup}>
          <Ionicons name="people-outline" size={16} color="#8e8e93" />
          <Text style={styles.applicantsText}>
            {typeof quest.applicantsCount === "number"
              ? `${quest.applicantsCount} applicants`
              : quest.applicantsCount}
          </Text>
        </View>

        <View style={styles.bountyBadge}>
          <Text style={styles.bountyText}>{quest.bounty}</Text>
        </View>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: "#ffffff",
    borderRadius: 18,
    borderWidth: 1,
    borderColor: "#ededed",
    padding: 16,
    gap: 12,
  },
  cardHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  statusGroup: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  activeBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "#e8f0fe",
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  activeDot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: "#056DFF",
  },
  activeText: {
    color: "#056DFF",
    fontSize: 12,
    fontWeight: "600",
    fontFamily: Fonts?.sans,
  },
  postedTime: {
    fontSize: 12,
    color: "#8e8e93",
    fontFamily: Fonts?.sans,
  },
  questTitle: {
    fontSize: 17,
    fontWeight: "600",
    color: "#1e1e1e",
    fontFamily: Fonts?.sans,
    lineHeight: 22,
  },
  creatorRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  miniAvatarWrapper: {
    position: "relative",
    width: 36,
    height: 36,
  },
  miniAvatar: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 1.5,
    borderColor: "#056DFF",
  },
  miniLevelBadge: {
    position: "absolute",
    bottom: -2,
    right: -2,
    backgroundColor: "#056DFF",
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#3884FF",
    paddingHorizontal: 4,
    paddingVertical: 0.5,
  },
  miniLevelText: {
    color: "#ffffff",
    fontSize: 7.5,
    fontWeight: "700",
  },
  creatorMeta: {
    gap: 2,
  },
  creatorName: {
    fontSize: 12,
    fontWeight: "600",
    color: "#1e1e1e",
    fontFamily: Fonts?.sans,
  },
  creatorRole: {
    fontSize: 12,
    fontWeight: "600",
    color: "#056DFF",
    fontFamily: Fonts?.sans,
  },
  metaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 16,
    paddingTop: 2,
  },
  metaItem: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
  },
  locationText: {
    fontSize: 12,
    fontWeight: "600",
    color: "#056DFF",
    fontFamily: Fonts?.sans,
  },
  timeText: {
    fontSize: 12,
    color: "#8e8e93",
    fontFamily: Fonts?.sans,
  },
  cardFooter: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: "#f5f5f7",
  },
  applicantsGroup: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  applicantsText: {
    fontSize: 13,
    color: "#8e8e93",
    fontFamily: Fonts?.sans,
  },
  bountyBadge: {
    backgroundColor: "#056DFF",
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 6,
  },
  bountyText: {
    color: "#ffffff",
    fontSize: 12,
    fontWeight: "500",
    fontFamily: Fonts?.sans,
  },
});
