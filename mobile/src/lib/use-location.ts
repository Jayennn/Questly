import * as Location from "expo-location";
import { useCallback, useEffect, useRef, useState } from "react";

import { type LatLng } from "./map";

/**
 * The caller's position, as a hook, for the map screens.
 *
 * `location.ts` answers "where should the Guild measure from?" and falls back to
 * campus so the list always renders. That fallback is wrong for a map: a route
 * drawn from campus to a quest 2 km away would be a route the user never asked
 * for and could mistake for their own. So this hook reports `null` instead, and
 * the screens say "waiting for your location" rather than inventing one.
 *
 * The first fix is attempted on mount, but a refusal is not an error: the maps
 * still render the quests, and `locate()` is what the recenter button calls when
 * the user wants to try again.
 */
export interface CurrentLocation {
  location: LatLng | null;
  locating: boolean;
  /** Set when a fix was attempted and did not arrive. Cleared on success. */
  notice: string | null;
  /**
   * Ask for a fix. Resolves with the point when one arrives, `null` when the
   * permission was refused or the device could not answer — so a caller that
   * needs to place a pin can do it without reading state that has not updated
   * yet.
   */
  locate: () => Promise<LatLng | null>;
}

type Fix = { point: LatLng } | { notice: string };

/**
 * One attempt at a foreground fix.
 *
 * A module function rather than a closure so the mount effect can start it
 * without touching state first: a synchronous `setState` in an effect body is a
 * cascading render, and this hook only needs to write state once the OS answers.
 */
async function requestFix(): Promise<Fix> {
  try {
    const permission = await Location.requestForegroundPermissionsAsync();
    if (permission.status !== Location.PermissionStatus.GRANTED) {
      return { notice: "Location permission denied. Showing the quest pins only." };
    }

    const fix = await Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Balanced,
    });
    return {
      point: {
        latitude: fix.coords.latitude,
        longitude: fix.coords.longitude,
      },
    };
  } catch {
    return { notice: "Could not get a location fix. Try again in a moment." };
  }
}

export function useCurrentLocation(): CurrentLocation {
  const [location, setLocation] = useState<LatLng | null>(null);
  const [locating, setLocating] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  // A screen can unmount while the OS is still deciding; writing state after
  // that is a warning at best and a leak at worst.
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const locate = useCallback(async (): Promise<LatLng | null> => {
    if (mounted.current) {
      setLocating(true);
    }
    const fix = await requestFix();

    if (!mounted.current) {
      return "point" in fix ? fix.point : null;
    }

    setLocating(false);
    if ("point" in fix) {
      setLocation(fix.point);
      setNotice(null);
      return fix.point;
    }
    setNotice(fix.notice);
    return null;
  }, []);

  // The first attempt, on mount. `locating` starts true, so the effect only has
  // to resolve the promise — no state is written before the OS answers.
  useEffect(() => {
    let cancelled = false;
    void requestFix().then((fix) => {
      if (cancelled) {
        return;
      }
      setLocating(false);
      if ("point" in fix) {
        setLocation(fix.point);
      } else {
        setNotice(fix.notice);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return { location, locating, notice, locate };
}
