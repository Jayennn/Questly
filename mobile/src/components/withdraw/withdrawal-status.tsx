import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import type { Withdrawal } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";

import { styles, SummaryRow } from "./styles";

/**
 * One payout, after it was requested.
 *
 * The screen never claims the money arrived: the server reserved the funds before
 * asking the bank, and only the bank's answer settles them. So this view reports
 * the server's status verbatim, and the destination rows are read from the
 * withdrawal rather than from the saved account — they are where the money actually
 * went, and they stay correct even if that account is edited or deleted afterwards.
 */
export function WithdrawalStatusView({
  withdrawal,
  simulating,
  simulateError,
  onSimulate,
  onReset,
  onHome,
}: {
  withdrawal: Withdrawal;
  simulating: boolean;
  simulateError: unknown;
  onSimulate: (outcome: "succeed" | "fail") => void;
  onReset: () => void;
  onHome: () => void;
}) {
  const settled = withdrawal.status !== "processing";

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
        <Text style={styles.headerTitle}>Penarikan</Text>
      </View>

      <View style={styles.statusSection}>
        {withdrawal.status === "processing" ? (
          <>
            <ActivityIndicator size="large" color="#056DFF" />
            <Text style={styles.statusTitle}>Sedang diproses</Text>
            <Text style={styles.statusBody}>
              Bank belum mengonfirmasi. Nominal dan biaya sudah ditahan dari saldo
              kamu, jadi saldo itu tidak bisa dipakai lagi.
            </Text>
          </>
        ) : withdrawal.status === "succeeded" ? (
          <>
            <Ionicons name="checkmark-circle" size={44} color="#34c759" />
            <Text style={styles.statusTitle}>Dana terkirim</Text>
            <Text style={styles.statusBody}>
              Bank sudah mengirim dana ke rekening tujuan.
            </Text>
          </>
        ) : withdrawal.status === "reversed" ? (
          <>
            <Ionicons name="return-down-back" size={44} color="#b26a00" />
            <Text style={styles.statusTitle}>Dana dikembalikan</Text>
            <Text style={styles.statusBody}>
              Bank menarik kembali dana setelah sempat masuk. Nominal dan biaya
              sudah kembali ke saldo kamu.
            </Text>
          </>
        ) : (
          <>
            <Ionicons name="close-circle" size={44} color="#ff3b30" />
            <Text style={styles.statusTitle}>Penarikan gagal</Text>
            <Text style={styles.statusBody}>
              Tidak ada dana yang keluar. Nominal dan biaya sudah kembali ke saldo
              kamu.
            </Text>
          </>
        )}

        {withdrawal.failure_code ? (
          <Text style={styles.failureCode}>{withdrawal.failure_code}</Text>
        ) : null}
      </View>

      <View style={styles.summary}>
        <SummaryRow label="Bank" value={withdrawal.bank_code} />
        <SummaryRow label="Rekening" value={withdrawal.account_number} />
        <SummaryRow label="Atas nama" value={withdrawal.account_holder_name} />
        <SummaryRow label="Nominal" value={formatRupiah(Number(withdrawal.amount))} />
        <SummaryRow label="Biaya" value={formatRupiah(Number(withdrawal.fee))} />
        <SummaryRow
          label="Total dipotong"
          value={formatRupiah(Number(withdrawal.total_debited))}
          total
        />
      </View>

      {/*
        The sandbox has no domestic payout channel, so a payout asked for there
        never settles on its own. `simulatable` is the server saying which mode it
        is in, so this block does not appear in live mode.
      */}
      {withdrawal.simulatable && withdrawal.status === "processing" ? (
        <View style={styles.sandbox}>
          <View style={styles.sandboxNote}>
            <Ionicons name="information-circle-outline" size={16} color="#b26a00" />
            <Text style={styles.sandboxText}>
              Mode sandbox: akun ini tidak punya kanal transfer bank, jadi payout
              tidak akan selesai sendiri. Selesaikan lewat simulasi di bawah untuk
              menguji alurnya.
            </Text>
          </View>
          <View style={styles.sandboxActions}>
            <Pressable
              disabled={simulating}
              onPress={() => onSimulate("succeed")}
              style={styles.devButton}
            >
              {simulating ? (
                <ActivityIndicator color="#8e8e93" />
              ) : (
                <Text style={styles.devText}>Simulasikan berhasil (sandbox)</Text>
              )}
            </Pressable>
            <Pressable
              disabled={simulating}
              onPress={() => onSimulate("fail")}
              style={styles.devButton}
            >
              <Text style={styles.devText}>Simulasikan gagal (sandbox)</Text>
            </Pressable>
          </View>
        </View>
      ) : null}

      {simulateError ? (
        <Text style={styles.error}>{describeError(simulateError)}</Text>
      ) : null}

      <Pressable
        onPress={settled ? onHome : onReset}
        style={({ pressed }) => [styles.wrapper, pressed && { opacity: 0.9 }]}
      >
        <LinearGradient
          colors={["#056DFF", "#3884FF"]}
          start={{ x: 0, y: 1 }}
          end={{ x: 0, y: 0 }}
          style={styles.gradientButton}
        >
          <Text style={styles.buttonText}>
            {settled ? "Kembali ke beranda" : "Kembali"}
          </Text>
        </LinearGradient>
      </Pressable>
    </ScrollView>
  );
}
