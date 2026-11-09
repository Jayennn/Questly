import { Fonts } from "@/constants/theme";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { Pressable, StyleSheet, Text, View } from "react-native";

export interface WalletBalanceProps {
  balance?: string;
  label?: string;
  onTopUp?: () => void;
  onWithdraw?: () => void;
}

export function WalletBalance({
  balance = "Rp 1.450.000",
  label = "Balance",
  onTopUp,
  onWithdraw,
}: WalletBalanceProps) {
  return (
    <LinearGradient
      colors={["#056DFF", "#3884FF"]}
      start={{ x: 0, y: 1 }}
      end={{ x: 0, y: 0 }}
      style={styles.card}
    >
      {/* Header: Label & Wallet Icon */}
      <View style={styles.header}>
        <Text style={styles.label}>{label}</Text>
        <Ionicons name="wallet-outline" size={18} color="#ffffff" />
      </View>

      {/* Main Balance Display */}
      <Text style={styles.balance}>{balance}</Text>

      {/* Actions Row: Isi Saldo & Tarik Dana */}
      <View style={styles.actionsRow}>
        <Pressable style={styles.actionPill} onPress={onTopUp} hitSlop={4}>
          <Ionicons name="add-circle-outline" size={14} color="#ffffff" />
          <Text style={styles.actionText}>Isi Saldo</Text>
        </Pressable>

        <Pressable style={styles.actionPill} onPress={onWithdraw} hitSlop={4}>
          <Ionicons name="arrow-up-outline" size={14} color="#ffffff" />
          <Text style={styles.actionText}>Tarik Dana</Text>
        </Pressable>
      </View>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  card: {
    width: "100%",
    borderRadius: 18,
    padding: 20,
    gap: 16,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  label: {
    fontSize: 12,
    fontWeight: "500",
    color: "rgba(255, 255, 255, 0.8)",
    fontFamily: Fonts?.sans,
  },
  balance: {
    fontSize: 24,
    fontWeight: "700",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.5,
  },
  actionsRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
  },
  actionPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "rgba(255, 255, 255, 0.18)",
    paddingVertical: 6,
    paddingHorizontal: 14,
    borderRadius: 999,
  },
  actionText: {
    fontSize: 12,
    fontWeight: "500",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
});
