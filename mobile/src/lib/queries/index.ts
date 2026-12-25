/**
 * Every server-state hook, re-exported by domain.
 *
 * `src/lib/queries.ts` was one file because there was one consumer pattern; it is
 * now a package because 500 lines of hooks is a file nobody reads to find the one
 * they want. The split is by domain — account, quests, wallet, verification,
 * gamification — and the keys stay in one registry (`keys.ts`), because
 * invalidation matches by prefix and a key spelled at a call site is a cache entry
 * that silently stops refreshing.
 *
 * Screens keep importing from `@/lib/queries`, so this barrel is the public
 * surface: a module added here is available everywhere, and a hook that moves
 * between modules does not change a single call site.
 */

export { queryKeys } from "./keys";
export { useChat, useSendMessage } from "./chat";

export {
  useDeactivateAccount,
  useDeleteAvatar,
  useMe,
  usePublicProfile,
  useUpdateProfile,
  useUploadAvatar,
  type AvatarUpload,
  type ProfileUpdate,
} from "./account";

export {
  useAddQuestEvidence,
  useApplyToQuest,
  useApproveApplicant,
  useCancelQuest,
  useCompleteWork,
  useConfirmCompletion,
  usePublishQuest,
  useQuestApplicants,
  useQuestRatings,
  useReassignApplicant,
  useRejectApplicant,
  useReleaseSuspendedAssignee,
  useRequestRevision,
  useReportQuest,
  useSendTip,
  useSubmitRating,
  useWithdrawAssignment,
  useGuild,
  useQuest,
  useQuestEvidence,
  useQuestHistory,
  useStartWork,
  type ApplyResult,
  type ApproveApplicantResult,
  type PublishQuestDraft,
  type QuestHistoryScope,
  type RatingSubmission,
  type RejectApplicantResult,
  type ReportCategory,
  type ReportQuestInput,
  type StartWorkResult,
} from "./quests";

export {
  useMarkAllNotificationsRead,
  useMarkNotificationRead,
  useNotifications,
  useUnreadNotifications,
  type UnreadBadge,
} from "./notifications";

export { useGamification } from "./gamification";

export {
  useExtractKtp,
  useSubmitVerification,
  useVerification,
} from "./verification";

export { useStatement, useWallet } from "./ledger";

export { useCreateTopUp, useSimulateTopUp, useTopUpStatus } from "./topups";

export {
  useBankAccounts,
  useBanks,
  useCreateBankAccount,
  useCreateWithdrawal,
  useDeleteBankAccount,
  useSetDefaultBankAccount,
  useSimulateWithdrawal,
  useWithdrawalStatus,
  type BankAccountRequest,
  type WithdrawalRequest,
} from "./withdrawals";
