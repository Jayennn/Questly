import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

import type { TokenPair } from "./types";

/**
 * Token persistence.
 *
 * On a device the pair lives in the platform keystore via SecureStore, so a
 * stolen backup does not contain a usable credential.
 *
 * On web SecureStore is unavailable — the module has no implementation there —
 * so the web build falls back to `localStorage`. That is a real downgrade: any
 * script on the origin can read it. It is acceptable only because the web build
 * exists for development and review; a shipped web client would need the
 * httpOnly-cookie flow instead, which this backend does not offer.
 */

const ACCESS_KEY = "questly.access";
const REFRESH_KEY = "questly.refresh";

const isWeb = Platform.OS === "web";

async function getItem(key: string): Promise<string | null> {
  if (isWeb) {
    return globalThis.localStorage?.getItem(key) ?? null;
  }
  return SecureStore.getItemAsync(key);
}

async function setItem(key: string, value: string): Promise<void> {
  if (isWeb) {
    globalThis.localStorage?.setItem(key, value);
    return;
  }
  await SecureStore.setItemAsync(key, value);
}

async function removeItem(key: string): Promise<void> {
  if (isWeb) {
    globalThis.localStorage?.removeItem(key);
    return;
  }
  await SecureStore.deleteItemAsync(key);
}

export async function saveTokens(tokens: TokenPair): Promise<void> {
  await Promise.all([
    setItem(ACCESS_KEY, tokens.access),
    setItem(REFRESH_KEY, tokens.refresh),
  ]);
}

export async function readTokens(): Promise<TokenPair | null> {
  const [access, refresh] = await Promise.all([
    getItem(ACCESS_KEY),
    getItem(REFRESH_KEY),
  ]);

  // Half a pair is no pair: without both, a refresh attempt would fail anyway.
  if (!access || !refresh) {
    return null;
  }
  return { access, refresh };
}

export async function clearTokens(): Promise<void> {
  await Promise.all([removeItem(ACCESS_KEY), removeItem(REFRESH_KEY)]);
}
