import { afterEach, describe, expect, it, jest } from "@jest/globals";

import {
  CAMERA_START,
  CLUSTER_MAX_ZOOM,
  FALLBACK_CENTER,
  buildExternalMapsUrl,
  buildRouteUrl,
  cameraAfterPan,
  cameraGate,
  cameraKey,
  canSeeExactLocation,
  clusterQuestsForZoom,
  clusterZoomRegion,
  computeMapRegion,
  fetchRoute,
  fitZoomForRegion,
  formatDistance,
  formatDuration,
  groupCoLocatedQuests,
  haversineMeters,
  isValidCoordinate,
  parseOsrmRoute,
  pickerPlacement,
  projectToWorld,
  questMapTarget,
  routeOrigin,
  shouldZoomIntoCluster,
  straightLineRoute,
  unprojectFromWorld,
  zoomFromRegion,
} from "@/lib/map";
import type { QuestLocation } from "@/lib/types";

/**
 * The map helpers, as pure functions.
 *
 * Nothing here renders. The components are thin over these — the pin placement,
 * the privacy decision, the route geometry and the external link are all decided
 * by functions tested in this file, which is why the two platform renderers can
 * differ without the behaviour differing.
 */

const CAMPUS = { latitude: -7.771234, longitude: 110.37789 };

describe("isValidCoordinate", () => {
  it("accepts an ordinary point", () => {
    expect(isValidCoordinate(CAMPUS.latitude, CAMPUS.longitude)).toBe(true);
  });

  it("rejects NaN, which is what a failed parse produces", () => {
    expect(isValidCoordinate(Number.NaN, 110.37)).toBe(false);
    expect(isValidCoordinate(-7.77, Number("not a number"))).toBe(false);
  });

  it("rejects values outside the legal range", () => {
    expect(isValidCoordinate(91, 110)).toBe(false);
    expect(isValidCoordinate(-91, 110)).toBe(false);
    expect(isValidCoordinate(0, 181)).toBe(false);
    expect(isValidCoordinate(0, -181)).toBe(false);
  });

  it("rejects null island", () => {
    // The classic "no fix yet" value. A pin there is in the Atlantic.
    expect(isValidCoordinate(0, 0)).toBe(false);
    // But a real point on the equator or the prime meridian is fine.
    expect(isValidCoordinate(0, 110.37)).toBe(true);
    expect(isValidCoordinate(-7.77, 0)).toBe(true);
  });

  it("rejects non-numbers", () => {
    expect(isValidCoordinate("−7.7", 110)).toBe(false);
    expect(isValidCoordinate(null, 110)).toBe(false);
    expect(isValidCoordinate(undefined, undefined)).toBe(false);
  });
});

describe("questMapTarget", () => {
  const precise: QuestLocation = {
    precision: "precise",
    point: { latitude: "-7.771234", longitude: "110.377890" },
    label: null,
  };
  const fuzzy: QuestLocation = {
    precision: "fuzzy",
    center: { latitude: "-7.771", longitude: "110.378" },
    radius_m: 150,
    label: null,
  };

  it("returns the exact point for a precise payload", () => {
    expect(questMapTarget(precise)).toEqual({
      mode: "exact",
      point: { latitude: -7.771234, longitude: 110.37789 },
      label: null,
    });
  });

  it("returns the centre and radius for a fuzzy payload", () => {
    expect(questMapTarget(fuzzy)).toEqual({
      mode: "area",
      center: { latitude: -7.771, longitude: 110.378 },
      radiusM: 150,
      label: null,
    });
  });

  it("reads the decision from the payload, never from my_role", () => {
    // A fuzzy payload stays fuzzy even for a role that would normally see the
    // door. The server is the authority; the client only renders what it got.
    const quest = {
      location: fuzzy,
      my_role: "quest_giver" as const,
    };
    expect(questMapTarget(quest)?.mode).toBe("area");
  });

  it("accepts a quest object as well as a bare location", () => {
    expect(questMapTarget({ location: precise })?.mode).toBe("exact");
  });

  it("returns null rather than a pin at null island", () => {
    expect(
      questMapTarget({
        precision: "precise",
        point: { latitude: "0", longitude: "0" },
        label: null,
      }),
    ).toBeNull();
  });
});

