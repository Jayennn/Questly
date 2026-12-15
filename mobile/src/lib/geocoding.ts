import { isValidCoordinate, type LatLng } from "./map";

/**
 * Location autocomplete backed by OpenStreetMap Nominatim.
 *
 * Free and requires no API key, matching the OSM tile stack used by `QuestMap`.
 * Callers debounce input (~450ms) and abort superseded requests so we stay well
 * within Nominatim's 1 req/s fair-use policy.
 */

const NOMINATIM_URL = "https://nominatim.openstreetmap.org/search";
const NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse";

export interface LocationSuggestion {
  id: string;
  /** Short primary name (e.g. building, street, or landmark). */
  title: string;
  /** Remaining address context (district, city, province). */
  subtitle: string;
  point: LatLng;
}

interface NominatimRawItem {
  place_id?: string | number;
  display_name?: string;
  name?: string;
  lat?: string | number;
  lon?: string | number;
}

export function parseNominatimResults(raw: unknown): LocationSuggestion[] {
  if (!Array.isArray(raw)) {
    return [];
  }

  const results: LocationSuggestion[] = [];
  for (const entry of raw) {
    if (!entry || typeof entry !== "object") {
      continue;
    }
    const item = entry as NominatimRawItem;
    const latitude = Number(item.lat);
    const longitude = Number(item.lon);
    if (!isValidCoordinate(latitude, longitude)) {
      continue;
    }

    const displayName =
      typeof item.display_name === "string" ? item.display_name.trim() : "";
    const parts = displayName
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    const explicitName =
      typeof item.name === "string" ? item.name.trim() : "";
    const title = explicitName || parts[0] || `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
    const subtitleParts =
      parts[0] && parts[0].toLowerCase() === title.toLowerCase()
        ? parts.slice(1)
        : parts;
    const subtitle = subtitleParts.slice(0, 3).join(", ");

    results.push({
      id: String(item.place_id ?? `${latitude}:${longitude}`),
      title,
      subtitle,
      point: {
        latitude: Number(latitude.toFixed(6)),
        longitude: Number(longitude.toFixed(6)),
      },
    });
  }
  return results;
}

export async function searchLocations(
  query: string,
  signal?: AbortSignal,
): Promise<LocationSuggestion[]> {
  const trimmed = query.trim();
  if (trimmed.length < 3) {
    return [];
  }

  const params = new URLSearchParams({
    q: trimmed,
    format: "json",
    limit: "5",
    addressdetails: "1",
    countrycodes: "id",
  });

  const response = await fetch(`${NOMINATIM_URL}?${params.toString()}`, {
    signal,
    headers: {
      Accept: "application/json",
      "Accept-Language": "id,en",
      "User-Agent": "QuestlyMobile/1.0",
    },
  });

  if (!response.ok) {
    throw new Error(`Location search failed with HTTP ${response.status}`);
  }

  const data: unknown = await response.json();
  return parseNominatimResults(data);
}

interface NominatimReverseAddress {
  road?: string;
  pedestrian?: string;
  neighbourhood?: string;
  suburb?: string;
  village?: string;
  city_district?: string;
  town?: string;
  city?: string;
  county?: string;
}

interface NominatimReverseRaw {
  name?: string;
  display_name?: string;
  address?: NominatimReverseAddress;
}

/**
 * Turn a Nominatim reverse-geocode payload into a concise, human-readable
 * Indonesian area label (e.g. "Jl. Soekarno Hatta, Balikpapan"). Returns `null`
 * when nothing meaningful is present so callers can show a clean fallback.
 */
export function parseNominatimReverseResult(raw: unknown): string | null {
  if (!raw || typeof raw !== "object") {
    return null;
  }
  const item = raw as NominatimReverseRaw;
  const addr = item.address;

  if (addr && typeof addr === "object") {
    const primary =
      item.name?.trim() ||
      addr.road?.trim() ||
      addr.pedestrian?.trim() ||
      addr.neighbourhood?.trim() ||
      addr.suburb?.trim() ||
      addr.village?.trim();
    const secondary =
      addr.city_district?.trim() ||
      addr.town?.trim() ||
      addr.city?.trim() ||
      addr.county?.trim();

    if (primary && secondary && primary.toLowerCase() !== secondary.toLowerCase()) {
      return `${primary}, ${secondary}`;
    }
    if (primary) {
      return primary;
    }
    if (secondary) {
      return secondary;
    }
  }

  if (typeof item.display_name === "string" && item.display_name.trim()) {
    const parts = item.display_name
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (parts.length > 0) {
      return parts.slice(0, 2).join(", ");
    }
  }

  return null;
}

/**
 * Resolve a coordinate pair to a human-readable street/area name.
 * Never throws: returns `null` when offline or rate-limited so the UI falls
 * back gracefully without showing raw coordinates.
 */
export async function reverseGeocode(
  point: LatLng,
  signal?: AbortSignal,
): Promise<string | null> {
  if (!isValidCoordinate(point.latitude, point.longitude)) {
    return null;
  }

  const params = new URLSearchParams({
    lat: String(point.latitude),
    lon: String(point.longitude),
    format: "json",
    addressdetails: "1",
    zoom: "17",
  });

  try {
    const response = await fetch(`${NOMINATIM_REVERSE_URL}?${params.toString()}`, {
      signal,
      headers: {
        Accept: "application/json",
        "Accept-Language": "id,en",
        "User-Agent": "QuestlyMobile/1.0",
      },
    });
    if (!response.ok) {
      return null;
    }
    const data: unknown = await response.json();
    return parseNominatimReverseResult(data);
  } catch {
    return null;
  }
}
