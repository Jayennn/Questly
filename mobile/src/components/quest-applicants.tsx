import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import { ActivityIndicator } from "react-native";

import { ApplicantProfileSheet } from "@/components/applicant-profile-sheet";
import { SubmitError } from "@/components/feedback";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  isApplicantSuspended,
  orderApplicantsForGiver,
} from "@/lib/executorTracker";
import { formatRelative } from "@/lib/format";
import { evaluateApplicantEligibility } from "@/lib/publicProfile";
import {
  useApproveApplicant,
  useQuestApplicants,
  useRejectApplicant,
} from "@/lib/queries";
import type { Quest, QuestApplicant } from "@/lib/types";

/**
 * The applicant list and the Quest Giver's decision (E-27 / E-28 / E-29).
 *
 * Rendered only for the quest's owner while the quest can still receive a
 * decision (`open` or `applied`). Before this section existed, a Quest Giver saw
 * only the applicant *count* on the sheet and had no way to approve or reject
 * anyone — the endpoints were live but the client never called them.
 *
 * The server is the authority on every rule: only the owner may read the list,
 * a suspended or unverified applicant cannot be approved, and approving one
 * applicant auto-rejects the rest. The section mirrors the eligibility it is
 * given (`account_status`, `verification_status`) so it does not offer an
 * Approve button the server would refuse with a 409.
 */
export function QuestApplicantsSection({ quest }: { quest: Quest }) {
  const isOwner = quest.my_role === "quest_giver";
  const deciding = quest.status === "open" || quest.status === "applied";
  const [selectedApplicantId, setSelectedApplicantId] = useState<string | null>(
    null,
  );
  const [confirmApproveId, setConfirmApproveId] = useState<string | null>(null);
  const listing = useQuestApplicants(quest.id, isOwner && deciding);
  const approve = useApproveApplicant(quest.id);
  const reject = useRejectApplicant(quest.id);

  if (!isOwner || !deciding) {
    return null;
  }

  const applicants = orderApplicantsForGiver(listing.data?.results ?? []);
  const selectedApplicant =
    applicants.find((row) => row.id === selectedApplicantId) ?? null;
  const pending = listing.data?.pending_decision ?? 0;
  const decisionError = approve.error ?? reject.error;

  const handleApprove = (applicantId: string) => {
    approve.mutate(applicantId, {
      onSuccess: () => {
        setSelectedApplicantId(null);
        setConfirmApproveId(null);
      },
    });
  };

  const handleReject = (applicantId: string) => {
    reject.mutate(applicantId, {
      onSuccess: () => setSelectedApplicantId(null),
    });
  };

  return (
    <VStack className="gap-2">
      <HStack className="items-center justify-between">
        <Text size="sm" bold className="text-foreground">
          Applicants
        </Text>
        {pending > 0 ? (
          <Box className="rounded-full bg-accent px-2.5 py-1">
            <Text size="2xs" bold className="text-accent-foreground">
              {pending} waiting
            </Text>
          </Box>
        ) : null}
      </HStack>

      {listing.isPending ? (
        <ActivityIndicator color={colors.primary} className="mt-1" />
      ) : listing.error ? (
        <Text size="xs" className="text-destructive">
          {describeError(listing.error)}
        </Text>
      ) : applicants.length === 0 ? (
        <Text size="sm" className="leading-relaxed text-tertiary-foreground">
          No applicants yet. People who apply will show up here for you to
          approve or reject.
        </Text>
      ) : (
        <VStack className="gap-3">
          {applicants.map((applicant) => (
            <ApplicantCard
              key={applicant.id}
              applicant={applicant}
              approving={approve.isPending && approve.variables === applicant.id}
              rejecting={reject.isPending && reject.variables === applicant.id}
              confirmingApprove={confirmApproveId === applicant.id}
              disabled={approve.isPending || reject.isPending}
              onInspect={() => setSelectedApplicantId(applicant.id)}
              onRequestApprove={() => setConfirmApproveId(applicant.id)}
              onCancelApprove={() => setConfirmApproveId(null)}
              onConfirmApprove={() => handleApprove(applicant.id)}
              onReject={() => handleReject(applicant.id)}
            />
          ))}
        </VStack>
      )}

      {decisionError ? (
        <SubmitError message={describeError(decisionError)} />
      ) : null}

      <ApplicantProfileSheet
        applicant={selectedApplicant}
        approving={
          selectedApplicant !== null &&
          approve.isPending &&
          approve.variables === selectedApplicant.id
        }
        rejecting={
          selectedApplicant !== null &&
          reject.isPending &&
          reject.variables === selectedApplicant.id
        }
        disabled={approve.isPending || reject.isPending}
        onApprove={handleApprove}
        onReject={handleReject}
        onClose={() => setSelectedApplicantId(null)}
      />
    </VStack>
  );
}

/**
 * One candidate, with the two decisions when the application is still open.
 *
 * An applicant who is no longer eligible (`account_status` not `active` or
 * `verification_status` not `verified`) is listed — the Quest Giver needs to
 * know who applied — but Approve is disabled and the reason is shown, because
 * E-28 refuses it with `APPLICANT_ACCOUNT_INACTIVE` / `APPLICANT_NOT_VERIFIED`.
 */