describe("canSeeExactLocation", () => {
  it("is true only for the two people on the quest", () => {
    expect(canSeeExactLocation("quest_giver")).toBe(true);
    expect(canSeeExactLocation("accepted_adventurer")).toBe(true);
    expect(canSeeExactLocation("applicant")).toBe(false);
    expect(canSeeExactLocation("viewer")).toBe(false);
  });
});

describe("computeMapRegion", () => {
  it("frames every point with padding", () => {
    const region = computeMapRegion([
      { latitude: -7.78, longitude: 110.37 },
      { latitude: -7.76, longitude: 110.39 },
    ]);

    expect(region.latitude).toBeCloseTo(-7.77, 6);
    expect(region.longitude).toBeCloseTo(110.38, 6);
    // 0.02 degrees of span, padded by 1.6.
    expect(region.latitudeDelta).toBeCloseTo(0.032, 6);
    expect(region.longitudeDelta).toBeCloseTo(0.032, 6);
  });

  it("includes the user's own position", () => {
    const region = computeMapRegion(
      [{ latitude: -7.78, longitude: 110.37 }],
      { latitude: -7.7, longitude: 110.4 },
    );

    expect(region.latitudeDelta).toBeGreaterThan(0.07);
    expect(region.latitude).toBeCloseTo((-7.78 + -7.7) / 2, 6);
  });

  it("never collapses to a zero-size box for a single point", () => {
    const region = computeMapRegion([CAMPUS]);
    expect(region.latitudeDelta).toBeGreaterThan(0);
    expect(region.longitudeDelta).toBeGreaterThan(0);
    expect(region.latitude).toBeCloseTo(CAMPUS.latitude, 6);
  });

  it("falls back to campus when there is nothing to frame", () => {
    const region = computeMapRegion([], null);
    expect(region.latitude).toBeCloseTo(FALLBACK_CENTER.latitude, 6);
    expect(region.longitude).toBeCloseTo(FALLBACK_CENTER.longitude, 6);
    expect(region.latitudeDelta).toBeGreaterThan(0);
  });

  it("ignores invalid points instead of framing null island", () => {
    const region = computeMapRegion([
      { latitude: 0, longitude: 0 },
      CAMPUS,
    ]);
    expect(region.latitude).toBeCloseTo(CAMPUS.latitude, 6);
    expect(region.latitudeDelta).toBeLessThan(0.05);
  });

  it("uses a usable fallback when the supplied centre is invalid", () => {
    const region = computeMapRegion([], null, { latitude: 0, longitude: 0 });
    expect(region.latitude).toBeCloseTo(FALLBACK_CENTER.latitude, 6);
  });
});

describe("haversineMeters", () => {
  it("measures a known distance", () => {
    // One degree of latitude is about 111.2 km anywhere.
    const meters = haversineMeters(
      { latitude: -7, longitude: 110 },
      { latitude: -8, longitude: 110 },
    );
    expect(meters).toBeGreaterThan(111_000);
    expect(meters).toBeLessThan(111_400);
  });

  it("is zero for the same point", () => {
    expect(haversineMeters(CAMPUS, CAMPUS)).toBeCloseTo(0, 6);
  });
});

describe("projectToWorld / unprojectFromWorld", () => {
  it("round-trips a coordinate", () => {
    const projected = projectToWorld(CAMPUS.latitude, CAMPUS.longitude, 14);
    const restored = unprojectFromWorld(projected.x, projected.y, 14);

    expect(restored.latitude).toBeCloseTo(CAMPUS.latitude, 5);
    expect(restored.longitude).toBeCloseTo(CAMPUS.longitude, 5);
  });

  it("puts the null meridian at the middle of the world", () => {
    const projected = projectToWorld(0, 0, 0);
    expect(projected.x).toBeCloseTo(128, 6);
  });
});

