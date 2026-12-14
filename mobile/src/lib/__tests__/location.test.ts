import { afterEach, describe, expect, it, jest } from "@jest/globals";

import {
  CAMPUS_POSITION,
  FIX_TIMEOUT_MS,
  LOCATION_START,
  LOCATION_TIMEOUT_NAME,
  acquireFix,
  currentPosition,
  locationFailureFromError,
  locationFailureNotice,
  locationStateAfter,
  withTimeout,
  type FixRequest,
} from "@/lib/location";

/**
 * Location acquisition, as pure functions.
 *
 * `acquireFix` is the whole decision — insecure origin, permission, cached fix,
 * live fix with a timeout — and `locationStateAfter` is the transition table the
 * hook applies. Both are tested here without a renderer or a browser, which is
 * why a refusal can be asserted by its *reason* rather than by a spinner.
 */

const FIX = { latitude: -3.3194, longitude: 114.5908 };

/** A request that answers with `FIX` and records what was called. */
function workingRequest(overrides: Partial<FixRequest> = {}): FixRequest {
  return {
    insecureContext: false,
    hasProvider: true,
    requestPermission: async () => "granted",
    lastKnown: async () => null,
    current: async () => FIX,
    timeoutMs: 50,
    ...overrides,
  };
}

function positionError(code: number): Error {
  const error = new Error(`geolocation error ${code}`);
  Object.assign(error, { code });
  return error;
}

describe("acquireFix", () => {
  it("reports a real fix as ready", async () => {
    await expect(acquireFix(workingRequest())).resolves.toEqual({
      status: "ready",
      point: FIX,
    });
  });

  it("prefers a cached fix and does not wait for a live one", async () => {
    const current = jest.fn(async () => FIX);
    const cached = { latitude: -6.2, longitude: 106.8 };

    const outcome = await acquireFix(
      workingRequest({ lastKnown: async () => cached, current }),
    );

    expect(outcome).toEqual({ status: "ready", point: cached });
    expect(current).not.toHaveBeenCalled();
  });

  it("falls through to a live fix when the cached one is null or unusable", async () => {
    const nullCache = await acquireFix(workingRequest({ lastKnown: async () => null }));
    expect(nullCache).toEqual({ status: "ready", point: FIX });

    // Null island is what a provider returns when it has no fix; adopting it
    // would put the map in the Atlantic.
    const island = await acquireFix(
      workingRequest({ lastKnown: async () => ({ latitude: 0, longitude: 0 }) }),
    );
    expect(island).toEqual({ status: "ready", point: FIX });
  });

  it("reports a refused permission as denied without asking for a position", async () => {
    const current = jest.fn(async () => FIX);
    const outcome = await acquireFix(
      workingRequest({ requestPermission: async () => "denied", current }),
    );

    expect(outcome).toEqual({ status: "denied" });
    expect(current).not.toHaveBeenCalled();
  });

  it("times out when the permission prompt is never answered", async () => {
    // On web the permission request *is* a `getCurrentPosition` with no
    // options. A user who ignores the prompt used to leave the hook in
    // `locating` forever, with the recenter button disabled and no error shown.
    jest.useFakeTimers();
    const pending = acquireFix(
      workingRequest({
        timeoutMs: 200,
        requestPermission: () => new Promise<never>(() => {}),
      }),
    );

    await jest.advanceTimersByTimeAsync(250);

    await expect(pending).resolves.toEqual({ status: "timeout" });
    jest.useRealTimers();
  });

  it("asks the provider when the permission API itself throws", async () => {
    // Older Safari has geolocation but no `navigator.permissions.query`.
    const outcome = await acquireFix(
      workingRequest({
        requestPermission: async () => {
          throw new Error("navigator.permissions is not available");
        },
      }),
    );

    expect(outcome).toEqual({ status: "ready", point: FIX });
  });

  it("reports an insecure origin before touching the provider", async () => {
    const current = jest.fn(async () => FIX);
    const permission = jest.fn(async () => "granted" as const);

    const outcome = await acquireFix(
      workingRequest({
        insecureContext: true,
        requestPermission: permission,
        current,
      }),
    );

    expect(outcome).toEqual({ status: "insecure_context" });
    expect(permission).not.toHaveBeenCalled();
    expect(current).not.toHaveBeenCalled();
  });

  it("reports a missing provider as unavailable", async () => {
    const outcome = await acquireFix(workingRequest({ hasProvider: false }));
    expect(outcome).toEqual({ status: "unavailable" });
  });

  it("maps the W3C position-error codes", async () => {
    const at = async (code: number) =>
      acquireFix(
        workingRequest({
          current: async () => {
            throw positionError(code);
          },
        }),
      );

    expect(await at(1)).toEqual({ status: "denied" });
    expect(await at(2)).toEqual({ status: "unavailable" });
    expect(await at(3)).toEqual({ status: "timeout" });
  });

  it("times out instead of waiting on a provider that never answers", async () => {
    jest.useFakeTimers();
    const pending = acquireFix(
      workingRequest({
        timeoutMs: 200,
        current: () => new Promise<never>(() => {}),
      }),
    );

    await jest.advanceTimersByTimeAsync(250);

    await expect(pending).resolves.toEqual({ status: "timeout" });
    jest.useRealTimers();
  });

  it("rejects a fix that is not drawable", async () => {
    const outcome = await acquireFix(
      workingRequest({ current: async () => ({ latitude: 0, longitude: 0 }) }),
    );
    expect(outcome).toEqual({ status: "unavailable" });
  });
});

