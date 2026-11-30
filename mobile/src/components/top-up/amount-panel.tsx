import { formatRupiah } from "@/lib/format";
import { Pressable, Text, TextInput, View } from "react-native";

import { styles } from "./styles";

const QUICK_AMOUNTS = [15000, 25000, 50000];

/** The backend's floor and ceiling, mirrored so the button disables before a request. */
export const MIN_AMOUNT = 10_000;
export const MAX_AMOUNT = 10_000_000;

/**
 * Pick an amount.
 *
 * The hint names the bound that currently applies rather than printing both, so a
 * figure below the floor is explained by the floor and not by a rule about the
 * ceiling.
 */
export function AmountPanel({
  amount,
  onChange,
}: {
  amount: number;
  onChange: (digits: string) => void;
}) {
  return (
    <>
      <View style={styles.centerSection}>
        <TextInput
          style={styles.amountInput}
          keyboardType="numeric"
          placeholder="Min. Rp10.000"
          placeholderTextColor="rgba(30, 30, 30, 0.4)"
          value={amount > 0 ? `Rp${formatRupiah(amount).slice(3)}` : ""}
          onChangeText={(text) => onChange(text.replace(/\D/g, ""))}
          textAlign="center"
          autoFocus
        />
        <Text style={styles.hint}>
          {amount > 0 && amount < MIN_AMOUNT
            ? `Minimum ${formatRupiah(MIN_AMOUNT)}`
            : amount > MAX_AMOUNT
              ? `Maximum ${formatRupiah(MAX_AMOUNT)}`
              : "Bayar dengan QRIS dari aplikasi bank atau e-wallet mana pun."}
        </Text>
      </View>

      <View style={styles.pillsRow}>
        {QUICK_AMOUNTS.map((value) => {
          const isSelected = amount === value;
          return (
            <Pressable
              key={value}
              style={[styles.pill, isSelected && styles.pillActive]}
              onPress={() => onChange(value.toString())}
            >
              <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                {formatRupiah(value)}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </>
  );
}