describe("fitZoomForRegion", () => {
  it("picks a closer zoom for a tighter region", () => {
    const wide = fitZoomForRegion(
      { ...CAMPUS, latitudeDelta: 0.5, longitudeDelta: 0.5 },
      800,
      600,
    );
    const tight = fitZoomForRegion(
      { ...CAMPUS, latitudeDelta: 0.01, longitudeDelta: 0.01 },
      800,
      600,
    );

    expect(tight).toBeGreaterThan(wide);
  });

  it("stays inside the tile range", () => {
    const zoom = fitZoomForRegion(
      { ...CAMPUS, latitudeDelta: 0.0001, longitudeDelta: 0.0001 },
      800,
      600,
    );
    expect(zoom).toBeLessThanOrEqual(18);
    expect(zoom).toBeGreaterThanOrEqual(2);
  });

  it("falls back to a sane zoom for a zero viewport", () => {
    expect(
      fitZoomForRegion({ ...CAMPUS, latitudeDelta: 0.01, longitudeDelta: 0.01 }, 0, 0),
    ).toBe(14);
  });
});

describe("buildRouteUrl", () => {
  it("orders coordinates as longitude,latitude", () => {
    // OSRM takes `lon,lat`, the reverse of every other API in this app.
    const url = buildRouteUrl(CAMPUS, { latitude: -7.8, longitude: 110.4 });
    expect(url).toContain("/110.37789,-7.771234;110.4,-7.8?");
    expect(url).toContain("overview=full");
    expect(url).toContain("geometries=geojson");
  });

  it("uses the public OSRM host by default", () => {
    expect(buildRouteUrl(CAMPUS, CAMPUS)).toMatch(
      /^https:\/\/router\.project-osrm\.org\/route\/v1\/driving\//,
    );
  });
});

describe("parseOsrmRoute", () => {
  const payload = {
    code: "Ok",
    routes: [
      {
        distance: 1234.5,
        duration: 321.0,
        geometry: {
          // GeoJSON is [longitude, latitude].
          coordinates: [
            [110.37789, -7.771234],
            [110.38, -7.775],
            [110.39, -7.78],
          ],
        },
      },
    ],
  };

  it("flips GeoJSON pairs into latitude/longitude", () => {
    const route = parseOsrmRoute(payload);
    expect(route).not.toBeNull();
    expect(route?.coordinates[0]).toEqual({
      latitude: -7.771234,
      longitude: 110.37789,
    });
    expect(route?.distanceMeters).toBeCloseTo(1234.5, 3);
    expect(route?.durationSeconds).toBeCloseTo(321, 3);
    expect(route?.source).toBe("osrm");
  });

  it("returns null for a refusal", () => {
    expect(parseOsrmRoute({ code: "NoRoute", routes: [] })).toBeNull();
  });

  it("returns null for a route with no geometry", () => {
    expect(parseOsrmRoute({ code: "Ok", routes: [{ distance: 1, duration: 1 }] })).toBeNull();
    expect(
      parseOsrmRoute({
        code: "Ok",
        routes: [{ distance: 1, duration: 1, geometry: { coordinates: [[1, 2]] } }],
      }),
    ).toBeNull();
  });

  it("returns null for a non-object", () => {
    expect(parseOsrmRoute(null)).toBeNull();
    expect(parseOsrmRoute("Ok")).toBeNull();
  });

  it("returns null when a coordinate is not drawable", () => {
    expect(
      parseOsrmRoute({
        code: "Ok",
        routes: [
          {
            distance: 1,
            duration: 1,
            geometry: {
              coordinates: [
                [110.37, -7.77],
                [0, 0],
              ],
            },
          },
        ],
      }),
    ).toBeNull();
  });
});

describe("straightLineRoute", () => {
  it("draws two points and measures the gap", () => {
    const to = { latitude: -7.8, longitude: 110.4 };
    const route = straightLineRoute(CAMPUS, to);

    expect(route.coordinates).toEqual([CAMPUS, to]);
    expect(route.source).toBe("straight");
    expect(route.distanceMeters).toBeCloseTo(haversineMeters(CAMPUS, to), 6);
    expect(route.durationSeconds).toBeGreaterThan(0);
  });
});

