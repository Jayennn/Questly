import type { Quest, QuestLocation } from "@/lib/types";

/**
 * Geospatial, privacy and routing helpers for the in-app maps.
 *
 * Everything here is pure: no React, no native module, no network at import
 * time. That is deliberate — the map components differ per platform (native
 * maps on a device, OpenStreetMap raster tiles on web) but the *decisions* they
 * make must not, so the rules live in one tested module and both
 * implementations render from it.
 *
 * The privacy rule is the important one. The server decides whether a viewer
 * sees the exact point or a fuzzy area, and this module only *reads* that
 * decision from the payload — it never recomputes it from `my_role`, because a
 * client that guessed would be a client that could leak a coordinate the
 * server withheld.
 */

export interface LatLng {
  latitude: number;
  longitude: number;
}

export interface MapRegion extends LatLng {
  latitudeDelta: number;
  longitudeDelta: number;
}

/**
 * Campus reference — the same point the seed data and the API tests use.
 *
 * Used when there is no GPS fix and no pins: a map with no centre is a blank
 * screen, and a blank screen looks like a broken app rather than a missing
 * permission.
 */
export const FALLBACK_CENTER: LatLng = {
  latitude: -7.771234,
  longitude: 110.37789,
};

/** Tile size every raster map service uses, in CSS pixels. */
export const TILE_SIZE = 256;

/**
 * The smallest span a region may have, in degrees.
 *
 * A single point produces a zero-size box, and a zero-size box is a map zoomed
 * to infinity — or, on some renderers, a crash. Roughly 900 m across.
 */
const MIN_DELTA = 0.008;

/** Default span when nothing is known: about 2.2 km, the Guild's radius. */
const DEFAULT_DELTA = 0.02;

/**
 * Whether a pair of numbers can be drawn on a map.
 *
 * Rejects the three ways a coordinate arrives broken: `NaN` from a failed
 * `Number()` parse, a value outside the legal range, and `(0, 0)` — which is
 * the null island, what a geolocation API returns when it has no fix and what
 * an uninitialised form field holds. Drawing any of them puts a pin in the
 * Atlantic.
 */
export function isValidCoordinate(
  latitude: unknown,
  longitude: unknown,
): boolean {
  if (typeof latitude !== "number" || typeof longitude !== "number") {
    return false;
  }
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
    return false;
  }
  if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
    return false;
  }
  // Null island. No quest is published there and no phone reports it as a fix.
  return !(latitude === 0 && longitude === 0);
}

/** A parsed point, or `null` when the pair is not drawable. */
export function toLatLng(latitude: unknown, longitude: unknown): LatLng | null {
  const lat = typeof latitude === "string" ? Number(latitude) : latitude;
  const lng = typeof longitude === "string" ? Number(longitude) : longitude;
  if (!isValidCoordinate(lat, lng)) {
    return null;
  }
  return { latitude: lat as number, longitude: lng as number };
}

/**
 * The map target for one quest, as the server authorized it.
 *
 * `precise` yields the exact destination — the pin and the route. `fuzzy`
 * yields the published centre and the stated uncertainty, which is all an
 * unaccepted viewer is entitled to. Returns `null` when the payload carries no
 * drawable point, so the caller renders nothing rather than a pin at `0,0`.
 */
export type QuestMapTarget =
  | { mode: "exact"; point: LatLng; label: string | null }
  | { mode: "area"; center: LatLng; radiusM: number; label: string | null };

export function questMapTarget(
  quest: Pick<Quest, "location"> | QuestLocation,
): QuestMapTarget | null {
  const location = "location" in quest ? quest.location : quest;

  if (location.precision === "precise") {
    const point = toLatLng(location.point.latitude, location.point.longitude);
    return point === null
      ? null
      : { mode: "exact", point, label: location.label };
  }

  const center = toLatLng(location.center.latitude, location.center.longitude);
  if (center === null) {
    return null;
  }
  return {
    mode: "area",
    center,
    radiusM: location.radius_m,
    label: location.label,
  };
}

/** Whether this viewer is entitled to the exact point. */
export function canSeeExactLocation(myRole: Quest["my_role"]): boolean {
  return myRole === "quest_giver" || myRole === "accepted_adventurer";
}

