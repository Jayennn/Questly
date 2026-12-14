import { AccountPicker } from "@/components/withdraw/account-picker";
import { AmountPanel, FEE, MAX_AMOUNT, MIN_AMOUNT } from "@/components/withdraw/amount-panel";
import {
  backButtonClass,
  balanceLineClass,
  bottomSectionClass,
  centeredBodyClass,
  centeredButtonClass,
  centeredButtonTextClass,
  centeredClass,
  centeredStatusClass,
  contentContainerClass,
  errorClass,
  headerClass,
} from "@/components/withdraw/styles";
import { WithdrawalStatusView } from "@/components/withdraw/withdrawal-status";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Heading } from "@/components/ui/heading";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { VERIFICATION_LABELS, formatRupiah } from "@/lib/format";
import {
  useBankAccounts,
  useCreateWithdrawal,
  useDeleteBankAccount,
  useMe,
  useSimulateWithdrawal,
  useWallet,
  useWithdrawalStatus,
} from "@/lib/queries";
import type { Withdrawal } from "@/lib/types";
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

/**
 * Take money out of the wallet.
 *
 * Two steps on one screen: say where the money goes, then watch the payout settle.
 * The screen never claims the money arrived — the server reserves the funds first
 * and only the bank's answer settles them, so a balance shown as sent before the
 * gateway said so would be a number the ledger does not have.
 *
 * **The destination is a saved account, not three fields.** It is added once, and
 * its holder name is checked against the verified identity at that moment — so a
 * name that will be refused is refused while the user can still fix it, rather than
 * after the funds have been reserved. This screen then only picks which of their
 * accounts the money leaves from.
 *
 * The account the withdrawal starts from is the one the user named the default
 * on the bank-account screens. It is a pre-selection, not a silent destination:
 * the request names the account by id, so the user still confirms which one
 * leaves before any funds are reserved.
 *
 * This file is the coordinator — state, mutations, and which of the three views
 * applies. The drawing lives in `src/components/withdraw/`.
 */
