import { Ionicons } from "@expo/vector-icons";
import { router } from "expo-router";
import { ActivityIndicator, Pressable as RNPressable } from "react-native";
import { useState } from "react";

import { SubmitError } from "@/components/feedback";
import { StyledImage } from "@/components/ui/interop";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { canConfirmCompletion } from "@/lib/completion";
import {
  canAddEvidence,
  describeModeration,
  evidenceSlotsLeft,
  formatFileSize,
} from "@/lib/evidence";
import { formatRelative, formatRupiah } from "@/lib/format";
import {
  useAddQuestEvidence,
  useCompleteWork,
  useConfirmCompletion,
  useQuestEvidence,
  useRequestRevision,
} from "@/lib/queries";
import type { EvidenceDraft, Quest } from "@/lib/types";
import * as ImagePicker from "expo-image-picker";

/**
 * Completion proof, for the two people it is between.
 *
 * Two views in one component because they are one question asked from two sides:
 * the Adventurer is asked "show the work", the Quest Giver "is this the work?".
 * Splitting them would duplicate the upload, the listing and the empty state, and
 * the two would drift.
 *
 * The screen never decides who may do what — the server does, and refuses. What
 * it decides is whether to *offer* the action, so a button never fails: the
 * Adventurer sees an upload control only while the quest is in progress, and the
 * Quest Giver sees the photos as soon as there are any, with the confirm action
 * beside them (E-36).
 *
 * Confirming is a two-step action on purpose. The first press opens the
 * confirmation card rather than firing the mutation, because the payout is
 * irreversible: it moves the Quest Giver's money to the Adventurer and cannot be
 * recalled, and a single stray tap on a screen full of photos must not be enough.
 */
