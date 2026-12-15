import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import { ActivityIndicator, FlatList, View } from "react-native";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { AppBottomSheet } from "@/components/ui/app-bottom-sheet";
import { Box } from "@/components/ui/box";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useBanks } from "@/lib/queries";
import type { BankDirectoryEntry } from "@/lib/types";

/**
 * Pick one payable bank from the server's catalogue inside the unified
 * near-full-screen `AppBottomSheet`.
 */
export function BankPickerSheet({
  visible,
  selectedCode,
  onSelect,
  onClose,
}: {
  visible: boolean;
  selectedCode: string;
  onSelect: (code: string) => void;
  onClose: () => void;
}) {
  const banks = useBanks();
  const [query, setQuery] = useState("");

  const needle = query.trim().toLowerCase();
  const rows = (banks.data?.results ?? []).filter(
    (bank) =>
      needle === "" ||
      bank.bank_code.toLowerCase().includes(needle) ||
      bank.short_name.toLowerCase().includes(needle) ||
      bank.full_name.toLowerCase().includes(needle),
  );

  return (
    <AppBottomSheet
      visible={visible}
      onClose={onClose}
      title="Select Bank"
      subtitle="Pilih bank konvensional untuk penarikan"
      closeLabel="Close bank list"
      heightRatio={0.88}
    >
      <VStack className="flex-1 gap-3 px-5 pt-4">
        <Input
          placeholder="Cari nama atau kode bank"
          value={query}
          onChangeText={setQuery}
          autoCapitalize="none"
          autoCorrect={false}
          leftAccessory={
            <Ionicons name="search" size={18} color={colors.primary} />
          }
        />

        {banks.isPending ? (
          <ActivityIndicator color={colors.primary} className="py-8" />
        ) : banks.error ? (
          <Box className="items-center py-8">
            <Text
              size="sm"
              className="text-center leading-relaxed text-muted-foreground"
            >
              {describeError(banks.error)}
            </Text>
          </Box>
        ) : (
          <FlatList
            data={rows}
            keyExtractor={(bank) => bank.bank_code}
            keyboardShouldPersistTaps="handled"
            className="flex-1"
            contentContainerClassName="gap-1.5 pb-4"
            showsVerticalScrollIndicator={false}
            renderItem={({ item }) => (
              <BankRow
                bank={item}
                selected={item.bank_code === selectedCode}
                onPress={() => {
                  onSelect(item.bank_code);
                  onClose();
                }}
              />
            )}
            ListEmptyComponent={
              // `View`, not `Box`: VirtualizedList clones the empty
              // component with a style array, and on web `Box` is a raw `div`.
              <View className="items-center py-8">
                <Text
                  size="sm"
                  className="text-center leading-relaxed text-muted-foreground"
                >
                  Tidak ada bank yang cocok dengan pencarian.
                </Text>
              </View>
            }
          />
        )}
      </VStack>
    </AppBottomSheet>
  );
}

function BankRow({
  bank,
  selected,
  onPress,
}: {
  bank: BankDirectoryEntry;
  selected: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      className={
        selected
          ? "flex-row items-center gap-3 rounded-2xl border border-primary/25 bg-accent px-3.5 py-3.5 active:opacity-80"
          : "flex-row items-center gap-3 rounded-2xl border border-transparent px-3.5 py-3.5 active:opacity-70"
      }
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      accessibilityLabel={bank.short_name}
    >
      <BankBadge code={bank.bank_code} />
      <VStack className="min-w-0 flex-1 gap-0.5">
        <Text
          size="md"
          className="font-semibold text-foreground"
          numberOfLines={1}
        >
          {bank.short_name}
        </Text>
        <Text
          size="xs"
          className="text-muted-foreground"
          numberOfLines={1}
        >
          {bank.full_name}
        </Text>
      </VStack>
      {selected ? (
        <Ionicons name="checkmark-circle" size={20} color={colors.primary} />
      ) : null}
    </Pressable>
  );
}
