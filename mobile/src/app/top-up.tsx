import { Fonts } from "@/constants/theme";
import { LinearGradient } from "expo-linear-gradient";
import { router } from "expo-router";
import { useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

const QUICK_AMOUNTS = [15000, 25000, 50000];

export default function TopUpScreen() {
  const [amount, setAmount] = useState<string>("");

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;

  const formatRupiah = (val: number) => {
    return new Intl.NumberFormat("id-ID").format(val);
  };

  const handleQuickSelect = (val: number) => {
    setAmount(val.toString());
  };

  const handlePay = () => {
    router.push({
      pathname: "/qris",
      params: { amount: numericAmount || 15000 },
    });
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        style={styles.keyboardView}
      >
        <ScrollView
          style={styles.container}
          contentContainerStyle={styles.contentContainer}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
        >
          {/* Header */}
          <View style={styles.header}>
            <Pressable
              style={styles.backButton}
              onPress={() => router.back()}
              hitSlop={8}
            >
              <Text style={styles.backArrow}>←</Text>
            </Pressable>
            <Text style={styles.headerTitle}>Top Up Saldo</Text>
          </View>

          {/* Center Amount Display / Input */}
          <View style={styles.centerSection}>
            <TextInput
              style={styles.amountInput}
              keyboardType="numeric"
              placeholder="Min. Rp10,000"
              placeholderTextColor="rgba(30, 30, 30, 0.4)"
              value={
                numericAmount > 0 ? `Rp${formatRupiah(numericAmount)}` : ""
              }
              onChangeText={(text) => {
                const cleaned = text.replace(/\D/g, "");
                setAmount(cleaned);
              }}
              textAlign="center"
              autoFocus
            />
          </View>

          {/* Bottom Actions: Quick Pills + Bayar Sekarang Button */}
          <View style={styles.bottomSection}>
            {/* Quick Nominal Pills */}
            <View style={styles.pillsRow}>
              {QUICK_AMOUNTS.map((val) => {
                const isSelected = numericAmount === val;
                return (
                  <Pressable
                    key={val}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => handleQuickSelect(val)}
                  >
                    <Text
                      style={[
                        styles.pillText,
                        isSelected && styles.pillTextActive,
                      ]}
                    >
                      Rp{formatRupiah(val)}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {/* CTA Button: Bayar Sekarang */}
            <Pressable
              onPress={handlePay}
              style={({ pressed }) => [
                styles.buttonWrapper,
                pressed && { opacity: 0.9 },
              ]}
            >
              <LinearGradient
                colors={["#056DFF", "#3884FF"]}
                start={{ x: 0, y: 1 }}
                end={{ x: 0, y: 0 }}
                style={styles.gradientButton}
              >
                <View style={styles.innerShadow} pointerEvents="none" />
                <Text style={styles.buttonText}>Bayar Sekarang</Text>
              </LinearGradient>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  keyboardView: {
    flex: 1,
  },
  container: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  contentContainer: {
    flexGrow: 1,
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 32,
    gap: 20,
    justifyContent: "space-between",
  },
  // Header
  header: {
    width: "100%",
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    paddingVertical: 4,
  },
  backButton: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: "#056DFF",
    alignItems: "center",
    justifyContent: "center",
  },
  backArrow: {
    color: "#ffffff",
    fontSize: 16,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  headerTitle: {
    color: "#1e1e1e",
    fontSize: 20,
    fontWeight: "500",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
    lineHeight: 24,
  },
  // Center input
  centerSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    minHeight: 200,
  },
  amountInput: {
    width: "100%",
    fontSize: 36,
    fontWeight: "500",
    color: "#1e1e1e",
    fontFamily: Fonts?.sans,
    letterSpacing: -1.44,
    lineHeight: 44,
    textAlign: "center",
  },
  // Bottom Section
  bottomSection: {
    width: "100%",
    alignItems: "center",
    gap: 10,
  },
  pillsRow: {
    width: "100%",
    flexDirection: "row",
    gap: 10,
    paddingVertical: 4,
    alignItems: "center",
    justifyContent: "center",
  },
  pill: {
    flex: 1,
    paddingVertical: 6,
    paddingHorizontal: 12,
    borderRadius: 9999,
    height: 24,
    borderWidth: 1,
    borderColor: "#399bfc",
    backgroundColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
  },
  pillActive: {
    backgroundColor: "#056DFF",
    borderColor: "#056DFF",
  },
  pillText: {
    color: "#000000",
    fontSize: 12,
    fontWeight: "500",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.4,
    lineHeight: 12,
    textAlign: "center",
  },
  pillTextActive: {
    color: "#ffffff",
  },
  buttonWrapper: {
    width: "100%",
  },
  gradientButton: {
    width: "100%",
    height: 46,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#045EDE",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 14,
    paddingHorizontal: 24,
    overflow: "hidden",
  },
  innerShadow: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    height: 2.3,
    borderRadius: 999,
    backgroundColor: "#619EFF",
  },
  buttonText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "500",
    fontFamily: Fonts?.sans,
    letterSpacing: -0.56,
    lineHeight: 22,
  },
});
