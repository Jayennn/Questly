import { SurfaceCard } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { LAYOUT } from "@/constants/theme";
import { formatDate } from "@/lib/format";
import type { VerificationView } from "@/lib/types";
import { statusLabel } from "@/lib/verification";
import { ScrollView } from "react-native";

import { RecordRow } from "./settled-view";
import {
  descriptionClass,
  dividerClass,
  flexClass,
  headingClass,
  introClass,
  privacyBodyClass,
  privacyHeadingClass,
  rejectionClass,
  statusPillClass,
  statusPillTextClass,
  statusRowClass,
  statusTitleClass,
} from "./styles";

/**
 * A submission that was refused, or one that expired before anyone read it.
 *
 * Shown instead of the wizard until the user chooses to try again, because the
 * reason is the whole point of the screen: a user who cannot see why their e-KTP
 * was rejected sends the same photograph back. The backend accepts a new attempt
 * after either outcome — it refuses only an approved account or an already pending
 * row — so the notice ends in that action rather than in a dead end.
 */
export function DecidedView({
  submission,
  onRestart,
}: {
  submission: VerificationView;
  onRestart: () => void;
}) {
  const rejected = submission.status === "rejected";

  return (
    <ScrollView
      className={flexClass}
      contentContainerClassName={LAYOUT.scrollContent}
      showsVerticalScrollIndicator={false}
    >
      <VStack className={introClass}>
        <Heading size="xl" bold className={`${headingClass} tracking-tight`}>
          Identity verification
        </Heading>
        <Text size="sm" className={descriptionClass}>
          {rejected
            ? "Pengajuan terakhirmu tidak dapat disetujui. Kamu dapat mengirim pengajuan baru."
            : "Pengajuan terakhirmu kedaluwarsa sebelum sempat ditinjau admin. Kamu dapat mengirim pengajuan baru."}
        </Text>
      </VStack>

      <SurfaceCard>
        <HStack className={statusRowClass}>
          <Text size="md" bold className={statusTitleClass}>
            Basic verification
          </Text>
          <Box className={statusPillClass}>
            <Text size="xs" className={statusPillTextClass}>
              {statusLabel(submission)}
            </Text>
          </Box>
        </HStack>

        <Box className={dividerClass} />

        {/*
          The reviewer's own words, unedited. It is the only explanation the user
          gets, and a reworded version is one they cannot quote back when they ask
          about the decision.
        */}
        {submission.rejection_reason ? (
          <Text size="sm" className={rejectionClass}>
            {submission.rejection_reason}
          </Text>
        ) : null}

        <RecordRow label="Name on document" value={submission.legal_name} />
        <RecordRow label="Nomor e-KTP" value={submission.id_number} />
        <RecordRow label="Submitted" value={formatDate(submission.submitted_at)} />
        {submission.reviewed_at ? (
          <RecordRow label="Reviewed" value={formatDate(submission.reviewed_at)} />
        ) : null}
      </SurfaceCard>

      <SurfaceCard variant="accent">
        <Text size="md" bold className={privacyHeadingClass}>
          Your data stays confidential
        </Text>
        <Text size="sm" className={privacyBodyClass}>
          {`Hanya digunakan untuk verifikasi sesuai ketentuan hukum yang berlaku. Dihapus ${submission.retention.retention_years} tahun setelah keputusan.`}
        </Text>
      </SurfaceCard>

      <Button
        text="Mulai verifikasi baru"
        onPress={onRestart}
        accessibilityRole="button"
        accessibilityLabel="Start a new verification"
      />
    </ScrollView>
  );
}
