import { useState } from "react";
import { ActivityIndicator, ScrollView } from "react-native";

import { PublicProfileView } from "@/components/public-profile-view";
import { AppBottomSheet } from "@/components/ui/app-bottom-sheet";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { evaluateApplicantEligibility } from "@/lib/publicProfile";
import type { QuestApplicant } from "@/lib/types";

export interface ApplicantProfileSheetProps {
  applicant: QuestApplicant | null;
  approving: boolean;
  rejecting: boolean;
  disabled: boolean;
  onApprove: (applicantId: string) => void;
  onReject: (applicantId: string) => void;
  onClose: () => void;
}

/**
 * Near full-screen Applicant Profile & Trust History bottom sheet.
 *
 * Opened when a Quest Giver taps an applicant card so they can inspect the
 * candidate's verified badge, Trust Score, completion rate, work history, and
 * past reviews before deciding with the sticky `Tolak` / `Terima Pelamar` bar.
 */
export function ApplicantProfileSheet({
  applicant,
  approving,
  rejecting,
  disabled,
  onApprove,
  onReject,
  onClose,
}: ApplicantProfileSheetProps) {
  const [confirmingApprove, setConfirmingApprove] = useState(false);
  const eligibility = applicant
    ? evaluateApplicantEligibility(applicant.adventurer)
    : { eligible: false, reason: null };
  const undecided = applicant?.status === "applied";

  const handleClose = () => {
    setConfirmingApprove(false);
    onClose();
  };

  const footer =
    applicant && undecided ? (
      confirmingApprove ? (
        <VStack className="gap-2.5">
          <VStack className="gap-1 rounded-xl border border-primary/25 bg-accent px-3.5 py-2.5">
            <Text size="xs" bold className="text-foreground">
              Konfirmasi Terima Pelamar
            </Text>
            <Text size="xs" className="leading-snug text-muted-foreground">
              Terima{" "}
              <Text size="xs" bold className="text-foreground">
                @{applicant.adventurer.username}
              </Text>{" "}
              (Trust Score{" "}
              <Text size="xs" bold className="text-primary">
                {Math.round(Number(applicant.adventurer.trust_score))}
              </Text>
              ) untuk quest ini?
            </Text>
          </VStack>
          <HStack className="gap-3">
            <Box className="flex-1">
              <Button
                text="Batal"
                variant="outline"
                disabled={disabled}
                onPress={() => setConfirmingApprove(false)}
              />
            </Box>
            <Box className="flex-1">
              <Button
                text={approving ? undefined : "Ya, Terima"}
                disabled={disabled}
                onPress={() => onApprove(applicant.id)}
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
        <HStack className="gap-3">
          <Box className="flex-1">
            <Button
              text={rejecting ? undefined : "Tolak"}
              variant="outline"
              disabled={disabled}
              onPress={() => onReject(applicant.id)}
              accessibilityRole="button"
              accessibilityLabel={`Tolak ${applicant.adventurer.username}`}
              icon={
                rejecting ? (
                  <ActivityIndicator color={colors.primary} />
                ) : undefined
              }
            />
          </Box>
          <Box className="flex-1">
            <Button
              text={approving ? undefined : "Terima Pelamar"}
              disabled={disabled || !eligibility.eligible}
              onPress={() => setConfirmingApprove(true)}
              accessibilityRole="button"
              accessibilityLabel={`Terima ${applicant.adventurer.username}`}
              icon={
                approving ? (
                  <ActivityIndicator color={colors.background} />
                ) : undefined
              }
            />
          </Box>
        </HStack>
      )
    ) : undefined;

  return (
    <AppBottomSheet
      visible={applicant !== null}
      onClose={handleClose}
      title="Profil Pelamar"
      subtitle={
        applicant ? `@${applicant.adventurer.username}` : undefined
      }
      closeLabel="Tutup profil pelamar"
      heightRatio={0.9}
      footer={footer}
    >
      <ScrollView
        className="flex-1"
        contentContainerClassName="px-5 py-4"
        showsVerticalScrollIndicator={false}
      >
        {applicant ? (
          <PublicProfileView
            userId={applicant.adventurer.id}
            applicationMessage={applicant.message}
            eligibilityWarning={eligibility.reason}
          />
        ) : null}
      </ScrollView>
    </AppBottomSheet>
  );
}
