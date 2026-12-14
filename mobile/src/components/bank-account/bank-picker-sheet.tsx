import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator, FlatList, Modal, View } from "react-native";
import { useState } from "react";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { Box } from "@/components/ui/box";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useBanks } from "@/lib/queries";
import type { BankDirectoryEntry } from "@/lib/types";

/**
 * Pick one payable bank from the server's catalogue.
 *
 * The list is fetched rather than copied into the client: it is the same closed
 * set the save validates against, so a bank offered here cannot be one the
 * server refuses. Search matches the code and both names, because a user may
 * know the brand, the abbreviation, or the legal entity.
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
    <Modal
      visible={visible}
      transparent
      animationType="slide"
      onRequestClose={onClose}
    >
      <Box className="flex-1 justify-end bg-foreground/35">
        <Pressable
          className="absolute inset-0"
          onPress={onClose}
          accessibilityRole="button"
          accessibilityLabel="Close bank list"
        />
        <Box className="max-h-[80%] gap-3 rounded-t-3xl bg-background px-5 pt-4 pb-6">
          <HStack className="items-center justify-between gap-3">
            <Text size="md" bold className="text-foreground">
              Select Bank
            </Text>
            <Pressable
              onPress={onClose}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="Close bank list"
            >
              <Ionicons name="close" size={22} color={colors.textPrimary} />
            </Pressable>
          </HStack>

          <Input
            placeholder="Search bank"
            value={query}
            onChangeText={setQuery}
            autoCapitalize="none"
            autoCorrect={false}
            leftAccessory={
              <Ionicons name="search" size={16} color={colors.textTertiary} />
            }
          />

          {banks.isPending ? (
            <ActivityIndicator color={colors.primary} className="py-6" />
          ) : banks.error ? (
            <Box className="items-center py-6">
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
              className="grow-0"
              contentContainerClassName="gap-1"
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
                // `View`, not `Box`: VirtualizedList clones the empty component
                // with a style array, and on web `Box` is a raw `div`.
                <View className="items-center py-6">
                  <Text
                    size="sm"
                    className="text-center leading-relaxed text-muted-foreground"
                  >
                    No bank matches that name.
                  </Text>
                </View>
              }
            />
          )}
        </Box>
      </Box>
    </Modal>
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
          ? "flex-row items-center gap-3 rounded-lg bg-primary/10 px-1 py-2.5"
          : "flex-row items-center gap-3 rounded-lg px-1 py-2.5"
      }
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      accessibilityLabel={bank.short_name}
    >
      <BankBadge code={bank.bank_code} />
      <VStack className="min-w-0 flex-1 gap-0.5">
        <Text
          size="sm"
          className="font-medium text-foreground"
          numberOfLines={1}
        >
          {bank.short_name}
        </Text>
        <Text
          size="2xs"
          className="text-tertiary-foreground"
          numberOfLines={1}
        >
          {bank.full_name}
        </Text>
      </VStack>
      {selected ? (
        <Ionicons name="checkmark" size={18} color={colors.primary} />
      ) : null}
    </Pressable>
  );
}
