import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import { ActivityIndicator } from "react-native";

import { SubmitError } from "@/components/feedback";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRupiah } from "@/lib/format";
import { useCancelQuest, useWithdrawAssignment } from "@/lib/queries";
import type { Quest } from "@/lib/types";

const MAX_REASON_LENGTH = 300;

/**
 * Inline two-step cancellation controls inside `QuestDetailSheet`:
 * - **Quest Giver (`open` / `applied`)**: Cancel quest (E-25) and refund escrow.
 * - **Accepted Adventurer (`accepted` / `in_progress`)**: Withdraw assignment
 *   (E-30), reopening the quest and recording a withdrawal against completion rate.
 */
export function QuestCancellationSection({ quest }: { quest: Quest }) {
  const cancelQuest = useCancelQuest(quest.id);
  const withdrawAssignment = useWithdrawAssignment(quest.id);
  const [confirming, setConfirming] = useState(false);
  const [reason, setReason] = useState("");

  const canCancelQuest =
    quest.my_role === "quest_giver" &&
    (quest.status === "open" || quest.status === "applied");

  const canWithdrawAssignment =
    quest.my_role === "accepted_adventurer" &&
    (quest.status === "accepted" || quest.status === "in_progress");

  if (!canCancelQuest && !canWithdrawAssignment) {
    return null;
  }

  const isGiverAction = canCancelQuest;
  const mutation = isGiverAction ? cancelQuest : withdrawAssignment;
  const trimmed = reason.trim();

  if (!confirming) {
    return (
      <Pressable
        onPress={() => {
          setConfirming(true);
          mutation.reset();
        }}
        accessibilityRole="button"
        accessibilityLabel={
          isGiverAction ? "Cancel quest" : "Withdraw from quest assignment"
        }
        className="flex-row items-center justify-center gap-1.5 rounded-2xl border border-destructive/30 bg-destructive/5 py-2.5"
      >
        <Ionicons
          name="close-circle-outline"
          size={15}
          color={colors.error}
        />
        <Text size="xs" bold className="text-destructive">
          {isGiverAction ? "Batalkan quest" : "Batalkan lamaran / mundur"}
        </Text>
      </Pressable>
    );
  }

  return (
    <VStack className="gap-2.5 rounded-2xl border border-destructive/30 bg-destructive/5 p-4">
      <HStack className="items-center justify-between">
        <Text size="sm" bold className="text-destructive">
          {isGiverAction
            ? "Batalkan quest ini?"
            : "Mundur dari quest ini?"}
        </Text>
        <Pressable
          onPress={() => {
            setConfirming(false);
            mutation.reset();
          }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Close cancellation confirmation"
        >
          <Ionicons name="close" size={18} color={colors.textTertiary} />
        </Pressable>
      </HStack>

      <Text size="xs" className="leading-snug text-muted-foreground">
        {isGiverAction
          ? `Dana escrow sebesar ${formatRupiah(quest.payment_amount)} akan dikembalikan penuh ke saldo wallet kamu.`
          : "Quest akan dibuka kembali untuk Quest Giver, dan pembatalan ini akan mempengaruhi completion rate & Trust Score kamu."}
      </Text>

      <Input
        value={reason}
        onChangeText={setReason}
        placeholder="Alasan pembatalan (opsional, maks. 300 karakter)"
        multiline
        maxLength={MAX_REASON_LENGTH}
        editable={!mutation.isPending}
        accessibilityLabel="Cancellation reason"
        textAlignVertical="top"
        className="flex-1 text-[13px] leading-snug text-foreground placeholder:text-muted-foreground"
        inputContainerStyle={{
          minHeight: 68,
          height: "auto",
          alignItems: "flex-start",
          borderRadius: 14,
          paddingVertical: 10,
        }}
      />

      {mutation.error ? (
        <SubmitError message={describeError(mutation.error)} />
      ) : null}

      <HStack className="gap-2">
        <Box className="flex-1">
          <Button
            text="Kembali"
            variant="outline"
            disabled={mutation.isPending}
            onPress={() => {
              setConfirming(false);
              mutation.reset();
            }}
          />
        </Box>
        <Box className="flex-1">
          <Button
            text={
              mutation.isPending
                ? undefined
                : isGiverAction
                  ? "Ya, batalkan"
                  : "Ya, mundur"
            }
            disabled={mutation.isPending}
            onPress={() =>
              mutation.mutate(trimmed, {
                onSuccess: () => {
                  setConfirming(false);
                  setReason("");
                },
              })
            }
            icon={
              mutation.isPending ? (
                <ActivityIndicator color={colors.background} />
              ) : undefined
            }
          />
        </Box>
      </HStack>
    </VStack>
  );
}
