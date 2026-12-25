/**
 * Shapes the backend returns, mirroring `apps/users/serializers` and
 * `apps/quests/serializers`.
 *
 * Only what the client reads is declared. Fields the API returns but no screen
 * shows are deliberately absent, so adding one is a visible decision rather
 * than something that drifts in unnoticed.
 */

export interface User {
  id: string;
  username: string;
  email: string;
  phone_number: string;
  /**
   * The legal name on the approved identity submission, uppercased by the screen
   * that draws it. `null` for a verified account with no submission on file
   * (a seeded one) and for every unverified account — never invented.
   */
  full_name: string | null;
  /** A signed URL for the avatar, or `null` when none is set. Expires. */
  photo_url: string | null;
  bio: string;
  /** One handle or URL, as typed. Empty when the user has not added one. */
  social_media: string;
  account_status: AccountStatus;
  verification_status: VerificationStatus;
  level: number;
  experience: number;
  /** Whole rupiah, as a decimal string because DRF serialises Decimal that way. */
  trust_score: string;
  created_at: string;
  updated_at: string;
}

/** One completed/paid quest in a user's public work history (E-08). */
export interface PublicWorkHistoryItem {
  id: string;
  title: string;
  category: QuestCategory;
  completed_at: string;
}

/** One review received by a user from a past Quest Giver (E-08). */
export interface PublicReviewItem {
  id: string;
  score: number;
  review: string;
  created_at: string;
  quest_id: string;
  quest_title: string;
  quest_category: QuestCategory;
  reviewer: {
    id: string;
    username: string;
    photo_url: string | null;
  };
}

/** Safe public profile + trust history returned by `GET /users/<id>/` (E-08). */
export interface PublicProfile {
  id: string;
  username: string;
  photo_url: string | null;
  bio: string;
  social_media: string;
  level: number;
  trust_score: string;
  is_verified: boolean;
  average_rating: string;
  reviews_count: number;
  completed_quests_count: number;
  completion_rate: string;
  top_category: QuestCategory | null;
  work_history: PublicWorkHistoryItem[];
  reviews: PublicReviewItem[];
  created_at: string;
}

export type AccountStatus = "active" | "suspended" | "banned";
export type VerificationStatus =
  | "verified"
  | "pending_review"
  | "unverified"
  | "rejected";

export interface TokenPair {
  access: string;
  refresh: string;
}

export interface LoginResponse {
  user: User;
  tokens: TokenPair;
}

/** `POST /auth/register/` answers with the address to verify, not a session. */
export interface RegisterResponse {
  email: string;
  verification_required: boolean;
}

export type QuestStatus =
  | "open"
  | "applied"
  | "accepted"
  | "in_progress"
  | "completed"
  | "paid"
  | "cancelled"
  | "expired";

export type QuestCategory =
  | "deliver_or_collect"
  | "buy_on_behalf"
  | "light_physical_assistance"
  | "queue_or_wait"
  | "tutoring"
  | "cleaning"
  | "light_technical_assistance";

export interface Coordinate {
  latitude: string;
  longitude: string;
}

/**
 * A quest's location, as the server is willing to describe it to this viewer.
 *
 * `precise` carries a `point` and is returned only to the Quest Giver and to the
 * accepted Adventurer. Everyone else gets `fuzzy`: a rounded centre and a radius,
 * never the true coordinate. The client must not assume `point` exists.
 */
export type QuestLocation =
  | { precision: "precise"; point: Coordinate; label: string | null }
  | {
      precision: "fuzzy";
      center: Coordinate;
      radius_m: number;
      label: string | null;
    };

export type QuestRole =
  | "quest_giver"
  | "accepted_adventurer"
  | "applicant"
  | "viewer";

export interface AssignedApplicant {
  application_id: string;
  id: string;
  username: string;
  photo_url?: string | null;
  level: number;
  trust_score: string;
  is_verified: boolean;
  account_status?: string;
  message: string;
  accepted_at: string | null;
}

