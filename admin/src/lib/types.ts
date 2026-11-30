/**
 * The payloads the Admin API returns.
 *
 * Hand-written rather than generated, and deliberately narrow: a field the
 * console does not render is not typed here, so widening a response is a
 * decision rather than something a type silently accepts. Every shape below was
 * read from the view or serializer that produces it — see the backend path in
 * each comment.
 */

/** One page of any listing. Every queue in this API pages the same way. */
export interface Page<T> {
  count: number;
  page: number;
  page_size: number;
  total_pages: number;
  results: T[];
}

// ------------------------------------------------------------------ accounts

/** `ProfileSerializer` — `apps/users/serializers/profile.py`. */
export interface AdminUser {
  id: string;
  username: string;
  email: string;
  phone_number: string;
  /**
   * `user` or `admin`. The console refuses anything else at sign-in: the API
   * enforces it on every admin route, and this check exists so a non-admin
   * learns why immediately instead of meeting a 403 on the first queue.
   */
  role: string;
  account_status: string;
  verification_status: string;
  level: number;
  experience: number;
  trust_score: string;
  created_at: string;
  updated_at: string;
}

export interface TokenPair {
  access: string;
  refresh: string;
}

/** `POST /api/v1/auth/login/` — `apps/users/views/auth.py`. */
export interface LoginPayload {
  user: AdminUser;
  tokens: TokenPair;
}

// -------------------------------------------------------------- verification

/** One row of `GET /api/v1/admin/verifications/` — `queue_payload`. */
export interface VerificationQueueRow {
  id: string;
  status: string;
  document_type: string;
  document_state: string;
  submitted_at: string;
  /** The live claim, or `null` when nobody holds one. */
  claimed_by: { id: string; username: string } | null;
  claimed_at: string | null;
  claim_expires_at: string | null;
  user: {
    id: string;
    username: string;
    email: string;
    account_status: string;
    verification_status: string;
    previous_submissions: number;
  };
}

/** The retention block E-06 and E-08 return — `retention_policy()`. */
export interface RetentionPolicy {
  decision_status: string;
  policy: string;
  retention_years: number;
  pending_max_age_hours: number;
  presigned_url_ttl_seconds: number;
  metadata_retained: string[];
  document_state: string;
}

/**
 * `GET /api/v1/admin/verifications/{id}/` — `reviewer_payload` plus the signed
 * document URL.
 *
 * The URL is a bearer token for one identity document: it expires in minutes,
 * it is never logged, and it is not persisted anywhere in this console.
 */
export interface VerificationDetail {
  id: string;
  user_id: string;
  username: string;
  email: string;
  phone_number: string;
  account_status: string;
  current_verification_status: string;
  legal_name: string;
  id_number: string;
  birth_date: string | null;
  document_type: string;
  document_state: string;
  status: string;
  rejection_reason: string;
  name_matches_document: boolean | null;
  retention_until: string | null;
  submitted_at: string;
  reviewed_at: string | null;
  document_url: string | null;
  document_url_expires_at: string | null;
  document_url_note: string | null;
  retention: RetentionPolicy;
}

// ------------------------------------------------------------------- reports

export type ReportTargetType = "quest" | "user" | "message";

export type ReportStatus = "open" | "forwarded" | "resolved" | "rejected";

export interface ReporterSummary {
  id: string;
  username: string;
}

/** One row of `GET /api/v1/admin/reports/` — `report_payload`. */
export interface ReportRow {
  id: string;
  target_type: ReportTargetType;
  target_id: string;
  category: string;
  reason: string | null;
  status: ReportStatus;
  resolution: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
  reporter: ReporterSummary;
}

/** `GET /api/v1/admin/reports/` adds the per-status tab counts. */
export interface ReportQueuePage extends Page<ReportRow> {
  status_counts: Record<string, number>;
}

/** `GET /api/v1/admin/reports/{id}/` — the row plus history and decisions. */
export interface ReportDetail extends ReportRow {
  reporter: ReporterSummary & {
    account_status: string;
    verification_status: string;
    reports_submitted: number;
    reports_upheld: number;
  };
  moderation_actions: {
    id: string;
    action: string;
    reason: string;
    admin_id: string;
    created_at: string;
  }[];
}

// ------------------------------------------------------- reported targets

/** One row of `GET /api/v1/admin/quests/reported/`. */
export interface ReportedQuestRow {
  quest: {
    id: string;
    title: string;
    status: string;
    payment_amount: number;
    created_at: string;
  };
  report_count: number;
  latest_report: {
    id: string;
    category: string;
    created_at: string;
  } | null;
  quest_giver: {
    id: string;
    username: string;
    account_status: string;
  };
}

/** `GET /api/v1/admin/quests/{id}/` — E-55. */
export interface QuestModerationDetail {
  quest: {
    id: string;
    title: string;
    description: string;
    status: string;
    payment_amount: number;
    expires_at: string;
    deleted_at: string | null;
  };
  quest_giver: {
    id: string;
    username: string;
    account_status: string;
    verification_status: string;
    trust_score: string;
  };
  adventurer: {
    id: string;
    username: string;
    account_status: string;
  } | null;
  location: {
    precision: "fuzzy";
    center: { latitude: string; longitude: string };
    radius_m: number;
    label: string | null;
  };
  location_precision_note: string;
  escrow: {
    status: string;
    amount: string | null;
    released_at: string | null;
  };
  reports: {
    id: string;
    category: string;
    status: string;
    created_at: string;
  }[];
  deletable: boolean;
  deletion_effect: string;
}

/** One row of `GET /api/v1/admin/users/reported/`. */
export interface ReportedUserRow {
  user: {
    id: string;
    username: string;
    account_status: string;
    verification_status: string;
  };
  report_count: number;
  latest_report: {
    id: string;
    category: string;
    status: string;
    created_at: string;
  } | null;
  account_status: string;
  verification_status: string;
}

/** `GET /api/v1/admin/users/{id}/moderation/` — E-58. */
export interface UserModerationDetail {
  user: {
    id: string;
    username: string;
    email: string;
    phone_number: string;
    account_status: string;
    verification_status: string;
    created_at: string;
  };
  gamification: {
    level: number;
    xp: number;
    trust_score: string;
    completion_rate: string;
    completed_quests: number;
    cancelled_after_approval: number;
  };
  activity: {
    quests_created: number;
    quests_completed_as_adventurer: number;
    reports_received: number;
    reports_submitted: number;
    moderation_actions: {
      action: string;
      reason: string;
      created_at: string;
    }[];
  };
  reports: {
    id: string;
    category: string;
    status: string;
    created_at: string;
  }[];
  wallet: {
    available_balance: string;
    held_balance: string;
  };
  recent_quests: {
    id: string;
    title: string;
    status: string;
    created_at: string;
  }[];
}

// ---------------------------------------------------------------- withdrawals

/** One row of `GET /api/v1/admin/withdrawals/` — `admin_withdrawal_payload`. */
export interface AdminWithdrawalRow {
  id: string;
  amount: string;
  status: string;
  provider_ref: string;
  external_id: string;
  bank_code: string;
  account_number: string;
  account_holder_name: string;
  failure_code: string | null;
  created_at: string;
  settled_at: string | null;
  age_minutes: number;
  ledger_transaction_id: string | null;
  owner: { id: string; username: string };
}
