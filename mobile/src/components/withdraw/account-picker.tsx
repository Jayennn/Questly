import { describeError } from "@/lib/api";
import type { BankAccountList } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator, Pressable, Text, TextInput, View } from "react-native";

import { styles } from "./styles";

/**
 * The banks the backend will send to, mirrored so a typo is caught before a
 * request rather than after the funds were reserved. The server owns the list; an
 * unsupported code answers 400 with the codes it accepts.
 */
export const BANKS = [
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

/**
 * The saved destinations, one selectable row each.
 *
 * No default account, deliberately: a default is a silent destination, and the
 * failure mode of a silent destination is money sent to the wrong place by someone
 * in a hurry. The screen pre-selects only when exactly one is saved, which is not a
 * guess.
 */
export function AccountPicker({
  accounts,
  selectedId,
  onSelect,
  onDelete,
  adding,
  onToggleAdding,
}: {
  accounts: BankAccountList | undefined;
  selectedId: string;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  adding: boolean;
  onToggleAdding: () => void;
}) {
  return (
    <View style={styles.fieldGroup}>
      <Text style={styles.label}>Rekening tujuan</Text>

      {accounts === undefined ? (
        <ActivityIndicator color="#056DFF" />
      ) : accounts.results.length === 0 ? (
        <Text style={styles.fieldHint}>
          Belum ada rekening tersimpan. Tambahkan satu di bawah — nama pemiliknya
          harus sama dengan identitas yang sudah diverifikasi.
        </Text>
      ) : (
        <View style={styles.accountList}>
          {accounts.results.map((account) => {
            const isSelected = selectedId === account.id;
            return (
              <Pressable
                key={account.id}
                style={[styles.accountRow, isSelected && styles.accountRowActive]}
                onPress={() => onSelect(account.id)}
              >
                <View style={styles.accountMain}>
                  <Text style={styles.accountBank}>{account.bank_code}</Text>
                  <Text style={styles.accountNumber}>
                    {account.account_number}
                  </Text>
                  <Text style={styles.accountHolder}>
                    {account.account_holder_name}
                  </Text>
                </View>
                <Pressable hitSlop={10} onPress={() => onDelete(account.id)}>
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
        <Pressable onPress={onToggleAdding}>
          <Text style={styles.addToggle}>
            {adding ? "Batal" : "+ Tambah rekening lain"}
          </Text>
        </Pressable>
      ) : null}
    </View>
  );
}

/**
 * Add a destination, checked against the verified legal name.
 *
 * The name is compared by the server at save time, so a mismatch is refused while
 * the user can still correct it — instead of after the funds have been reserved and
 * the gateway has been asked.
 */
export function BankAccountForm({
  bank,
  accountNumber,
  holderName,
  canSubmit,
  pending,
  error,
  onBankChange,
  onAccountNumberChange,
  onHolderNameChange,
  onSubmit,
}: {
  bank: string;
  accountNumber: string;
  holderName: string;
  canSubmit: boolean;
  pending: boolean;
  error: unknown;
  onBankChange: (code: string) => void;
  onAccountNumberChange: (value: string) => void;
  onHolderNameChange: (value: string) => void;
  onSubmit: () => void;
}) {
  return (
    <View style={styles.fieldGroup}>
      <Text style={styles.label}>Bank</Text>
      <View style={styles.bankGrid}>
        {BANKS.map((code) => {
          const isSelected = bank === code;
          return (
            <Pressable
              key={code}
              style={[styles.chip, isSelected && styles.pillActive]}
              onPress={() => onBankChange(code)}
            >
              <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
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
          onAccountNumberChange(text.replace(/\D/g, "").slice(0, 20))
        }
        maxLength={20}
      />

      <Text style={styles.label}>Nama pemilik rekening</Text>
      <TextInput
        style={styles.field}
        placeholder="Sesuai identitas terverifikasi"
        placeholderTextColor="rgba(30, 30, 30, 0.4)"
        value={holderName}
        onChangeText={onHolderNameChange}
        autoCapitalize="words"
      />
      <Text style={styles.fieldHint}>
        Harus sama dengan nama pada identitas yang sudah kamu verifikasi. Server
        menolak nama yang berbeda, dan menolak di sini — bukan setelah dananya
        ditahan.
      </Text>

      {error ? (
        <Text style={styles.error}>{describeError(error)}</Text>
      ) : null}

      <Pressable
        onPress={onSubmit}
        disabled={!canSubmit || pending}
        style={({ pressed }) => [
          styles.secondaryButton,
          pressed && { opacity: 0.9 },
          (!canSubmit || pending) && { opacity: 0.5 },
        ]}
      >
        {pending ? (
          <ActivityIndicator color="#056DFF" />
        ) : (
          <Text style={styles.secondaryButtonText}>Simpan rekening</Text>
        )}
      </Pressable>
    </View>
  );
}
