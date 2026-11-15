import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { Button } from "@/components/ui/button";
import { colors, Fonts, radius } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { ACCOUNT_LABELS, VERIFICATION_LABELS } from "@/lib/format";
import { useMe } from "@/lib/queries";
import { useSession } from "@/lib/session-provider";
import type { User } from "@/lib/types";

/**
 * The caller's own profile, read from the API.
 *
 * Every field shown here comes from `GET /api/v1/users/me/`; nothing is a
 * placeholder. That is deliberate — this screen is the proof that the session,
 * the token refresh, and the error envelope all work end to end.
 */
export default function ProfileScreen() {
  const { signOut } = useSession();
  const { data: user, isPending, error, refetch, isRefetching } = useMe();

  return (
    <SafeAreaView style={styles.container} edges={["top"]}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Profile</Text>

        {isPending ? <ActivityIndicator color={colors.primary} /> : null}

        {error ? (
          <View style={styles.errorCard}>
            <Text style={styles.errorText}>{describeError(error)}</Text>
            <Button text="Try again" variant="outline" onPress={() => void refetch()} />
          </View>
        ) : null}

        {user ? (
          <>
            <View style={styles.card}>
              <View style={styles.identity}>
                <View style={styles.avatar}>
                  <Text style={styles.avatarText}>
                    {user.username.slice(0, 1).toUpperCase()}
                  </Text>
                </View>
                <View style={styles.identityText}>
                  <Text style={styles.name} numberOfLines={1}>
                    {user.username}
                  </Text>
                  <Text style={styles.email} numberOfLines={1}>
                    {user.email}
                  </Text>
                </View>
              </View>

              <View style={styles.badges}>
                <StatusBadge
                  label={VERIFICATION_LABELS[user.verification_status]}
                  tone={user.verification_status === "verified" ? "good" : "muted"}
                />
                <StatusBadge
                  label={ACCOUNT_LABELS[user.account_status]}
                  tone={user.account_status === "active" ? "good" : "bad"}
                />
              </View>
            </View>

            <View style={styles.card}>
              <Row label="Level" value={String(user.level)} />
              <Row label="Experience" value={String(user.experience)} />
              <Row label="Trust score" value={user.trust_score} />
              <Row label="Phone" value={user.phone_number} />
              <Row label="Member since" value={formatDate(user.created_at)} />
            </View>

            {user.verification_status !== "verified" ? (
              <Text style={styles.note}>
                Publishing and applying require a verified account. Verification
                is performed by an administrator.
              </Text>
            ) : null}

            <Button
              text={isRefetching ? "Refreshing…" : "Refresh"}
              variant="outline"
              onPress={() => void refetch()}
            />
            <Pressable style={styles.signOut} onPress={() => void signOut()}>
              <Ionicons name="log-out-outline" size={18} color={colors.error} />
              <Text style={styles.signOutText}>Sign out</Text>
            </Pressable>
          </>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue}>{value}</Text>
    </View>
  );
}

function StatusBadge({
  label,
  tone,
}: {
  label: string;
  tone: "good" | "bad" | "muted";
}) {
  const toneStyle =
    tone === "good"
      ? styles.badgeGood
      : tone === "bad"
        ? styles.badgeBad
        : styles.badgeMuted;
  return (
    <View style={[styles.badge, toneStyle]}>
      <Text style={styles.badgeText}>{label.replace(/_/g, " ")}</Text>
    </View>
  );
}

/** The API sends ISO 8601 with a Z; show a plain date, not a timestamp. */
function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: colors.background },
  content: { padding: 24, gap: 16 },
  title: {
    fontSize: 28,
    fontWeight: "700",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    letterSpacing: -0.6,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    padding: 16,
    gap: 12,
  },
  identity: { flexDirection: "row", alignItems: "center", gap: 12 },
  avatar: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  avatarText: {
    color: "#ffffff",
    fontSize: 22,
    fontWeight: "700",
    fontFamily: Fonts?.sans,
  },
  identityText: { flex: 1, gap: 2 },
  name: {
    fontSize: 17,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  email: {
    fontSize: 13,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  badges: { flexDirection: "row", gap: 8 },
  badge: {
    paddingVertical: 4,
    paddingHorizontal: 10,
    borderRadius: radius.pill,
  },
  badgeGood: { backgroundColor: "#e3f8e9" },
  badgeBad: { backgroundColor: "#ffe6e5" },
  badgeMuted: { backgroundColor: colors.border },
  badgeText: {
    fontSize: 11,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    textTransform: "capitalize",
  },
  row: { flexDirection: "row", justifyContent: "space-between" },
  rowLabel: {
    fontSize: 14,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  rowValue: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  note: {
    fontSize: 13,
    lineHeight: 19,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  errorCard: {
    gap: 10,
    padding: 16,
    borderRadius: radius.md,
    backgroundColor: "#ffe6e5",
  },
  errorText: {
    fontSize: 13,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
  signOut: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingVertical: 12,
  },
  signOutText: {
    fontSize: 14,
    fontWeight: "600",
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
});
