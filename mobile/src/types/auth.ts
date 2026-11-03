/**
 * Authentication and user domain types for the mobile client.
 */

/**
 * Account sanction states representing whether the user is in good standing or restricted.
 */
export type AccountStatus = 'active' | 'suspended' | 'banned';

/**
 * Identity document verification states determining transactional access.
 */
export type VerificationStatus = 'unverified' | 'pending' | 'verified' | 'rejected';

/**
 * Private user profile containing personal identity, account standing, and gamification figures.
 */
export interface User {
  id: string;
  email: string;
  phone_number: string;
  full_name: string;
  photo_url: string | null;
  account_status: AccountStatus;
  verification_status: VerificationStatus;
  level: number;
  xp: number;
  trust_score: number | string;
  completion_rate?: string | number;
  completed_quests?: number;
  cancelled_after_approval?: number;
  xp_to_next_level?: number | null;
  created_at?: string;
}

/**
 * Bearer and refresh token pair issued by the authentication service.
 */
export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

/**
 * Successful authentication response returned upon registration or sign-in.
 */
export interface AuthResponse {
  user: User;
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  wallet?: Record<string, unknown>;
  wallet_available_balance?: number;
  wallet_ledger_range?: Record<string, unknown>;
}

/**
 * Token rotation payload returned when extending an active session.
 */
export interface RefreshTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

/**
 * User credentials supplied for password-based sign-in.
 */
export interface LoginCredentials {
  email: string;
  password: string;
}

/**
 * Account registration payload providing contact identity and initial password.
 */
export interface RegisterPayload {
  email: string;
  phone_number: string;
  password: string;
  full_name: string;
}

/**
 * Granular field-level error detail within an error response.
 */
export interface ApiErrorDetail {
  field?: string;
  issue?: string;
  [key: string]: unknown;
}

/**
 * Standard error envelope payload containing a machine-readable code and explanatory message.
 */
export interface ApiErrorPayload {
  code: string;
  message: string;
  details?: ApiErrorDetail[] | unknown;
  request_id?: string;
}

/**
 * Top-level error response structure emitted by the platform API.
 */
export interface ApiErrorResponse {
  error: ApiErrorPayload;
}
