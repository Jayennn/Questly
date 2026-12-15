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
import {
  useCancelQuest,
  useReassignApplicant,
  useWithdrawAssignment,
} from "@/lib/queries";
import type { Quest } from "@/lib/types";

const MAX_REASON_LENGTH = 300;

/**
 * Inline cancellation, withdrawal, and accidental-accept reassignment controls:
 * - **Quest Giver (`open` / `applied`)**: Direct cancel (E-25) with 100% escrow refund.
 * - **Quest Giver (`accepted` within 15-min grace, max 1x)**: Reassign applicant
 *   without releasing escrow or penalizing Trust Score.
 * - **Quest Giver (`accepted` / `in_progress`)**: Direct cancel is blocked; shows
 *   escrow-protection notice pointing to dispute/moderation.
 * - **Pending Applicant (`applied`)**: Withdraw pending application with zero
 *   Trust Score penalty (max 1x re-apply allowed).
 * - **Accepted Adventurer (`accepted` / `in_progress`)**: Withdraw assignment
 *   (E-30), reopening quest, reducing Trust Score, and blocking re-apply.
 */
export function QuestCancellationSection({ quest }: { quest: Quest }) {
  const cancelQuest = useCancelQuest(quest.id);
  const withdrawAssignment = useWithdrawAssignment(quest.id);
  const reassignApplicant = useReassignApplicant(quest.id);
  const [confirming, setConfirming] = useState(false);
  const [confirmingReassign, setConfirmingReassign] = useState(false);
  const [reason, setReason] = useState("");

  const canCancelQuest =
    quest.my_role === "quest_giver" &&
    (quest.status === "open" || quest.status === "applied");

  const isGiverLocked =
    quest.my_role === "quest_giver" &&
    (quest.status === "accepted" || quest.status === "in_progress");

  const canReassign = isGiverLocked && Boolean(quest.can_reassign);

  const canWithdrawPending =
    quest.my_role === "applicant" &&
    quest.my_application?.status === "applied" &&
    (quest.status === "open" || quest.status === "applied");

  const canWithdrawAssignment =
    quest.my_role === "accepted_adventurer" &&
    (quest.status === "accepted" || quest.status === "in_progress");

  if (
    !canCancelQuest &&
    !isGiverLocked &&
    !canWithdrawPending &&
    !canWithdrawAssignment
  ) {
    return null;
  }

  // Case 1 & Case 3: Quest Giver once an Adventurer is accepted or in progress.
  if (isGiverLocked) {
    return (
      <VStack className="gap-3">
        {canReassign ? (
          confirmingReassign ? (
            <VStack className="gap-2.5 rounded-2xl border border-primary/30 bg-accent p-4">
              <HStack className="items-center justify-between">
                <Text size="sm" bold className="text-foreground">
                  Ganti Pelamar?
                </Text>
                <Pressable
                  onPress={() => {
                    setConfirmingReassign(false);
                    reassignApplicant.reset();
                  }}
                  hitSlop={8}
                  accessibilityRole="button"
                  accessibilityLabel="Tutup konfirmasi ganti pelamar"
                >
                  <Ionicons
                    name="close"
                    size={18}
                    color={colors.textTertiary}
                  />
                </Pressable>
              </HStack>

              <Text size="xs" className="leading-snug text-muted-foreground">
                Quest akan dibuka kembali tanpa melepas dana escrow. Pelamar
                yang dibatalkan tidak terkena penalti Trust Score, dan pelamar
                lain akan kembali menunggu pilihanmu (maksimal 1× per quest).
              </Text>

              {reassignApplicant.error ? (
                <SubmitError message={describeError(reassignApplicant.error)} />
              ) : null}

              <HStack className="gap-2">
                <Box className="flex-1">
                  <Button
                    text="Kembali"
                    variant="outline"
                    disabled={reassignApplicant.isPending}
                    onPress={() => {
                      setConfirmingReassign(false);
                      reassignApplicant.reset();
                    }}
                  />
                </Box>
                <Box className="flex-1">
                  <Button
                    text={
                      reassignApplicant.isPending ? undefined : "Ya, Ganti"
                    }
                    disabled={reassignApplicant.isPending}
                    onPress={() =>
                      reassignApplicant.mutate(undefined, {
                        onSuccess: () => setConfirmingReassign(false),
                      })
                    }
                    icon={
                      reassignApplicant.isPending ? (
                        <ActivityIndicator color={colors.background} />
                      ) : undefined
                    }
                  />
                </Box>
              </HStack>
            </VStack>
          ) : (
            <Pressable
              onPress={() => {
                setConfirmingReassign(true);
                reassignApplicant.reset();
              }}
              accessibilityRole="button"
              accessibilityLabel="Ganti pelamar dalam masa tenggang"
              className="flex-row items-center justify-center gap-1.5 rounded-2xl border border-primary/30 bg-accent py-2.5"
            >
              <Ionicons
                name="swap-horizontal-outline"
                size={16}
                color={colors.primary}
              />
              <Text size="xs" bold className="text-primary">
                Ganti Pelamar (Masa Tenggang 15 Mnt)
              </Text>
            </Pressable>
          )
        ) : null}

        <HStack className="items-start gap-2.5 rounded-2xl border border-border bg-muted/50 p-3.5">
          <Ionicons
            name="shield-checkmark-outline"
            size={18}
            color={colors.primary}
          />
          <Text size="xs" className="flex-1 leading-relaxed text-muted-foreground">
            Pelamar sudah diterima, sehingga pembatalan atau penghapusan quest
            sepihak dinonaktifkan dan dana escrow tetap tertahan aman hingga
            misi selesai.
          </Text>
        </HStack>
      </VStack>
    );
  }

  const isGiverAction = canCancelQuest;
  const mutation = isGiverAction ? cancelQuest : withdrawAssignment;
  const trimmed = reason.trim();

  const triggerLabel = isGiverAction
    ? "Batalkan quest"
    : canWithdrawPending
      ? "Batalkan lamaran"
      : "Mundur dari penugasan";

  const confirmTitle = isGiverAction
    ? "Batalkan quest ini?"
    : canWithdrawPending
      ? "Batalkan lamaran kamu?"
      : "Mundur dari quest ini?";

  const confirmBody = isGiverAction
    ? `Dana escrow sebesar ${formatRupiah(quest.payment_amount)} akan dikembalikan penuh ke saldo wallet kamu.`
    : canWithdrawPending
      ? "Lamaranmu akan dibatalkan tanpa penalti Trust Score. Kamu masih dapat melamar ulang maksimal 1 kali selama quest masih terbuka."
      : "Quest akan dibuka kembali untuk Quest Giver, Trust Score kamu akan berkurang, dan kamu tidak dapat melamar kembali pada quest ini.";

  if (!confirming) {
    return (
      <Pressable
        onPress={() => {
          setConfirming(true);
          mutation.reset();
        }}
        accessibilityRole="button"
        accessibilityLabel={triggerLabel}
        className="flex-row items-center justify-center gap-1.5 rounded-2xl border border-destructive/30 bg-destructive/5 py-2.5"
      >
        <Ionicons
          name="close-circle-outline"
          size={15}
          color={colors.error}
        />
        <Text size="xs" bold className="text-destructive">
          {triggerLabel}
        </Text>
      </Pressable>
    );
  }

  return (
    <VStack className="gap-2.5 rounded-2xl border border-destructive/30 bg-destructive/5 p-4">
      <HStack className="items-center justify-between">
        <Text size="sm" bold className="text-destructive">
          {confirmTitle}
        </Text>
        <Pressable
          onPress={() => {
            setConfirming(false);
            mutation.reset();
          }}
          hitSlop={8}
          accessibilityRole="button"
          accessibilityLabel="Tutup konfirmasi pembatalan"
        >
          <Ionicons name="close" size={18} color={colors.textTertiary} />
        </Pressable>
      </HStack>

      <Text size="xs" className="leading-snug text-muted-foreground">
        {confirmBody}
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
                : isGiverAction || canWithdrawPending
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
