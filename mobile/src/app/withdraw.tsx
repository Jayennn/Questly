import { Fonts } from "@/constants/theme";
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
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

/**
 * The banks the backend will send to, mirrored so a typo is caught before a
 * request rather than after the funds were reserved. The server owns the list;
 * an unsupported code answers 400 with the codes it accepts.
 */
const BANKS = [
  "BCA",
  "BNI",
  "BRI",
  "MANDIRI",
  "PERMATA",
  "CIMB",
  "BSI",
  "DANAMON",
  "BTN",
  "OCBC",
  "PANIN",
  "MEGA",
] as const;

const QUICK_AMOUNTS = [50_000, 100_000, 250_000];

/** The backend's floor, ceiling and fee, mirrored so the total is visible first. */
const MIN_AMOUNT = 10_000;
const MAX_AMOUNT = 10_000_000;
const FEE = 2_500;

/**
 * Take money out of the wallet.
 *
 * Two steps on one screen: say where the money goes, then watch the payout
 * settle. The screen never claims the money arrived — the server reserves the
 * funds first and only the bank's answer settles them, so a balance shown as
 * sent before the gateway said so would be a number the ledger does not have.
 *
 * **The destination is a saved account, not three fields.** It is added once, and
 * its holder name is checked against the verified identity at that moment — so a
 * name that will be refused is refused while the user can still fix it, rather
 * than after the funds have been reserved. This screen then only picks which of
 * their accounts the money leaves from.
 *
 * There is no default account, deliberately: a default is a silent destination,
 * and the failure mode of a silent destination is money sent to the wrong place
 * by someone in a hurry.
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

  // The freshest row wins, the same way the top-up screen decides: the poll is
  // the only source that can observe the bank answering on its own, and a
  // terminal row already held beats a stale poll.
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
    const settled = withdrawal.status !== "processing";
    return (
      <SafeAreaView style={styles.safeArea} edges={["top", "bottom"]}>
        <ScrollView
          style={styles.container}
          contentContainerStyle={styles.contentContainer}
          showsVerticalScrollIndicator={false}
        >
          <View style={styles.header}>
            <Pressable style={styles.backButton} onPress={reset} hitSlop={8}>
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
                  Bank belum mengonfirmasi. Nominal dan biaya sudah ditahan dari
                  saldo kamu, jadi saldo itu tidak bisa dipakai lagi.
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
                  Bank menarik kembali dana setelah sempat masuk. Nominal dan
                  biaya sudah kembali ke saldo kamu.
                </Text>
              </>
            ) : (
              <>
                <Ionicons name="close-circle" size={44} color="#ff3b30" />
                <Text style={styles.statusTitle}>Penarikan gagal</Text>
                <Text style={styles.statusBody}>
                  Tidak ada dana yang keluar. Nominal dan biaya sudah kembali ke
                  saldo kamu.
                </Text>
              </>
            )}

            {withdrawal.failure_code ? (
              <Text style={styles.failureCode}>{withdrawal.failure_code}</Text>
            ) : null}
          </View>

          <View style={styles.summary}>
            {/* Read from the withdrawal, not from the saved account: these are
                the details the money actually went to, and they stay correct
                even if that account is edited or deleted afterwards. */}
            <SummaryRow label="Bank" value={withdrawal.bank_code} />
            <SummaryRow label="Rekening" value={withdrawal.account_number} />
            <SummaryRow label="Atas nama" value={withdrawal.account_holder_name} />
            <SummaryRow
              label="Nominal"
              value={formatRupiah(Number(withdrawal.amount))}
            />
            <SummaryRow label="Biaya" value={formatRupiah(Number(withdrawal.fee))} />
            <SummaryRow
              label="Total dipotong"
              value={formatRupiah(Number(withdrawal.total_debited))}
              total
            />
          </View>

          {withdrawal.simulatable && withdrawal.status === "processing" ? (
            <View style={styles.sandbox}>
              <View style={styles.sandboxNote}>
                <Ionicons
                  name="information-circle-outline"
                  size={16}
                  color="#b26a00"
                />
                <Text style={styles.sandboxText}>
                  Mode sandbox: akun ini tidak punya kanal transfer bank, jadi
                  payout tidak akan selesai sendiri. Selesaikan lewat simulasi di
                  bawah untuk menguji alurnya.
                </Text>
              </View>
              <View style={styles.sandboxActions}>
                <Pressable
                  disabled={simulate.isPending}
                  onPress={() =>
                    simulate.mutate(
                      { id: withdrawal.id, outcome: "succeed" },
                      { onSuccess: setCreated },
                    )
                  }
                  style={styles.devButton}
                >
                  {simulate.isPending ? (
                    <ActivityIndicator color="#8e8e93" />
                  ) : (
                    <Text style={styles.devText}>
                      Simulasikan berhasil (sandbox)
                    </Text>
                  )}
                </Pressable>
                <Pressable
                  disabled={simulate.isPending}
                  onPress={() =>
                    simulate.mutate(
                      { id: withdrawal.id, outcome: "fail" },
                      { onSuccess: setCreated },
                    )
                  }
                  style={styles.devButton}
                >
                  <Text style={styles.devText}>Simulasikan gagal (sandbox)</Text>
                </Pressable>
              </View>
            </View>
          ) : null}

          {simulate.isError ? (
            <Text style={styles.error}>{describeError(simulate.error)}</Text>
          ) : null}

          <Pressable
            onPress={() => (settled ? router.replace("/(tabs)") : reset())}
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
            Saldo tersedia:{" "}
            {available === null ? "—" : formatRupiah(available)}
          </Text>

          <View style={styles.centerSection}>
            <TextInput
              style={styles.amountInput}
              keyboardType="numeric"
              placeholder="Min. Rp10.000"
              placeholderTextColor="rgba(30, 30, 30, 0.4)"
              value={
                numericAmount > 0
                  ? `Rp${formatRupiah(numericAmount).slice(3)}`
                  : ""
              }
              onChangeText={(text) => {
                setAmount(text.replace(/\D/g, ""));
              }}
              textAlign="center"
              autoFocus
            />
            <Text style={styles.hint}>
              {numericAmount > 0 && numericAmount < MIN_AMOUNT
                ? `Minimum ${formatRupiah(MIN_AMOUNT)}`
                : numericAmount > MAX_AMOUNT
                  ? `Maximum ${formatRupiah(MAX_AMOUNT)}`
                  : numericAmount > 0 && !isCovered
                    ? `Saldo tidak mencukupi: butuh ${formatRupiah(numericAmount + FEE)} termasuk biaya.`
                    : `Biaya ${formatRupiah(FEE)} dipotong di luar nominal.`}
            </Text>
          </View>

          <View style={styles.bottomSection}>
            <View style={styles.pillsRow}>
              {QUICK_AMOUNTS.map((value) => {
                const isSelected = numericAmount === value;
                return (
                  <Pressable
                    key={value}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => setAmount(value.toString())}
                  >
                    <Text
                      style={[
                        styles.pillText,
                        isSelected && styles.pillTextActive,
                      ]}
                    >
                      {formatRupiah(value)}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            {numericAmount > 0 ? (
              <View style={styles.summary}>
                <SummaryRow
                  label="Nominal"
                  value={formatRupiah(numericAmount)}
                />
                <SummaryRow label="Biaya" value={formatRupiah(FEE)} />
                <SummaryRow
                  label="Total dipotong"
                  value={formatRupiah(numericAmount + FEE)}
                  total
                />
              </View>
            ) : null}

            <View style={styles.fieldGroup}>
              <Text style={styles.label}>Rekening tujuan</Text>

              {accounts === undefined ? (
                <ActivityIndicator color="#056DFF" />
              ) : accounts.results.length === 0 ? (
                <Text style={styles.fieldHint}>
                  Belum ada rekening tersimpan. Tambahkan satu di bawah — nama
                  pemiliknya harus sama dengan identitas yang sudah diverifikasi.
                </Text>
              ) : (
                <View style={styles.accountList}>
                  {accounts.results.map((account) => {
                    const isSelected = selected?.id === account.id;
                    return (
                      <Pressable
                        key={account.id}
                        style={[
                          styles.accountRow,
                          isSelected && styles.accountRowActive,
                        ]}
                        onPress={() => setSelectedId(account.id)}
                      >
                        <View style={styles.accountMain}>
                          <Text style={styles.accountBank}>
                            {account.bank_code}
                          </Text>
                          <Text style={styles.accountNumber}>
                            {account.account_number}
                          </Text>
                          <Text style={styles.accountHolder}>
                            {account.account_holder_name}
                          </Text>
                        </View>
                        <Pressable
                          hitSlop={10}
                          onPress={() => {
                            // Safe at any time: a payout copied the destination
                            // onto itself, so this cannot rewrite history.
                            if (selected?.id === account.id) setSelectedId("");
                            deleteAccount.mutate(account.id);
                          }}
                        >
                          <Ionicons
                            name="close-circle-outline"
                            size={20}
                            color="#8e8e93"
                          />
                        </Pressable>
                      </Pressable>
                    );
                  })}
                </View>
              )}

              {accounts !== undefined && accounts.results.length > 0 ? (
                <Pressable onPress={() => setAdding((open) => !open)}>
                  <Text style={styles.addToggle}>
                    {adding ? "Batal" : "+ Tambah rekening lain"}
                  </Text>
                </Pressable>
              ) : null}
            </View>

            {adding || (accounts !== undefined && accounts.results.length === 0) ? (
              <View style={styles.fieldGroup}>
                <Text style={styles.label}>Bank</Text>
                <View style={styles.bankGrid}>
                  {BANKS.map((code) => {
                    const isSelected = bank === code;
                    return (
                      <Pressable
                        key={code}
                        style={[styles.chip, isSelected && styles.pillActive]}
                        onPress={() => setBank(code)}
                      >
                        <Text
                          style={[
                            styles.pillText,
                            isSelected && styles.pillTextActive,
                          ]}
                        >
                          {code}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>

                <Text style={styles.label}>Nomor rekening</Text>
                <TextInput
                  style={styles.field}
                  keyboardType="numeric"
                  placeholder="6–20 digit"
                  placeholderTextColor="rgba(30, 30, 30, 0.4)"
                  value={accountNumber}
                  onChangeText={(text) =>
                    setAccountNumber(text.replace(/\D/g, "").slice(0, 20))
                  }
                  maxLength={20}
                />

                <Text style={styles.label}>Nama pemilik rekening</Text>
                <TextInput
                  style={styles.field}
                  placeholder="Sesuai identitas terverifikasi"
                  placeholderTextColor="rgba(30, 30, 30, 0.4)"
                  value={holderName}
                  onChangeText={setHolderName}
                  autoCapitalize="words"
                />
                <Text style={styles.fieldHint}>
                  Harus sama dengan nama pada identitas yang sudah kamu
                  verifikasi. Server menolak nama yang berbeda, dan menolak di
                  sini — bukan setelah dananya ditahan.
                </Text>

                {createAccount.isError ? (
                  <Text style={styles.error}>
                    {describeError(createAccount.error)}
                  </Text>
                ) : null}

                <Pressable
                  onPress={() =>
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
                  disabled={!canAddAccount || createAccount.isPending}
                  style={({ pressed }) => [
                    styles.secondaryButton,
                    pressed && { opacity: 0.9 },
                    (!canAddAccount || createAccount.isPending) && {
                      opacity: 0.5,
                    },
                  ]}
                >
                  {createAccount.isPending ? (
                    <ActivityIndicator color="#056DFF" />
                  ) : (
                    <Text style={styles.secondaryButtonText}>
                      Simpan rekening
                    </Text>
                  )}
                </Pressable>
              </View>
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
                    // The id, never the details: the destination was checked
                    // when it was saved, and a body typed here could not be.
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

function SummaryRow({
  label,
  value,
  total = false,
}: {
  label: string;
  value: string;
  total?: boolean;
}) {
  return (
    <View style={[styles.summaryRow, total && styles.summaryRowTotal]}>
      <Text style={[styles.summaryLabel, total && styles.summaryLabelTotal]}>
        {label}
      </Text>
      <Text style={[styles.summaryValue, total && styles.summaryValueTotal]}>
        {value}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  keyboardView: {
    flex: 1,
  },
  container: {
    flex: 1,
  },
  contentContainer: {
    flexGrow: 1,
    paddingHorizontal: 24,
    paddingBottom: 24,
    gap: 12,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 16,
    gap: 12,
  },
  backButton: {
    width: 32,
    height: 32,
    alignItems: "center",
    justifyContent: "center",
  },
  backArrow: {
    fontSize: 22,
    color: "#1e1e1e",
  },
  headerTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  balanceLine: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
  },
  centerSection: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 12,
    paddingVertical: 12,
  },
  amountInput: {
    fontFamily: Fonts.sans,
    fontWeight: "700",
    fontSize: 40,
    color: "#1e1e1e",
    width: "100%",
    paddingVertical: 8,
    textAlign: "center",
    outlineWidth: 0,
  },
  hint: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 16,
  },
  bottomSection: {
    gap: 16,
  },
  pillsRow: {
    flexDirection: "row",
    gap: 8,
  },
  pill: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
    alignItems: "center",
  },
  pillActive: {
    backgroundColor: "#056DFF",
    borderColor: "#056DFF",
  },
  pillText: {
    fontFamily: Fonts.sans,
    fontWeight: "500",
    fontSize: 13,
    color: "#1e1e1e",
  },
  pillTextActive: {
    color: "#ffffff",
  },
  summary: {
    borderRadius: 16,
    backgroundColor: "#f7f8fa",
    paddingVertical: 4,
    paddingHorizontal: 16,
  },
  summaryRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 8,
  },
  summaryRowTotal: {
    borderTopWidth: 1,
    borderTopColor: "#e5e7eb",
  },
  summaryLabel: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
  },
  summaryLabelTotal: {
    fontWeight: "600",
    color: "#1e1e1e",
  },
  summaryValue: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#1e1e1e",
  },
  summaryValueTotal: {
    fontWeight: "700",
  },
  fieldGroup: {
    gap: 8,
  },
  label: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  bankGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  chip: {
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
  },
  field: {
    borderWidth: 1,
    borderColor: "#ededed",
    borderRadius: 14,
    paddingHorizontal: 16,
    paddingVertical: 14,
    fontFamily: Fonts.sans,
    fontSize: 15,
    color: "#1e1e1e",
    outlineWidth: 0,
  },
  fieldHint: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  accountList: {
    gap: 8,
  },
  accountRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderWidth: 1,
    borderColor: "#ededed",
    borderRadius: 14,
    paddingHorizontal: 16,
    paddingVertical: 12,
  },
  accountRowActive: {
    borderColor: "#056DFF",
    backgroundColor: "rgba(5, 109, 255, 0.06)",
  },
  accountMain: {
    gap: 2,
  },
  accountBank: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 14,
    color: "#1e1e1e",
  },
  accountNumber: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#1e1e1e",
    letterSpacing: 0.5,
  },
  accountHolder: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  addToggle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 13,
    color: "#056DFF",
    paddingVertical: 4,
  },
  secondaryButton: {
    borderWidth: 1,
    borderColor: "#056DFF",
    borderRadius: 14,
    paddingVertical: 14,
    alignItems: "center",
    marginTop: 4,
  },
  secondaryButtonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 15,
    color: "#056DFF",
  },
  error: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#ff3b30",
    textAlign: "center",
  },
  statusSection: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 24,
  },
  statusTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  statusBody: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    color: "#8e8e93",
    textAlign: "center",
    paddingHorizontal: 24,
  },
  failureCode: {
    fontFamily: Fonts.sans,
    fontSize: 11,
    color: "#8e8e93",
    letterSpacing: 0.5,
  },
  sandbox: {
    gap: 8,
  },
  sandboxNote: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 6,
    backgroundColor: "#fff7e6",
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 12,
  },
  sandboxText: {
    flex: 1,
    fontFamily: Fonts.sans,
    fontSize: 12,
    lineHeight: 17,
    color: "#8a5300",
  },
  sandboxActions: {
    alignItems: "center",
  },
  devButton: {
    alignItems: "center",
    paddingVertical: 8,
  },
  devText: {
    fontFamily: Fonts.sans,
    fontSize: 13,
    color: "#8e8e93",
    textDecorationLine: "underline",
  },
  centered: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    paddingHorizontal: 32,
  },
  centeredTitle: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 18,
    color: "#1e1e1e",
  },
  centeredBody: {
    fontFamily: Fonts.sans,
    fontSize: 14,
    lineHeight: 20,
    color: "#8e8e93",
    textAlign: "center",
  },
  centeredStatus: {
    fontFamily: Fonts.sans,
    fontSize: 12,
    color: "#8e8e93",
  },
  centeredButton: {
    marginTop: 8,
    paddingVertical: 12,
    paddingHorizontal: 24,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#ededed",
  },
  centeredButtonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 14,
    color: "#1e1e1e",
  },
  wrapper: {
    width: "100%",
  },
  gradientButton: {
    height: 54,
    borderRadius: 999,
    alignItems: "center",
    justifyContent: "center",
    overflow: "hidden",
  },
  innerShadow: {
    ...StyleSheet.absoluteFill,
  },
  buttonText: {
    fontFamily: Fonts.sans,
    fontWeight: "600",
    fontSize: 16,
    color: "#ffffff",
  },
});