describe("locationStateAfter", () => {
  it("moves from locating to ready and keeps the fix", () => {
    expect(locationStateAfter(LOCATION_START, { status: "ready", point: FIX })).toEqual({
      status: "ready",
      location: FIX,
    });
  });

  it("records every failure as a status, with no fix on a first attempt", () => {
    for (const status of ["denied", "timeout", "unavailable", "insecure_context"] as const) {
      expect(locationStateAfter(LOCATION_START, { status })).toEqual({
        status,
        location: null,
      });
    }
  });

  it("keeps the last good fix when a retry fails", () => {
    const ready = locationStateAfter(LOCATION_START, { status: "ready", point: FIX });

    expect(locationStateAfter(ready, { status: "timeout" })).toEqual({
      status: "timeout",
      location: FIX,
    });
  });
});

describe("locationFailureFromError", () => {
  it("recognises the hook's own timeout", () => {
    const error = new Error("slow");
    error.name = LOCATION_TIMEOUT_NAME;
    expect(locationFailureFromError(error)).toBe("timeout");
  });

  it("defaults to unavailable for anything it cannot classify", () => {
    expect(locationFailureFromError(new Error("boom"))).toBe("unavailable");
    expect(locationFailureFromError(null)).toBe("unavailable");
    expect(locationFailureFromError("denied")).toBe("unavailable");
  });
});

describe("locationFailureNotice", () => {
  it("says something different for each reason", () => {
    const failures = ["denied", "unavailable", "insecure_context", "timeout"] as const;
    const notices = failures.map((failure) => locationFailureNotice(failure));

    expect(new Set(notices).size).toBe(4);
    for (const notice of notices) {
      expect(notice).toMatch(/location/i);
      expect(notice).toMatch(/default area/);
    }
  });

  it("names HTTPS for the insecure-origin case", () => {
    expect(locationFailureNotice("insecure_context")).toMatch(/HTTPS/);
  });

  it("does not claim a fallback while a previous fix is still shown", () => {
    // A failed retry keeps the last fix (`locationStateAfter`), so the copy has
    // to describe the map the user is actually looking at.
    for (const failure of ["denied", "timeout"] as const) {
      const notice = locationFailureNotice(failure, true);
      expect(notice).not.toMatch(/default area/);
      expect(notice).toMatch(/last known position/i);
    }
  });
});

describe("withTimeout", () => {
  afterEach(() => {
    jest.useRealTimers();
  });

  it("passes a value through untouched", async () => {
    await expect(withTimeout(Promise.resolve(FIX), 1_000)).resolves.toEqual(FIX);
  });

  it("rejects with the timeout name once the budget is spent", async () => {
    jest.useFakeTimers();
    const guarded = withTimeout(new Promise<never>(() => {}), FIX_TIMEOUT_MS);
    // Attached before the clock moves, so the rejection is observed rather than
    // reported as an unhandled one.
    const rejection = guarded.catch((error: unknown) => error);

    await jest.advanceTimersByTimeAsync(FIX_TIMEOUT_MS + 1);

    const error = await rejection;
    expect(error).toBeInstanceOf(Error);
    expect((error as Error).name).toBe(LOCATION_TIMEOUT_NAME);
    expect((error as Error).message).toMatch(/no location fix/i);
  });
});

describe("currentPosition", () => {
  it("falls back to campus rather than throwing when the platform refuses", async () => {
    // The Guild answers 400 without coordinates, so this path is load-bearing:
    // a rejection here would leave the list with nothing to render.
    const position = await currentPosition();
    expect(position.source === "device" || position.source === "fallback").toBe(true);
    if (position.source === "fallback") {
      expect(position.latitude).toBe(CAMPUS_POSITION.latitude);
      expect(position.longitude).toBe(CAMPUS_POSITION.longitude);
    }
  });
});
