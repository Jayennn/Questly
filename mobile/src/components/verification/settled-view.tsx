import { Box } from "@/components/ui/box";
import { Heading } from "@/components/ui/heading";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { formatDate } from "@/lib/format";
import type { VerificationView } from "@/lib/types";
import { statusLabel } from "@/lib/verification";
import { ScrollView } from "react-native";

import {
  contentClass,
  descriptionClass,
  dividerClass,
  flexClass,
  headingClass,
  introClass,
  privacyBodyClass,
  privacyClass,
  privacyHeadingClass,
  recordLabelClass,
  recordRowClass,
  recordValueClass,
  statusCardClass,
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
      contentContainerClassName={contentClass}
      showsVerticalScrollIndicator={false}
    >
      <VStack className={introClass}>
        <Heading size="xl" className={headingClass}>
          Identity verification
        </Heading>
        <Text size="sm" className={descriptionClass}>
          {submission.status === "approved"
            ? "Your identity is verified. You can publish and apply to quests."
            : "An administrator is reviewing your e-KTP. This usually takes 1-2 business days."}
        </Text>
      </VStack>

      <VStack className={statusCardClass}>
        <HStack className={statusRowClass}>
          <Text size="md" className={statusTitleClass}>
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
      </VStack>

      <VStack className={privacyClass}>
        <Text size="md" className={privacyHeadingClass}>
          Your data stays confidential
        </Text>
        <Text size="sm" className={privacyBodyClass}>
          {`Used only for verification, in accordance with legal regulations. Deleted ${submission.retention.retention_years} years after a decision.`}
        </Text>
      </VStack>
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