export interface Quest {
  id: string;
  title: string;
  description: string;
  category: QuestCategory;
  /** Whole rupiah. */
  payment_amount: number;
  currency: string;
  minimum_level: number;
  status: QuestStatus;
  location: QuestLocation;
  quest_giver: {
    id: string;
    username: string;
    level: number;
    trust_score: string;
    photo_url?: string | null;
  };
  /** Present only to the Quest Giver; null for everyone else. */
  application_count: number | null;
  start_by: string;
  expires_at: string;
  accepted_at?: string | null;
  /** Number of times Quest Giver used the 15-min reassign grace window (owner-only). */
  reassign_count?: number | null;
  /** True when Quest Giver can undo an accidental acceptance within 15 min. */
  can_reassign?: boolean;
  /** Number of evidence revision requests used (max 2). */
  revision_count?: number;
  max_revisions?: number;
  can_request_revision?: boolean;
  revision_note?: string | null;
  confirmation_deadline_at?: string | null;
  /** Selected Adventurer once accepted; visible to participants only. */
  assigned_applicant?: AssignedApplicant | null;
  /** Role-filtered applicants (owner sees active + suspended; others get []). */
  applicants?: QuestApplicant[];
  /** True when the assigned Adventurer's account is currently suspended. */
  is_participant_suspended?: boolean;
  /** True when Quest Giver can release the suspended assignee (no evidence yet). */
  can_release_suspended_assignee?: boolean;
  created_at: string;
  my_application: {
    id: string;
    status: string;
    applied_at: string;
  } | null;
  my_role: QuestRole;
  tip_amount?: number | null;
  /** Present only when the request supplied a position. */
  distance_km?: number;
}

export interface QuestPage {
  count: number;
  page: number;
  page_size: number;
  applied_filters: {
    scope: string;
    radius_km: number;
    category: string[];
    sort: string;
  };
  results: Quest[];
}

/**
 * One completion photo (E-34/E-35).
 *
 * `url` is a short-lived signed URL, not a public one: the bucket is private, and
 * a URL that outlived the read would be a photo of somebody's home reachable by
 * anyone who saw the link. `url_expires_at` is what lets a screen re-read rather
 * than show a broken image.
 */
export interface QuestEvidence {
  id: string;
  url: string;
  url_expires_at: string;
  content_type: string;
  width: number;
  height: number;
  byte_size: number;
  moderation_status: EvidenceModeration;
  moderation_reason: string | null;
  created_at: string;
}

/** What the moderator said about one photo. `removed` items are never served. */
export type EvidenceModeration = "approved" | "flagged" | "removed";

/** `GET quests/{id}/evidence/` — the collection, not a page: a quest has a handful. */
export interface QuestEvidenceList {
  count: number;
  results: QuestEvidence[];
}

/**
 * One application as the Quest Giver sees it (E-27).
 *
 * `account_status` and `verification_status` are moderation state, present only
 * on the owner-facing list: a candidate may have been sanctioned after applying,
 * and the Quest Giver has to see that before deciding. The server still refuses
 * to approve a suspended or unverified applicant (E-28); this is what lets the
 * screen say why instead of offering a button that fails.
 */
export interface QuestApplicant {
  id: string;
  quest_id: string;
  adventurer: {
    id: string;
    username: string;
    level: number;
    trust_score: string;
    account_status: AccountStatus;
    verification_status: VerificationStatus;
  };
  status: "applied" | "accepted" | "rejected" | "withdrawn";
  is_suspended?: boolean;
  message: string;
  applied_at: string;
  decided_at: string | null;
}

/**
 * `GET quests/{id}/applicants/` — E-27.
 *
 * `pending_decision` counts applications still in `applied`, so the sheet can
 * show how many people are waiting without recounting the list itself.
 */
export interface QuestApplicantList {
  results: QuestApplicant[];
  pending_decision: number;
}

/**
 * `POST quests/{id}/confirm/` — E-36, the payout.
 *
 * The response carries what moved rather than only the new status: a client that
 * had to make three more calls to learn the split would show the Quest Giver a
 * quest that silently became `paid` with no explanation of what it cost.
 * `platform_commission` and `adventurer_net` are decimal strings, as every money
 * field the API prints.
 */
export interface ConfirmCompletionResult {
  quest: {
    id: string;
    status: QuestStatus;
    paid_at: string | null;
  };
  payout: {
    payment_amount: number;
    platform_commission: string;
    adventurer_net: string;
    escrow_status: string;
  };
  gamification: {
    adventurer_xp: number;
    adventurer_level: number;
    trust_score: string;
    completion_rate: string;
  };
}

/**
 * One rating on a quest (E-37/E-38).
 *
 * The reviewer is a name and an id and nothing else: a rating is visible to the
 * two participants, and a profile's contact details are not part of that.
 */
