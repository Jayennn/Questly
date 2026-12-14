import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { StyledImage } from "@/components/ui/interop";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import type { TopUp } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator, ScrollView } from "react-native";

import {
  amountLabelClass,
  backButtonClass,
  channelClass,
  contentContainerClass,
  devButtonClass,
  devTextClass,
  errorClass,
  headerClass,
  paidBodyClass,
  paidBoxClass,
  qrFrameClass,
  qrHintClass,
  qrImageClass,
  qrSectionClass,
  sandboxNoteClass,
  sandboxTextClass,
  waitingClass,
  waitingTextClass,
} from "./styles";
import { Heading } from "@/components/ui/heading";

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
          Pembayaran
        </Heading>
      </HStack>

      <VStack className={qrSectionClass}>
        {topUp.status !== "paid" ? (
          <>
            <Text size="sm" className={amountLabelClass}>
              Total
            </Text>
            <Heading size="2xl" className="text-foreground">
              {formatRupiah(Number(topUp.amount))}
            </Heading>
          </>
        ) : null}

        {topUp.status === "paid" ? (
          <VStack className={paidBoxClass}>
            <Ionicons name="checkmark-circle" size={44} color={colors.success} />
            <Heading size="md" className="text-foreground">
              Top-up berhasil
            </Heading>
            <Text size="sm" className={paidBodyClass}>
              Saldo sudah masuk ke dompet kamu.
            </Text>
          </VStack>
        ) : topUp.status === "expired" || topUp.status === "failed" ? (
          <VStack className={paidBoxClass}>
            <Ionicons name="close-circle" size={44} color={colors.error} />
            <Heading size="md" className="text-foreground">
              {topUp.status === "expired" ? "Kode kedaluwarsa" : "Top-up gagal"}
            </Heading>
            <Text size="sm" className={paidBodyClass}>
              Tidak ada dana yang terpotong. Coba lagi dengan nominal baru.
            </Text>
          </VStack>
        ) : (
          <>
            <VStack className={qrFrameClass}>
              {topUp.qr_image ? (
                <StyledImage
                  source={{ uri: topUp.qr_image }}
                  className={qrImageClass}
                  contentFit="contain"
                />
              ) : (
                <ActivityIndicator color={colors.primary} />
              )}
            </VStack>
            <Text size="xs" className={channelClass}>
              QRIS · {topUp.channel_code}
            </Text>
            {topUp.scannable ? (
              <Text size="sm" className={qrHintClass}>
                Buka aplikasi bank atau e-wallet, pilih Scan QR, lalu arahkan ke
                kode di atas. Halaman ini diperbarui otomatis.
              </Text>
            ) : (
              <HStack className={sandboxNoteClass}>
                <Ionicons
                  name="information-circle-outline"
                  size={16}
                  color={colors.warning}
                />
                <Text size="xs" className={sandboxTextClass}>
                  Mode sandbox: kode ini tidak bisa discan. Pakai “Simulasikan
                  pembayaran” di bawah untuk menguji alurnya.
                </Text>
              </HStack>
            )}
            <HStack className={waitingClass}>
              <ActivityIndicator size="small" color={colors.primary} />
              <Text size="sm" className={waitingTextClass}>
                Menunggu pembayaran
              </Text>
            </HStack>
          </>
        )}
      </VStack>

      {topUp.status === "pending" ? (
        <Pressable
          onPress={onSimulate}
          disabled={simulating}
          className={devButtonClass}
        >
          {simulating ? (
            <ActivityIndicator color={colors.textSecondary} />
          ) : (
            <Text size="sm" className={devTextClass}>
              Simulasikan pembayaran (sandbox)
            </Text>
          )}
        </Pressable>
      ) : null}

      {simulateError ? (
        <Text size="sm" className={errorClass}>
          {describeError(simulateError)}
        </Text>
      ) : null}

      <Button
        text={topUp.status === "paid" ? "Kembali ke beranda" : "Ganti nominal"}
        onPress={topUp.status === "paid" ? onHome : onReset}
      />
    </ScrollView>
  );
}
