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
  account_status: AccountStatus;
  verification_status: VerificationStatus;
  level: number;
  experience: number;
  /** Whole rupiah, as a decimal string because DRF serialises Decimal that way. */
  trust_score: string;
  created_at: string;
  updated_at: string;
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

/** The envelope every endpoint answers with, success or failure. */
export interface ApiEnvelope<T> {
  success: true;
  message: string;
  data: T;
}

/**
 * A refusal, in the backend's error envelope (API-STANDARD §2).
 *
 * `code` is the only field a screen may decide from — including which language
 * to show. `message` is English prose for a developer or a log; a screen that
 * renders it directly shows English to an Indonesian user.
 */
export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    /** Per-field problems, keyed by field name. */
    details: Record<string, string[]>;
  };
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
  };
  /** Present only to the Quest Giver; null for everyone else. */
  application_count: number | null;
  start_by: string;
  expires_at: string;
  created_at: string;
  my_application: {
    id: string;
    status: string;
    applied_at: string;
  } | null;
  my_role: QuestRole;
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
 * `account_number` is masked by the server, never here: a full number in the
 * client is one that ends up in a screenshot.
 */
export interface BankAccount {
  id: string;
  bank_code: string;
  account_number: string;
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
  created_at: string;
}

export interface BankAccountList {
  results: BankAccount[];
}
