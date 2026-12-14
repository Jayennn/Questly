import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Input } from "@/components/ui/input";
import { Pressable } from "@/components/ui/pressable";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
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
import { ActivityIndicator } from "react-native";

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
    <VStack className="gap-2">
      <Text size="sm" bold className="text-foreground">
        {target.label}
      </Text>

      {ratings.isPending ? (
        <ActivityIndicator color={colors.primary} className="mt-1" />
      ) : ratings.error ? (
        <Text size="xs" className="text-destructive">
          {describeError(ratings.error)}
        </Text>
      ) : window === null ? (
        // A `paid` quest always carries a window; reaching this means the read
        // and the quest disagree. Say nothing rather than guess a state.
        null
      ) : (
        <>
          {formOpen ? (
            <VStack className="gap-2">
              <HStack
                className="items-center gap-1.5"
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
                <Text size="xs" className="ml-1 text-muted-foreground">
                  {score === 0 ? "Belum dipilih" : formatScore(score)}
                </Text>
              </HStack>

              <Input
                value={review}
                onChangeText={setReview}
                placeholder={`Ceritakan pengalamanmu (opsional, maks. ${length.max} karakter)`}
                multiline
                maxLength={length.max}
                editable={!submit.isPending}
                accessibilityLabel="Review"
                textAlignVertical="top"
                className="flex-1 text-[13px] leading-snug text-foreground placeholder:text-muted-foreground"
                inputContainerStyle={{
                  minHeight: 72,
                  height: "auto",
                  alignItems: "flex-start",
                  borderRadius: 8,
                  paddingVertical: 10,
                }}
              />
              <Text size="2xs" className="self-end text-tertiary-foreground">
                {length.length}/{length.max}
              </Text>

              <Button
                onPress={() => submit.mutate({ score, review: review.trim() })}
                disabled={formError !== null || submit.isPending}
                accessibilityLabel="Submit rating"
                icon={
                  submit.isPending ? (
                    <ActivityIndicator color={colors.primaryLight} />
                  ) : undefined
                }
                text={submit.isPending ? undefined : "Kirim penilaian"}
              />

              {/*
                Guidance before the first tap, a refusal after it: printing
                "pick a score" as an error on a form nobody has touched reads as
                a mistake the user made.
              */}
              {score === 0 ? (
                <Text size="2xs" className="leading-snug text-tertiary-foreground">
                  Pilih 1–5 bintang untuk memberi penilaian.
                </Text>
              ) : formError ? (
                <Text size="2xs" className="leading-snug text-tertiary-foreground">
                  {formError}
                </Text>
              ) : null}
            </VStack>
          ) : mine ? (
            <SubmittedCard rating={mine} subject={target.subject} />
          ) : (
            <Text size="sm" className="leading-snug text-tertiary-foreground">
              Waktu penilaian sudah berakhir. Penilaian tidak bisa lagi dikirim.
            </Text>
          )}

          {theirs ? (
            <VStack className="gap-1 rounded-lg border border-border p-3">
              <Text size="xs" bold className="text-foreground" numberOfLines={1}>
                Penilaian dari {theirs.reviewer.username}
              </Text>
              <StarRow score={theirs.score} />
              {theirs.review ? (
                <Text size="sm" className="leading-snug text-muted-foreground">
                  {theirs.review}
                </Text>
              ) : null}
            </VStack>
          ) : null}

          {/*
            The window's own deadline, shown only while the form is still open:
            after that the notice above already says it passed, and printing a
            date next to "you cannot rate" is noise.
          */}
          {formOpen && window.is_open ? (
            <Text size="2xs" className="leading-snug text-tertiary-foreground">
              Penilaian ditutup {formatWindowClose(window.closes_at)}.
            </Text>
          ) : null}
        </>
      )}

      {submit.error ? (
        <Text size="xs" className="text-destructive">
          {describeError(submit.error)}
        </Text>
      ) : null}
    </VStack>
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
    <VStack className="gap-1.5 rounded-lg border border-border bg-secondary p-3">
      <HStack className="items-center justify-between gap-2">
        <Text
          size="sm"
          bold
          className="min-w-0 flex-1 text-foreground"
          numberOfLines={2}
        >
          Penilaianmu untuk {subject}
        </Text>
        <Text size="sm" bold className="shrink-0 text-foreground" numberOfLines={1}>
          {formatScore(rating.score)}
        </Text>
      </HStack>
      <StarRow score={rating.score} />
      {rating.review ? (
        <Text size="sm" className="leading-snug text-muted-foreground">
          {rating.review}
        </Text>
      ) : null}
      <Text size="2xs" className="leading-snug text-tertiary-foreground">
        Dikirim {formatRatedAt(rating.created_at)}. Penilaian tidak bisa diubah.
      </Text>
    </VStack>
  );
}

/** Five stars, filled to the score. Static: this is a record, not a control. */
function StarRow({ score }: { score: number }) {
  return (
    <HStack className="items-center gap-1.5" accessibilityLabel={`${formatScore(score)}`}>
      {RATING_SCORES.map((value) => (
        <Ionicons
          key={value}
          name={value <= score ? "star" : "star-outline"}
          size={16}
          color={value <= score ? colors.warning : colors.border}
        />
      ))}
    </HStack>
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