/**
 * A region that frames every point, with room around the edges.
 *
 * `padding` is a multiplier on the tighter axis, not a number of pixels: the
 * caller does not know the viewport here, and a region expressed in degrees is
 * what every renderer wants.
 */
export function computeMapRegion(
  points: LatLng[],
  userLocation: LatLng | null = null,
  fallbackCenter: LatLng = FALLBACK_CENTER,
  padding = 1.6,
): MapRegion {
  const all = [...points, ...(userLocation ? [userLocation] : [])].filter(
    (point) => isValidCoordinate(point.latitude, point.longitude),
  );

  if (all.length === 0) {
    const center = isValidCoordinate(
      fallbackCenter.latitude,
      fallbackCenter.longitude,
    )
      ? fallbackCenter
      : FALLBACK_CENTER;
    return {
      ...center,
      latitudeDelta: DEFAULT_DELTA,
      longitudeDelta: DEFAULT_DELTA,
    };
  }

  const latitudes = all.map((point) => point.latitude);
  const longitudes = all.map((point) => point.longitude);
  const minLat = Math.min(...latitudes);
  const maxLat = Math.max(...latitudes);
  const minLng = Math.min(...longitudes);
  const maxLng = Math.max(...longitudes);

  const latitudeDelta = Math.max((maxLat - minLat) * padding, MIN_DELTA);
  const longitudeDelta = Math.max((maxLng - minLng) * padding, MIN_DELTA);

  return {
    latitude: (minLat + maxLat) / 2,
    longitude: (minLng + maxLng) / 2,
    latitudeDelta,
    longitudeDelta,
  };
}

/**
 * How the camera decides to move.
 *
 * The bug this exists to prevent: the camera was driven by `region` alone, so a
 * recenter that resolved to the *same* coordinates produced an identical region,
 * the renderer's camera effect saw no change, and the button did nothing. The
 * mirror-image bug is a region recomputed because a quest arrived or a marker
 * was selected, which yanked the map out from under a user who had panned.
 *
 * So two inputs, not one:
 *
 * - `token` — bumped by the parent on an explicit "Locate me", which always
 *   moves the camera even when the target region is unchanged.
 * - `panned` — set when the user drags or zooms. While set, an automatic region
 *   change is ignored; a new token clears it, because the user just asked to be
 *   followed again.
 */
export interface CameraGate {
  /** The last explicit recenter the camera obeyed. */
  token: number;
  /** The user moved the camera themselves. */
  panned: boolean;
  /** The region key the camera last applied, or `null` before the first move. */
  key: string | null;
}

export const CAMERA_START: CameraGate = { token: 0, panned: false, key: null };

/** The user dragged or zoomed: stop following automatic region changes. */
export function cameraAfterPan(gate: CameraGate): CameraGate {
  return gate.panned ? gate : { ...gate, panned: true };
}

/**
 * A stable key for a region, to five decimals (about a metre). Two renders that
 * compute the same camera must not move it.
 */
export function cameraKey(region: MapRegion): string {
  return `${region.latitude.toFixed(5)}:${region.longitude.toFixed(5)}:${region.latitudeDelta.toFixed(5)}:${region.longitudeDelta.toFixed(5)}`;
}

/**
 * Whether the camera may move now, and the gate to carry into the next render.
 *
 * Pure so both platform renderers make the identical decision — the one thing
 * the split is not allowed to change.
 */
export function cameraGate(
  gate: CameraGate,
  token: number,
  key: string,
): { apply: boolean; next: CameraGate } {
  const tokenChanged = token !== gate.token;
  if (tokenChanged) {
    return { apply: true, next: { token, panned: false, key } };
  }
  if (gate.panned || key === gate.key) {
    return { apply: false, next: gate };
  }
  return { apply: true, next: { ...gate, key } };
}

/**
 * What the pin picker should hold.
 *
 * Three inputs, in priority order: the user's own point (a tap or a drag) always
 * wins; otherwise their fix is adopted as the pin; otherwise there is no pin.
 * `auto` says which of the two produced the point, so the picker knows an
 * adopted fix may still be replaced by the user but never the reverse.
 *
 * The adoption rule is what makes the publish form usable on a phone: the fix
 * arrives after the map mounts, and a picker that stayed empty (or sat on campus)
 * until the user found themselves on the map was the bug this replaced.
 */
