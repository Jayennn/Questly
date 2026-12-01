import { Fonts, colors } from "@/constants/theme";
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
} from "@/lib/queries";
import type { EvidenceDraft, Quest } from "@/lib/types";
import * as ImagePicker from "expo-image-picker";
import { useState } from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";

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
  const [picking, setPicking] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const photos = listing.data?.results ?? [];
  const isAdventurer = quest.my_role === "accepted_adventurer";
  const canUpload = canAddEvidence(quest, photos.length);
  const canConfirm = canConfirmCompletion(quest);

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
      add.mutate(draft);
    } finally {
      setPicking(false);
    }
  };

  return (
    <View style={styles.block}>
      <View style={styles.headerRow}>
        <Text style={styles.sectionLabel}>Completion proof</Text>
        {photos.length > 0 ? (
          <Text style={styles.count}>
            {photos.length} {photos.length === 1 ? "photo" : "photos"}
          </Text>
        ) : null}
      </View>

      {listing.isPending ? (
        <ActivityIndicator color={colors.primary} style={styles.spinner} />
      ) : listing.error ? (
        <Text style={styles.error}>{describeError(listing.error)}</Text>
      ) : photos.length === 0 ? (
        <Text style={styles.empty}>
          {isAdventurer
            ? "Photograph the finished work before marking it complete."
            : "The Adventurer has not attached any proof yet."}
        </Text>
      ) : (
        <View style={styles.photoRow}>
          {photos.map((photo) => {
            const note = describeModeration(
              photo.moderation_status,
              photo.moderation_reason,
            );
            return (
              <View key={photo.id} style={styles.photoCell}>
                {/*
                  The URL is a short-lived signed grant, so it is rendered as
                  given: building one here would be a URL the platform never
                  authorised.
                */}
                <Image
                  source={{ uri: photo.url }}
                  style={styles.photo}
                  accessibilityLabel={`Completion photo, ${formatFileSize(
                    photo.byte_size,
                  )}`}
                />
                {note ? <Text style={styles.flag}>{note}</Text> : null}
                <Text style={styles.photoMeta}>
                  {formatRelative(photo.created_at)}
                </Text>
              </View>
            );
          })}
        </View>
      )}

      {canUpload ? (
        <View style={styles.actions}>
          <Pressable
            style={[styles.button, (picking || add.isPending) && styles.buttonBusy]}
            disabled={picking || add.isPending}
            onPress={() => void pick()}
            accessibilityRole="button"
            accessibilityLabel="Add a completion photo"
          >
            {add.isPending ? (
              <ActivityIndicator color={colors.primary} />
            ) : (
              <Text style={styles.buttonText}>
                {photos.length === 0 ? "Add a photo" : "Add another photo"}
              </Text>
            )}
          </Pressable>
          <Text style={styles.slots}>
            {evidenceSlotsLeft(photos.length)} of 5 slots left
          </Text>
        </View>
      ) : null}

      {add.error ? <Text style={styles.error}>{describeError(add.error)}</Text> : null}

      {/*
        Completion is gated on the listing, not on a local flag: the server
        refuses a quest with no evidence, and the listing is the same fact it
        checks. Offering the button with none would be offering a 409.
      */}
      {isAdventurer && quest.status === "in_progress" ? (
        <Pressable
          style={[
            styles.completeButton,
            (photos.length === 0 || complete.isPending) && styles.buttonBusy,
          ]}
          disabled={photos.length === 0 || complete.isPending}
          onPress={() => complete.mutate()}
          accessibilityRole="button"
          accessibilityLabel="Mark the work complete"
        >
          {complete.isPending ? (
            <ActivityIndicator color="#ffffff" />
          ) : (
            <Text style={styles.completeText}>
              {photos.length === 0 ? "Add a photo first" : "Mark work complete"}
            </Text>
          )}
        </Pressable>
      ) : null}

      {complete.error ? (
        <Text style={styles.error}>{describeError(complete.error)}</Text>
      ) : null}

      {/*
        E-36. The success panel outlives the action: once the quest is `paid`,
        `canConfirm` is false, and the Quest Giver still needs to be told what the
        payout cost them rather than watch the section go blank.
      */}
      {confirm.data ? (
        <View style={styles.released}>
          <Text style={styles.releasedTitle}>Payment released</Text>
          <Text style={styles.releasedBody}>
            {formatRupiah(confirm.data.payout.payment_amount)} left escrow. The
            Adventurer received{" "}
            {formatRupiah(Number(confirm.data.payout.adventurer_net))} after the{" "}
            {formatRupiah(Number(confirm.data.payout.platform_commission))}{" "}
            commission.
          </Text>
        </View>
      ) : canConfirm ? (
        confirming ? (
          <View style={styles.confirmCard}>
            <Text style={styles.confirmTitle}>
              Release {formatRupiah(quest.payment_amount)}?
            </Text>
            <Text style={styles.confirmBody}>
              This accepts the work and pays the Adventurer from escrow. It is
              final and cannot be undone.
            </Text>
            <View style={styles.confirmActions}>
              <Pressable
                style={styles.confirmSecondary}
                onPress={() => setConfirming(false)}
                disabled={confirm.isPending}
                accessibilityRole="button"
                accessibilityLabel="Keep reviewing the proof"
              >
                <Text style={styles.confirmSecondaryText}>Keep reviewing</Text>
              </Pressable>
              <Pressable
                style={[
                  styles.confirmPrimary,
                  confirm.isPending && styles.buttonBusy,
                ]}
                onPress={() => confirm.mutate()}
                disabled={confirm.isPending}
                accessibilityRole="button"
                accessibilityLabel="Release the payment"
              >
                {confirm.isPending ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text style={styles.confirmPrimaryText}>Release payment</Text>
                )}
              </Pressable>
            </View>
          </View>
        ) : (
          <Pressable
            style={styles.completeButton}
            onPress={() => setConfirming(true)}
            accessibilityRole="button"
            accessibilityLabel="Confirm completion and release payment"
          >
            <Text style={styles.completeText}>
              Confirm completion &amp; release payment
            </Text>
          </Pressable>
        )
      ) : null}

      {confirm.error ? (
        <Text style={styles.error}>{describeError(confirm.error)}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  block: { gap: 8 },
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  sectionLabel: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  count: {
    fontSize: 12,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  empty: {
    fontSize: 13,
    lineHeight: 18,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  photoRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  photoCell: { gap: 4, width: 96 },
  photo: {
    width: 96,
    height: 96,
    borderRadius: 9,
    backgroundColor: colors.surface,
  },
  flag: {
    fontSize: 10,
    lineHeight: 13,
    color: colors.warning,
    fontFamily: Fonts?.sans,
  },
  photoMeta: {
    fontSize: 10,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  actions: { gap: 4 },
  button: {
    height: 40,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonBusy: { opacity: 0.5 },
  buttonText: {
    fontSize: 13,
    fontWeight: "500",
    color: colors.primary,
    fontFamily: Fonts?.sans,
  },
  slots: {
    fontSize: 11,
    textAlign: "center",
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  completeButton: {
    height: 44,
    borderRadius: 999,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  completeText: {
    fontSize: 14,
    fontWeight: "600",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  released: {
    gap: 4,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: colors.success,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  releasedTitle: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.success,
    fontFamily: Fonts?.sans,
  },
  releasedBody: {
    fontSize: 12,
    lineHeight: 17,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  confirmCard: {
    gap: 8,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    padding: 12,
  },
  confirmTitle: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  confirmBody: {
    fontSize: 12,
    lineHeight: 17,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  confirmActions: { flexDirection: "row", gap: 8 },
  confirmSecondary: {
    flex: 1,
    height: 40,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: "#ffffff",
    alignItems: "center",
    justifyContent: "center",
  },
  confirmSecondaryText: {
    fontSize: 13,
    fontWeight: "500",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  confirmPrimary: {
    flex: 1,
    height: 40,
    borderRadius: 999,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  confirmPrimaryText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  spinner: { marginTop: 4 },
  error: {
    fontSize: 12,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
});
