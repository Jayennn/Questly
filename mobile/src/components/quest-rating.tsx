import { Fonts, colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import {
  canRateQuest,
  formatScore,
  myRating,
  ratingFormError,
  ratingTarget,
  receivedRating,
  RATING_SCORES,
  reviewLength,
} from "@/lib/ratings";
import { useMe, useQuestRatings, useSubmitRating } from "@/lib/queries";
import type { Quest, QuestRating } from "@/lib/types";
import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";

/**
 * Two-way ratings, once the payout has landed (E-37 / E-38).
 *
 * The last thing a paid quest owes its two participants: each rates the other,
 * once, inside the window. The section renders for a participant on a `paid`
 * quest and then takes one of three shapes, decided by the server's own read:
 *
 * - the form, while the window is open and this viewer has not rated;
 * - the submitted rating, read-only, once they have — never the form again,
 *   because a second submission is a 409 rather than an edit;
 * - the closed-window notice, when the three days ran out first.
 *
 * The received rating is shown in every one of those shapes: a rating is visible
 * to both participants as soon as it is submitted, and a screen that hid the
 * counterparty's verdict until this viewer wrote theirs would be inventing a
 * double-blind delay the specification does not have.
 */
export function QuestRatingSection({ quest }: { quest: Quest }) {
  const me = useMe();
  const ratings = useQuestRatings(quest.status === "paid" ? quest.id : undefined);
  const submit = useSubmitRating(quest.id);
  const [score, setScore] = useState(0);
  const [review, setReview] = useState("");

  const target = ratingTarget(quest);
  if (quest.status !== "paid" || target === null) {
    return null;
  }

  const data = ratings.data;
  const window = data?.window ?? null;
  const results = data?.results ?? [];
  const mine = myRating(results, me.data?.id);
  const theirs = receivedRating(results, me.data?.id);
  const formOpen = canRateQuest(quest, window);
  const length = reviewLength(review);
  const formError = formOpen ? ratingFormError(score, review) : null;

  return (
    <View style={styles.block}>
      <Text style={styles.sectionLabel}>{target.label}</Text>

      {ratings.isPending ? (
        <ActivityIndicator color={colors.primary} style={styles.spinner} />
      ) : ratings.error ? (
        <Text style={styles.error}>{describeError(ratings.error)}</Text>
      ) : window === null ? (
        // A `paid` quest always carries a window; reaching this means the read
        // and the quest disagree. Say nothing rather than guess a state.
        null
      ) : (
        <>
          {formOpen ? (
            <View style={styles.form}>
              <View
                style={styles.starRow}
                accessibilityRole="radiogroup"
                accessibilityLabel={`Rating from 1 to ${RATING_SCORES.length}`}
              >
                {RATING_SCORES.map((value) => {
                  const selected = value <= score;
                  return (
                    <Pressable
                      key={value}
                      onPress={() => setScore(value)}
                      disabled={submit.isPending}
                      accessibilityRole="radio"
                      accessibilityState={{ selected: score === value }}
                      accessibilityLabel={`${value} of ${RATING_SCORES.length} stars`}
                      hitSlop={6}
                    >
                      <Ionicons
                        name={selected ? "star" : "star-outline"}
                        size={30}
                        color={selected ? colors.warning : colors.border}
                      />
                    </Pressable>
                  );
                })}
                <Text style={styles.scoreText}>
                  {score === 0 ? "Belum dipilih" : formatScore(score)}
                </Text>
              </View>

              <TextInput
                style={styles.reviewInput}
                value={review}
                onChangeText={setReview}
                placeholder={`Ceritakan pengalamanmu (opsional, maks. ${length.max} karakter)`}
                placeholderTextColor={colors.textTertiary}
                multiline
                maxLength={length.max}
                editable={!submit.isPending}
                accessibilityLabel="Review"
              />
              <Text style={styles.counter}>
                {length.length}/{length.max}
              </Text>

              <Pressable
                style={[
                  styles.submitButton,
                  (formError !== null || submit.isPending) && styles.busy,
                ]}
                disabled={formError !== null || submit.isPending}
                onPress={() => submit.mutate({ score, review: review.trim() })}
                accessibilityRole="button"
                accessibilityLabel="Submit rating"
              >
                {submit.isPending ? (
                  <ActivityIndicator color="#ffffff" />
                ) : (
                  <Text style={styles.submitText}>Kirim penilaian</Text>
                )}
              </Pressable>

              {/*
                Guidance before the first tap, a refusal after it: printing
                "pick a score" as an error on a form nobody has touched reads as
                a mistake the user made.
              */}
              {score === 0 ? (
                <Text style={styles.hint}>
                  Pilih 1–5 bintang untuk memberi penilaian.
                </Text>
              ) : formError ? (
                <Text style={styles.hint}>{formError}</Text>
              ) : null}
            </View>
          ) : mine ? (
            <SubmittedCard rating={mine} subject={target.subject} />
          ) : (
            <Text style={styles.empty}>
              Waktu penilaian sudah berakhir. Penilaian tidak bisa lagi dikirim.
            </Text>
          )}

          {theirs ? (
            <View style={styles.received}>
              <Text style={styles.receivedTitle}>
                Penilaian dari {theirs.reviewer.username}
              </Text>
              <StarRow score={theirs.score} />
              {theirs.review ? (
                <Text style={styles.receivedReview}>{theirs.review}</Text>
              ) : null}
            </View>
          ) : null}

          {/*
            The window's own deadline, shown only while the form is still open:
            after that the notice above already says it passed, and printing a
            date next to "you cannot rate" is noise.
          */}
          {formOpen && window.is_open ? (
            <Text style={styles.hint}>
              Penilaian ditutup {formatWindowClose(window.closes_at)}.
            </Text>
          ) : null}
        </>
      )}

      {submit.error ? (
        <Text style={styles.error}>{describeError(submit.error)}</Text>
      ) : null}
    </View>
  );
}

/** A submitted rating, read-only. */
function SubmittedCard({
  rating,
  subject,
}: {
  rating: QuestRating;
  subject: string;
}) {
  return (
    <View style={styles.submitted}>
      <View style={styles.submittedHead}>
        <Text style={styles.submittedTitle}>Penilaianmu untuk {subject}</Text>
        <Text style={styles.submittedScore}>{formatScore(rating.score)}</Text>
      </View>
      <StarRow score={rating.score} />
      {rating.review ? (
        <Text style={styles.submittedReview}>{rating.review}</Text>
      ) : null}
      <Text style={styles.hint}>
        Dikirim {formatRatedAt(rating.created_at)}. Penilaian tidak bisa diubah.
      </Text>
    </View>
  );
}

/** Five stars, filled to the score. Static: this is a record, not a control. */
function StarRow({ score }: { score: number }) {
  return (
    <View style={styles.starRow} accessibilityLabel={`${formatScore(score)}`}>
      {RATING_SCORES.map((value) => (
        <Ionicons
          key={value}
          name={value <= score ? "star" : "star-outline"}
          size={16}
          color={value <= score ? colors.warning : colors.border}
        />
      ))}
    </View>
  );
}

/** `3 Jan 2026` — the day is enough for a deadline three days out. */
function formatWindowClose(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "segera";
  }
  return date.toLocaleDateString("id-ID", { day: "numeric", month: "short" });
}

