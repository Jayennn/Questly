import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Heading } from "@/components/ui/heading";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import type { Withdrawal } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator, ScrollView } from "react-native";

import {
  backButtonClass,
  contentContainerClass,
  devButtonClass,
  devTextClass,
  errorClass,
  failureCodeClass,
  headerClass,
  sandboxActionsClass,
  sandboxClass,
  sandboxNoteClass,
  sandboxTextClass,
  statusBodyClass,
  statusSectionClass,
  summaryClass,
  SummaryRow,
} from "./styles";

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
      className="flex-1"
      contentContainerClassName={contentContainerClass}
      showsVerticalScrollIndicator={false}
    >
      <HStack className={headerClass}>
        <Pressable
          className={backButtonClass}
          onPress={onReset}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Go back"
        >
          <Ionicons name="arrow-back" size={20} color={colors.textPrimary} />
        </Pressable>
        <Heading size="md" className="text-foreground">
          Penarikan
        </Heading>
      </HStack>

      <VStack className={statusSectionClass}>
        {withdrawal.status === "processing" ? (
          <>
            <ActivityIndicator size="large" color={colors.primary} />
            <Heading size="md" className="text-foreground">
              Sedang diproses
            </Heading>
            <Text size="sm" className={statusBodyClass}>
              Bank belum mengonfirmasi. Nominal dan biaya sudah ditahan dari saldo
              kamu, jadi saldo itu tidak bisa dipakai lagi.
            </Text>
          </>
        ) : withdrawal.status === "succeeded" ? (
          <>
            <Ionicons name="checkmark-circle" size={44} color={colors.success} />
            <Heading size="md" className="text-foreground">
              Dana terkirim
            </Heading>
            <Text size="sm" className={statusBodyClass}>
              Bank sudah mengirim dana ke rekening tujuan.
            </Text>
          </>
        ) : withdrawal.status === "reversed" ? (
          <>
            <Ionicons name="return-down-back" size={44} color={colors.warning} />
            <Heading size="md" className="text-foreground">
              Dana dikembalikan
            </Heading>
            <Text size="sm" className={statusBodyClass}>
              Bank menarik kembali dana setelah sempat masuk. Nominal dan biaya
              sudah kembali ke saldo kamu.
            </Text>
          </>
        ) : (
          <>
            <Ionicons name="close-circle" size={44} color={colors.error} />
            <Heading size="md" className="text-foreground">
              Penarikan gagal
            </Heading>
            <Text size="sm" className={statusBodyClass}>
              Tidak ada dana yang keluar. Nominal dan biaya sudah kembali ke saldo
              kamu.
            </Text>
          </>
        )}

        {withdrawal.failure_code ? (
          <Text size="xs" className={failureCodeClass}>
            {withdrawal.failure_code}
          </Text>
        ) : null}
      </VStack>

      <VStack className={summaryClass}>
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
      </VStack>

      {/*
        The sandbox has no domestic payout channel, so a payout asked for there
        never settles on its own. `simulatable` is the server saying which mode it
        is in, so this block does not appear in live mode.
      */}
      {withdrawal.simulatable && withdrawal.status === "processing" ? (
        <VStack className={sandboxClass}>
          <HStack className={sandboxNoteClass}>
            <Ionicons
              name="information-circle-outline"
              size={16}
              color={colors.warning}
            />
            <Text size="xs" className={sandboxTextClass}>
              Mode sandbox: akun ini tidak punya kanal transfer bank, jadi payout
              tidak akan selesai sendiri. Selesaikan lewat simulasi di bawah untuk
              menguji alurnya.
            </Text>
          </HStack>
          <VStack className={sandboxActionsClass}>
            <Pressable
              disabled={simulating}
              onPress={() => onSimulate("succeed")}
              className={devButtonClass}
            >
              {simulating ? (
                <ActivityIndicator color={colors.textSecondary} />
              ) : (
                <Text size="sm" className={devTextClass}>
                  Simulasikan berhasil (sandbox)
                </Text>
              )}
            </Pressable>
            <Pressable
              disabled={simulating}
              onPress={() => onSimulate("fail")}
              className={devButtonClass}
            >
              <Text size="sm" className={devTextClass}>
                Simulasikan gagal (sandbox)
              </Text>
            </Pressable>
          </VStack>
        </VStack>
      ) : null}

      {simulateError ? (
        <Text size="sm" className={errorClass}>
          {describeError(simulateError)}
        </Text>
      ) : null}

      <Button
        text={settled ? "Kembali ke beranda" : "Kembali"}
        onPress={settled ? onHome : onReset}
      />
    </ScrollView>
  );
}
