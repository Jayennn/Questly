/**
 * HTTP client for communicating with the platform backend service.
 */



import { clearTokens, getAccessToken, getRefreshToken, saveTokens } from '../auth/tokenStorage';
import type {
  ApiErrorPayload,
  ApiErrorResponse,
  AuthResponse,
  LoginCredentials,
  RefreshTokenResponse,
  RegisterPayload,
  User,
} from '../types/auth';

/**
 * Default network location for local development environments.
 * When USB port forwarding is active via `adb reverse tcp:8000 tcp:8000`,
 * localhost (127.0.0.1) routes directly to the development host.
 */
const DEFAULT_BASE_URL = 'http://127.0.0.1:8000';

let configuredBaseUrl = process.env.EXPO_PUBLIC_API_URL || DEFAULT_BASE_URL;

/**
 * Retrieve the current active base URL used for all API requests.
 *
 * @returns The base URL string.
 */
export function getApiBaseUrl(): string {
  return configuredBaseUrl;
}

/**
 * Configure the base URL used by the HTTP client at runtime.
 *
 * @param url - The new base URL to communicate with.
 */
export function setApiBaseUrl(url: string): void {
  configuredBaseUrl = url.replace(/\/+$/, '');
}

/**
 * Application error carrying structured failure codes and field-level validation details.
 */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details?: unknown;
  readonly requestId?: string;

  /**
   * Initialize a structured API error with HTTP status and machine-readable code.
   *
   * @param message - Human-readable explanation of the error.
   * @param code - Machine-readable error identifier.
   * @param status - HTTP response status code.
   * @param details - Optional list or dictionary of validation issues.
   * @param requestId - Optional request tracing identifier.
   */
  constructor(
    message: string,
    code: string,
    status: number,
    details?: unknown,
    requestId?: string,
  ) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
    this.requestId = requestId;
  }
}

/**
 * Request configuration parameters for the HTTP transport layer.
 */
export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown;
  skipAuth?: boolean;
  _isRetry?: boolean;
}

let activeRefreshPromise: Promise<RefreshTokenResponse> | null = null;

/**
 * Coordinate token refresh with concurrency safety to prevent token replay issues.
 *
 * @param token - The active refresh token.
 * @returns The newly rotated session token pair.
 */
async function coordinateTokenRefresh(token: string): Promise<RefreshTokenResponse> {
  if (activeRefreshPromise) {
    return activeRefreshPromise;
  }

  activeRefreshPromise = (async () => {
    try {
      const response = await fetch(`${configuredBaseUrl}/api/auth/refresh`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({ refresh_token: token }),
      });

      if (!response.ok) {
        let errorPayload: ApiErrorPayload | undefined;
        try {
          const data = (await response.json()) as ApiErrorResponse;
          errorPayload = data.error;
        } catch {
          // Non-JSON response fallback.
        }
        throw new ApiError(
          errorPayload?.message || 'Token refresh rejected',
          errorPayload?.code || 'SESSION_EXPIRED',
          response.status,
          errorPayload?.details,
          errorPayload?.request_id,
        );
      }

      const refreshed = (await response.json()) as RefreshTokenResponse;
      await saveTokens({
        accessToken: refreshed.access_token,
        refreshToken: refreshed.refresh_token,
      });
      return refreshed;
    } finally {
      activeRefreshPromise = null;
    }
  })();

  return activeRefreshPromise;
}

/**
 * Send an HTTP request with automatic authentication header attachment and 401 refresh recovery.
 *
 * @typeParam T - Expected JSON response payload type.
 * @param path - Server path relative to the base URL.
 * @param options - Request options including HTTP method, headers, and body.
 * @returns The parsed JSON response body.
 */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const targetUrl = `${configuredBaseUrl}${normalizedPath}`;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };

  if (!options.skipAuth && !headers.Authorization) {
    const accessToken = await getAccessToken();
    if (accessToken) {
      headers.Authorization = `Bearer ${accessToken}`;
    }
  }

  let requestBody: BodyInit | null | undefined;
  if (options.body && typeof options.body === 'object' && !(options.body instanceof FormData)) {
    requestBody = JSON.stringify(options.body);
  } else if (typeof options.body === 'string') {
    requestBody = options.body;
  }

  const fetchOptions: RequestInit = {
    ...options,
    headers,
    body: requestBody,
  };

  const response = await fetch(targetUrl, fetchOptions);

  if (response.status === 401 && !options.skipAuth && !options._isRetry) {
    const currentRefreshToken = await getRefreshToken();
    if (currentRefreshToken) {
      try {
        const refreshed = await coordinateTokenRefresh(currentRefreshToken);
        const retryHeaders = {
          ...headers,
          Authorization: `Bearer ${refreshed.access_token}`,
        };
        return await request<T>(path, {
          ...options,
          headers: retryHeaders,
          _isRetry: true,
        });
      } catch (refreshError) {
        await clearTokens();
        throw refreshError;
      }
    }
  }

  if (response.status === 204) {
    return undefined as unknown as T;
  }

  let responseData: unknown = null;
  const contentType = response.headers.get('content-type');
  if (contentType && contentType.includes('application/json')) {
    try {
      responseData = await response.json();
    } catch {
      responseData = null;
    }
  }

  if (!response.ok) {
    const errorEnvelope = responseData as ApiErrorResponse | null;
    const errorInfo = errorEnvelope?.error;
    throw new ApiError(
      errorInfo?.message || `Request failed with status ${response.status}`,
      errorInfo?.code || 'REQUEST_FAILED',
      response.status,
      errorInfo?.details,
      errorInfo?.request_id,
    );
  }

  return responseData as T;
}

/**
 * Authenticate an account using email and password credentials.
 *
 * @param credentials - User email and password.
 * @returns The authentication response containing user profile and tokens.
 */
export async function login(credentials: LoginCredentials): Promise<AuthResponse> {
  return request<AuthResponse>('/api/auth/login', {
    method: 'POST',
    body: credentials,
    skipAuth: true,
  });
}

/**
 * Register a new user account with contact information and password.
 *
 * @param payload - User registration details.
 * @returns The authentication response with user profile and initial session tokens.
 */
export async function register(payload: RegisterPayload): Promise<AuthResponse> {
  return request<AuthResponse>('/api/auth/register', {
    method: 'POST',
    body: payload,
    skipAuth: true,
  });
}

/**
 * Explicitly rotate a refresh token to obtain a fresh session token pair.
 *
 * @param refreshToken - The active refresh token.
 * @returns Rotated access and refresh tokens.
 */
export async function rotateToken(refreshToken: string): Promise<RefreshTokenResponse> {
  return coordinateTokenRefresh(refreshToken);
}

/**
 * Terminate the active session and optionally revoke all sessions across devices.
 *
 * @param options - Configuration specifying whether all sessions should be revoked.
 */
export async function logout(options?: { all_devices?: boolean }): Promise<void> {
  await request<void>('/api/auth/logout', {
    method: 'POST',
    body: { all_devices: options?.all_devices ?? false },
  });
}

/**
 * Fetch the private profile of the currently authenticated account.
 *
 * @returns The user's account profile.
 */
export async function fetchMe(): Promise<User> {
  return request<User>('/api/users/me', {
    method: 'GET',
  });
}