describe("fetchRoute", () => {
  const originalFetch = globalThis.fetch;
  const mockFetch = (impl: (...args: never[]) => Promise<unknown>) =>
    jest.fn(impl) as unknown as typeof fetch;

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("returns the parsed route when the router answers", async () => {
    globalThis.fetch = mockFetch(async () => ({
      ok: true,
      json: async () => ({
        code: "Ok",
        routes: [
          {
            distance: 900,
            duration: 120,
            geometry: {
              coordinates: [
                [110.37789, -7.771234],
                [110.38, -7.775],
              ],
            },
          },
        ],
      }),
    }));

    const route = await fetchRoute(CAMPUS, { latitude: -7.775, longitude: 110.38 });
    expect(route.source).toBe("osrm");
    expect(route.coordinates).toHaveLength(2);
  });

  it("falls back to a straight line when the request fails", async () => {
    globalThis.fetch = mockFetch(async () => {
      throw new Error("offline");
    });

    const route = await fetchRoute(CAMPUS, { latitude: -7.775, longitude: 110.38 });
    expect(route.source).toBe("straight");
    expect(route.coordinates).toHaveLength(2);
    expect(route.distanceMeters).toBeGreaterThan(0);
  });

  it("falls back when the router answers with an error status", async () => {
    globalThis.fetch = mockFetch(async () => ({
      ok: false,
      json: async () => ({}),
    }));

    const route = await fetchRoute(CAMPUS, { latitude: -7.775, longitude: 110.38 });
    expect(route.source).toBe("straight");
  });

  it("does not call the network for an invalid point", async () => {
    const fetchMock = jest.fn();
    globalThis.fetch = fetchMock as unknown as typeof fetch;

    const route = await fetchRoute(CAMPUS, { latitude: 0, longitude: 0 });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(route.source).toBe("straight");
  });
});

describe("buildExternalMapsUrl", () => {
  it("builds a keyless universal directions link", () => {
    const url = buildExternalMapsUrl(-7.771234, 110.37789, "Antar dokumen");
    expect(url).toMatch(/^https:\/\/www\.google\.com\/maps\/dir\/\?/);
    expect(url).toContain("destination=-7.771234%2C110.37789");
    expect(url).toContain("travelmode=driving");
    expect(url).toContain("destination_name=Antar+dokumen");
  });

  it("omits the label when there is none", () => {
    expect(buildExternalMapsUrl(-7.77, 110.37)).not.toContain("destination_name");
  });
});

describe("formatDistance / formatDuration", () => {
  it("switches units at a kilometre", () => {
    expect(formatDistance(850)).toBe("850 m");
    expect(formatDistance(1200)).toBe("1.2 km");
    expect(formatDistance(12345)).toBe("12.3 km");
  });

  it("never says zero minutes", () => {
    expect(formatDuration(5)).toBe("1 min");
    expect(formatDuration(600)).toBe("10 min");
    expect(formatDuration(3900)).toBe("1 j 5 m");
  });

  it("reports nonsense as a dash", () => {
    expect(formatDistance(Number.NaN)).toBe("—");
    expect(formatDuration(-1)).toBe("—");
  });
});