export default function WithdrawScreen() {
  const { data: me, error: meError, refetch: refetchMe } = useMe();
  const { data: wallet } = useWallet();
  const createWithdrawal = useCreateWithdrawal();
  const simulate = useSimulateWithdrawal();
  const { data: accounts } = useBankAccounts();
  const deleteAccount = useDeleteBankAccount();

  const [amount, setAmount] = useState<string>("");
  const [selectedId, setSelectedId] = useState<string>("");
  const [created, setCreated] = useState<Withdrawal | null>(null);

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;
  const available =
    wallet === undefined ? null : Number(wallet.available_balance);

  const isInRange = numericAmount >= MIN_AMOUNT && numericAmount <= MAX_AMOUNT;
  const isCovered =
    available === null || (isInRange && numericAmount + FEE <= available);

  // The account the user picked, then the one they named the default, then the
  // only one they have. The default is a pre-selection they chose on the
  // bank-account screen — not a guess: the payout request still names this id,
  // so changing it is one tap and nothing moves unseen.
  const selected =
    accounts?.results.find((row) => row.id === selectedId) ??
    accounts?.results.find((row) => row.is_default) ??
    (accounts?.results.length === 1 ? accounts.results[0] : undefined);

  const canSubmit =
    isInRange && isCovered && selected !== undefined && !createWithdrawal.isPending;

  // Poll only while a row is in flight and still unresolved.
  const { data: polled } = useWithdrawalStatus(
    created && created.status === "processing" ? created.id : null,
  );

  // The freshest row wins, the same way the top-up screen decides: the poll is the
  // only source that can observe the bank answering on its own, and a terminal row
  // already held beats a stale poll.
  const withdrawal =
    created && created.status !== "processing" ? created : (polled ?? created);

  const reset = () => {
    setCreated(null);
    setAmount("");
    setSelectedId("");
    createWithdrawal.reset();
    simulate.reset();
  };

  if (me === undefined && !meError) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className={centeredClass}>
          <ActivityIndicator color={colors.primary} />
          <Text size="sm" className={centeredBodyClass}>
            Loading your account…
          </Text>
        </VStack>
      </SafeAreaView>
    );
  }

  if (meError) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className={centeredClass}>
          <Ionicons name="cloud-offline-outline" size={40} color={colors.textSecondary} />
          <Heading size="md" className="text-foreground">
            Could not load your account
          </Heading>
          <Text size="sm" className={centeredBodyClass}>
            {describeError(meError)}
          </Text>
          <Pressable
            onPress={() => void refetchMe()}
            className={centeredButtonClass}
            accessibilityRole="button"
          >
            <Text size="sm" className={centeredButtonTextClass}>
              Try again
            </Text>
          </Pressable>
        </VStack>
      </SafeAreaView>
    );
  }

  if (me !== undefined && me.verification_status !== "verified") {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className={centeredClass}>
          <Ionicons name="shield-outline" size={44} color={colors.textSecondary} />
          <Heading size="md" className="text-foreground">
            Verifikasi diperlukan
          </Heading>
          <Text size="sm" className={centeredBodyClass}>
            Hanya akun terverifikasi yang bisa menarik dana, dan nama pemilik
            rekening harus sama dengan identitas yang sudah disetujui.
          </Text>
          <Text size="xs" className={centeredStatusClass}>
            Status kamu: {VERIFICATION_LABELS[me.verification_status]}
          </Text>
          <Pressable onPress={() => router.back()} className={centeredButtonClass}>
            <Text size="sm" className={centeredButtonTextClass}>
              Kembali
            </Text>
          </Pressable>
        </VStack>
      </SafeAreaView>
    );
  }

  if (withdrawal) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <WithdrawalStatusView
          withdrawal={withdrawal}
          simulating={simulate.isPending}
          simulateError={simulate.error}
          onSimulate={(outcome) =>
            simulate.mutate(
              { id: withdrawal.id, outcome },
              { onSuccess: setCreated },
            )
          }
          onReset={reset}
          onHome={() => router.replace("/(tabs)")}
        />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        className="flex-1"
      >
        <ScrollView
          className="flex-1"
          contentContainerClassName={contentContainerClass}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
        >
          <HStack className={headerClass}>
            <Pressable
              className={backButtonClass}
              onPress={() => router.back()}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="Go back"
            >
              <Ionicons name="arrow-back" size={20} color={colors.textPrimary} />
            </Pressable>
            <Heading size="md" className="text-foreground">
              Tarik Dana
            </Heading>
          </HStack>

          <Text size="sm" className={balanceLineClass}>
            Saldo tersedia: {available === null ? "—" : formatRupiah(available)}
          </Text>

          <VStack className={bottomSectionClass}>
            <AmountPanel
              amount={numericAmount}
              available={available}
              covered={isCovered}
              onChange={setAmount}
            />

            <AccountPicker
              accounts={accounts}
              selectedId={selected?.id ?? ""}
              onSelect={setSelectedId}
              onDelete={(id) => {
                // Safe at any time: a payout copied the destination onto itself,
                // so this cannot rewrite history.
                if (selected?.id === id) setSelectedId("");
                deleteAccount.mutate(id);
              }}
              onAddAccount={() => router.push("/bank-accounts/intro")}
            />

            {createWithdrawal.isError ? (
              <Text size="sm" className={errorClass}>
                {describeError(createWithdrawal.error)}
              </Text>
            ) : null}

            <Button
              text={createWithdrawal.isPending ? undefined : "Tarik Dana"}
              disabled={!canSubmit}
              onPress={() =>
                createWithdrawal.mutate(
                  {
                    amount: numericAmount,
                    // The id, never the details: the destination was checked when
                    // it was saved, and a body typed here could not be.
                    bank_account_id: selected?.id ?? "",
                  },
                  { onSuccess: setCreated },
                )
              }
              icon={
                createWithdrawal.isPending ? (
                  <ActivityIndicator color="white" />
                ) : undefined
              }
            />
          </VStack>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
