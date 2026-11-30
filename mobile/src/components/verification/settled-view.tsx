import { formatDate } from "@/lib/format";
import type { VerificationView } from "@/lib/types";
import { statusLabel } from "@/lib/verification";
import { ScrollView, Text, View } from "react-native";

import { styles } from "./styles";

/**
 * A submission that can no longer be edited.
 *
 * Rendered instead of the wizard because the endpoint answers 409 for a pending
 * or approved row: a form that always fails teaches the user nothing.
 */
export function SettledView({ submission }: { submission: VerificationView }) {
  return (
    <ScrollView
      style={styles.flex}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
    >
      <View style={styles.intro}>
        <Text style={styles.heading}>Identity verification</Text>
        <Text style={styles.description}>
          {submission.status === "approved"
            ? "Your identity is verified. You can publish and apply to quests."
            : "An administrator is reviewing your e-KTP. This usually takes 1-2 business days."}
        </Text>
      </View>

      <View style={styles.statusCard}>
        <View style={styles.statusRow}>
          <Text style={styles.statusTitle}>Basic verification</Text>
          <View style={styles.statusPill}>
            <Text style={styles.statusPillText}>{statusLabel(submission)}</Text>
          </View>
        </View>

        <View style={styles.divider} />

        <RecordRow label="Name on document" value={submission.legal_name} />
        <RecordRow label="Nomor e-KTP" value={submission.id_number} />
        <RecordRow label="Tanggal Lahir" value={submission.birth_date ?? "—"} />
        <RecordRow label="Submitted" value={formatDate(submission.submitted_at)} />
        {submission.reviewed_at ? (
          <RecordRow label="Reviewed" value={formatDate(submission.reviewed_at)} />
        ) : null}
      </View>

      <View style={styles.privacy}>
        <Text style={styles.privacyHeading}>Your data stays confidential</Text>
        <Text style={styles.privacyBody}>
          {`Used only for verification, in accordance with legal regulations. Deleted ${submission.retention.retention_years} years after a decision.`}
        </Text>
      </View>
    </ScrollView>
  );
}

/** One labelled value inside the status card. */
export function RecordRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.recordRow}>
      <Text style={styles.recordLabel}>{label}</Text>
      <Text style={styles.recordValue} numberOfLines={1}>
        {value}
      </Text>
    </View>
  );
}
