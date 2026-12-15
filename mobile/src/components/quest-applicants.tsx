import { Ionicons } from "@expo/vector-icons";
import { ActivityIndicator } from "react-native";

import { SubmitError } from "@/components/feedback";
import { Box } from "@/components/ui/box";
import { Button } from "@/components/ui/button";
import { HStack } from "@/components/ui/hstack";
import { Text } from "@/components/ui/text";
import { VStack } from "@/components/ui/vstack";
import { colors } from "@/constants/theme";
import { describeError } from "@/lib/api";
import { formatRelative } from "@/lib/format";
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
  // The hook is called unconditionally; `enabled` keeps a non-owner or a
  // decided quest from issuing a read the server would refuse with a 403.
  const listing = useQuestApplicants(quest.id, isOwner && deciding);
  const approve = useApproveApplicant(quest.id);
  const reject = useRejectApplicant(quest.id);

  if (!isOwner || !deciding) {
    return null;
  }

  const applicants = listing.data?.results ?? [];
  const pending = listing.data?.pending_decision ?? 0;
  const decisionError = approve.error ?? reject.error;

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
              disabled={approve.isPending || reject.isPending}
              onApprove={() => approve.mutate(applicant.id)}
              onReject={() => reject.mutate(applicant.id)}
            />
          ))}
        </VStack>
      )}

      {decisionError ? (
        <SubmitError message={describeError(decisionError)} />
      ) : null}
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
  disabled,
  onApprove,
  onReject,
}: {
  applicant: QuestApplicant;
  approving: boolean;
  rejecting: boolean;
  disabled: boolean;
  onApprove: () => void;
  onReject: () => void;
}) {
  const { adventurer } = applicant;
  const eligible =
    adventurer.account_status === "active" &&
    adventurer.verification_status === "verified";
  const undecided = applicant.status === "applied";

  return (
    <VStack className="gap-2.5 rounded-2xl border border-border bg-muted/50 p-3">
      <HStack className="items-center gap-3">
        <Box className="h-10 w-10 items-center justify-center rounded-full bg-accent">
          <Text size="sm" bold className="text-primary">
            {adventurer.username.slice(0, 1).toUpperCase()}
          </Text>
        </Box>

        <VStack className="flex-1 gap-0.5">
          <Text size="sm" bold className="text-foreground" numberOfLines={1}>
            {adventurer.username}
          </Text>
          <Text size="2xs" className="text-tertiary-foreground">
            Lv.{adventurer.level} · Trust{" "}
            {Math.round(Number(adventurer.trust_score))} · Applied{" "}
            {formatRelative(applicant.applied_at)}
          </Text>
        </VStack>

        {applicant.status === "accepted" ? (
          <HStack className="items-center gap-1 rounded-full bg-success/15 px-2.5 py-1">
            <Ionicons name="checkmark" size={12} color={colors.success} />
            <Text size="2xs" bold className="text-success">
              Accepted
            </Text>
          </HStack>
        ) : null}
      </HStack>

      {applicant.message.trim().length > 0 ? (
        <Text size="xs" className="leading-relaxed text-muted-foreground">
          {applicant.message}
        </Text>
      ) : null}

      {!eligible ? (
        <HStack className="items-start gap-1.5">
          <Ionicons name="warning-outline" size={14} color={colors.warning} />
          <Text size="2xs" className="flex-1 leading-relaxed text-warning">
            {adventurer.account_status !== "active"
              ? "This applicant's account is no longer active. They cannot be approved."
              : "This applicant is no longer verified. They cannot be approved."}
          </Text>
        </HStack>
      ) : null}

      {undecided ? (
        <HStack className="gap-2">
          <Box className="flex-1">
            <Button
              text={rejecting ? undefined : "Reject"}
              variant="outline"
              disabled={disabled}
              onPress={onReject}
              accessibilityRole="button"
              accessibilityLabel={`Reject ${adventurer.username}`}
              icon={
                rejecting ? (
                  <ActivityIndicator color={colors.primary} />
                ) : undefined
              }
            />
          </Box>
          <Box className="flex-1">
            <Button
              text={approving ? undefined : "Approve"}
              disabled={disabled || !eligible}
              onPress={onApprove}
              accessibilityRole="button"
              accessibilityLabel={`Approve ${adventurer.username}`}
              icon={
                approving ? (
                  <ActivityIndicator color={colors.background} />
                ) : undefined
              }
            />
          </Box>
        </HStack>
      ) : null}
    </VStack>
  );
}