export interface QuestRating {
  id: string;
  reviewer: { id: string; username: string };
  /** 1–5. The server refuses anything else, including a numeric string. */
  score: number;
  /** Empty when the reviewer wrote nothing; never null. */
  review: string;
  created_at: string;
}

/**
 * `GET quests/{id}/ratings/` — the two directions at most, plus the window.
 *
 * `window` is null on a quest that is not `paid`: nothing can have been rated
 * before payment, and the read answers an empty list rather than refusing.
 * `my_rating_submitted` is the server's own answer to "may I still rate", which
 * is why the screen gates on it rather than on its own copy of the list.
 */
export interface QuestRatings {
  results: QuestRating[];
  window: {
    opens_at: string;
    closes_at: string;
    is_open: boolean;
    my_rating_submitted: boolean;
  } | null;
  bounded: boolean;
  max_items: number;
}

/**
 * `POST quests/{id}/rating/` — E-37.
 *
 * The reviewee is implied by who is calling, so the response names them along
 * with the Trust Score before and after: the change is the point, and a client
 * that only showed the new number would make it look like it had always been
 * there.
 */
export interface SubmitRatingResult {
  rating: {
    id: string;
    score: number;
    review: string;
    created_at: string;
  };
  reviewee: {
    id: string;
    trust_score_before: string;
    trust_score_after: string;
    rating_average: string;
    completion_rate: string;
  };
  window: { closes_at: string; rating_submitted: boolean };
}

/** A local pick, before it is uploaded. Mirrors the KTP document shape. */
export interface EvidenceDraft {
  uri: string;
  name: string;
  type: string;
  /** Web hands over a real `File`; a device has only a URI. */
  file?: File;
}

/** One attempt to put money into a wallet. Mirrors the backend's `TopUp`. */
export type TopUpStatus = "pending" | "paid" | "expired" | "failed";

export interface TopUp {
  id: string;
  amount: string;
  status: TopUpStatus;
  provider: string;
  /** `QRIS`, or empty before the gateway answers. */
  channel_code: string;
  /**
   * The QR payload, and a PNG data URI of it, ready to draw.
   *
   * Both are null once the code can no longer be scanned — paid or expired — so
   * a settled top-up cannot show a code that invites a second payment.
   */
  qr_string: string | null;
  qr_image: string | null;
  /**
   * Whether the code is a real QRIS payload.
   *
   * False in sandbox, where Xendit returns the placeholder
   * `some-random-qr-string`: it draws into a valid QR symbol that no bank app
   * will accept, so the screen must not instruct anyone to scan it.
   */
  scannable: boolean;
  expires_at: string | null;
  paid_amount: string | null;
  paid_at: string | null;
  payment_method: string | null;
  payment_channel: string | null;
  created_at: string;
}

/** One attempt to take money out of a wallet. Mirrors the backend's `Withdrawal`. */
export type WithdrawalStatus =
  | "processing"
  | "succeeded"
  | "failed"
  | "reversed";

export interface Withdrawal {
  id: string;
  amount: string;
  /** Charged on top of `amount` and refunded when the payout does not happen. */
  fee: string;
  /** `amount` plus `fee`: what the reserve takes out of the balance. */
  total_debited: string;
  status: WithdrawalStatus;
  provider: string;
  /**
   * The saved account these details were copied from.
   *
   * Provenance, not the record: `null` once that account is deleted, and the
   * copied fields below never change. Kept so a user can see which of their
   * accounts a payout came from.
   */
  bank_account_id: string | null;
  bank_code: string;
  /** Masked to the last four digits by the server, not by this client. */
  account_number: string;
  account_holder_name: string;
  failure_code: string | null;
  settled_at: string | null;
  created_at: string;
  /**
   * Whether `…/simulate/` exists for this row.
   *
   * True only in test mode, where the sandbox account has no domestic payout
   * channel and a real payout cannot complete. Live mode answers 404 there, so
   * the screen offers the button only when the server says it is there.
   */
  simulatable: boolean;
}

export interface Wallet {
  currency: string;
  available_balance: string;
  held_balance: string;
  total_balance: string;
  ledger_range: {
    from_seq: number | null;
    to_seq: number | null;
    entry_count: number;
  };
}

/**
 * A destination saved once, then chosen per withdrawal.
 *
 * `account_number` is the masked display value. `account_number_full` is the
 * owner-scoped full number the withdrawal screen shows as the destination; both
 * come from the server, never masked client-side.
 */
