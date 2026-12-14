import { AmountPanel, MAX_AMOUNT, MIN_AMOUNT } from "@/components/top-up/amount-panel";
import { PaymentView } from "@/components/top-up/payment-view";
import {
  backButtonClass,
  bottomSectionClass,
  contentContainerClass,
  errorClass,
  headerClass,
} from "@/components/top-up/styles";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { Heading } from "@/components/ui/heading";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { Ionicons } from "@expo/vector-icons";
import { useCreateTopUp, useSimulateTopUp, useTopUpStatus } from "@/lib/queries";
import type { TopUp } from "@/lib/types";
import { router } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

/**
 * Top up the wallet.
 *
 * Two steps on one screen: pick an amount, then pay the QRIS code that appears.
 * The code is drawn here rather than on a page the gateway hosts, because the whole
 * point of QRIS is that the payer scans with the bank app already on their phone —
 * sending them to a web page would mean the code they need to scan is behind a
 * browser they have to switch away from.
 *
 * The screen never decides that money arrived. It asks for a code, shows it, and
 * polls until the backend reports what the gateway said. A balance shown as
 * credited before settlement would be a number the user could spend and the ledger
 * did not have.
 *
 * This file is the coordinator — state, mutations, and which of the two views
 * applies. The drawing lives in `src/components/top-up/`.
 */
export default function TopUpScreen() {
  const [amount, setAmount] = useState<string>("");
  const [created, setCreated] = useState<TopUp | null>(null);
  const createTopUp = useCreateTopUp();
  const simulate = useSimulateTopUp();

  const numericAmount = parseInt(amount.replace(/\D/g, ""), 10) || 0;
  const isInRange = numericAmount >= MIN_AMOUNT && numericAmount <= MAX_AMOUNT;

  // Poll only while a code is on screen and still payable.
  const { data: polled } = useTopUpStatus(
    created && created.status === "pending" ? created.id : null,
  );

  // The freshest row wins. Polled first, because it is the only source that can
  // observe the gateway settling on its own — but a terminal row the caller already
  // holds beats a stale poll result, which is why `paid` short-circuits. Copied into
  // state this would need an effect to sync, and an effect that writes the value it
  // reads is a render loop waiting to happen.
  const topUp = created && created.status !== "pending" ? created : (polled ?? created);

  const handlePay = () => {
    if (!isInRange || createTopUp.isPending) {
      return;
    }

    createTopUp.mutate(numericAmount, { onSuccess: setCreated });
  };

  const reset = () => {
    setCreated(null);
    setAmount("");
    createTopUp.reset();
    simulate.reset();
  };

  if (topUp) {
    return (
      <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
        <PaymentView
          topUp={topUp}
          simulating={simulate.isPending}
          simulateError={simulate.error}
          onSimulate={() => simulate.mutate(topUp.id, { onSuccess: setCreated })}
          onReset={reset}
          onHome={() => router.replace("/(tabs)")}
        />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView className="flex-1 bg-background" edges={["top", "bottom"]}>
      <KeyboardAvoidingView
        behavior={Platform.OS === "ios" ? "padding" : "height"}
        className="flex-1"
      >
        <ScrollView
          className="flex-1"
          contentContainerClassName={contentContainerClass}
          showsVerticalScrollIndicator={false}
          keyboardShouldPersistTaps="handled"
        >
          <HStack className={headerClass}>
            <Pressable
              className={backButtonClass}
              onPress={() => router.back()}
              hitSlop={8}
              accessibilityRole="button"
              accessibilityLabel="Go back"
            >
              <Ionicons name="arrow-back" size={20} color={colors.textPrimary} />
            </Pressable>
            <Heading size="md" className="text-foreground">
              Top Up Saldo
            </Heading>
          </HStack>

          <VStack className={bottomSectionClass}>
            <AmountPanel amount={numericAmount} onChange={setAmount} />

            {createTopUp.isError ? (
              <Text size="sm" className={errorClass}>
                {describeError(createTopUp.error)}
              </Text>
            ) : null}

            <Button
              text={createTopUp.isPending ? undefined : "Bayar Sekarang"}
              disabled={!isInRange || createTopUp.isPending}
              onPress={handlePay}
              icon={
                createTopUp.isPending ? (
                  <ActivityIndicator color="white" />
                ) : undefined
              }
            />
          </VStack>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
