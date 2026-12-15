import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { RefreshControl } from "react-native";
import Animated from "react-native-reanimated";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { SubmitError } from "@/components/feedback";
import {
  AppHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import {
  enterFade,
  exitFade,
  layoutTransition,
} from "@/components/motion/animations";
import { Stagger } from "@/components/motion/stagger";
import { SuccessBanner } from "@/components/success-banner";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { MotionModal } from "@/components/ui/motion-modal";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { leaveBankAccountsList } from "@/lib/bankAccountNavigation";
import { useMotionConfig } from "@/lib/motion";
import { useBankAccounts, useDeleteBankAccount } from "@/lib/queries";
import type { BankAccount } from "@/lib/types";

/**
 * The caller's saved payout destinations.
 *
 * The withdrawal screen picks one of these per payout; this screen is where they
 * are added, named, marked as the default the withdrawal screen starts from,
 * and removed. The account number is the server's masked value — the screen
 * needs to tell two accounts apart, not to print a number that ends up in a
 * screenshot.
 */
export default function BankAccountsScreen() {
  const { data, isPending, error, refetch, isRefetching } = useBankAccounts();
  const deleteAccount = useDeleteBankAccount();
  const { reduced } = useMotionConfig();
  const [pendingDelete, setPendingDelete] = useState<BankAccount | null>(null);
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
    leaveBankAccountsList(router);
  };

  const openIntro = () => router.push("/bank-accounts/intro");

  const closeDelete = () => {
    if (deleteAccount.isPending) {
      return;
    }
    deleteAccount.reset();
    setPendingDelete(null);
  };

  return (
    <Screen
      edges={["top", "bottom"]}
      scroll={false}
      header={
        <Box>
          <AppHeader
            title="Withdrawal Bank Account"
            onBack={goBack}
            right={
              <Pressable
                className="h-10 w-10 items-center justify-center rounded-full bg-accent"
                onPress={openIntro}
                hitSlop={8}
                accessibilityRole="button"
                accessibilityLabel="Add a bank account"
              >
                <Ionicons name="add" size={22} color={colors.primary} />
              </Pressable>
            }
          />
          {showSaved ? (
            <Box className="px-5 pb-2">
              <SuccessBanner
                message="Bank account saved"
                onDismiss={() => setDismissedSaved(saved ?? null)}
              />
            </Box>
          ) : null}
        </Box>
      }
    >
      <Animated.FlatList
        data={accounts}
        keyExtractor={(account) => account.id}
        itemLayoutAnimation={layoutTransition(reduced)}
        contentContainerClassName={
          accounts.length === 0 ? LAYOUT.listContentEmpty : LAYOUT.listContent
        }
        showsVerticalScrollIndicator={false}
        renderItem={({ item, index }) => (
          <Stagger index={index} exit>
            <SurfaceCard className="flex-row items-center gap-3">
              <Pressable
                className="flex-1 flex-row items-center gap-3"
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
                    size="md"
                    bold
                    className="tracking-tight text-foreground"
                    numberOfLines={1}
                  >
                    {item.account_holder_name.toUpperCase()}
                  </Text>
                  <Text
                    size="sm"
                    className="text-muted-foreground"
                    numberOfLines={1}
                  >
                    {item.account_number} · {item.bank_short_name}
                  </Text>
                  <HStack className="mt-0.5 flex-wrap gap-1.5">
                    {/*
                      "Verified" is a statement about the name check, not an
                      inquiry to the bank: the server only stores an account
                      whose holder name matched the legal name on the reviewed
                      identity. The detail screen spells that out.
                    */}
                    <Box className="rounded-full bg-success/15 px-2.5 py-1">
                      <Text size="2xs" bold className="text-success">
                        Verified
                      </Text>
                    </Box>
                    {item.is_default ? (
                      <Animated.View
                        entering={enterFade(reduced)}
                        exiting={exitFade(reduced)}
                        layout={layoutTransition(reduced)}
                      >
                        <Box className="rounded-full bg-muted px-2.5 py-1">
                          <Text size="2xs" bold className="text-muted-foreground">
                            Default for withdrawal
                          </Text>
                        </Box>
                      </Animated.View>
                    ) : null}
                    {item.has_pending_withdrawal ? (
                      <Box className="rounded-full bg-warning/15 px-2.5 py-1">
                        <Text size="2xs" bold className="text-warning">
                          Penarikan diproses
                        </Text>
                      </Box>
                    ) : null}
                  </HStack>
                </VStack>
              </Pressable>
              <Pressable
                className={`h-10 w-10 items-center justify-center rounded-full ${
                  item.has_pending_withdrawal
                    ? "bg-muted opacity-50"
                    : "bg-destructive/10 active:opacity-70"
                }`}
                hitSlop={6}
                disabled={Boolean(item.has_pending_withdrawal)}
                onPress={() => setPendingDelete(item)}
                accessibilityRole="button"
                accessibilityState={{
                  disabled: Boolean(item.has_pending_withdrawal),
                }}
                accessibilityLabel={
                  item.has_pending_withdrawal
                    ? "Rekening tidak dapat dihapus karena ada penarikan diproses"
                    : `Delete ${item.bank_short_name} account`
                }
              >
                <Ionicons
                  name={
                    item.has_pending_withdrawal
                      ? "lock-closed-outline"
                      : "trash-outline"
                  }
                  size={19}
                  color={
                    item.has_pending_withdrawal
                      ? colors.textTertiary
                      : colors.error
                  }
                />
              </Pressable>
            </SurfaceCard>
          </Stagger>
        )}
        ListEmptyComponent={
          isPending ? (
            <StatusBlock variant="loading" />
          ) : error ? (
            <StatusBlock
              variant="error"
              error={error}
              title="Could not load your accounts"
              retryLabel="Try again"
              onRetry={() => void refetch()}
            />
          ) : (
            <StatusBlock
              variant="empty"
              icon="business-outline"
              title="No bank account yet"
              body="Tambahkan rekening tujuan untuk penarikan dana. Nama pemilik rekening harus sesuai dengan identitas terverifikasi."
              actionLabel="Add Bank Account"
              onAction={openIntro}
            />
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

      <MotionModal
        visible={pendingDelete !== null}
        onRequestClose={closeDelete}
        contentClassName={LAYOUT.modal}
      >
        <Heading size="lg" bold className="tracking-tight text-foreground">
          Delete bank account?
        </Heading>
        <Text className="text-[13px] leading-[19px] text-muted-foreground">
          {pendingDelete
            ? `${pendingDelete.bank_short_name} ${pendingDelete.account_number} akan dihapus dari daftar rekening tersimpan. Penarikan yang sudah diproses sebelumnya tidak terpengaruh.`
            : ""}
        </Text>
        {deleteAccount.error ? (
          <SubmitError message={describeError(deleteAccount.error)} />
        ) : null}
        <Button
          text={deleteAccount.isPending ? "Deleting…" : "Delete account"}
          variant="outline"
          textStyle={{ color: colors.error }}
          disabled={deleteAccount.isPending}
          onPress={() => {
            if (!pendingDelete) {
              return;
            }
            deleteAccount.mutate(pendingDelete.id, {
              onSuccess: () => {
                deleteAccount.reset();
                setPendingDelete(null);
              },
            });
          }}
        />
        <Pressable
          className="items-center py-2"
          onPress={closeDelete}
          accessibilityRole="button"
          accessibilityLabel="Cancel"
        >
          <Text className="text-[13px] font-medium text-muted-foreground">
            Cancel
          </Text>
        </Pressable>
      </MotionModal>
    </Screen>
  );
}