export function QuestEvidenceSection({ quest }: { quest: Quest }) {
  const listing = useQuestEvidence(quest.id);
  const add = useAddQuestEvidence(quest.id);
  const complete = useCompleteWork(quest.id);
  const confirm = useConfirmCompletion(quest.id);
  const requestRevision = useRequestRevision(quest.id);
  const [picking, setPicking] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [revising, setRevising] = useState(false);
  const [revisionReason, setRevisionReason] = useState("");
  const [failedDraft, setFailedDraft] = useState<EvidenceDraft | null>(null);

  const photos = listing.data?.results ?? [];
  const isAdventurer = quest.my_role === "accepted_adventurer";
  const canUpload = canAddEvidence(quest, photos.length);
  const canConfirm = canConfirmCompletion(quest);
  const revisionCount = quest.revision_count ?? 0;
  const maxRevisions = quest.max_revisions ?? 2;
  const canRequestRevision = canConfirm && revisionCount < maxRevisions;

  const uploadDraft = (draft: EvidenceDraft) => {
    setFailedDraft(null);
    add.mutate(draft, {
      onError: () => setFailedDraft(draft),
      onSuccess: () => setFailedDraft(null),
    });
  };

  const pick = async () => {
    setPicking(true);
    try {
      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        // No crop: the proof is the whole frame, and a crop the uploader chose is
        // one the Quest Giver cannot see past.
        allowsEditing: false,
        quality: 0.85,
      });
      if (result.canceled) {
        return;
      }
      const asset = result.assets[0];
      const draft: EvidenceDraft = {
        uri: asset.uri,
        name: asset.fileName ?? `evidence.${asset.mimeType?.split("/")[1] ?? "jpg"}`,
        type: asset.mimeType ?? "image/jpeg",
        file: asset.file,
      };
      uploadDraft(draft);
    } finally {
      setPicking(false);
    }
  };

  return (
    <VStack className="gap-2">
      <HStack className="items-center justify-between">
        <Text size="sm" bold className="text-foreground">
          Completion proof
        </Text>
        {photos.length > 0 ? (
          <Text size="xs" className="text-muted-foreground">
            {photos.length} {photos.length === 1 ? "photo" : "photos"}
          </Text>
        ) : null}
      </HStack>

      {listing.isPending ? (
        <ActivityIndicator color={colors.primary} className="mt-1" />
      ) : listing.error ? (
        <Text size="xs" className="text-destructive">
          {describeError(listing.error)}
        </Text>
      ) : photos.length === 0 ? (
        <Text size="sm" className="leading-relaxed text-tertiary-foreground">
          {isAdventurer
            ? "Foto hasil pekerjaan sebelum menandai misi selesai."
            : quest.status === "completed" || quest.status === "paid"
              ? "Misi telah diselesaikan."
              : "Belum ada lampiran bukti dari Adventurer."}
        </Text>
      ) : (
        <HStack className="flex-wrap gap-2">
          {photos.map((photo, index) => {
            const note = describeModeration(
              photo.moderation_status,
              photo.moderation_reason,
            );
            return (
              <VStack key={photo.id} className="w-24 gap-1">
                {/*
                  The URL is a short-lived signed grant, so it is rendered as
                  given: building one here would be a URL the platform never
                  authorised.
                */}
                <RNPressable
                  onPress={() =>
                    router.replace({
                      pathname: "/quest/[id]/evidence",
                      params: { id: quest.id, index: String(index) },
                    })
                  }
                  accessibilityRole="button"
                  accessibilityLabel={`Preview completion photo ${index + 1} of ${photos.length}`}
                >
                  <Box className="relative h-24 w-24 overflow-hidden rounded-xl bg-muted">
                    <StyledImage
                      source={{ uri: photo.url }}
                      className="h-24 w-24"
                      contentFit="cover"
                      accessibilityLabel={`Completion photo, ${formatFileSize(
                        photo.byte_size,
                      )}`}
                    />
                    <Box className="absolute bottom-1 right-1 rounded-full bg-foreground/70 p-1">
                      <Ionicons
                        name="expand-outline"
                        size={11}
                        color={colors.background}
                      />
                    </Box>
                  </Box>
                </RNPressable>
                {note ? (
                  <Text className="text-[10px] leading-tight text-warning">
                    {note}
                  </Text>
                ) : null}
                <Text className="text-[10px] text-tertiary-foreground">
                  {formatRelative(photo.created_at)}
                </Text>
              </VStack>
            );
          })}
        </HStack>
      )}

      {canUpload ? (
        <VStack className="gap-1">
          <Button
            text={
              add.isPending
                ? undefined
                : photos.length === 0
                  ? "Add a photo"
                  : "Add another photo"
            }
            variant="outline"
            disabled={picking || add.isPending}
            onPress={() => void pick()}
            accessibilityRole="button"
            accessibilityLabel="Add a completion photo"
            icon={
              add.isPending ? (
                <ActivityIndicator color={colors.primary} />
              ) : undefined
            }
          />
          <Text size="2xs" className="text-center text-tertiary-foreground">
            {evidenceSlotsLeft(photos.length)} of 5 slots left
          </Text>
        </VStack>
      ) : null}

      {add.error ? (
        <VStack className="gap-2 rounded-2xl border border-destructive/25 bg-destructive/5 p-3">
          <SubmitError message={describeError(add.error)} />
          {failedDraft ? (
            <HStack className="items-center gap-3">
              <StyledImage
                source={{ uri: failedDraft.uri }}
                className="h-12 w-12 rounded-xl bg-secondary"
                contentFit="cover"
              />
              <Box className="flex-1">
                <Button
                  text={add.isPending ? undefined : "Coba Lagi Unggah"}
                  variant="outline"
                  disabled={add.isPending}
                  onPress={() => uploadDraft(failedDraft)}
                  icon={
                    add.isPending ? (
                      <ActivityIndicator color={colors.primary} />
                    ) : undefined
                  }
                />
              </Box>
            </HStack>
          ) : null}
        </VStack>
      ) : null}

      {isAdventurer && quest.status === "in_progress" && quest.revision_note ? (
        <HStack className="items-start gap-2 rounded-2xl border border-warning/30 bg-warning/10 p-3">
          <Ionicons name="alert-circle" size={16} color={colors.warning} />
          <VStack className="flex-1 gap-0.5">
            <Text size="xs" bold className="text-foreground">
              Catatan Revisi dari Quest Giver ({revisionCount}/{maxRevisions})
            </Text>
            <Text size="xs" className="leading-snug text-muted-foreground">
              {quest.revision_note}
            </Text>
          </VStack>
        </HStack>
      ) : null}

      {/*
        Completion is gated on the listing, not on a local flag: the server
        refuses a quest with no evidence, and the listing is the same fact it
        checks. Offering the button with none would be offering a 409.
      */}
      {isAdventurer && quest.status === "in_progress" ? (
        <Button
          text={
            complete.isPending
              ? undefined
              : photos.length === 0
                ? "Add a photo first"
                : "Mark work complete"
          }
          disabled={photos.length === 0 || complete.isPending}
          onPress={() => complete.mutate()}
          accessibilityRole="button"
          accessibilityLabel="Mark the work complete"
          icon={
            complete.isPending ? (
              // The primary fill's own foreground: a spinner in the accent
              // colour would vanish into the button.
              <ActivityIndicator color={colors.background} />
            ) : undefined
          }
        />
      ) : null}

      {complete.error ? <SubmitError message={describeError(complete.error)} /> : null}

      {/*
        E-36. The success panel outlives the action: once the quest is `paid`,
        `canConfirm` is false, and the Quest Giver still needs to be told what the
        payout cost them rather than watch the section go blank.
      */}
      {confirm.data ? (
        <VStack className="gap-1 rounded-2xl border border-success/25 bg-success/15 p-4">
          <HStack className="items-center gap-1.5">
            <Ionicons name="checkmark-circle" size={14} color={colors.success} />
            <Text size="sm" bold className="text-success">
              Payment released
            </Text>
          </HStack>
          <Text size="xs" className="leading-relaxed text-muted-foreground">
            {formatRupiah(confirm.data.payout.payment_amount)} left escrow. The
            Adventurer received{" "}
            {formatRupiah(Number(confirm.data.payout.adventurer_net))} after the{" "}
            {formatRupiah(Number(confirm.data.payout.platform_commission))}{" "}
            commission.
          </Text>
        </VStack>
      ) : canConfirm ? (
        confirming ? (
          <VStack className="gap-2 rounded-2xl border border-border bg-muted p-4">
            <Text size="sm" bold className="text-foreground" numberOfLines={2}>
              Release {formatRupiah(quest.payment_amount)}?
            </Text>
            <Text size="xs" className="leading-relaxed text-muted-foreground">
              This accepts the work and pays the Adventurer from escrow. It is
              final and cannot be undone.
            </Text>
            <HStack className="gap-2">
              <Box className="flex-1">
                <Button
                  text="Keep reviewing"
                  variant="outline"
                  onPress={() => setConfirming(false)}
                  disabled={confirm.isPending}
                  accessibilityRole="button"
                  accessibilityLabel="Keep reviewing the proof"
                />
              </Box>
              <Box className="flex-1">
                <Button
                  text={confirm.isPending ? undefined : "Release payment"}
                  disabled={confirm.isPending}
                  onPress={() => confirm.mutate()}
                  accessibilityRole="button"
                  accessibilityLabel="Release the payment"
                  icon={
                    confirm.isPending ? (
                      <ActivityIndicator color={colors.background} />
                    ) : undefined
                  }
                />
              </Box>
            </HStack>
          </VStack>
        ) : (
          <VStack className="gap-2.5">
            <Button
              text="Setujui & Rilis Dana"
              disabled={confirm.isPending || requestRevision.isPending}
              onPress={() => {
                setRevising(false);
                setConfirming(true);
              }}
              accessibilityRole="button"
              accessibilityLabel="Confirm completion and release payment"
            />

            {canRequestRevision ? (
              revising ? (
                <VStack className="gap-2 rounded-2xl border border-primary/25 bg-accent p-3.5">
                  <Text size="xs" bold className="text-foreground">
                    Minta Revisi Bukti ({revisionCount + 1}/{maxRevisions})
                  </Text>
                  <Input
                    value={revisionReason}
                    onChangeText={setRevisionReason}
                    placeholder="Jelaskan bagian bukti yang perlu diperbaiki..."
                    multiline
                    maxLength={300}
                    editable={!requestRevision.isPending}
                  />
                  {requestRevision.error ? (
                    <SubmitError message={describeError(requestRevision.error)} />
                  ) : null}
                  <HStack className="gap-2">
                    <Box className="flex-1">
                      <Button
                        text="Batal"
                        variant="outline"
                        disabled={requestRevision.isPending}
                        onPress={() => {
                          setRevising(false);
                          requestRevision.reset();
                        }}
                      />
                    </Box>
                    <Box className="flex-1">
                      <Button
                        text={
                          requestRevision.isPending
                            ? undefined
                            : "Kirim Revisi"
                        }
                        disabled={
                          requestRevision.isPending ||
                          revisionReason.trim().length === 0
                        }
                        onPress={() =>
                          requestRevision.mutate(revisionReason.trim(), {
                            onSuccess: () => {
                              setRevising(false);
                              setRevisionReason("");
                            },
                          })
                        }
                        icon={
                          requestRevision.isPending ? (
                            <ActivityIndicator color={colors.background} />
                          ) : undefined
                        }
                      />
                    </Box>
                  </HStack>
                </VStack>
              ) : (
                <Button
                  text={`Minta Revisi (sisa ${maxRevisions - revisionCount}×)`}
                  variant="outline"
                  disabled={confirm.isPending || requestRevision.isPending}
                  onPress={() => setRevising(true)}
                  accessibilityRole="button"
                  accessibilityLabel="Minta revisi bukti kerja"
                />
              )
            ) : (
              <HStack className="items-start gap-2 rounded-2xl border border-border bg-muted/50 p-3">
                <Ionicons
                  name="information-circle-outline"
                  size={16}
                  color={colors.textSecondary}
                />
                <Text size="xs" className="flex-1 leading-snug text-muted-foreground">
                  Batas permintaan revisi ({maxRevisions}×) sudah tercapai.
                  Silakan pilih{" "}
                  <Text size="xs" bold className="text-foreground">
                    Setujui & Rilis Dana
                  </Text>{" "}
                  untuk menyelesaikan quest ini.
                </Text>
              </HStack>
            )}
          </VStack>
        )
      ) : null}

      {confirm.error ? (
        <SubmitError message={describeError(confirm.error)} />
      ) : null}
    </VStack>
  );
}