function ApplicantCard({
  applicant,
  approving,
  rejecting,
  confirmingApprove,
  disabled,
  onInspect,
  onRequestApprove,
  onCancelApprove,
  onConfirmApprove,
  onReject,
}: {
  applicant: QuestApplicant;
  approving: boolean;
  rejecting: boolean;
  confirmingApprove: boolean;
  disabled: boolean;
  onInspect: () => void;
  onRequestApprove: () => void;
  onCancelApprove: () => void;
  onConfirmApprove: () => void;
  onReject: () => void;
}) {
  const { adventurer } = applicant;
  const suspended = isApplicantSuspended(applicant);
  const eligibility = evaluateApplicantEligibility(adventurer);
  const undecided = applicant.status === "applied";

  return (
    <VStack
      className={`gap-2.5 rounded-2xl border p-3.5 ${
        suspended
          ? "border-warning/35 bg-warning/5"
          : "border-border bg-muted/50"
      }`}
    >
      <Pressable
        onPress={onInspect}
        className="flex-row items-center gap-3 active:opacity-75"
        accessibilityRole="button"
        accessibilityLabel={`Lihat profil dan rekam jejak ${adventurer.username}`}
      >
        <Box className="h-10 w-10 items-center justify-center rounded-full bg-accent">
          <Text size="sm" bold className="text-primary">
            {adventurer.username.slice(0, 1).toUpperCase()}
          </Text>
        </Box>

        <VStack className="flex-1 gap-0.5">
          <HStack className="items-center gap-1.5">
            <Text size="sm" bold className="text-foreground" numberOfLines={1}>
              {adventurer.username}
            </Text>
            {adventurer.verification_status === "verified" ? (
              <Ionicons
                name="shield-checkmark"
                size={13}
                color={colors.success}
              />
            ) : null}
            {suspended ? (
              <Box className="rounded-full bg-destructive/15 px-2 py-0.5">
                <Text size="2xs" bold className="text-destructive">
                  Ditangguhkan
                </Text>
              </Box>
            ) : null}
          </HStack>
          <Text size="2xs" className="text-muted-foreground">
            Lv.{adventurer.level} · Trust{" "}
            {Math.round(Number(adventurer.trust_score))} ·{" "}
            {formatRelative(applicant.applied_at)}
          </Text>
          <Text size="2xs" bold className="text-primary">
            Lihat profil & ulasan →
          </Text>
        </VStack>

        {applicant.status === "accepted" ? (
          <HStack className="items-center gap-1 rounded-full bg-success/15 px-2.5 py-1">
            <Ionicons name="checkmark" size={12} color={colors.success} />
            <Text size="2xs" bold className="text-success">
              Diterima
            </Text>
          </HStack>
        ) : (
          <Ionicons
            name="chevron-forward"
            size={16}
            color={colors.textTertiary}
          />
        )}
      </Pressable>

      {applicant.message.trim().length > 0 ? (
        <Text size="xs" className="leading-relaxed text-muted-foreground">
          {applicant.message}
        </Text>
      ) : null}

      {suspended ? (
        <HStack className="items-start gap-1.5">
          <Ionicons name="warning-outline" size={14} color={colors.warning} />
          <Text size="2xs" className="flex-1 leading-relaxed text-warning">
            Akun sedang ditangguhkan sementara oleh moderator.
          </Text>
        </HStack>
      ) : eligibility.reason ? (
        <HStack className="items-start gap-1.5">
          <Ionicons name="warning-outline" size={14} color={colors.warning} />
          <Text size="2xs" className="flex-1 leading-relaxed text-warning">
            {eligibility.reason}
          </Text>
        </HStack>
      ) : null}

      {undecided ? (
        confirmingApprove ? (
          <VStack className="gap-2.5 rounded-xl border border-primary/30 bg-accent p-3">
            <Text size="xs" bold className="text-foreground">
              Konfirmasi Terima Pelamar
            </Text>
            <Text size="xs" className="leading-snug text-muted-foreground">
              Terima{" "}
              <Text size="xs" bold className="text-foreground">
                @{adventurer.username}
              </Text>{" "}
              (Trust Score{" "}
              <Text size="xs" bold className="text-primary">
                {Math.round(Number(adventurer.trust_score))}
              </Text>
              ) untuk mengerjakan quest ini? Pelamar lain akan ditutup otomatis.
            </Text>
            <HStack className="gap-2">
              <Box className="flex-1">
                <Button
                  text="Batal"
                  variant="outline"
                  disabled={disabled}
                  onPress={onCancelApprove}
                />
              </Box>
              <Box className="flex-1">
                <Button
                  text={approving ? undefined : "Ya, Terima"}
                  disabled={disabled}
                  onPress={onConfirmApprove}
                  icon={
                    approving ? (
                      <ActivityIndicator color={colors.background} />
                    ) : undefined
                  }
                />
              </Box>
            </HStack>
          </VStack>
        ) : (
          <HStack className="gap-2">
            <Box className="flex-1">
              <Button
                text={rejecting ? undefined : "Tolak"}
                variant="outline"
                disabled={disabled}
                onPress={onReject}
                accessibilityRole="button"
                accessibilityLabel={`Tolak ${adventurer.username}`}
                icon={
                  rejecting ? (
                    <ActivityIndicator color={colors.primary} />
                  ) : undefined
                }
              />
            </Box>
            <Box className="flex-1">
              <Button
                text={approving ? undefined : "Terima"}
                disabled={disabled || suspended || !eligibility.eligible}
                onPress={onRequestApprove}
                accessibilityRole="button"
                accessibilityLabel={`Terima ${adventurer.username}`}
                icon={
                  approving ? (
                    <ActivityIndicator color={colors.background} />
                  ) : undefined
                }
              />
            </Box>
          </HStack>
        )
      ) : null}
    </VStack>
  );
}
