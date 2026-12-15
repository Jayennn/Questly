import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { BankBadge } from "@/components/bank-account/bank-badge";
import { BankPickerSheet } from "@/components/bank-account/bank-picker-sheet";
import { SubmitError } from "@/components/feedback";
import {
  AppHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Button, type ButtonStatus } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  finishNewBankAccountSave,
  openVerificationFromBankAccount,
} from "@/lib/bankAccountNavigation";
import {
  useBanks,
  useCreateBankAccount,
  useMe,
  useVerification,
} from "@/lib/queries";

const ACCOUNT_NUMBER = /^\d{6,20}$/;

/**
 * Save a payout destination, once.
 *
 * The holder name is not typed here: it comes from the approved identity
 * submission, because the server compares the two and refuses a mismatch. A
 * form that let the user type a third spelling would only produce a refusal
 * after the work of typing it.
 *
 * The bank list is the server's, and the number is validated by the same rule
 * the server applies (6–20 digits) so the button is disabled long before a
 * request that could only fail.
 */
export default function NewBankAccountScreen() {
  const me = useMe();
  const verification = useVerification();
  const banks = useBanks();
  const createAccount = useCreateBankAccount();

  const [bankCode, setBankCode] = useState("");
  const [accountNumber, setAccountNumber] = useState("");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [buttonStatus, setButtonStatus] = useState<ButtonStatus>("idle");
  const navigationTimer = useRef<number | undefined>(undefined);

  useEffect(() => () => clearTimeout(navigationTimer.current), []);

  const bank = banks.data?.results.find((row) => row.bank_code === bankCode);
  const legalName = verification.data?.legal_name ?? null;
  const canSubmit =
    bankCode !== "" && ACCOUNT_NUMBER.test(accountNumber) && legalName !== null;
  const verified = me.data?.verification_status === "verified";

  const back = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/bank-accounts");
    }
  };

  if (me.isPending) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock variant="loading" label="Memuat akun…" />
      </Screen>
    );
  }

  if (!verified) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <VStack className="flex-1 items-center justify-center gap-4 px-5">
          <StatusBlock
            variant="empty"
            inline
            icon="shield-outline"
            title="Verification required"
            body="Rekening penarikan hanya dapat disimpan jika nama pemiliknya sesuai dengan identitas terverifikasi. Selesaikan verifikasi terlebih dahulu, lalu kembali ke sini."
            actionLabel="Go to verification"
            onAction={() => openVerificationFromBankAccount(router)}
          />
          <Box className="w-full max-w-60">
            <Button text="Back" variant="outline" onPress={back} />
          </Box>
        </VStack>
      </Screen>
    );
  }

  return (
    <>
    <Screen
      edges={["top", "bottom"]}
      keyboardAvoiding
      header={<AppHeader title="Add Bank Account" onBack={back} />}
      footer={
        <VStack className="gap-2 bg-background px-5 pt-3 pb-2">
          <Button
            text="Add Bank Account"
            status={buttonStatus}
            successText="Added"
            disabled={
              !canSubmit ||
              createAccount.isPending ||
              buttonStatus !== "idle"
            }
            onPress={() => {
              setButtonStatus("loading");
              createAccount.mutate(
                {
                  bank_code: bankCode,
                  account_number: accountNumber,
                  // The name the server will compare against, not a retyped
                  // one: the field is read-only for exactly this reason.
                  account_holder_name: legalName ?? "",
                },
                {
                  onSuccess: () => {
                    setButtonStatus("success");
                    navigationTimer.current = setTimeout(() => {
                      // Dismiss back to the existing list with a fresh token
                      // per save so the confirmation banner shows again
                      // without piling screens onto the back stack.
                      finishNewBankAccountSave(router, String(Date.now()));
                    }, 520);
                  },
                  onError: () => setButtonStatus("idle"),
                },
              );
            }}
          />
        </VStack>
      }
    >
          <VStack className="gap-5">
            <SurfaceCard variant="accent" className="flex-row items-start gap-3">
              <Ionicons
                name="information-circle-outline"
                size={20}
                color={colors.primary}
              />
              <Text
                size="sm"
                className="flex-1 leading-relaxed text-accent-foreground"
              >
                Hanya daftarkan rekening bank konvensional. Virtual account atau
                e-wallet tidak dapat digunakan.
              </Text>
            </SurfaceCard>

            <Input
              label="Bank account name must be:"
              value={legalName ? legalName.toUpperCase() : ""}
              editable={false}
              placeholder="—"
              helperText="Terisi otomatis sesuai data verifikasi identitas."
            />

            {verification.error ? (
              <SubmitError message={describeError(verification.error)} />
            ) : !verification.isPending && legalName === null ? (
              // Verified accounts normally have an approved submission, but a
              // seeded one may not. Saying so is better than an empty field and
              // a button that can never enable.
              <SubmitError message="Nama identitas yang disetujui belum tersedia untuk dicocokkan dengan pemilik rekening. Hubungi dukungan sebelum menyimpan rekening penarikan." />
            ) : null}

            <VStack className="gap-2">
              <Text size="sm" bold className="text-foreground">
                Select Bank
              </Text>
              <Pressable
                className="h-14 flex-row items-center gap-3 rounded-2xl border-[1.5px] border-input bg-background px-4 active:opacity-80"
                onPress={() => setPickerOpen(true)}
                accessibilityRole="button"
                accessibilityLabel="Select bank"
              >
                {bank ? (
                  <>
                    <BankBadge code={bank.bank_code} />
                    <Text
                      size="md"
                      className="flex-1 text-base text-foreground"
                      numberOfLines={1}
                    >
                      {bank.short_name}
                    </Text>
                  </>
                ) : (
                  <>
                    <Ionicons
                      name="business-outline"
                      size={20}
                      color={colors.textTertiary}
                    />
                    <Text size="md" className="flex-1 text-base text-muted-foreground">
                      Select Bank
                    </Text>
                  </>
                )}
                <Ionicons
                  name="chevron-down"
                  size={20}
                  color={colors.textTertiary}
                />
              </Pressable>
            </VStack>

            <Input
              label="Account Number"
              value={accountNumber}
              onChangeText={(text) =>
                setAccountNumber(text.replace(/\D/g, "").slice(0, 20))
              }
              placeholder="Masukkan nomor rekening"
              keyboardType="numeric"
              inputMode="numeric"
              maxLength={20}
              helperText="6–20 digit, hanya angka."
            />

            {createAccount.error ? (
              <SubmitError message={describeError(createAccount.error)} />
            ) : null}
          </VStack>
    </Screen>
    <BankPickerSheet
      visible={pickerOpen}
      selectedCode={bankCode}
      onSelect={setBankCode}
      onClose={() => setPickerOpen(false)}
    />
    </>
  );
}
