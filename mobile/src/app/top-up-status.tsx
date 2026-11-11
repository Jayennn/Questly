import { Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import { useTopUpStatus } from "@/lib/queries";
import type { TopUpStatus } from "@/lib/types";
import { LinearGradient } from "expo-linear-gradient";
import * as Linking from "expo-linking";
import { router, useLocalSearchParams } from "expo-router";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

/**
 * Waiting room for a top-up.
 *
 * The payment happens on the gateway's page, so this screen cannot know whether
 * it worked — it polls the backend, which knows because the gateway called it
 * back. Nothing here credits anything: it only reports.
 *
 * `paid` is the only state that claims money arrived. A pending top-up stays
 * pending until the gateway says otherwise, however long the user stared at the
 * success page.
 */

const COPY: Record<TopUpStatus, { title: string; body: string }> = {
  pending: {
    title: "Waiting for payment",
    body: "Finish the payment in your bank or e-wallet app. This screen updates on its own.",
  },
  paid: {
    title: "Top-up successful",
    body: "The money is in your wallet.",
  },
  expired: {
    title: "Invoice expired",
    body: "The payment window closed before it was paid. Nothing was charged.",
  },
  failed: {
    title: "Top-up failed",
    body: "The invoice could not be created. Nothing was charged.",
  },
};

export default function TopUpStatusScreen() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const topUp = useTopUpStatus(id ?? null);

  const status = topUp.data?.status;
  const copy = status ? COPY[status] : COPY.pending;

  return (
    <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
      <View style={styles.container}>
        <View style={styles.center}>
          {status === "paid" ? (
            <Text style={styles.mark}>✓</Text>
          ) : topUp.isError ? (
            <Text style={styles.mark}>!</Text>
          ) : (
            <ActivityIndicator size="large" color="#056DFF" />
          )}

          <Text style={styles.title}>{copy.title}</Text>
          <Text style={styles.body}>
            {topUp.isError ? describeError(topUp.error) : copy.body}
          </Text>

          {topUp.data ? (
            <View style={styles.summary}>
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Amount</Text>
                <Text style={styles.summaryValue}>
                  {formatRupiah(Number(topUp.data.paid_amount ?? topUp.data.amount))}
                </Text>
              </View>
              {topUp.data.payment_channel ? (
                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Paid with</Text>
                  <Text style={styles.summaryValue}>
                    {topUp.data.payment_channel}
                  </Text>
                </View>
              ) : null}
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Reference</Text>
                <Text style={styles.summaryValue} numberOfLines={1}>
                  {topUp.data.id.slice(0, 8).toUpperCase()}
                </Text>
              </View>
            </View>
          ) : null}
        </View>

        {status === "pending" && topUp.data?.checkout_url ? (
          <Pressable
            style={styles.secondary}
            onPress={() => void Linking.openURL(topUp.data!.checkout_url)}
          >
            <Text style={styles.secondaryText}>Reopen payment page</Text>
          </Pressable>
        ) : null}

        <Pressable
          onPress={() => router.replace("/(tabs)")}
          style={({ pressed }) => [styles.wrapper, pressed && { opacity: 0.9 }]}
        >
          <LinearGradient
            colors={["#056DFF", "#3884FF"]}
            start={{ x: 0, y: 1 }}
            end={{ x: 0, y: 0 }}
            style={styles.button}
          >
            <Text style={styles.buttonText}>
              {status === "paid" ? "Back to home" : "Close"}
            </Text>
          </LinearGradient>
        </Pressable>
      </View>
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
    paddingHorizontal: 24,
    paddingBottom: 24,
  },
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
  },
  mark: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 44,
    color: "#34c759",
  },
  title: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 20,
    color: "#1e1e1e",
    textAlign: "center",
  },
  body: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    color: "#8e8e93",
    textAlign: "center",
    lineHeight: 20,
    paddingHorizontal: 12,
  },
  summary: {
    width: "100%",
    marginTop: 20,
    padding: 16,
    borderRadius: 16,
    backgroundColor: "#f2f2f7",
    gap: 10,
  },
  summaryRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 12,
  },
  summaryLabel: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
  },
  summaryValue: {
    fontFamily: Fonts.sans,
    fontWeight: "500",
    fontSize: 13,
    color: "#1e1e1e",
    flexShrink: 1,
  },
  secondary: {
    alignItems: "center",
    paddingVertical: 12,
  },
  secondaryText: {
    fontFamily: Fonts.sans,
    fontWeight: "500",
    fontSize: 14,
    color: "#056DFF",
  },
  wrapper: {
    width: "100%",
  },
  button: {
    height: 54,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 16,
    color: "#ffffff",
  },
});