export interface BankAccount {
  id: string;
  bank_code: string;
  /** Presentation name, e.g. `Bank BNI`. The server owns the catalogue. */
  bank_short_name: string;
  /** Legal name, e.g. `PT Bank Negara Indonesia (Persero) Tbk`. */
  bank_full_name: string;
  /** Masked, e.g. `******7890`. */
  account_number: string;
  /** Full number, owner-scoped, for the withdrawal confirmation. */
  account_number_full: string;
  account_holder_name: string;
  /**
   * What made the platform believe this account belongs to its owner.
   *
   * `identity` means the holder name matched the legal name on a reviewed KTP —
   * a string comparison, not an inquiry to the bank. `provider` would mean the
   * bank confirmed it, and nothing can produce that yet, so the screen must not
   * describe `identity` as though it were `provider`.
   */
  name_checked_by: "identity" | "provider";
  /**
   * The account the withdrawal screen starts from. `false` on every row until
   * the user names one; the server keeps at most one `true` per user.
   */
  is_default: boolean;
  has_pending_withdrawal?: boolean;
  created_at: string;
}

export interface BankAccountList {
  results: BankAccount[];
}

/** One bank the platform can pay out to, as `GET /wallet/bank-accounts/banks/`. */
export interface BankDirectoryEntry {
  bank_code: string;
  short_name: string;
  full_name: string;
}

/**
 * The caller's own standing, from `GET /gamification/me/`.
 *
 * Recomputed server-side on every read, so these numbers can never disagree with
 * the quests and ratings they are derived from — which is why the screen reads
 * this rather than caching a level from the login response.
 */
export interface Gamification {
  xp: number;
  level: number;
  /** Two decimals, as a string, like every other score the API prints. */
  trust_score: string;
  /**
   * The components behind `trust_score`, recomputed by the server on every read.
   * `rating_average` is `0.00` until the account has been rated at least once —
   * a real value, not a missing one, which is why the profile hides the line at
   * zero rather than printing a score nobody gave.
   */
  trust_score_components?: {
    rating_average: string;
    rating_percentage: string;
    completion_rate: string;
  };
  /** Quests that reached `paid`: the only thing that awards XP. */
  completed_quests: number;
  /**
   * Awards earned. Empty until a badge catalogue exists — the backend says so
   * explicitly rather than returning a placeholder, so an empty list here is the
   * truth and not a loading failure.
   */
  badges: string[];
}

/** Fate of one verification attempt. Distinct from the account's standing. */
export type VerificationDecision = "pending" | "approved" | "rejected" | "expired";

/**
 * The caller's latest verification request, from `users/me/verification/`.
 *
 * This is the row itself, which is exactly what `POST users/me/verification/`
 * answers. The GET branch returns it wrapped in `VerificationView` with the two
 * facts a screen needs to explain the state — those are added by the read, not
 * by the write, so a caller that needs them re-reads.
 *
 * `id_number` is masked by the server to the last four digits: the owner needs to
 * recognise which number they submitted, and a full NIK in a response is a value
 * that ends up in a screenshot.
 */
export interface VerificationSubmission {
  id: string;
  legal_name: string;
  /** Masked, e.g. `************1234`. */
  id_number: string;
  /** `YYYY-MM-DD`, or null on a submission made before the field existed. */
  birth_date: string | null;
  document_type: string;
  document_state: string;
  status: VerificationDecision;
  rejection_reason: string | null;
  name_matches_document: boolean | null;
  retention_until: string | null;
  submitted_at: string;
  reviewed_at: string | null;
  reviewed_by: string | null;
}

/**
 * A submission plus the two facts a client needs to explain the state.
 *
 * `retention` is the policy the identity image is kept under. It is rendered
 * because UU 27/2022 requires the retention period to be stated to the person
 * whose document is held.
 */
export interface VerificationView extends VerificationSubmission {
  verification_status: VerificationStatus;
  account_status: AccountStatus;
  retention: {
    decision_status: string;
    policy: string;
    retention_years: number;
    pending_max_age_hours: number;
    presigned_url_ttl_seconds: number;
    metadata_retained: string[];
  };
}

/** What `POST users/me/verification/` accepts, as multipart form data. */
export interface VerificationSubmit {
  legal_name: string;
  /** Exactly 16 digits, as printed on the e-KTP. */
  id_number: string;
  /** `YYYY-MM-DD`, as printed on the e-KTP. */
  birth_date: string;
  /** A local file URI, or a `File` on web. */
  document: { uri: string; name: string; type: string; file?: File };
}