export interface PickerPlacement {
  point: LatLng | null;
  /** `true` when the point is the user's fix, adopted rather than chosen. */
  auto: boolean;
}

export function pickerPlacement(
  value: LatLng | null,
  userLocation: LatLng | null,
  touched: boolean,
): PickerPlacement {
  if (value && isValidCoordinate(value.latitude, value.longitude)) {
    return { point: value, auto: false };
  }
  if (
    !touched &&
    userLocation &&
    isValidCoordinate(userLocation.latitude, userLocation.longitude)
  ) {
    return { point: userLocation, auto: true };
  }
  return { point: null, auto: false };
}

/**
 * Where an in-app route starts.
 *
 * The caller's fix, or nothing. Never campus: a route drawn from a fallback
 * centre to a quest two kilometres away is a route the user never asked for and
 * could mistake for their own, and the screen already says "waiting for your
 * location" rather than pretending.
 */
export function routeOrigin(userLocation: LatLng | null): LatLng | null {
  if (
    userLocation &&
    isValidCoordinate(userLocation.latitude, userLocation.longitude)
  ) {
    return userLocation;
  }
  return null;
}

/** Great-circle distance in metres. */
export function haversineMeters(a: LatLng, b: LatLng): number {
  const earthRadiusM = 6371008.8;
  const toRad = (value: number) => (value * Math.PI) / 180;

  const phi1 = toRad(a.latitude);
  const phi2 = toRad(b.latitude);
  const deltaPhi = toRad(b.latitude - a.latitude);
  const deltaLambda = toRad(b.longitude - a.longitude);

  const h =
    Math.sin(deltaPhi / 2) ** 2 +
    Math.cos(phi1) * Math.cos(phi2) * Math.sin(deltaLambda / 2) ** 2;
  return 2 * earthRadiusM * Math.asin(Math.sqrt(h));
}

/** Web Mercator: latitude/longitude to pixel coordinates at a zoom level. */
export function projectToWorld(
  latitude: number,
  longitude: number,
  zoom: number,
): { x: number; y: number } {
  const scale = TILE_SIZE * 2 ** zoom;
  const sinLat = Math.sin((latitude * Math.PI) / 180);
  // Clamped because Mercator diverges at the poles, and a pin at ±90 would
  // produce an infinite pixel offset rather than an off-screen one.
  const clamped = Math.max(Math.min(sinLat, 0.9999), -0.9999);
  return {
    x: ((longitude + 180) / 360) * scale,
    y:
      (0.5 -
        Math.log((1 + clamped) / (1 - clamped)) / (4 * Math.PI)) *
      scale,
  };
}

/** The inverse of `projectToWorld`. */
export function unprojectFromWorld(
  x: number,
  y: number,
  zoom: number,
): LatLng {
  const scale = TILE_SIZE * 2 ** zoom;
  const longitude = (x / scale) * 360 - 180;
  const n = Math.PI - (2 * Math.PI * y) / scale;
  const latitude = (180 / Math.PI) * Math.atan(Math.sinh(n));
  return { latitude, longitude };
}

/**
 * The integer zoom at which `region` fits inside `width` x `height`.
 *
 * Integer because raster tiles only exist at integer zooms; a fractional zoom
 * would need the tiles scaled, which is what a real map library does and what
 * this web renderer deliberately does not.
 */
export function fitZoomForRegion(
  region: MapRegion,
  width: number,
  height: number,
): number {
  if (width <= 0 || height <= 0) {
    return 14;
  }
  const latitudeDelta = Math.max(region.latitudeDelta, MIN_DELTA / 10);
  const longitudeDelta = Math.max(region.longitudeDelta, MIN_DELTA / 10);

  // Longitude is linear in pixels; latitude is not, so the vertical span is
  // measured by projecting both edges instead of dividing by 360.
  const top = projectToWorld(
    region.latitude + latitudeDelta / 2,
    region.longitude,
    0,
  );
  const bottom = projectToWorld(
    region.latitude - latitudeDelta / 2,
    region.longitude,
    0,
  );
  const worldHeightPerZoom = Math.abs(bottom.y - top.y) || 1e-9;
  const worldWidthPerZoom = (longitudeDelta / 360) * TILE_SIZE;

  const zoomForHeight = Math.log2(height / worldHeightPerZoom);
  const zoomForWidth = Math.log2(width / worldWidthPerZoom);
  const zoom = Math.min(zoomForHeight, zoomForWidth);

  if (!Number.isFinite(zoom)) {
    return 14;
  }
  return Math.max(2, Math.min(18, Math.floor(zoom)));
}

