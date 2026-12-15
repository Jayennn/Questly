import { AmountPanel, FEE, MAX_AMOUNT, MIN_AMOUNT } from "@/components/withdraw/amount-panel";
import {
  addToggleClass,
  balanceLineClass,
  destinationNumberClass,
  fieldGroupClass,
  fieldHintClass,
  labelClass,
} from "@/components/withdraw/styles";
import { WithdrawalStatusView } from "@/components/withdraw/withdrawal-status";
import { SubmitError } from "@/components/feedback";
import {
  AppHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import { Button } from "@/components/ui/button";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { VERIFICATION_LABELS, formatRupiah } from "@/lib/format";
import {
  useBankAccounts,
  useCreateWithdrawal,
  useMe,
  useSimulateWithdrawal,
  useWallet,
  useWithdrawalStatus,
} from "@/lib/queries";
import type { Withdrawal } from "@/lib/types";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator } from "react-native";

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
 * after the funds have been reserved. Saved accounts are managed (created,
 * deleted, marked default) on `/bank-accounts`; this screen only shows the
 * destination number and lets the user jump there.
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

  const [amount, setAmount] = useState<string>("");
  const [created, setCreated] = useState<Withdrawal | null>(null);

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;
  const available =
    wallet === undefined ? null : Number(wallet.available_balance);

  const isInRange = numericAmount >= MIN_AMOUNT && numericAmount <= MAX_AMOUNT;
  const isCovered =
    available === null || (isInRange && numericAmount + FEE <= available);

  // The account the user named the default, or the only one they have. The
  // default is chosen on the bank-account screens — not a guess: the payout
  // request still names this id, so nothing moves unseen.
  const selected =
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
    createWithdrawal.reset();
    simulate.reset();
  };

  if (me === undefined && !meError) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock variant="loading" label="Loading your account…" />
      </Screen>
    );
  }

  if (meError) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock
          variant="error"
          title="Could not load your account"
          error={meError}
          onRetry={() => void refetchMe()}
        />
      </Screen>
    );
  }

  if (me !== undefined && me.verification_status !== "verified") {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock
          variant="empty"
          icon="shield-outline"
          title="Verification required"
          body={`Hanya akun terverifikasi yang bisa menarik dana, dan nama pemilik rekening harus sama dengan identitas yang sudah disetujui. Status kamu: ${VERIFICATION_LABELS[me.verification_status]}.`}
          actionLabel="Kembali"
          onAction={() => router.back()}
        />
      </Screen>
    );
  }

  if (withdrawal) {
    return (
      <Screen
        edges={["top", "bottom"]}
        header={
          <AppHeader
            align="left"
            title="Penarikan"
            onBack={reset}
          />
        }
      >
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
      </Screen>
    );
  }

  return (
    <Screen
      edges={["top", "bottom"]}
      keyboardAvoiding
      header={
        <AppHeader
          align="left"
          title="Tarik Dana"
          onBack={() => router.back()}
        />
      }
    >
      <Text size="sm" className={balanceLineClass}>
        Saldo tersedia: {available === null ? "—" : formatRupiah(available)}
      </Text>

      <AmountPanel
        amount={numericAmount}
        available={available}
        covered={isCovered}
        onChange={setAmount}
      />

      <VStack className={fieldGroupClass}>
        <Text size="xs" className={labelClass}>
          Rekening tujuan
        </Text>
        {accounts === undefined ? (
          <ActivityIndicator color={colors.primary} />
        ) : selected ? (
          <SurfaceCard className="flex-row items-center justify-between gap-3">
            <Text
              size="sm"
              bold
              className={destinationNumberClass}
              numberOfLines={1}
            >
              {selected.account_number_full}
            </Text>
            <Pressable
              onPress={() => router.push("/bank-accounts")}
              accessibilityRole="button"
              accessibilityLabel="Manage bank accounts"
              className="rounded-full bg-accent px-3.5 py-2"
            >
              <Text size="sm" className={addToggleClass}>
                Kelola rekening
              </Text>
            </Pressable>
          </SurfaceCard>
        ) : (
          <>
            <Text size="xs" className={fieldHintClass}>
              {accounts.results.length === 0
                ? "Belum ada rekening tersimpan. Tambahkan satu — nama pemiliknya harus sama dengan identitas yang sudah diverifikasi."
                : "Belum ada rekening default. Pilih salah satu di halaman rekening."}
            </Text>
            <Pressable
              onPress={() =>
                router.push(
                  accounts.results.length === 0
                    ? "/bank-accounts/intro"
                    : "/bank-accounts",
                )
              }
              accessibilityRole="button"
              className="self-start rounded-full bg-accent px-3.5 py-2"
            >
              <Text size="sm" className={addToggleClass}>
                {accounts.results.length === 0
                  ? "+ Tambah rekening"
                  : "Kelola rekening"}
              </Text>
            </Pressable>
          </>
        )}
      </VStack>

      {createWithdrawal.isError ? (
        <SubmitError message={describeError(createWithdrawal.error)} />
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
            <ActivityIndicator color={colors.background} />
          ) : undefined
        }
      />
    </Screen>
  );
}