describe("cameraGate", () => {
  const region = { latitude: -3.3194, longitude: 114.5908, latitudeDelta: 0.02, longitudeDelta: 0.02 };
  const key = cameraKey(region);

  it("applies the first camera it is given", () => {
    const decision = cameraGate(CAMERA_START, 0, key);
    expect(decision.apply).toBe(true);
    expect(decision.next.key).toBe(key);
  });

  it("does not re-apply an identical camera on a re-render", () => {
    const first = cameraGate(CAMERA_START, 0, key);
    expect(cameraGate(first.next, 0, key).apply).toBe(false);
  });

  it("moves the camera when the region changes on its own", () => {
    const first = cameraGate(CAMERA_START, 0, key);
    const moved = { ...region, latitude: -3.35 };
    expect(cameraGate(first.next, 0, cameraKey(moved)).apply).toBe(true);
  });

  it("holds the camera after the user pans", () => {
    const first = cameraGate(CAMERA_START, 0, key);
    const panned = cameraAfterPan(first.next);

    // A quest arriving recomputes the region; the camera must not move.
    const moved = { ...region, latitude: -3.35 };
    expect(cameraGate(panned, 0, cameraKey(moved)).apply).toBe(false);
  });

  it("moves the camera on an explicit recenter even when the region is identical", () => {
    // The regression: after a pan, "Locate me" resolves to the same fix the map
    // already had, so the region is unchanged — only the bumped token moves it.
    const first = cameraGate(CAMERA_START, 0, key);
    const panned = cameraAfterPan(first.next);

    const decision = cameraGate(panned, 1, key);

    expect(decision.apply).toBe(true);
    expect(decision.next.panned).toBe(false);
    expect(decision.next.token).toBe(1);
  });

  it("follows automatic region changes again after a recenter", () => {
    const first = cameraGate(CAMERA_START, 0, key);
    const panned = cameraAfterPan(first.next);
    const applied = cameraGate(panned, 1, key).next;

    const moved = { ...region, latitude: -3.35 };
    expect(cameraGate(applied, 1, cameraKey(moved)).apply).toBe(true);
  });

  it("keys a region to about a metre, so sub-metre jitter does not move it", () => {
    const jittered = { ...region, latitude: region.latitude + 0.0000001 };
    expect(cameraKey(jittered)).toBe(key);
  });
});

describe("pickerPlacement", () => {
  const chosen = { latitude: -3.3, longitude: 114.6 };
  const fix = { latitude: -3.3194, longitude: 114.5908 };

  it("adopts the fix as the pin while the user has not chosen one", () => {
    expect(pickerPlacement(null, fix, false)).toEqual({ point: fix, auto: true });
  });

  it("keeps a point the user chose, even with a fix available", () => {
    expect(pickerPlacement(chosen, fix, true)).toEqual({ point: chosen, auto: false });
  });

  it("does not adopt a fix after the user has taken the pin", () => {
    expect(pickerPlacement(null, fix, true)).toEqual({ point: null, auto: false });
  });

  it("has no pin while the fix is unknown", () => {
    expect(pickerPlacement(null, null, false)).toEqual({ point: null, auto: false });
  });

  it("ignores a null-island fix", () => {
    expect(pickerPlacement(null, { latitude: 0, longitude: 0 }, false)).toEqual({
      point: null,
      auto: false,
    });
  });
});

describe("routeOrigin", () => {
  it("uses the caller's fix", () => {
    const fix = { latitude: -3.3194, longitude: 114.5908 };
    expect(routeOrigin(fix)).toEqual(fix);
  });

  it("never substitutes a fallback for a missing fix", () => {
    // A route drawn from campus is a journey the user never asked for.
    expect(routeOrigin(null)).toBeNull();
    expect(routeOrigin({ latitude: 0, longitude: 0 })).toBeNull();
  });
});

describe("groupCoLocatedQuests", () => {
  const makeEntry = (id: string, lat: string, lng: string) => {
    const quest = {
      id,
      title: `Quest ${id}`,
      description: "",
      category: "deliver_or_collect" as const,
      payment_amount: 50000,
      currency: "IDR",
      minimum_level: 1,
      status: "open" as const,
      location: {
        precision: "fuzzy" as const,
        center: { latitude: lat, longitude: lng },
        radius_m: 150,
        label: null,
      },
      quest_giver: {
        id: "g1",
        username: "giver",
        level: 1,
        trust_score: "90.00",
      },
      application_count: null,
      start_by: "2026-12-16T05:00:00Z",
      expires_at: "2026-12-17T05:00:00Z",
      created_at: "2026-12-16T01:00:00Z",
      my_application: null,
      my_role: "viewer" as const,
    };
    const target = questMapTarget(quest)!;
    return { quest, target };
  };

  it("groups 3 quests at identical coordinates into one cluster without mutating coordinates", () => {
    const entries = [
      makeEntry("q1", "-1.143500", "116.869800"),
      makeEntry("q2", "-1.143500", "116.869800"),
      makeEntry("q3", "-1.143500", "116.869800"),
    ];

    const clusters = groupCoLocatedQuests(entries);
    expect(clusters).toHaveLength(1);
    expect(clusters[0].items.map((item) => item.quest.id)).toEqual([
      "q1",
      "q2",
      "q3",
    ]);
    // Original quest coordinates stay untouched.
    expect(clusters[0].items[1].quest.location).toEqual(
      entries[1].quest.location,
    );
  });

  it("groups quests within 15m and keeps quests further apart in separate clusters", () => {
    const entries = [
      makeEntry("a", "-1.143500", "116.869800"),
      // ~5.5 meters north
      makeEntry("b", "-1.143450", "116.869800"),
      // ~111 meters north
      makeEntry("c", "-1.142500", "116.869800"),
    ];

    const clusters = groupCoLocatedQuests(entries);
    expect(clusters).toHaveLength(2);
    expect(clusters[0].items.map((item) => item.quest.id)).toEqual(["a", "b"]);
    expect(clusters[1].items.map((item) => item.quest.id)).toEqual(["c"]);
  });
});