/**
 * What `POST users/kyc/extract-ktp/` returns: a local RapidOCR read of the card,
 * used only to pre-fill the form. Every field may be null; the user still types
 * or corrects the values, and the server re-reads the card on submit.
 */
export interface KtpOcrExtraction {
  nik: string | null;
  full_name: string | null;
  /** `YYYY-MM-DD` when readable. */
  birth_date: string | null;
  gender: string | null;
  address: string | null;
  /** Mean OCR score, 0..1. */
  ocr_confidence: number;
  ocr_flags: string[];
}

/**
 * One posting in the caller's ledger, from `GET /wallet/transactions/`.
 *
 * Amounts are strings because they are `Decimal` on the server and a `float` here
 * would round money. `signed_amount` already carries the direction, so a screen
 * must not apply the sign a second time.
 */
export interface StatementRow {
  /** Monotonic per account; the statement's tie-breaker and its range. */
  seq: number;
  transaction_id: string;
  event_type: LedgerEventType;
  direction: "debit" | "credit";
  amount: string;
  signed_amount: string;
  /** The balance once this posting was applied, so a reader can reconcile by eye. */
  balance_after: string;
  created_at: string;
}

/** One business event per ledger transaction. */
export type LedgerEventType =
  | "top_up"
  | "escrow_hold"
  | "escrow_release"
  | "tip"
  | "commission"
  | "escrow_refund"
  | "withdrawal_reserve"
  | "withdrawal_settle"
  | "withdrawal_reversal";

/** One page of the statement, newest first. */
export interface StatementPage {
  count: number;
  page: number;
  page_size: number;
  results: StatementRow[];
}

/**
 * One notification, from `GET /notifications/` (E-47).
 *
 * `payload` is a small object of identifiers and display strings — never a KTP
 * reference, a coordinate, or a chat body. The client uses `type` to choose a
 * deep link and `payload` to fill it, so an unknown key is safe to ignore and an
 * unknown `type` is safe to render without a link.
 */
export interface NotificationItem {
  id: string;
  /** Monotonic per table; the polling watermark a client keeps. */
  seq: number;
  type: NotificationType;
  payload: Record<string, string | number | boolean | null>;
  read_at: string | null;
  created_at: string;
}

/** Every value the contract's `notification_type` enum fixes (§3.12). */
export type NotificationType =
  | "new_application"
  | "application_approved"
  | "application_rejected"
  | "assignment_timed_out"
  | "quest_cancelled"
  | "quest_reopened"
  | "quest_expired"
  | "evidence_uploaded"
  | "funds_released"
  | "tip_received"
  | "new_rating"
  | "verification_approved"
  | "verification_rejected"
  | "withdrawal_settled"
  | "withdrawal_failed"
  | "sanction_lifted"
  | "new_message"
  | "message_removed";

/**
 * One page of the inbox.
 *
 * `unread_count` is the badge and is independent of the filters; `latest_seq`
 * is the inbox's maximum, so a client that has rendered up to it has missed
 * nothing whatever filter it was reading.
 */
export interface NotificationPage {
  results: NotificationItem[];
  next_cursor: string | null;
  has_more: boolean;
  latest_seq: number;
  unread_count: number;
}

/** One registered push device (E-50). */
export interface PushDevice {
  id: string;
  expo_push_token: string;
  platform: "android" | "ios";
  last_seen_at: string;
}

export interface ChatParticipant {
  id: string;
  full_name: string;
  photo_url: string | null;
}

export interface ChatConversation {
  id: string;
  quest_id: string;
  assignment_id: string;
  quest_title: string;
  my_role: "quest_giver" | "adventurer";
  other_participant: ChatParticipant;
  is_read_only: boolean;
  created_at: string;
  closed_at: string | null;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  assignment_id: string;
  sender: ChatParticipant;
  seq: number;
  updated_seq: number;
  body: string;
  attachment: { url: string; expires_at: string; moderation_status: string } | null;
  moderation_status: "approved" | "pending" | "rejected";
  sent_at: string;
  read_at: string | null;
  deleted_at: string | null;
}

export interface ChatPage {
  conversation: ChatConversation;
  results: ChatMessage[];
  latest_seq: number;
  next_cursor: string | null;
  has_more: boolean;
}
