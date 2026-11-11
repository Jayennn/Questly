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
export type VerificationStatus = "verified" | "pending" | "unverified" | "rejected";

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

export interface ApiErrorEnvelope {
  success: false;
  message: string;
  /** Per-field problems, keyed by field name. */
  errors?: Record<string, string[]>;
  /** A machine-readable code where the backend supplies one. */
  code?: string;
}
