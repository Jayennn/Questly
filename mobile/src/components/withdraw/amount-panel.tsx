import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { formatRupiah } from "@/lib/format";
import { TextInput } from "react-native";

import {
  amountInputClass,
  amountInputStyle,
  centerSectionClass,
  hintClass,
  pillActiveClass,
  pillClass,
  pillTextActiveClass,
  pillTextClass,
  pillsRowClass,
  summaryClass,
  SummaryRow,
} from "./styles";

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
      <VStack className={centerSectionClass}>
        <TextInput
          className={amountInputClass}
          style={amountInputStyle}
          keyboardType="numeric"
          placeholder="Min. Rp10.000"
          placeholderTextColor={colors.textTertiary}
          value={amount > 0 ? `Rp${formatRupiah(amount).slice(3)}` : ""}
          onChangeText={(text) => onChange(text.replace(/\D/g, "").slice(0, 8))}
          maxLength={12}
          textAlign="center"
          autoFocus
        />
        <Text size="sm" className={hintClass}>
          {amount > 0 && amount < MIN_AMOUNT
            ? `Minimum ${formatRupiah(MIN_AMOUNT)}`
            : amount > MAX_AMOUNT
              ? `Maximum ${formatRupiah(MAX_AMOUNT)}`
              : amount > 0 && !covered
                ? `Saldo tidak mencukupi: butuh ${formatRupiah(amount + FEE)} termasuk biaya.`
                : `Biaya ${formatRupiah(FEE)} dipotong di luar nominal.`}
        </Text>
      </VStack>

      <HStack className={pillsRowClass}>
        {QUICK_AMOUNTS.map((value) => {
          const isSelected = amount === value;
          return (
            <Pressable
              key={value}
              className={
                isSelected ? `${pillClass} ${pillActiveClass}` : pillClass
              }
              onPress={() => onChange(value.toString())}
            >
              <Text
                size="sm"
                className={
                  isSelected
                    ? `${pillTextClass} ${pillTextActiveClass}`
                    : pillTextClass
                }
              >
                {formatRupiah(value)}
              </Text>
            </Pressable>
          );
        })}
      </HStack>

      {amount > 0 ? (
        <VStack className={summaryClass}>
          <SummaryRow label="Nominal" value={formatRupiah(amount)} />
          <SummaryRow label="Biaya" value={formatRupiah(FEE)} />
          <SummaryRow
            label="Total dipotong"
            value={formatRupiah(amount + FEE)}
            total
          />
        </VStack>
      ) : null}
    </>
  );
}
