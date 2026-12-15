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
} from "./styles";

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
              : "Bayar dengan QRIS dari aplikasi bank atau e-wallet mana pun."}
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
    </>
  );
}
