import { Fonts } from "@/constants/theme";
import { Pressable, StyleSheet, Text, View } from "react-native";

export interface RunningMission {
  title: string;
  bounty: string;
  /**
   * The other party on the quest — its Quest Giver, from the Adventurer's side.
   *
   * Not the adventurer: the quest payload carries no accepted-adventurer field, so
   * a card that claimed to name one could only print the caller, and the caller
   * reading their own name is not information. The Quest Giver is the name the
   * payload does carry, and the one the person doing the work needs.
   */
  questGiver: string;
  remainingTime: string;
}

export interface RunningMissionCardProps {
  mission?: RunningMission;
  onChat?: () => void;
  onDetails?: () => void;
}

const DEFAULT_MISSION: RunningMission = {
  title: "Bersihkan Rumah",
  bounty: "Rp50,000",
  questGiver: "Budi Saputra",
  remainingTime: "01:45:20",
};

export function RunningMissionCard({
  mission = DEFAULT_MISSION,
  onChat,
  onDetails,
}: RunningMissionCardProps) {
  return (
    <View style={styles.card}>
      {/* Top Metadata */}
      <View style={styles.topRow}>
        <View>
          <Text style={styles.bounty}>{mission.bounty}</Text>
          <Text style={styles.counterpart}>
            Quest Giver: {mission.questGiver}
          </Text>
        </View>

        <View style={styles.timerContainer}>
          <View style={styles.timerHeader}>
            <Text style={styles.timerLabel}>Remaining Time</Text>
          </View>
          <Text style={styles.timerValue}>{mission.remainingTime}</Text>
        </View>
      </View>

      {/* Mission Title */}
      <Text style={styles.title}>{mission.title}</Text>

      {/* Action Buttons */}
      <View style={styles.actions}>
        <Pressable style={styles.button} onPress={onChat}>
          <Text style={styles.buttonText}>Chat</Text>
        </Pressable>
        <Pressable style={styles.button} onPress={onDetails}>
          <Text style={styles.buttonText}>Details</Text>
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: "#056DFF",
    borderRadius: 32,
    padding: 22,
    gap: 16,
    height: 300,
    justifyContent: "space-between",
  },
  topRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    justifyContent: "space-between",
  },
  bounty: {
    fontSize: 20,
    fontWeight: "500",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.5,
  },
  counterpart: {
    fontSize: 12,
    color: "#ffffff",
    fontWeight: "500",
    fontFamily: Fonts?.sans,
    marginTop: 4,
  },
  timerContainer: {
    gap: 4,
    alignItems: "flex-end",
  },
  timerHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
  },
  timerLabel: {
    fontSize: 12,
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  timerValue: {
    fontSize: 12,
    fontWeight: "500",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
    marginTop: 2,
  },
  title: {
    fontSize: 42,
    fontWeight: "600",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.8,
    lineHeight: 50,
    maxWidth: 200,
  },
  actions: {
    flexDirection: "row",
    gap: 10,
    marginTop: 4,
  },
  button: {
    flex: 1,
    height: 44,
    backgroundColor: "#ffffff",
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonText: {
    color: "#056DFF",
    fontSize: 14,
    fontWeight: "600",
    fontFamily: Fonts?.sans,
  },
});
