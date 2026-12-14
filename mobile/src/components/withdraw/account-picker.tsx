import { Box } from "@/components/ui/box";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator } from "react-native";

import { colors } from "@/constants/theme";
import type { BankAccountList } from "@/lib/types";
import {
  accountBankClass,
  accountHolderClass,
  accountListClass,
  accountMainClass,
  accountNumberClass,
  accountRowActiveClass,
  accountRowClass,
  addToggleClass,
  fieldGroupClass,
  fieldHintClass,
  labelClass,
} from "./styles";

/**
 * The saved destinations, one selectable row each.
 *
 * The screen decides which row starts selected — the user's saved default, or
 * the only account they have — and this component draws whatever it is told.
 * The default is a starting point, not a destination money moves to on its own:
 * the request names the selected row.
 *
 * Adding is not done here. It is a screen with steps (the explanation, the
 * bank picker, the name check), and a form nested in the payout flow would be a
 * second copy of it that drifts.
 */
export function AccountPicker({
  accounts,
  selectedId,
  onSelect,
  onDelete,
  onAddAccount,
}: {
  accounts: BankAccountList | undefined;
  selectedId: string;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onAddAccount: () => void;
}) {
  return (
    <VStack className={fieldGroupClass}>
      <Text size="xs" className={labelClass}>
        Rekening tujuan
      </Text>

      {accounts === undefined ? (
        <ActivityIndicator color={colors.primary} />
      ) : accounts.results.length === 0 ? (
        <Text size="xs" className={fieldHintClass}>
          Belum ada rekening tersimpan. Tambahkan satu — nama pemiliknya harus
          sama dengan identitas yang sudah diverifikasi.
        </Text>
      ) : (
        <VStack className={accountListClass}>
          {accounts.results.map((account) => {
            const isSelected = selectedId === account.id;
            return (
              // Selection and removal are siblings, not nested controls: a
              // Pressable inside a Pressable renders a <button> inside a
              // <button>, which the web build rejects at runtime.
              <Box
                key={account.id}
                className={
                  isSelected
                    ? `${accountRowClass} ${accountRowActiveClass}`
                    : accountRowClass
                }
              >
                <Pressable
                  className="flex-1"
                  onPress={() => onSelect(account.id)}
                  accessibilityRole="button"
                  accessibilityState={{ selected: isSelected }}
                  accessibilityLabel={`${account.bank_short_name} ${account.account_number}`}
                >
                  <VStack className={accountMainClass}>
                    <Text size="sm" className={accountBankClass} numberOfLines={1}>
                      {account.bank_code}
                    </Text>
                    <Text size="sm" className={accountNumberClass} numberOfLines={1}>
                      {account.account_number}
                    </Text>
                    <Text size="xs" className={accountHolderClass} numberOfLines={1}>
                      {account.account_holder_name}
                    </Text>
                  </VStack>
                </Pressable>
                <Pressable
                  hitSlop={10}
                  onPress={() => onDelete(account.id)}
                  accessibilityRole="button"
                  accessibilityLabel={`Remove ${account.bank_short_name} account`}
                >
                  <Ionicons
                    name="close-circle-outline"
                    size={20}
                    color={colors.textSecondary}
                  />
                </Pressable>
              </Box>
            );
          })}
        </VStack>
      )}

      <Pressable onPress={onAddAccount} accessibilityRole="button">
        <Text size="sm" className={addToggleClass}>
          {accounts !== undefined && accounts.results.length > 0
            ? "+ Tambah rekening lain"
            : "+ Tambah rekening"}
        </Text>
      </Pressable>
    </VStack>
  );
}
