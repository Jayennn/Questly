import { Ionicons } from "@expo/vector-icons";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";

import { BankBadge } from "@/components/bank-account/bank-badge";
import { SubmitError } from "@/components/feedback";
import {
  AppHeader,
  Screen,
  StatusBlock,
  SurfaceCard,
} from "@/components/layout";
import { SuccessBanner } from "@/components/success-banner";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { MotionModal } from "@/components/ui/motion-modal";
import { Pressable } from "@/components/ui/pressable";
import { SpringSwitch } from "@/components/ui/spring-switch";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors, LAYOUT } from "@/constants/theme";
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
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock variant="loading" label="Loading account…" />
      </Screen>
    );
  }

  if (error) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <VStack className="flex-1 items-center justify-center gap-4 px-5">
          <StatusBlock
            variant="error"
            inline
            error={error}
            title="Could not load this account"
            onRetry={() => void refetch()}
          />
          <Box className="w-full max-w-60">
            <Button text="Back" variant="outline" onPress={back} />
          </Box>
        </VStack>
      </Screen>
    );
  }

  if (!account) {
    return (
      <Screen edges={["top", "bottom"]} scroll={false}>
        <StatusBlock
          variant="empty"
          icon="business-outline"
          title="This account is no longer saved"
          body="It may have been removed from another screen. Your payouts that already used it are unaffected."
          actionLabel="Back to accounts"
          onAction={back}
        />
      </Screen>
    );
  }

  return (
    <>
    <Screen
      edges={["top", "bottom"]}
      header={
        <AppHeader
          title="Withdrawal Bank Account Detail"
          onBack={back}
        />
      }
    >
        {saved ? (
          <SuccessBanner
            message="Saved successfully"
            onDismiss={() => setSaved(false)}
          />
        ) : null}

        <SurfaceCard>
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
        </SurfaceCard>

        <Text size="xs" className="text-tertiary-foreground">
          Set as default bank account for:
        </Text>
        <SurfaceCard className="flex-row items-center justify-between gap-3">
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
          <SpringSwitch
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
            accessibilityLabel="Default withdrawal account"
          />
        </SurfaceCard>

        {setDefault.error ? (
          <SubmitError message={describeError(setDefault.error)} />
        ) : null}
    </Screen>

      <MotionModal
        visible={infoOpen}
        onRequestClose={() => setInfoOpen(false)}
        contentClassName={LAYOUT.modal}
      >
        <Text size="md" bold className="text-foreground">
          Default payout account
        </Text>
        <Text size="sm" className="leading-relaxed text-muted-foreground">
          The withdrawal screen starts with this account selected. You can still
          choose a different account for each payout, and nothing is sent until
          you confirm the withdrawal.
        </Text>
        <Button text="Got it" onPress={() => setInfoOpen(false)} />
      </MotionModal>
    </>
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
