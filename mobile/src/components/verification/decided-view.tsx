import { formatDate } from "@/lib/format";
import type { VerificationView } from "@/lib/types";
import { statusLabel } from "@/lib/verification";
import { Pressable, ScrollView, Text, View } from "react-native";

import { RecordRow } from "./settled-view";
import { styles } from "./styles";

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
      style={styles.flex}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
    >
      <View style={styles.intro}>
        <Text style={styles.heading}>Identity verification</Text>
        <Text style={styles.description}>
          {rejected
            ? "Your last submission was not accepted. You can send a new one."
            : "Your last submission expired before an administrator reviewed it. You can send a new one."}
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

        {/*
          The reviewer's own words, unedited. It is the only explanation the user
          gets, and a reworded version is one they cannot quote back when they ask
          about the decision.
        */}
        {submission.rejection_reason ? (
          <Text style={styles.rejection}>{submission.rejection_reason}</Text>
        ) : null}

        <RecordRow label="Name on document" value={submission.legal_name} />
        <RecordRow label="Nomor e-KTP" value={submission.id_number} />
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

      <Pressable
        style={styles.primary}
        onPress={onRestart}
        accessibilityRole="button"
        accessibilityLabel="Start a new verification"
      >
        <Text style={styles.primaryLabel}>Mulai verifikasi baru</Text>
      </Pressable>
    </ScrollView>
  );
}
