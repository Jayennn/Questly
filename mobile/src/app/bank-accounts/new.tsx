import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { BankPickerSheet } from "@/components/bank-account/bank-picker-sheet";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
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
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className="flex-1 items-center justify-center gap-2.5 px-6">
          <ActivityIndicator color={colors.primary} />
        </VStack>
      </SafeAreaView>
    );
  }

  if (!verified) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className="flex-1 items-center justify-center gap-2.5 px-6">
          <Ionicons name="shield-outline" size={40} color={colors.textSecondary} />
          <Text size="md" bold className="text-center text-foreground">
            Verification required
          </Text>
          <Text
            size="sm"
            className="text-center leading-relaxed text-muted-foreground"
          >
            A payout account is only saved when its holder name matches your
            verified identity. Finish verification, then come back.
          </Text>
          <Button
            text="Go to verification"
            onPress={() => router.push("/verification")}
          />
          <Button text="Back" variant="outline" onPress={back} />
        </VStack>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        className="flex-1"
        behavior={Platform.OS === "ios" ? "padding" : "height"}
      >
        <ScrollView
          contentContainerClassName="grow px-5 pb-6"
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
        >
          <HStack className="items-center gap-2 py-3">
            <Pressable
              className="h-10 w-10 items-center justify-center"
              onPress={back}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="Go back"
            >
              <Ionicons
                name="arrow-back"
                size={22}
                color={colors.textPrimary}
              />
            </Pressable>
            <Text
              size="xl"
              bold
              className="flex-1 tracking-tight text-foreground"
            >
              Add Bank Account
            </Text>
          </HStack>

          <VStack className="gap-4 pt-1">
            <HStack className="gap-2.5 rounded-lg bg-primary/10 p-3.5">
              <Ionicons
                name="information-circle-outline"
                size={18}
                color={colors.primary}
              />
              <Text
                size="xs"
                className="flex-1 leading-relaxed text-foreground"
              >
                Only register a conventional bank account. Virtual accounts or
                e-wallets are not applicable.
              </Text>
            </HStack>

            <Input
              label="Bank account name must be:"
              value={legalName ? legalName.toUpperCase() : ""}
              editable={false}
              placeholder="—"
              className="text-[15px] text-muted-foreground"
              helperText="Auto filled based on the registered identity verification."
            />

            {verification.error ? (
              <Text size="xs" className="text-destructive">
                {describeError(verification.error)}
              </Text>
            ) : !verification.isPending && legalName === null ? (
              // Verified accounts normally have an approved submission, but a
              // seeded one may not. Saying so is better than an empty field and
              // a button that can never enable.
              <Text size="xs" className="text-destructive">
                No approved identity name is on file to match an account holder
                against. Contact support before saving a payout account.
              </Text>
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
              <Text size="xs" className="text-destructive">
                {describeError(createAccount.error)}
              </Text>
            ) : null}
          </VStack>
        </ScrollView>

        <VStack className="gap-2 bg-background px-5 pt-3 pb-2">
          <Button
            text="Add Bank Account"
            disabled={!canSubmit || createAccount.isPending}
            onPress={() =>
              createAccount.mutate(
                {
                  bank_code: bankCode,
                  account_number: accountNumber,
                  // The name the server will compare against, not a retyped
                  // one: the field is read-only for exactly this reason.
                  account_holder_name: legalName ?? "",
                },
                {
                  onSuccess: () =>
                    router.navigate({
                      pathname: "/bank-accounts",
                      // A fresh token per save: the list compares it with the
                      // one the user dismissed, so the second save shows the
                      // confirmation again.
                      params: { saved: String(Date.now()) },
                    }),
                },
              )
            }
          />
        </VStack>
      </KeyboardAvoidingView>

      <BankPickerSheet
        visible={pickerOpen}
        selectedCode={bankCode}
        onSelect={setBankCode}
        onClose={() => setPickerOpen(false)}
      />
    </SafeAreaView>
  );
}