/** One route between two points, ready to draw. */
export interface RouteGeometry {
  coordinates: LatLng[];
  distanceMeters: number;
  durationSeconds: number;
  /** `osrm` when the router answered, `straight` when it did not. */
  source: "osrm" | "straight";
}

/** The straight-line fallback: two points, Haversine distance. */
export function straightLineRoute(from: LatLng, to: LatLng): RouteGeometry {
  const distanceMeters = haversineMeters(from, to);
  return {
    coordinates: [from, to],
    distanceMeters,
    // 5 m/s is a conservative urban average; the number is only ever shown as
    // an estimate next to the word "straight line", never as a promise.
    durationSeconds: distanceMeters / 5,
    source: "straight",
  };
}

/**
 * The OSRM public router. Free, no key, and explicitly meant for light use —
 * which is what a demo needs and what a production deployment would replace
 * with a keyed provider.
 */
export const OSRM_BASE = "https://router.project-osrm.org/route/v1/driving";

export function buildRouteUrl(
  from: LatLng,
  to: LatLng,
  base: string = OSRM_BASE,
): string {
  // OSRM takes `lon,lat` in that order — the reverse of every other API here.
  const path = `${from.longitude},${from.latitude};${to.longitude},${to.latitude}`;
  return `${base}/${path}?overview=full&geometries=geojson`;
}

/**
 * Parse an OSRM response into a drawable route, or `null` if it is unusable.
 *
 * GeoJSON coordinates are `[longitude, latitude]`. Reading them as
 * `[latitude, longitude]` is the classic bug and puts the route in the ocean,
 * so the flip is done here, once, with a test.
 */
export function parseOsrmRoute(payload: unknown): RouteGeometry | null {
  if (payload === null || typeof payload !== "object") {
    return null;
  }
  const body = payload as {
    code?: unknown;
    routes?: {
      distance?: unknown;
      duration?: unknown;
      geometry?: { coordinates?: unknown };
    }[];
  };
  if (body.code !== "Ok" || !Array.isArray(body.routes) || body.routes.length === 0) {
    return null;
  }

  const route = body.routes[0];
  const raw = route?.geometry?.coordinates;
  if (!Array.isArray(raw) || raw.length < 2) {
    return null;
  }

  const coordinates: LatLng[] = [];
  for (const pair of raw) {
    if (!Array.isArray(pair) || pair.length < 2) {
      return null;
    }
    const point = toLatLng(pair[1], pair[0]);
    if (point === null) {
      return null;
    }
    coordinates.push(point);
  }

  const distance = Number(route?.distance);
  const duration = Number(route?.duration);
  if (!Number.isFinite(distance) || !Number.isFinite(duration)) {
    return null;
  }

  return {
    coordinates,
    distanceMeters: distance,
    durationSeconds: duration,
    source: "osrm",
  };
}

/**
 * Ask the router for a route, falling back to a straight line.
 *
 * The fallback is not a degradation to be hidden — it is the honest answer when
 * the router is unreachable, and the caller labels it as such. A map that shows
 * nothing because a third party is down is worse than a map that shows a
 * dashed line and says "straight line".
 */
