import * as Location from "expo-location";
import { Platform } from "react-native";

import { isValidCoordinate } from "./map";

/**
 * The caller's position, and the vocabulary for when there is none.
 *
 * `currentPosition()` answers "where should the Guild measure from?" and falls
 * back to campus so the list always renders. That fallback is load-bearing
 * rather than cosmetic: the backend measures 2 km from the coordinates in the
 * query string, so a quest list without a position is not a smaller list — it
 * is a 400. On a web build, in a browser that refuses geolocation, or on a
 * simulator with no fix, the Guild still has to render something.
 *
 * The map screens use `useCurrentLocation` instead, which never substitutes a
 * guess. Both go through the same failure vocabulary below so a screen can say
 * *why* there is no fix instead of showing a generic apology.
 */

/** Campus reference used by the seed data and the API tests. */
export const CAMPUS_POSITION = { latitude: -7.771234, longitude: 110.37789 };

/** How long a foreground fix may take before it is treated as timed out. */
export const FIX_TIMEOUT_MS = 10_000;

/** How old a cached fix may be and still be preferred over no centre at all. */
export const LAST_KNOWN_MAX_AGE_MS = 60_000;

/** The `name` on the error `withTimeout` rejects with, so it maps to `timeout`. */
export const LOCATION_TIMEOUT_NAME = "LocationTimeoutError";

/**
 * Why a foreground fix did not arrive.
 *
 * The four cases are not interchangeable: a refused permission is the user's
 * decision and needs a different sentence (and a different retry) from a device
 * with location services switched off, a slow GPS, or a web build served over
 * plain HTTP where the browser blocks geolocation outright.
 */
export type LocationFailure =
  | "denied"
  | "unavailable"
  | "insecure_context"
  | "timeout";

/**
 * The hook's whole state machine. `locating` is an attempt in flight; `ready`
 * means `location` holds a real fix; everything else is a failure the screen
 * should explain without blocking the map.
 */
export type LocationStatus = "locating" | "ready" | LocationFailure;

export interface Position {
  latitude: number;
  longitude: number;
  /** How the position was obtained, so the screen can say when it is a guess. */
  source: "device" | "fallback";
}

/** A drawable point; `null` means the pair was not usable. */
export interface FixPoint {
  latitude: number;
  longitude: number;
}

/**
 * The platform operations one fix attempt needs, as an interface.
 *
 * Declared here rather than in the hook so the decision logic below is a pure
 * function of them: the tests drive every branch — refused, timed out, cached,
 * insecure origin — without mocking `expo-location` or a browser.
 */
export interface FixRequest {
  /** `true` only when the browser says the page is not a secure context. */
  insecureContext: boolean;
  /** `false` when the platform has no geolocation provider at all. */
  hasProvider: boolean;
  requestPermission: () => Promise<"granted" | "denied" | "undetermined">;
  /** A cached fix, or `null`. May throw on platforms without one. */
  lastKnown?: () => Promise<FixPoint | null>;
  current: () => Promise<FixPoint>;
  timeoutMs?: number;
}

/** The result of one attempt: a point, or the reason there is none. */
export type FixOutcome =
  | { status: "ready"; point: FixPoint }
  | { status: LocationFailure };

/** What the hook holds: the last good fix, and what happened on the last try. */
export interface LocationState {
  status: LocationStatus;
  location: FixPoint | null;
}

export const LOCATION_START: LocationState = {
  status: "locating",
  location: null,
};

/**
 * The transition table, as a pure function.
 *
 * A failed *retry* keeps the fix that already arrived — losing a good position
 * because a second attempt timed out would blank the marker and re-centre the
 * map on the fallback for no reason. A first failure leaves `location` null,
 * which is what the map screens read as "no fix".
 */
export function locationStateAfter(
  state: LocationState,
  outcome: FixOutcome,
): LocationState {
  return outcome.status === "ready"
    ? { status: "ready", location: outcome.point }
    : { status: outcome.status, location: state.location };
}

