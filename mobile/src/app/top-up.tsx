import { Fonts } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import {
  useCreateTopUp,
  useSimulateTopUp,
  useTopUpStatus,
} from "@/lib/queries";
import type { TopUp } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  Image,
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
 * Two steps on one screen: pick an amount, then pay the QRIS code that appears.
 * The code is drawn here rather than on a page the gateway hosts, because the
 * whole point of QRIS is that the payer scans with the bank app already on their
 * phone — sending them to a web page would mean the code they need to scan is
 * behind a browser they have to switch away from.
 *
 * The screen never decides that money arrived. It asks for a code, shows it, and
 * polls until the backend reports what the gateway said. A balance shown as
 * credited before settlement would be a number the user could spend and the
 * ledger did not have.
 */
export default function TopUpScreen() {
  const [amount, setAmount] = useState<string>("");
  const [created, setCreated] = useState<TopUp | null>(null);
  const createTopUp = useCreateTopUp();
  const simulate = useSimulateTopUp();

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;
  const isInRange = numericAmount >= MIN_AMOUNT && numericAmount <= MAX_AMOUNT;

  // Poll only while a code is on screen and still payable.
  const { data: polled } = useTopUpStatus(
    created && created.status === "pending" ? created.id : null,
  );

  // The freshest row wins. Polled first, because it is the only source that can
  // observe the gateway settling on its own — but a terminal row the caller
  // already holds beats a stale poll result, which is why `paid` short-circuits.
  // Copied into state this would need an effect to sync, and an effect that
  // writes the value it reads is a render loop waiting to happen.
  const topUp =
    created && created.status !== "pending" ? created : (polled ?? created);

  const handlePay = () => {
    if (!isInRange || createTopUp.isPending) {
      return;
    }

    createTopUp.mutate(numericAmount, { onSuccess: setCreated });
  };

  const reset = () => {
    setCreated(null);
    setAmount("");
    createTopUp.reset();
    simulate.reset();
  };

  if (topUp) {
    return (
      <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
        <ScrollView
          style={styles.container}
          contentContainerStyle={styles.contentContainer}
          showsVerticalScrollIndicator={false}
        >
          <View style={styles.header}>
            <Pressable style={styles.backButton} onPress={reset} hitSlop={8}>
              <Text style={styles.backArrow}>←</Text>
            </Pressable>
            <Text style={styles.headerTitle}>Pembayaran</Text>
          </View>

          <View style={styles.qrSection}>
            {/* The amount is the question being answered while a code is on
                screen — "what am I paying?". Once it settled, the answer is in
                the balance, and repeating the figure above a success card only
                competes with it. */}
            {topUp.status !== "paid" ? (
              <>
                <Text style={styles.amountLabel}>Total</Text>
                <Text style={styles.amountValue}>
                  {formatRupiah(Number(topUp.amount))}
                </Text>
              </>
            ) : null}

            {topUp.status === "paid" ? (
              <View style={styles.paidBox}>
                <Ionicons name="checkmark-circle" size={44} color="#34c759" />
                <Text style={styles.paidTitle}>Top-up berhasil</Text>
                <Text style={styles.paidBody}>
                  Saldo sudah masuk ke dompet kamu.
                </Text>
              </View>
            ) : topUp.status === "expired" || topUp.status === "failed" ? (
              <View style={styles.paidBox}>
                <Ionicons name="close-circle" size={44} color="#ff3b30" />
                <Text style={styles.paidTitle}>
                  {topUp.status === "expired"
                    ? "Kode kedaluwarsa"
                    : "Top-up gagal"}
                </Text>
                <Text style={styles.paidBody}>
                  Tidak ada dana yang terpotong. Coba lagi dengan nominal baru.
                </Text>
              </View>
            ) : (
              <>
                <View style={styles.qrFrame}>
                  {topUp.qr_image ? (
                    <Image
                      source={{ uri: topUp.qr_image }}
                      style={styles.qrImage}
                      resizeMode="contain"
                    />
                  ) : (
                    <ActivityIndicator color="#056DFF" />
                  )}
                </View>
                <Text style={styles.channel}>QRIS · {topUp.channel_code}</Text>
                {topUp.scannable ? (
                  <Text style={styles.qrHint}>
                    Buka aplikasi bank atau e-wallet, pilih Scan QR, lalu
                    arahkan ke kode di atas. Halaman ini diperbarui otomatis.
                  </Text>
                ) : (
                  <View style={styles.sandboxNote}>
                    <Ionicons
                      name="information-circle-outline"
                      size={16}
                      color="#b26a00"
                    />
                    <Text style={styles.sandboxText}>
                      Mode sandbox: kode ini tidak bisa discan. Pakai
                      “Simulasikan pembayaran” di bawah untuk menguji alurnya.
                    </Text>
                  </View>
                )}
                <View style={styles.waiting}>
                  <ActivityIndicator size="small" color="#056DFF" />
                  <Text style={styles.waitingText}>Menunggu pembayaran</Text>
                </View>
              </>
            )}
          </View>

          {topUp.status === "pending" ? (
            <Pressable
              onPress={() =>
                simulate.mutate(topUp.id, { onSuccess: setCreated })
              }
              disabled={simulate.isPending}
              style={styles.devButton}
            >
              {simulate.isPending ? (
                <ActivityIndicator color="#8e8e93" />
              ) : (
                <Text style={styles.devText}>
                  Simulasikan pembayaran (sandbox)
                </Text>
              )}
            </Pressable>
          ) : null}

          {simulate.isError ? (
            <Text style={styles.error}>{describeError(simulate.error)}</Text>
          ) : null}

          <Pressable
            onPress={() =>
              topUp.status === "paid" ? router.replace("/(tabs)") : reset()
            }
            style={({ pressed }) => [
              styles.wrapper,
              pressed && { opacity: 0.9 },
            ]}
          >
            <LinearGradient
              colors={["#056DFF", "#3884FF"]}
              start={{ x: 0, y: 1 }}
              end={{ x: 0, y: 0 }}
              style={styles.gradientButton}
            >
              <Text style={styles.buttonText}>
                {topUp.status === "paid"
                  ? "Kembali ke beranda"
                  : "Ganti nominal"}
              </Text>
            </LinearGradient>
          </Pressable>
        </ScrollView>
      </SafeAreaView>
    );
  }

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
              value={
                numericAmount > 0
                  ? `Rp${formatRupiah(numericAmount).slice(3)}`
                  : ""
              }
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
                  : "Bayar dengan QRIS dari aplikasi bank atau e-wallet mana pun."}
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
                    onPress={() => setAmount(value.toString())}
                  >
                    <Text
                      style={[
                        styles.pillText,
                        isSelected && styles.pillTextActive,
                      ]}
                    >
                      {formatRupiah(value)}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {createTopUp.isError ? (
              <Text style={styles.error}>
                {describeError(createTopUp.error)}
              </Text>
            ) : null}

            <Pressable
              onPress={handlePay}
              disabled={!isInRange || createTopUp.isPending}
              style={({ pressed }) => [
                styles.wrapper,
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
    // Also in the style, not only as a prop: the prop alone does not reach the
    // web input, so the figure rendered flush left in the browser build.
    textAlign: "center",
    // The browser draws a focus ring around a full-width field, which reads as a
    // box around a number that is already the only thing on screen. The field
    // takes focus automatically, so that ring is the first thing seen.
    outlineWidth: 0,
  },
  hint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 16,
  },
  qrSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingTop: 8,
  },
  amountLabel: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
  },
  amountValue: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 30,
    color: "#1e1e1e",
  },
  qrFrame: {
    marginTop: 16,
    padding: 12,
    borderRadius: 20,
    backgroundColor: "#f2f2f7",
    alignItems: "center",
    justifyContent: "center",
    minWidth: 236,
    minHeight: 236,
  },
  qrImage: {
    width: 212,
    height: 212,
  },
  channel: {
    marginTop: 4,
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 12,
    color: "#8e8e93",
    letterSpacing: 0.5,
  },
  qrHint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    lineHeight: 19,
    paddingHorizontal: 12,
    marginTop: 4,
  },
  sandboxNote: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 6,
    backgroundColor: "#fff7e6",
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 12,
    marginTop: 4,
  },
  sandboxText: {
    flex: 1,
    fontFamily: Fonts.sans,
    fontSize: 12,
    lineHeight: 17,
    color: "#8a5300",
  },
  waiting: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginTop: 8,
  },
  waitingText: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#056DFF",
  },
  paidBox: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 32,
  },
  paidTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  paidBody: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 24,
  },
  devButton: {
    alignItems: "center",
    paddingVertical: 12,
  },
  devText: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textDecorationLine: "underline",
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
  wrapper: {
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