function formatRatedAt(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return "baru saja";
  }
  return date.toLocaleDateString("id-ID", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

const styles = StyleSheet.create({
  block: { gap: 8 },
  sectionLabel: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  form: { gap: 8 },
  starRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  scoreText: {
    marginLeft: 4,
    fontSize: 12,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  reviewInput: {
    minHeight: 72,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: "#ffffff",
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 13,
    lineHeight: 18,
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
    textAlignVertical: "top",
  },
  counter: {
    alignSelf: "flex-end",
    fontSize: 11,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  submitButton: {
    height: 44,
    borderRadius: 999,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  busy: { opacity: 0.5 },
  submitText: {
    fontSize: 14,
    fontWeight: "600",
    color: "#ffffff",
    fontFamily: Fonts?.sans,
  },
  submitted: {
    gap: 6,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    padding: 12,
  },
  submittedHead: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  submittedTitle: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  submittedScore: {
    fontSize: 13,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  submittedReview: {
    fontSize: 13,
    lineHeight: 18,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  received: {
    gap: 4,
    borderRadius: 9,
    borderWidth: 1,
    borderColor: colors.border,
    padding: 12,
  },
  receivedTitle: {
    fontSize: 12,
    fontWeight: "600",
    color: colors.textPrimary,
    fontFamily: Fonts?.sans,
  },
  receivedReview: {
    fontSize: 13,
    lineHeight: 18,
    color: colors.textSecondary,
    fontFamily: Fonts?.sans,
  },
  empty: {
    fontSize: 13,
    lineHeight: 18,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  hint: {
    fontSize: 11,
    lineHeight: 15,
    color: colors.textTertiary,
    fontFamily: Fonts?.sans,
  },
  spinner: { marginTop: 4 },
  error: {
    fontSize: 12,
    color: colors.error,
    fontFamily: Fonts?.sans,
  },
});
