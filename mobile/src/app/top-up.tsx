import { Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import { useCreateTopUp } from "@/lib/queries";
import type { TopUp } from "@/lib/types";
import { LinearGradient } from "expo-linear-gradient";
import * as Linking from "expo-linking";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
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

/** The backend's floor and ceiling, mirrored so the button disables before a request. */
const MIN_AMOUNT = 10_000;
const MAX_AMOUNT = 10_000_000;

/**
 * Top up the wallet.
 *
 * The screen does not take a payment. It asks the backend for an invoice, opens
 * the gateway's hosted page for the actual card or e-wallet entry, and then
 * hands off to `/top-up-status` which polls until the gateway confirms.
 *
 * That shape is deliberate: card details never pass through this app, and the
 * balance changes only when the gateway tells the backend the money arrived.
 * Anything the screen showed before that would be a number the user could spend
 * and the ledger did not have.
 */
export default function TopUpScreen() {
  const [amount, setAmount] = useState<string>("");
  const createTopUp = useCreateTopUp();

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;
  const isInRange = numericAmount >= MIN_AMOUNT && numericAmount <= MAX_AMOUNT;

  const handleQuickSelect = (value: number) => {
    setAmount(value.toString());
  };

  const handlePay = () => {
    if (!isInRange || createTopUp.isPending) {
      return;
    }

    createTopUp.mutate(numericAmount, {
      onSuccess: (topUp: TopUp) => {
        // Opening the gateway page before navigating means the user lands on a
        // status screen that is already explaining where they just came from.
        void Linking.openURL(topUp.checkout_url);
        router.push({
          pathname: "/top-up-status",
          params: { id: topUp.id },
        });
      },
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

          <View style={styles.centerSection}>
            <TextInput
              style={styles.amountInput}
              keyboardType="numeric"
              placeholder="Min. Rp10.000"
              placeholderTextColor="rgba(30, 30, 30, 0.4)"
              value={numericAmount > 0 ? `Rp${formatRupiah(numericAmount).slice(3)}` : ""}
              onChangeText={(text) => {
                setAmount(text.replace(/\D/g, ""));
              }}
              textAlign="center"
              autoFocus
            />
            <Text style={styles.hint}>
              {numericAmount > 0 && numericAmount < MIN_AMOUNT
                ? `Minimum ${formatRupiah(MIN_AMOUNT)}`
                : numericAmount > MAX_AMOUNT
                  ? `Maximum ${formatRupiah(MAX_AMOUNT)}`
                  : "You will finish the payment in your bank or e-wallet app."}
            </Text>
          </View>

          <View style={styles.bottomSection}>
            <View style={styles.pillsRow}>
              {QUICK_AMOUNTS.map((value) => {
                const isSelected = numericAmount === value;
                return (
                  <Pressable
                    key={value}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => handleQuickSelect(value)}
                  >
                    <Text
                      style={[styles.pillText, isSelected && styles.pillTextActive]}
                    >
                      {formatRupiah(value)}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {createTopUp.isError ? (
              <Text style={styles.error}>{describeError(createTopUp.error)}</Text>
            ) : null}

            <Pressable
              onPress={handlePay}
              disabled={!isInRange || createTopUp.isPending}
              style={({ pressed }) => [
                styles.buttonWrapper,
                pressed && { opacity: 0.9 },
                (!isInRange || createTopUp.isPending) && { opacity: 0.5 },
              ]}
            >
              <LinearGradient
                colors={["#056DFF", "#3884FF"]}
                start={{ x: 0, y: 1 }}
                end={{ x: 0, y: 0 }}
                style={styles.gradientButton}
              >
                <View style={styles.innerShadow} pointerEvents="none" />
                {createTopUp.isPending ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text style={styles.buttonText}>Bayar Sekarang</Text>
                )}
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
  },
  contentContainer: {
    flexGrow: 1,
    paddingHorizontal: 24,
    paddingBottom: 24,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 16,
    gap: 12,
  },
  backButton: {
    width: 32,
    height: 32,
    alignItems: "center",
    justifyContent: "center",
  },
  backArrow: {
    fontSize: 22,
    color: "#1e1e1e",
  },
  headerTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  centerSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
  },
  amountInput: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 40,
    color: "#1e1e1e",
    width: "100%",
    paddingVertical: 8,
  },
  hint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 16,
  },
  bottomSection: {
    gap: 16,
  },
  pillsRow: {
    flexDirection: "row",
    gap: 8,
  },
  pill: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
    alignItems: "center",
  },
  pillActive: {
    backgroundColor: "#056DFF",
    borderColor: "#056DFF",
  },
  pillText: {
    fontFamily: Fonts.sans,
    fontWeight: "500",
    fontSize: 13,
    color: "#1e1e1e",
  },
  pillTextActive: {
    color: "#ffffff",
  },
  error: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#ff3b30",
    textAlign: "center",
  },
  buttonWrapper: {
    width: "100%",
  },
  gradientButton: {
    height: 54,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
  },
  innerShadow: {
    ...StyleSheet.absoluteFill,
  },
  buttonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 16,
    color: "#ffffff",
  },
});