export async function fetchRoute(
  from: LatLng,
  to: LatLng,
  options: { timeoutMs?: number; signal?: AbortSignal } = {},
): Promise<RouteGeometry> {
  if (
    !isValidCoordinate(from.latitude, from.longitude) ||
    !isValidCoordinate(to.latitude, to.longitude)
  ) {
    return straightLineRoute(from, to);
  }

  const timeoutMs = options.timeoutMs ?? 6000;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  // An outer cancellation (the screen closing) must also stop the request.
  const onOuterAbort = () => controller.abort();
  options.signal?.addEventListener("abort", onOuterAbort);

  try {
    const response = await fetch(buildRouteUrl(from, to), {
      signal: controller.signal,
    });
    if (!response.ok) {
      return straightLineRoute(from, to);
    }
    const parsed = parseOsrmRoute(await response.json());
    return parsed ?? straightLineRoute(from, to);
  } catch {
    return straightLineRoute(from, to);
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", onOuterAbort);
  }
}

/**
 * A universal maps link, for the one thing the in-app map cannot do: spoken
 * turn-by-turn navigation.
 *
 * `google.com/maps/dir/?api=1` is the documented no-key URL form and opens the
 * installed maps app on both platforms, so there is no per-platform branch and
 * no API key to configure.
 */
export function buildExternalMapsUrl(
  latitude: number,
  longitude: number,
  label?: string,
): string {
  const params = new URLSearchParams({
    api: "1",
    destination: `${latitude},${longitude}`,
    travelmode: "driving",
  });
  if (label) {
    params.set("destination_name", label);
  }
  return `https://www.google.com/maps/dir/?${params.toString()}`;
}

/** `1.2 km` / `850 m` — a distance a person reads, not a raw metre count. */
export function formatDistance(meters: number): string {
  if (!Number.isFinite(meters) || meters < 0) {
    return "—";
  }
  if (meters < 1000) {
    return `${Math.round(meters)} m`;
  }
  return `${(meters / 1000).toFixed(1)} km`;
}

/** `12 min` / `1 j 5 m` — rounded up, because "0 min" is never true. */
export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "—";
  }
  const minutes = Math.max(1, Math.round(seconds / 60));
  if (minutes < 60) {
    return `${minutes} min`;
  }
  const hours = Math.floor(minutes / 60);
  return `${hours} j ${minutes % 60} m`;
}

/** Distance below which two quest pins visually stack and should be grouped. */
export const CO_LOCATED_THRESHOLD_METERS = 15;
/** Screen-space radius (px) for dynamic zoom-based marker clustering. */
export const CLUSTER_PIXEL_RADIUS = 48;
/** Maximum map zoom level where clusters expand into a swipeable picker. */
export const CLUSTER_MAX_ZOOM = 18;
/** Distance below which two points are treated as identical (cannot separate by zooming). */
export const CLUSTER_IDENTICAL_METERS = 10;

export interface QuestMapEntry {
  quest: Quest;
  target: QuestMapTarget;
}

export interface QuestCluster {
  /** Anchor quest id (used as the marker id). */
  id: string;
  point: LatLng;
  approximate: boolean;
  radiusM: number | null;
  items: QuestMapEntry[];
}

/**
 * Derive an approximate Web Mercator zoom level (`1..CLUSTER_MAX_ZOOM`) from a
 * visible `MapRegion`'s longitude span.
 */
export function zoomFromRegion(region: MapRegion): number {
  const span = Math.max(region.longitudeDelta, 0.0001);
  const raw = Math.log2(360 / span);
  return Math.max(1, Math.min(CLUSTER_MAX_ZOOM, raw));
}

/**
 * Dynamic zoom-based marker clustering: groups quests whose projected screen
 * distance at `zoom` is within `pixelRadius` (default 48 px) into one cluster
 * without altering any quest's stored coordinates.
 */
