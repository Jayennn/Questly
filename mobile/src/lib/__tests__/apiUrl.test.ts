import { describe, expect, it } from "@jest/globals";

import { apiBaseUrl, DEFAULT_API_ORIGIN } from "../apiUrl";

/**
 * `api.ts` appends `/api/v1` to whatever this returns, so every case here is
 * about what the *next* request URL becomes — a doubled version segment is a
 * 404 on all of them, and an empty origin sends them into the app bundle.
 */
describe("apiBaseUrl", () => {
  it("falls back to the local server when nothing is configured", () => {
    expect(apiBaseUrl(undefined)).toBe(DEFAULT_API_ORIGIN);
    expect(apiBaseUrl("")).toBe(DEFAULT_API_ORIGIN);
    expect(apiBaseUrl("   ")).toBe(DEFAULT_API_ORIGIN);
  });

  it("keeps a bare origin as it is", () => {
    expect(apiBaseUrl("http://127.0.0.1:8000")).toBe("http://127.0.0.1:8000");
    expect(apiBaseUrl("https://api-production-bfdcdb3a.up.railway.app")).toBe(
      "https://api-production-bfdcdb3a.up.railway.app",
    );
  });

  it("drops a trailing slash", () => {
    expect(apiBaseUrl("https://example.test/")).toBe("https://example.test");
    expect(apiBaseUrl("https://example.test///")).toBe("https://example.test");
  });

  it("accepts a value that already carries the version", () => {
    expect(apiBaseUrl("https://example.test/api/v1")).toBe(
      "https://example.test",
    );
    expect(apiBaseUrl("https://example.test/api/v1/")).toBe(
      "https://example.test",
    );
    expect(apiBaseUrl("  https://example.test/api/v1  ")).toBe(
      "https://example.test",
    );
  });

  it("does not treat a path that merely ends in 'v1' as the version", () => {
    expect(apiBaseUrl("https://example.test/gateway/v1")).toBe(
      "https://example.test/gateway/v1",
    );
  });

  it("falls back rather than returning an empty origin", () => {
    expect(apiBaseUrl("/api/v1")).toBe(DEFAULT_API_ORIGIN);
  });
});
