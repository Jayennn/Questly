import { SurfaceCard } from "@/components/layout";
import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { LAYOUT } from "@/constants/theme";
import { formatDate } from "@/lib/format";
import type { VerificationView } from "@/lib/types";
import { statusLabel } from "@/lib/verification";
import { ScrollView } from "react-native";

import {
  descriptionClass,
  dividerClass,
  flexClass,
  headingClass,
  introClass,
  privacyBodyClass,
  privacyHeadingClass,
  recordLabelClass,
  recordRowClass,
  recordValueClass,
  statusPillClass,
  statusPillTextClass,
  statusRowClass,
  statusTitleClass,
} from "./styles";

/**
 * A submission that can no longer be edited.
 *
 * Rendered instead of the wizard because the endpoint answers 409 for a pending
 * or approved row: a form that always fails teaches the user nothing.
 */
export function SettledView({ submission }: { submission: VerificationView }) {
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
          {submission.status === "approved"
            ? "Identitasmu sudah terverifikasi. Kamu sekarang dapat membuat dan melamar quest."
            : "Admin sedang meninjau e-KTP kamu. Proses ini biasanya memerlukan 1–2 hari kerja."}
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

        <RecordRow label="Name on document" value={submission.legal_name} />
        <RecordRow label="Nomor e-KTP" value={submission.id_number} />
        <RecordRow label="Tanggal Lahir" value={submission.birth_date ?? "—"} />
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
    </ScrollView>
  );
}

/** One labelled value inside the status card. */
export function RecordRow({ label, value }: { label: string; value: string }) {
  return (
    <HStack className={recordRowClass}>
      <Text size="sm" className={recordLabelClass}>
        {label}
      </Text>
      <Text size="sm" className={recordValueClass} numberOfLines={1}>
        {value}
      </Text>
    </HStack>
  );
}
