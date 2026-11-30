import { formatRupiah } from "@/lib/format";
import { Pressable, Text, TextInput, View } from "react-native";

import { styles, SummaryRow } from "./styles";

const QUICK_AMOUNTS = [50_000, 100_000, 250_000];

/** The backend's floor, ceiling and fee, mirrored so the total is visible first. */
export const MIN_AMOUNT = 10_000;
export const MAX_AMOUNT = 10_000_000;
export const FEE = 2_500;

/**
 * The amount: one big input, three quick picks, and the total it will cost.
 *
 * The hint under the input is the only place the floor, the ceiling and the fee
 * are explained, so it names whichever one currently applies rather than printing
 * three rules and leaving the user to pick.
 */
export function AmountPanel({
  amount,
  available,
  covered,
  onChange,
}: {
  amount: number;
  available: number | null;
  covered: boolean;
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
              : amount > 0 && !covered
                ? `Saldo tidak mencukupi: butuh ${formatRupiah(amount + FEE)} termasuk biaya.`
                : `Biaya ${formatRupiah(FEE)} dipotong di luar nominal.`}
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

      {amount > 0 ? (
        <View style={styles.summary}>
          <SummaryRow label="Nominal" value={formatRupiah(amount)} />
          <SummaryRow label="Biaya" value={formatRupiah(FEE)} />
          <SummaryRow
            label="Total dipotong"
            value={formatRupiah(amount + FEE)}
            total
          />
        </View>
      ) : null}
    </>
  );
}
