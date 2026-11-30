import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import type { TopUp } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  Text,
  View,
} from "react-native";

import { styles } from "./styles";

/**
 * The code to pay, or the gateway's verdict on it.
 *
 * The amount is shown while a code is on screen — "what am I paying?" — and
 * dropped once it settled, because by then the answer is in the balance and
 * repeating the figure above a success card only competes with it.
 *
 * `scannable` is the server saying whether the code can actually be scanned: the
 * sandbox returns a placeholder no scanner can read, and saying so is better than
 * letting the user point a phone at it.
 */
export function PaymentView({
  topUp,
  simulating,
  simulateError,
  onSimulate,
  onReset,
  onHome,
}: {
  topUp: TopUp;
  simulating: boolean;
  simulateError: unknown;
  onSimulate: () => void;
  onReset: () => void;
  onHome: () => void;
}) {
  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.contentContainer}
      showsVerticalScrollIndicator={false}
    >
      <View style={styles.header}>
        <Pressable style={styles.backButton} onPress={onReset} hitSlop={8}>
          <Text style={styles.backArrow}>←</Text>
        </Pressable>
        <Text style={styles.headerTitle}>Pembayaran</Text>
      </View>

      <View style={styles.qrSection}>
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
            <Text style={styles.paidBody}>Saldo sudah masuk ke dompet kamu.</Text>
          </View>
        ) : topUp.status === "expired" || topUp.status === "failed" ? (
          <View style={styles.paidBox}>
            <Ionicons name="close-circle" size={44} color="#ff3b30" />
            <Text style={styles.paidTitle}>
              {topUp.status === "expired" ? "Kode kedaluwarsa" : "Top-up gagal"}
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
                Buka aplikasi bank atau e-wallet, pilih Scan QR, lalu arahkan ke
                kode di atas. Halaman ini diperbarui otomatis.
              </Text>
            ) : (
              <View style={styles.sandboxNote}>
                <Ionicons
                  name="information-circle-outline"
                  size={16}
                  color="#b26a00"
                />
                <Text style={styles.sandboxText}>
                  Mode sandbox: kode ini tidak bisa discan. Pakai “Simulasikan
                  pembayaran” di bawah untuk menguji alurnya.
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
          onPress={onSimulate}
          disabled={simulating}
          style={styles.devButton}
        >
          {simulating ? (
            <ActivityIndicator color="#8e8e93" />
          ) : (
            <Text style={styles.devText}>Simulasikan pembayaran (sandbox)</Text>
          )}
        </Pressable>
      ) : null}

      {simulateError ? (
        <Text style={styles.error}>{describeError(simulateError)}</Text>
      ) : null}

      <Pressable
        onPress={topUp.status === "paid" ? onHome : onReset}
        style={({ pressed }) => [styles.wrapper, pressed && { opacity: 0.9 }]}
      >
        <LinearGradient
          colors={["#056DFF", "#3884FF"]}
          start={{ x: 0, y: 1 }}
          end={{ x: 0, y: 0 }}
          style={styles.gradientButton}
        >
          <Text style={styles.buttonText}>
            {topUp.status === "paid" ? "Kembali ke beranda" : "Ganti nominal"}
          </Text>
        </LinearGradient>
      </Pressable>
    </ScrollView>
  );
}
