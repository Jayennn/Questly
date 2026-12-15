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
  ocr_nik: string;
  ocr_full_name: string;
  ocr_confidence: number | null;
  ocr_flags: string[];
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

/**
 * One completion photo, as `GET /api/v1/quests/{id}/evidence/` returns it.
 *
 * `url` is a short-lived signed grant (ten minutes), so it is rendered as given
 * and never cached or rebuilt: a key in the client would be a URL the platform
 * did not authorize.
 */
export interface QuestEvidenceRow {
  id: string;
  url: string;
  url_expires_at: string;
  content_type: string;
  width: number;
  height: number;
  byte_size: number;
  moderation_status: string;
  moderation_reason: string | null;
  created_at: string;
}

/** `GET /api/v1/quests/{id}/evidence/`. */
export interface QuestEvidenceList {
  count: number;
  results: QuestEvidenceRow[];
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
    role: string;
    is_staff: boolean;
    is_superuser: boolean;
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
  /**
   * What returns to the wallet if this payout is resolved as failed: the amount
   * plus the fee. Sent by the server rather than recomputed here, so a refund
   * cannot drift from the rate the row was created under.
   */
  refundable: string;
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
  /**
   * Who resolved this payout by hand, and on what evidence — E-66.
   *
   * `null` on a row no person decided. A row resolved by a callback or the sweep
   * has no reconciliation block even though it has a terminal status, which is
   * how the queue tells "a person read the dashboard" apart from "the gateway
   * answered".
   */
  reconciliation: {
    reconciled_at: string;
    reconciled_by: string;
    provider_reference: string | null;
    note: string | null;
  } | null;
  owner: { id: string; username: string };
}

/** The two outcomes an operator may record. Mirrors `RECONCILE_*` in the service. */
export type ReconciliationOutcome = "succeeded" | "failed";

// ---------------------------------------------------------------- audit log

/**
 * One row of `GET /api/v1/admin/audit-logs/` — `apps/audit/services.py`.
 *
 * `actor.id` is null for an entry no human wrote: a sweep or a gateway callback.
 * The backend fills `username` with the writer's label ("system", "xendit") in
 * that case, so the column is never blank — which is why the screen prints the
 * username and not the id.
 *
 * `object_id` is a UUID string or null, and it is the only link between the row
 * and the thing it names: the log stores no foreign key to the target, because a
 * deleted quest must not take its own audit trail with it.
 */
export interface AuditLogRow {
  id: string;
  actor: { id: string | null; username: string };
  action: string;
  object_type: string;
  object_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

// ------------------------------------------------------------- user directory

/**
 * One row of `GET /api/v1/admin/users/` — `AdminAccountSerializer`.
 *
 * The admin listing, not the public one: `account_status` and
 * `verification_status` are present because the directory filters on them, and a
 * row that cannot show the field it was filtered by is a row an operator has to
 * take on trust. `phone_number` is absent on purpose — it belongs to the account
 * panel, which reads one account at a time.
 */
export interface AdminDirectoryRow {
  id: string;
  username: string;
  email: string;
  role: string;
  is_staff: boolean;
  is_superuser: boolean;
  account_status: string;
  verification_status: string;
  level: number;
  trust_score: string;
  created_at: string;
}
