import { AccountPicker, BankAccountForm } from "@/components/withdraw/account-picker";
import { AmountPanel, FEE, MAX_AMOUNT, MIN_AMOUNT } from "@/components/withdraw/amount-panel";
import { styles } from "@/components/withdraw/styles";
import { WithdrawalStatusView } from "@/components/withdraw/withdrawal-status";
import { describeError } from "@/lib/api";
import { VERIFICATION_LABELS, formatRupiah } from "@/lib/format";
import {
  useBankAccounts,
  useCreateBankAccount,
  useCreateWithdrawal,
  useDeleteBankAccount,
  useMe,
  useSimulateWithdrawal,
  useWallet,
  useWithdrawalStatus,
} from "@/lib/queries";
import type { Withdrawal } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { LinearGradient } from "expo-linear-gradient";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  View,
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
 * There is no default account, deliberately: a default is a silent destination, and
 * the failure mode of a silent destination is money sent to the wrong place by
 * someone in a hurry.
 *
 * This file is the coordinator — state, mutations, and which of the three views
 * applies. The drawing lives in `src/components/withdraw/`.
 */
export default function WithdrawScreen() {
  const { data: me } = useMe();
  const { data: wallet } = useWallet();
  const createWithdrawal = useCreateWithdrawal();
  const simulate = useSimulateWithdrawal();
  const { data: accounts } = useBankAccounts();
  const createAccount = useCreateBankAccount();
  const deleteAccount = useDeleteBankAccount();

  const [amount, setAmount] = useState<string>("");
  const [selectedId, setSelectedId] = useState<string>("");
  const [adding, setAdding] = useState(false);
  const [bank, setBank] = useState<string>("");
  const [accountNumber, setAccountNumber] = useState<string>("");
  const [holderName, setHolderName] = useState<string>("");
  const [created, setCreated] = useState<Withdrawal | null>(null);

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;
  const available =
    wallet === undefined ? null : Number(wallet.available_balance);

  const isInRange = numericAmount >= MIN_AMOUNT && numericAmount <= MAX_AMOUNT;
  const isAccountValid = /^\d{6,20}$/.test(accountNumber);
  const isHolderValid = holderName.trim().length >= 3;
  const isCovered =
    available === null || (isInRange && numericAmount + FEE <= available);

  // The account the user picked, or the only one they have. Never guessed from a
  // default: with two accounts saved, one of them is not obviously "theirs".
  const selected =
    accounts?.results.find((row) => row.id === selectedId) ??
    (accounts?.results.length === 1 ? accounts.results[0] : undefined);

  const canAddAccount = isAccountValid && isHolderValid && bank !== "";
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
    setAdding(false);
    setBank("");
    setAccountNumber("");
    setHolderName("");
    createWithdrawal.reset();
    simulate.reset();
    createAccount.reset();
  };

  if (me !== undefined && me.verification_status !== "verified") {
    return (
      <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
        <View style={styles.centered}>
          <Ionicons name="shield-outline" size={44} color="#8e8e93" />
          <Text style={styles.centeredTitle}>Verifikasi diperlukan</Text>
          <Text style={styles.centeredBody}>
            Hanya akun terverifikasi yang bisa menarik dana, dan nama pemilik
            rekening harus sama dengan identitas yang sudah disetujui.
          </Text>
          <Text style={styles.centeredStatus}>
            Status kamu: {VERIFICATION_LABELS[me.verification_status]}
          </Text>
          <Pressable onPress={() => router.back()} style={styles.centeredButton}>
            <Text style={styles.centeredButtonText}>Kembali</Text>
          </Pressable>
        </View>
      </SafeAreaView>
    );
  }

  if (withdrawal) {
    return (
      <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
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
            <Text style={styles.headerTitle}>Tarik Dana</Text>
          </View>

          <Text style={styles.balanceLine}>
            Saldo tersedia: {available === null ? "—" : formatRupiah(available)}
          </Text>

          <View style={styles.bottomSection}>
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
              adding={adding}
              onToggleAdding={() => setAdding((open) => !open)}
            />

            {adding || (accounts !== undefined && accounts.results.length === 0) ? (
              <BankAccountForm
                bank={bank}
                accountNumber={accountNumber}
                holderName={holderName}
                canSubmit={canAddAccount}
                pending={createAccount.isPending}
                error={createAccount.error}
                onBankChange={setBank}
                onAccountNumberChange={setAccountNumber}
                onHolderNameChange={setHolderName}
                onSubmit={() =>
                  createAccount.mutate(
                    {
                      bank_code: bank,
                      account_number: accountNumber,
                      account_holder_name: holderName.trim(),
                    },
                    {
                      onSuccess: (account) => {
                        setSelectedId(account.id);
                        setAdding(false);
                        setBank("");
                        setAccountNumber("");
                        setHolderName("");
                      },
                    },
                  )
                }
              />
            ) : null}

            {createWithdrawal.isError ? (
              <Text style={styles.error}>
                {describeError(createWithdrawal.error)}
              </Text>
            ) : null}

            <Pressable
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
              disabled={!canSubmit}
              style={({ pressed }) => [
                styles.wrapper,
                pressed && { opacity: 0.9 },
                !canSubmit && { opacity: 0.5 },
              ]}
            >
              <LinearGradient
                colors={["#056DFF", "#3884FF"]}
                start={{ x: 0, y: 1 }}
                end={{ x: 0, y: 0 }}
                style={styles.gradientButton}
              >
                <View style={styles.innerShadow} pointerEvents="none" />
                {createWithdrawal.isPending ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text style={styles.buttonText}>Tarik Dana</Text>
                )}
              </LinearGradient>
            </Pressable>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
