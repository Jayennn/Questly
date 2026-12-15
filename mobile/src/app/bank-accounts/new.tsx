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
        <StatusBlock variant="loading" label="Loading your account…" />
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
            body="A payout account is only saved when its holder name matches your verified identity. Finish verification, then come back."
            actionLabel="Go to verification"
            onAction={() => router.push("/verification")}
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
                      router.navigate({
                        pathname: "/bank-accounts",
                        // A fresh token per save: the list compares it with
                        // the one the user dismissed, so the second save
                        // shows the confirmation again.
                        params: { saved: String(Date.now()) },
                      });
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
          <VStack className="gap-4">
            <SurfaceCard variant="accent" className="flex-row items-start gap-3">
              <Ionicons
                name="information-circle-outline"
                size={18}
                color={colors.primary}
              />
              <Text
                size="xs"
                className="flex-1 leading-relaxed text-accent-foreground"
              >
                Only register a conventional bank account. Virtual accounts or
                e-wallets are not applicable.
              </Text>
            </SurfaceCard>

            <Input
              label="Bank account name must be:"
              value={legalName ? legalName.toUpperCase() : ""}
              editable={false}
              placeholder="—"
              className="text-[15px] text-muted-foreground"
              helperText="Auto filled based on the registered identity verification."
            />

            {verification.error ? (
              <SubmitError message={describeError(verification.error)} />
            ) : !verification.isPending && legalName === null ? (
              // Verified accounts normally have an approved submission, but a
              // seeded one may not. Saying so is better than an empty field and
              // a button that can never enable.
              <SubmitError message="No approved identity name is on file to match an account holder against. Contact support before saving a payout account." />
            ) : null}

            <VStack className="gap-1.5">
              <Text size="sm" bold className="text-foreground">
                Select Bank
              </Text>
              <Pressable
                className="h-13 flex-row items-center gap-2.5 rounded-full border border-input bg-background px-4"
                onPress={() => setPickerOpen(true)}
                accessibilityRole="button"
                accessibilityLabel="Select bank"
              >
                {bank ? (
                  <>
                    <BankBadge code={bank.bank_code} />
                    <Text
                      size="md"
                      className="flex-1 text-foreground"
                      numberOfLines={1}
                    >
                      {bank.short_name}
                    </Text>
                  </>
                ) : (
                  <>
                    <Ionicons
                      name="business-outline"
                      size={18}
                      color={colors.textTertiary}
                    />
                    <Text size="md" className="flex-1 text-muted-foreground">
                      Select Bank
                    </Text>
                  </>
                )}
                <Ionicons
                  name="chevron-down"
                  size={18}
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
              placeholder="Account Number"
              keyboardType="numeric"
              inputMode="numeric"
              maxLength={20}
              helperText="6–20 digits, numbers only."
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