/** Reject with a `timeout` once `ms` elapses, without cancelling the source. */
export function withTimeout<T>(promise: Promise<T>, ms: number): Promise<T> {
  const { promise: guarded, resolve, reject } = Promise.withResolvers<T>();

  const timer = setTimeout(() => {
    const error = new Error(`No location fix within ${ms} ms.`);
    error.name = LOCATION_TIMEOUT_NAME;
    reject(error);
  }, ms);

  promise.then(
    (value) => {
      clearTimeout(timer);
      resolve(value);
    },
    (error: unknown) => {
      clearTimeout(timer);
      reject(error);
    },
  );

  return guarded;
}

/**
 * Map whatever the platform threw onto the four states.
 *
 * The numeric branch is **web only**: `expo-location` re-throws the browser's
 * `GeolocationPositionError`, whose codes are 1 denied, 2 unavailable, 3
 * timeout. On a device it throws `CodedException` subclasses with string codes
 * (`E_LOCATION_UNAVAILABLE`, `E_LOCATION_UNAUTHORIZED`), which deliberately fall
 * through to "unavailable" — a native refusal is already caught by the
 * permission check above, and a native hang by `withTimeout`, so there is no
 * numeric code to read there.
 */
export function locationFailureFromError(error: unknown): LocationFailure {
  if (error instanceof Error && error.name === LOCATION_TIMEOUT_NAME) {
    return "timeout";
  }
  if (error && typeof error === "object" && "code" in error) {
    const code = error.code;
    if (code === 1) {
      return "denied";
    }
    if (code === 3) {
      return "timeout";
    }
  }
  return "unavailable";
}

const FAILURE_NOTICES: Record<LocationFailure, string> = {
  denied: "Location permission is off. Showing the default area.",
  unavailable:
    "Location is unavailable on this device. Showing the default area.",
  insecure_context:
    "Location needs a secure (HTTPS) connection. Showing the default area.",
  timeout: "Location took too long. Showing the default area.",
};

/**
 * One sentence per failure, shown in the map's status pill.
 *
 * `keepingFix` is not decoration: a failed *retry* keeps the fix that already
 * arrived (`locationStateAfter`), so "showing the default area" would be a lie
 * about the map the user is looking at — it is showing their last position.
 */
export function locationFailureNotice(
  failure: LocationFailure,
  keepingFix = false,
): string {
  if (keepingFix) {
    return failure === "timeout"
      ? "Location took too long. Showing your last known position."
      : "Could not refresh your location. Showing your last known position.";
  }
  return FAILURE_NOTICES[failure];
}

/**
 * One attempt at a foreground fix.
 *
 * Order matters, and it is the whole fix for "the map never followed me":
 *
 * 1. **Insecure origin / no provider** is checked first, because a browser on a
 *    plain-HTTP LAN address does not fail geolocation — it never offers it, and
 *    "unavailable" would send the user to their OS settings for a page problem.
 * 2. **Permission** is requested, and a refusal is reported as `denied` rather
 *    than thrown into a catch-all.
 * 3. **A cached fix** is used when it is fresh: instant, and good enough to
 *    centre a map, so the camera lands on the user instead of the fallback.
 * 4. **A live fix** is bounded by `timeoutMs`, so the hook cannot sit in
 *    `locating` forever on a device with no satellites.
 */