describe("dynamic zoom-based marker clustering", () => {
  const makeEntry = (id: string, lat: string, lng: string) => {
    const quest = {
      id,
      title: `Quest ${id}`,
      description: "",
      category: "deliver_or_collect" as const,
      payment_amount: 50000,
      currency: "IDR",
      minimum_level: 1,
      status: "open" as const,
      location: {
        precision: "fuzzy" as const,
        center: { latitude: lat, longitude: lng },
        radius_m: 150,
        label: null,
      },
      quest_giver: {
        id: "g1",
        username: "giver",
        level: 1,
        trust_score: "90.00",
      },
      application_count: null,
      start_by: "2026-12-16T05:00:00Z",
      expires_at: "2026-12-17T05:00:00Z",
      created_at: "2026-12-16T01:00:00Z",
      my_application: null,
      my_role: "viewer" as const,
    };
    const target = questMapTarget(quest)!;
    return { quest, target };
  };

  it("merges nearby quests at low zoom (pinch out) and splits them at high zoom (pinch in)", () => {
    // ~220 meters apart
    const entries = [
      makeEntry("q1", "-1.143500", "116.869800"),
      makeEntry("q2", "-1.141500", "116.869800"),
    ];

    // Pinch out (low zoom = 12): within 48px, should merge into 1 cluster.
    const zoomedOut = clusterQuestsForZoom(entries, 12);
    expect(zoomedOut).toHaveLength(1);
    expect(zoomedOut[0].items.map((item) => item.quest.id)).toEqual([
      "q1",
      "q2",
    ]);
    expect(shouldZoomIntoCluster(zoomedOut[0], 12)).toBe(true);

    // Tapping that cluster computes a tighter zoom region covering both pins.
    const nextRegion = clusterZoomRegion(zoomedOut[0], 12);
    expect(zoomFromRegion(nextRegion)).toBeGreaterThan(12);

    // Pinch in (high zoom = 17): separated beyond 48px, should split into 2 pins.
    const zoomedIn = clusterQuestsForZoom(entries, 17);
    expect(zoomedIn).toHaveLength(2);
    expect(zoomedIn.map((c) => c.items[0].quest.id)).toEqual(["q1", "q2"]);
    expect(shouldZoomIntoCluster(zoomedIn[0], 17)).toBe(false);
  });

  it("keeps identical-coordinate quests grouped at max zoom and returns all quests on select", () => {
    const entries = [
      makeEntry("same-1", "-1.143500", "116.869800"),
      makeEntry("same-2", "-1.143500", "116.869800"),
      makeEntry("same-3", "-1.143500", "116.869800"),
    ];

    const atMaxZoom = clusterQuestsForZoom(entries, CLUSTER_MAX_ZOOM);
    expect(atMaxZoom).toHaveLength(1);
    expect(atMaxZoom[0].items.map((item) => item.quest.id)).toEqual([
      "same-1",
      "same-2",
      "same-3",
    ]);
    // Because all points are identical (< 10m), tapping opens the preview carousel instead of zooming.
    expect(shouldZoomIntoCluster(atMaxZoom[0], CLUSTER_MAX_ZOOM)).toBe(false);
    expect(shouldZoomIntoCluster(atMaxZoom[0], 13)).toBe(false);
  });
});
