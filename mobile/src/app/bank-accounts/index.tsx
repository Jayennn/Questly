import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { ScreenHeader } from "@/components/screen-header";
import { SuccessBanner } from "@/components/success-banner";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { useBankAccounts } from "@/lib/queries";

/**
 * The caller's saved payout destinations.
 *
 * The withdrawal screen picks one of these per payout; this screen is where they
 * are added and named, and where one can be marked the default the withdrawal
 * screen starts from. The account number is the server's masked value — the
 * screen needs to tell two accounts apart, not to print a number that ends up in
 * a screenshot.
 */
export default function BankAccountsScreen() {
  const { data, isPending, error, refetch, isRefetching } = useBankAccounts();
  // The form lands here with a token that changes on every save. Compared with
  // the token the user dismissed, so returning to a list that is already
  // mounted still shows the new confirmation — and dismissing it stays
  // dismissed.
  const { saved } = useLocalSearchParams<{ saved?: string }>();
  const [dismissedSaved, setDismissedSaved] = useState<string | null>(null);
  const showSaved = saved !== undefined && saved !== dismissedSaved;

  const accounts = data?.results ?? [];

  const goBack = () => {
    // A deep link into this route has nothing behind it, so the profile is the
    // honest destination rather than a `back()` that does nothing.
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/profile");
    }
  };

  const openIntro = () => router.push("/bank-accounts/intro");

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <FlatList
        data={accounts}
        keyExtractor={(account) => account.id}
        contentContainerClassName={
          accounts.length === 0
            ? "grow justify-center px-5 pb-6"
            : "grow px-5 pb-6"
        }
        showsVerticalScrollIndicator={false}
        ListHeaderComponent={
          <Box>
            <ScreenHeader
              title="Withdrawal Bank Account"
              onClose={goBack}
              right={
                <Pressable
                  onPress={openIntro}
                  hitSlop={8}
                  accessibilityRole="button"
                  accessibilityLabel="Add a bank account"
                >
                  <Ionicons name="add" size={26} color={colors.primary} />
                </Pressable>
              }
            />
            {showSaved ? (
              <SuccessBanner
                message="Bank account saved"
                onDismiss={() => setDismissedSaved(saved ?? null)}
              />
            ) : null}
          </Box>
        }
        renderItem={({ item }) => (
          <Pressable
            className="flex-row items-center gap-3 rounded-2xl border border-border bg-background p-4"
            onPress={() =>
              router.push({
                pathname: "/bank-accounts/[id]",
                params: { id: item.id },
              })
            }
            accessibilityRole="button"
            accessibilityLabel={`Open ${item.bank_short_name} account detail`}
          >
            <BankBadge code={item.bank_code} />
            <VStack className="min-w-0 flex-1 gap-1">
              <Text
                size="sm"
                bold
                className="tracking-tight text-foreground"
                numberOfLines={1}
              >
                {item.account_holder_name.toUpperCase()}
              </Text>
              <Text
                size="xs"
                className="text-muted-foreground"
                numberOfLines={1}
              >
                {item.account_number} · {item.bank_short_name}
              </Text>
              <HStack className="mt-0.5 flex-wrap gap-1.5">
                {/*
                  "Verified" is a statement about the name check, not an
                  inquiry to the bank: the server only stores an account whose
                  holder name matched the legal name on the reviewed identity.
                  The detail screen spells that out.
                */}
                <Box className="rounded-full bg-success/15 px-2.5 py-1">
                  <Text size="2xs" bold className="text-success">
                    Verified
                  </Text>
                </Box>
                {item.is_default ? (
                  <Box className="rounded-full bg-muted px-2.5 py-1">
                    <Text size="2xs" bold className="text-muted-foreground">
                      Default for withdrawal
                    </Text>
                  </Box>
                ) : null}
              </HStack>
            </VStack>
          </Pressable>
        )}
        ItemSeparatorComponent={() => <Box className="h-3" />}
        /*
          Both branches are `View`s, not `VStack`s: VirtualizedList clones the
          empty component with `style={[inversionStyle, previous]}`, and on web
          the gluestack layout primitives render a raw `div`, which cannot take
          an RN style array.
        */
        ListEmptyComponent={
          isPending ? (
            <ActivityIndicator color={colors.primary} />
          ) : error ? (
            <View className="items-center justify-center gap-2.5 px-6">
              <Ionicons
                name="cloud-offline-outline"
                size={32}
                color={colors.textTertiary}
              />
              <Text size="md" bold className="text-center text-foreground">
                Could not load your accounts
              </Text>
              <Text
                size="sm"
                className="text-center leading-relaxed text-muted-foreground"
              >
                {describeError(error)}
              </Text>
              <Button
                text="Try again"
                variant="outline"
                onPress={() => void refetch()}
              />
            </View>
          ) : (
            <View className="items-center justify-center gap-2.5 px-6">
              <Ionicons
                name="business-outline"
                size={32}
                color={colors.textTertiary}
              />
              <Text size="md" bold className="text-center text-foreground">
                No bank account yet
              </Text>
              <Text
                size="sm"
                className="text-center leading-relaxed text-muted-foreground"
              >
                Add the account you want your withdrawals paid into. The holder
                name must match your verified identity.
              </Text>
              <Button text="Add Bank Account" onPress={openIntro} />
            </View>
          )
        }
        refreshControl={
          <RefreshControl
            refreshing={isRefetching}
            onRefresh={() => void refetch()}
            tintColor={colors.primary}
          />
        }
      />
    </SafeAreaView>
  );
}
