import * as Location from "expo-location";

/**
 * The caller's position, for the Guild radius.
 *
 * The backend measures 2 km from the coordinates in the query string, so a
 * quest list without a position is not a smaller list — it is a 400. That makes
 * the fallback below load-bearing rather than cosmetic: on a web build, in a
 * browser that refuses geolocation, or on a simulator with no fix, the Guild
 * still has to render something.
 */

/** Campus reference used by the seed data and the API tests. */
export const CAMPUS_POSITION = { latitude: -7.771234, longitude: 110.37789 };

export interface Position {
  latitude: number;
  longitude: number;
  /** How the position was obtained, so the screen can say when it is a guess. */
  source: "device" | "fallback";
}

export async function currentPosition(): Promise<Position> {
  try {
    const permission = await Location.requestForegroundPermissionsAsync();
    if (permission.status !== Location.PermissionStatus.GRANTED) {
      return { ...CAMPUS_POSITION, source: "fallback" };
    }

    const fix = await Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Balanced,
    });

    return {
      latitude: fix.coords.latitude,
      longitude: fix.coords.longitude,
      source: "device",
    };
  } catch {
    // No location provider, a refused permission, or a timeout: the Guild still
    // needs a centre, and saying "near campus" is honest about which one.
    return { ...CAMPUS_POSITION, source: "fallback" };
  }
}
