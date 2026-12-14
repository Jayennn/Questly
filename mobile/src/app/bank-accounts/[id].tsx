import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Modal, ScrollView, Switch } from "react-native";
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
import { useBankAccounts, useSetDefaultBankAccount } from "@/lib/queries";

/**
 * One saved destination, in full, with the default switch.
 *
 * The switch writes `is_default` on the server, which unsets the previous
 * default in the same transaction. That flag decides which account the
 * withdrawal screen starts from — it never sends anything: the payout request
 * still names its account explicitly, so this screen cannot move money.
 *
 * "Verified" is spelled out as a name check against the approved identity, not
 * as the bank confirming the owner. The server records the difference as
 * `name_checked_by`, and a screen that printed the stronger claim would be
 * asserting a check nobody ran.
 */
export default function BankAccountDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { data, isPending, error, refetch } = useBankAccounts();
  const setDefault = useSetDefaultBankAccount();
  const [saved, setSaved] = useState(false);
  const [infoOpen, setInfoOpen] = useState(false);
  // The switch is controlled by the server's row, which only changes after the
  // invalidated list is re-read. Holding the pressed value until the mutation
  // settles keeps the thumb where the user put it instead of snapping back for
  // the length of a request.
  const [pressedDefault, setPressedDefault] = useState<boolean | null>(null);

  const account = data?.results.find((row) => row.id === id);

  const back = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/bank-accounts");
    }
  };

  if (isPending) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className="flex-1 items-center justify-center gap-2.5 px-6">
          <ActivityIndicator color={colors.primary} />
        </VStack>
      </SafeAreaView>
    );
  }

  if (error) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className="flex-1 items-center justify-center gap-2.5 px-6">
          <Ionicons
            name="cloud-offline-outline"
            size={32}
            color={colors.textTertiary}
          />
          <Text size="md" bold className="text-center text-foreground">
            Could not load this account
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
          <Button text="Back" variant="outline" onPress={back} />
        </VStack>
      </SafeAreaView>
    );
  }

  if (!account) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <VStack className="flex-1 items-center justify-center gap-2.5 px-6">
          <Ionicons
            name="business-outline"
            size={32}
            color={colors.textTertiary}
          />
          <Text size="md" bold className="text-center text-foreground">
            This account is no longer saved
          </Text>
          <Text
            size="sm"
            className="text-center leading-relaxed text-muted-foreground"
          >
            It may have been removed from another screen. Your payouts that
            already used it are unaffected.
          </Text>
          <Button text="Back to accounts" onPress={back} />
        </VStack>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <ScrollView
        contentContainerClassName="grow px-5 pb-6"
        showsVerticalScrollIndicator={false}
      >
        <ScreenHeader title="Withdrawal Bank Account Detail" onClose={back} />

        {saved ? (
          <SuccessBanner
            message="Saved successfully"
            onDismiss={() => setSaved(false)}
          />
        ) : null}

        <Box className="gap-4 rounded-2xl border border-border bg-background p-4">
          <Box className="self-end">
            <BankBadge code={account.bank_code} />
          </Box>

          <DetailField
            label="Bank Name"
            value={account.bank_full_name.toUpperCase()}
          />
          <DetailField label="Status" value="Verified" success />
          <DetailField label="Account Number" value={account.account_number} />
          <DetailField
            label="Account Holder Name"
            value={account.account_holder_name.toUpperCase()}
          />

          <Text
            size="2xs"
            className="border-t border-border pt-3 leading-relaxed text-tertiary-foreground"
          >
            Verified means the holder name matched the legal name on your
            approved identity. The bank itself has not been contacted.
          </Text>
        </Box>

        <Text size="xs" className="mt-6 mb-2 text-tertiary-foreground">
          Set as default bank account for:
        </Text>
        <HStack className="items-center justify-between gap-3 border-y border-border py-3">
          <HStack className="shrink items-center gap-1.5">
            <Text size="sm" className="text-foreground">
              Withdrawal / Payout
            </Text>
            <Pressable
              onPress={() => setInfoOpen(true)}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="What a default account means"
            >
              <Ionicons
                name="information-circle-outline"
                size={16}
                color={colors.textTertiary}
              />
            </Pressable>
          </HStack>
          <Switch
            value={pressedDefault ?? account.is_default}
            onValueChange={(next) => {
              setPressedDefault(next);
              setDefault.mutate(
                { id: account.id, isDefault: next },
                {
                  onSuccess: () => setSaved(true),
                  onSettled: () => setPressedDefault(null),
                },
              );
            }}
            disabled={setDefault.isPending}
            // The native switch paints from colour props, not a className, so
            // these are the one place this screen names the palette.
            trackColor={{ false: colors.border, true: colors.primary }}
            thumbColor={colors.background}
            // `thumbColor` is native-only. The web renderer paints the knob from
            // its own default (#009688, a teal the palette does not contain) and
            // reads `activeThumbColor` instead; spread so the extra prop does not
            // widen the cross-platform `SwitchProps` type.
            {...({ activeThumbColor: colors.background } as Record<string, unknown>)}
            accessibilityLabel="Default withdrawal account"
          />
        </HStack>

        {setDefault.error ? (
          <Text size="xs" className="text-destructive">
            {describeError(setDefault.error)}
          </Text>
        ) : null}
      </ScrollView>

      <Modal
        visible={infoOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setInfoOpen(false)}
      >
        <VStack className="flex-1 items-center justify-center bg-foreground/35 p-6">
          <VStack className="w-full max-w-md gap-3 rounded-2xl bg-background p-5">
            <Text size="md" bold className="text-foreground">
              Default payout account
            </Text>
            <Text
              size="sm"
              className="leading-relaxed text-muted-foreground"
            >
              The withdrawal screen starts with this account selected. You can
              still choose a different account for each payout, and nothing is
              sent until you confirm the withdrawal.
            </Text>
            <Button text="Got it" onPress={() => setInfoOpen(false)} />
          </VStack>
        </VStack>
      </Modal>
    </SafeAreaView>
  );
}

function DetailField({
  label,
  value,
  success = false,
}: {
  label: string;
  value: string;
  success?: boolean;
}) {
  return (
    <VStack className="gap-1">
      <Text size="xs" className="text-tertiary-foreground">
        {label}
      </Text>
      <Text
        size="sm"
        bold
        className={success ? "text-success" : "text-foreground"}
      >
        {value}
      </Text>
    </VStack>
  );
}