export async function acquireFix(request: FixRequest): Promise<FixOutcome> {
  if (request.insecureContext) {
    return { status: "insecure_context" };
  }
  if (!request.hasProvider) {
    return { status: "unavailable" };
  }

  try {
    // Bounded, and not only for tidiness: on web, expo-location's
    // `requestForegroundPermissionsAsync` *is* a `getCurrentPosition` call with
    // no options, so a user who ignores the browser prompt leaves it pending
    // forever. Without this wrapper the hook never leaves `locating` and the
    // recenter button stays disabled — the exact "map never follows me"
    // symptom, with no error to show for it.
    const permission = await withTimeout(
      request.requestPermission(),
      request.timeoutMs ?? FIX_TIMEOUT_MS,
    );
    if (permission === "denied") {
      return { status: "denied" };
    }
  } catch (error) {
    // A prompt that timed out is a timeout, not an unavailable device: there is
    // nothing left to ask, and the user needs to be told which one it was.
    if (error instanceof Error && error.name === LOCATION_TIMEOUT_NAME) {
      return { status: "timeout" };
    }
    // A browser without `navigator.permissions` (older Safari) throws here even
    // though geolocation itself works. Fall through and let the provider answer:
    // it rejects with a real `GeolocationPositionError` if the user says no.
    if (__DEV__) {
      console.warn("[location] permission request failed, asking the provider:", error);
    }
  }

  if (request.lastKnown) {
    try {
      const known = await request.lastKnown();
      if (known && isValidCoordinate(known.latitude, known.longitude)) {
        return { status: "ready", point: known };
      }
    } catch (error) {
      if (__DEV__) {
        console.warn("[location] cached position unavailable:", error);
      }
    }
  }

  try {
    const point = await withTimeout(
      request.current(),
      request.timeoutMs ?? FIX_TIMEOUT_MS,
    );
    if (!isValidCoordinate(point.latitude, point.longitude)) {
      return { status: "unavailable" };
    }
    return { status: "ready", point };
  } catch (error) {
    if (__DEV__) {
      console.warn("[location] current position failed:", error);
    }
    return { status: locationFailureFromError(error) };
  }
}

/** The real platform, as a `FixRequest`. Web is detected from the bundle. */
export function platformFixRequest(): FixRequest {
  const isWeb = Platform.OS === "web";
  return {
    insecureContext: isWeb && !isSecureContextAvailable(),
    hasProvider:
      !isWeb || (typeof navigator !== "undefined" && "geolocation" in navigator),
    requestPermission: async () => {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (permission.status === Location.PermissionStatus.GRANTED) {
        return "granted";
      }
      if (permission.status === Location.PermissionStatus.DENIED) {
        return "denied";
      }
      return "undetermined";
    },
    lastKnown: async () => {
      const fix = await Location.getLastKnownPositionAsync({
        maxAge: LAST_KNOWN_MAX_AGE_MS,
      });
      return fix
        ? { latitude: fix.coords.latitude, longitude: fix.coords.longitude }
        : null;
    },
    current: async () => {
      const fix = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Balanced,
      });
      return { latitude: fix.coords.latitude, longitude: fix.coords.longitude };
    },
    timeoutMs: FIX_TIMEOUT_MS,
  };
}

/**
 * `isSecureContext` is false only on a non-secure origin; `undefined` means the
 * runtime does not report it, which is not a reason to refuse a fix.
 */
function isSecureContextAvailable(): boolean {
  const scope: unknown = globalThis;
  if (scope && typeof scope === "object" && "isSecureContext" in scope) {
    return scope.isSecureContext !== false;
  }
  return true;
}

export async function currentPosition(): Promise<Position> {
  try {
    const outcome = await acquireFix({
      ...platformFixRequest(),
      // The Guild's centre may come from a cached fix; that is a real device
      // position, not a guess, so it is reported as `device`.
      timeoutMs: FIX_TIMEOUT_MS,
    });

    return outcome.status === "ready"
      ? { ...outcome.point, source: "device" }
      : { ...CAMPUS_POSITION, source: "fallback" };
  } catch (error) {
    // The Guild still needs a centre, and saying "near campus" is honest about
    // which one. The reason is logged so a developer does not have to guess.
    if (__DEV__) {
      console.warn("[location] currentPosition fell back to campus:", error);
    }
    return { ...CAMPUS_POSITION, source: "fallback" };
  }
}
