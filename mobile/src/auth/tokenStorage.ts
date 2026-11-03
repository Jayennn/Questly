/**
 * Persistent and in-memory credential storage for session tokens.
 */

import * as SecureStore from 'expo-secure-store';

const ACCESS_TOKEN_KEY = 'questly_access_token';
const REFRESH_TOKEN_KEY = 'questly_refresh_token';

let memoryAccessToken: string | null = null;
let memoryRefreshToken: string | null = null;

/**
 * Determine whether device-level hardware-backed secure storage is accessible.
 *
 * @returns A promise resolving to true if secure storage is available, false otherwise.
 */
async function isSecureStoreAvailable(): Promise<boolean> {
  try {
    return await SecureStore.isAvailableAsync();
  } catch {
    return false;
  }
}

/**
 * Persist an access and refresh token pair to secure storage with an in-memory fallback.
 *
 * @param tokens - The session tokens to persist.
 */
export async function saveTokens(tokens: {
  accessToken: string;
  refreshToken: string;
}): Promise<void> {
  memoryAccessToken = tokens.accessToken;
  memoryRefreshToken = tokens.refreshToken;

  const available = await isSecureStoreAvailable();
  if (available) {
    try {
      await Promise.all([
        SecureStore.setItemAsync(ACCESS_TOKEN_KEY, tokens.accessToken),
        SecureStore.setItemAsync(REFRESH_TOKEN_KEY, tokens.refreshToken),
      ]);
    } catch {
      // In-memory fallback remains active if secure store write encounters an issue.
    }
  }
}

/**
 * Retrieve the active access token from secure storage, falling back to memory if needed.
 *
 * @returns The current access token, or null if unauthenticated.
 */
export async function getAccessToken(): Promise<string | null> {
  const available = await isSecureStoreAvailable();
  if (available) {
    try {
      const token = await SecureStore.getItemAsync(ACCESS_TOKEN_KEY);
      if (token) {
        memoryAccessToken = token;
        return token;
      }
    } catch {
      // Fall back to memory access token.
    }
  }
  return memoryAccessToken;
}

/**
 * Retrieve the active refresh token from secure storage, falling back to memory if needed.
 *
 * @returns The current refresh token, or null if no session exists.
 */
export async function getRefreshToken(): Promise<string | null> {
  const available = await isSecureStoreAvailable();
  if (available) {
    try {
      const token = await SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
      if (token) {
        memoryRefreshToken = token;
        return token;
      }
    } catch {
      // Fall back to memory refresh token.
    }
  }
  return memoryRefreshToken;
}

/**
 * Clear all persisted session tokens from both secure hardware storage and memory.
 */
export async function clearTokens(): Promise<void> {
  memoryAccessToken = null;
  memoryRefreshToken = null;

  const available = await isSecureStoreAvailable();
  if (available) {
    try {
      await Promise.all([
        SecureStore.deleteItemAsync(ACCESS_TOKEN_KEY),
        SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY),
      ]);
    } catch {
      // Non-fatal if secure store delete fails; memory is already cleared.
    }
  }
}
