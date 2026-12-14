import { useCallback, useEffect, useRef, useState } from "react";

import {
  LOCATION_START,
  acquireFix,
  locationFailureNotice,
  locationStateAfter,
  platformFixRequest,
  type FixOutcome,
  type LocationFailure,
  type LocationState,
  type LocationStatus,
} from "./location";
import type { LatLng } from "./map";

/**
 * The caller's position, as a hook, for the map screens.
 *
 * `currentPosition()` answers "where should the Guild measure from?" and falls
 * back to campus so the list always renders. That fallback is wrong for a map: a
 * route drawn from campus to a quest 2 km away would be a route the user never
 * asked for and could mistake for their own. So this hook reports `null` instead,
 * and the screens say "waiting for your location" rather than inventing one.
 *
 * The first fix is attempted on mount. A refusal is not fatal: the maps still
 * render the quests, the failure is reported as a state (never swallowed), and
 * `locate()` is what the recenter button calls when the user wants to try again.
 *
 * Two things this hook guarantees, because the map is the thing that broke
 * without them:
 *
 * - `locate()` always re-attempts, even after a failure. A permission the user
 *   has since granted in the browser's own UI is picked up on the next tap.
 * - A slow earlier attempt can never overwrite a newer one, so the camera
 *   follows the fix the user actually asked for.
 */
export interface CurrentLocation {
  location: LatLng | null;
  /** `locating` while an attempt is in flight, `ready` on a fix, else why not. */
  status: LocationStatus;
  /** The reason for `status`, or `null` while locating / ready. */
  failure: LocationFailure | null;
  /** One sentence for the status pill, `null` once the user dismissed it. */
  notice: string | null;
  locating: boolean;
  /**
   * Ask for a fix. Resolves with the point when one arrives, `null` when the
   * permission was refused or the device could not answer — so a caller that
   * needs to place a pin can do it without reading state that has not updated
   * yet.
   */
  locate: () => Promise<LatLng | null>;
  /** Hide the status pill until the next attempt. */
  dismissNotice: () => void;
}

export function useCurrentLocation(): CurrentLocation {
  const [state, setState] = useState<LocationState>(LOCATION_START);
  const [dismissed, setDismissed] = useState(false);

  // A screen can unmount while the OS is still deciding; writing state after
  // that is a warning at best and a leak at worst.
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  // Monotonic attempt id: a fix that arrives after a newer attempt started is
  // stale, and must not move the camera back.
  const attempt = useRef(0);

  // The one place a result becomes state. Called from a promise callback, never
  // synchronously in an effect body — a synchronous `setState` there is a
  // cascading render, and the mount attempt starts from `locating` already.
  const applyOutcome = useCallback((outcome: FixOutcome, id: number) => {
    if (!mounted.current || id !== attempt.current) {
      return;
    }
    setState((current) => locationStateAfter(current, outcome));
  }, []);

  // The first attempt, on mount. `status` starts as `locating`, so nothing has
  // to be written before the OS answers.
  useEffect(() => {
    const id = attempt.current + 1;
    attempt.current = id;
    void acquireFix(platformFixRequest()).then((outcome) =>
      applyOutcome(outcome, id),
    );
  }, [applyOutcome]);

  // A retry is a user action, so it may announce itself: the spinner comes back
  // and a dismissed notice returns with the new reason. It always re-asks — a
  // permission the user has since changed in the browser's own UI is picked up
  // here, which is what the recenter button promises.
  const locate = useCallback(async (): Promise<LatLng | null> => {
    setState((current) => ({ ...current, status: "locating" }));
    setDismissed(false);

    const id = attempt.current + 1;
    attempt.current = id;

    let outcome: FixOutcome;
    try {
      outcome = await acquireFix(platformFixRequest());
    } catch (error) {
      // `acquireFix` reports its own failures; this only catches a defect in
      // the wiring, which must still surface as a state rather than a crash.
      if (__DEV__) {
        console.warn("[location] fix acquisition threw:", error);
      }
      outcome = { status: "unavailable" };
    }

    applyOutcome(outcome, id);
    return outcome.status === "ready" ? outcome.point : null;
  }, [applyOutcome]);

  const dismissNotice = useCallback(() => setDismissed(true), []);

  const { status, location } = state;
  const failure = status === "ready" || status === "locating" ? null : status;

  return {
    location,
    status,
    failure,
    notice:
      failure && !dismissed
        ? locationFailureNotice(failure, location !== null)
        : null,
    locating: status === "locating",
    locate,
    dismissNotice,
  };
}