export function clusterQuestsForZoom(
  entries: QuestMapEntry[],
  zoom: number,
  pixelRadius: number = CLUSTER_PIXEL_RADIUS,
): QuestCluster[] {
  const clampedZoom = Math.max(1, Math.min(CLUSTER_MAX_ZOOM, zoom));
  const groups: {
    id: string;
    anchorPx: { x: number; y: number };
    sumLat: number;
    sumLng: number;
    approximate: boolean;
    radiusM: number | null;
    items: QuestMapEntry[];
  }[] = [];

  for (const entry of entries) {
    const point =
      entry.target.mode === "exact" ? entry.target.point : entry.target.center;
    const px = projectToWorld(point.latitude, point.longitude, clampedZoom);
    const approximate = entry.target.mode === "area";
    const radiusM = entry.target.mode === "area" ? entry.target.radiusM : null;

    const match = groups.find(
      (g) => Math.hypot(g.anchorPx.x - px.x, g.anchorPx.y - px.y) <= pixelRadius,
    );

    if (match) {
      match.items.push(entry);
      match.sumLat += point.latitude;
      match.sumLng += point.longitude;
      if (approximate && match.radiusM === null) {
        match.radiusM = radiusM;
      }
      if (!approximate) {
        match.approximate = false;
      }
    } else {
      groups.push({
        id: entry.quest.id,
        anchorPx: px,
        sumLat: point.latitude,
        sumLng: point.longitude,
        approximate,
        radiusM,
        items: [entry],
      });
    }
  }

  return groups.map((g) => ({
    id: g.id,
    point: {
      latitude: g.sumLat / g.items.length,
      longitude: g.sumLng / g.items.length,
    },
    approximate: g.approximate,
    radiusM: g.radiusM,
    items: g.items,
  }));
}

/** Whether a cluster contains at least two quests at distinct coordinates (`>= 10 m`). */
export function clusterHasDistinctLocations(
  cluster: QuestCluster,
  thresholdMeters: number = CLUSTER_IDENTICAL_METERS,
): boolean {
  if (cluster.items.length < 2) {
    return false;
  }
  const first = cluster.items[0].target;
  const anchor = first.mode === "exact" ? first.point : first.center;
  return cluster.items.slice(1).some((entry) => {
    const pt =
      entry.target.mode === "exact" ? entry.target.point : entry.target.center;
    return haversineMeters(anchor, pt) >= thresholdMeters;
  });
}

/**
 * Whether tapping a cluster should zoom in to split it (`true`) or open the
 * swipeable preview carousel (`false` — single quest, max zoom, or identical spot).
 */
export function shouldZoomIntoCluster(
  cluster: QuestCluster,
  currentZoom: number,
): boolean {
  return (
    cluster.items.length > 1 &&
    currentZoom < CLUSTER_MAX_ZOOM - 0.25 &&
    clusterHasDistinctLocations(cluster)
  );
}

/** Target camera region when tapping a multi-point cluster to zoom in. */
export function clusterZoomRegion(
  cluster: QuestCluster,
  currentZoom: number,
): MapRegion {
  const points = cluster.items.map((item) =>
    item.target.mode === "exact" ? item.target.point : item.target.center,
  );
  const fitted = computeMapRegion(points, null);
  // Guarantee at least +2 zoom steps in so tapping always visibly expands.
  const targetSpan = 360 / Math.pow(2, Math.min(CLUSTER_MAX_ZOOM, currentZoom + 2));
  const lngDelta = Math.min(fitted.longitudeDelta, targetSpan);
  const latDelta = Math.min(fitted.latitudeDelta, targetSpan);
  return {
    latitude: fitted.latitude,
    longitude: fitted.longitude,
    latitudeDelta: Math.max(latDelta, 0.0008),
    longitudeDelta: Math.max(lngDelta, 0.0008),
  };
}

/**
 * Group quests whose map pin sits at identical or nearly identical coordinates
 * (`< thresholdMeters`) so stacked pins render as one numbered cluster marker
 * without altering any quest's stored coordinates.
 */
export function groupCoLocatedQuests(
  entries: QuestMapEntry[],
  thresholdMeters: number = CO_LOCATED_THRESHOLD_METERS,
): QuestCluster[] {
  const clusters: QuestCluster[] = [];

  for (const entry of entries) {
    const point =
      entry.target.mode === "exact" ? entry.target.point : entry.target.center;
    const approximate = entry.target.mode === "area";
    const radiusM = entry.target.mode === "area" ? entry.target.radiusM : null;

    const match = clusters.find(
      (cluster) => haversineMeters(cluster.point, point) < thresholdMeters,
    );

    if (match) {
      match.items.push(entry);
      if (approximate && match.radiusM === null) {
        match.radiusM = radiusM;
      }
      if (!approximate) {
        match.approximate = false;
      }
    } else {
      clusters.push({
        id: entry.quest.id,
        point,
        approximate,
        radiusM,
        items: [entry],
      });
    }
  }

  return clusters;
}
