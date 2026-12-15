import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";

import { AppHeader, Screen } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { continueFromBankAccountIntro } from "@/lib/bankAccountNavigation";

/**
 * What the user reads before typing an account number.
 *
 * This exists because the form cannot fix a wrong name: the server compares the
 * holder against the verified legal name and refuses a mismatch, so the one fact
 * worth stating first is that the two must be the same. Reached from the list's
 * `+`, and shown to first-time users before their first account.
 */
export default function BankAccountIntroScreen() {
  const back = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace("/bank-accounts");
    }
  };

  return (
    <Screen
      edges={["top", "bottom"]}
      scroll={false}
      header={
        <AppHeader onBack={back} backIcon="close" backLabel="Close" />
      }
      footer={
        <VStack className="gap-2 bg-background px-5 pt-3 pb-2">
          <Button
            text="Continue"
            onPress={() => continueFromBankAccountIntro(router)}
          />
          <Button text="Maybe later" variant="outline" onPress={back} />
        </VStack>
      }
    >
      <VStack className="flex-1 items-center justify-center gap-3 px-5">
        <Box className="mb-2 h-33 w-33 items-center justify-center rounded-full bg-primary/10">
          <Ionicons name="business-outline" size={54} color={colors.primary} />
          <Box className="absolute right-2 bottom-2 h-8.5 w-8.5 items-center justify-center rounded-full bg-background">
            <Ionicons name="checkmark-circle" size={28} color={colors.success} />
          </Box>
        </Box>
        <Heading size="xl" bold className="text-center tracking-tight text-foreground">
          Add Bank Account
        </Heading>
        <Text size="sm" className="text-center leading-relaxed text-muted-foreground">
          Pastikan nama pemilik rekening sesuai dengan nama pada e-KTP kamu.
        </Text>
      </VStack>
    </Screen>
  );
}
