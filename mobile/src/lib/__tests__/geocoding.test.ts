import { describe, expect, it, jest } from "@jest/globals";

import {
  parseNominatimResults,
  parseNominatimReverseResult,
  searchLocations,
} from "../geocoding";

describe("parseNominatimResults", () => {
  it("parses valid Nominatim results into title, subtitle, and 6-decimal coords", () => {
    const items = parseNominatimResults([
      {
        place_id: 42,
        name: "Universitas Mulawarman",
        display_name:
          "Universitas Mulawarman, Gunung Kelua, Samarinda Ulu, Samarinda, Kalimantan Timur, Indonesia",
        lat: "-0.46854321",
        lon: "117.15678912",
      },
    ]);

    expect(items).toEqual([
      {
        id: "42",
        title: "Universitas Mulawarman",
        subtitle: "Gunung Kelua, Samarinda Ulu, Samarinda",
        point: { latitude: -0.468543, longitude: 117.156789 },
      },
    ]);
  });

  it("skips entries with invalid coordinates and handles non-array payloads", () => {
    expect(parseNominatimResults(null)).toEqual([]);
    expect(
      parseNominatimResults([
        { place_id: 1, name: "Bad", lat: "not-a-number", lon: "117.1" },
        { place_id: 2, name: "Out of range", lat: "95", lon: "117.1" },
        {
          place_id: 3,
          display_name: "BIG Mall Samarinda, Sungai Kunjang, Samarinda",
          lat: "-0.5251",
          lon: "117.1182",
        },
      ]),
    ).toEqual([
      {
        id: "3",
        title: "BIG Mall Samarinda",
        subtitle: "Sungai Kunjang, Samarinda",
        point: { latitude: -0.5251, longitude: 117.1182 },
      },
    ]);
  });
});

describe("searchLocations", () => {
  it("returns empty array without fetching for queries shorter than 3 chars", async () => {
    const spy = jest.spyOn(globalThis, "fetch");
    await expect(searchLocations("ab")).resolves.toEqual([]);
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });
});

describe("parseNominatimReverseResult", () => {
  it("formats street and city into a readable Indonesian area label", () => {
    expect(
      parseNominatimReverseResult({
        address: {
          road: "Jl. Soekarno Hatta",
          city: "Balikpapan",
        },
      }),
    ).toBe("Jl. Soekarno Hatta, Balikpapan");
  });

  it("falls back to display_name segments when structured address is missing", () => {
    expect(
      parseNominatimReverseResult({
        display_name: "Karang Joang, Balikpapan Utara, Kalimantan Timur",
      }),
    ).toBe("Karang Joang, Balikpapan Utara");
  });

  it("returns null for empty or invalid payloads", () => {
    expect(parseNominatimReverseResult(null)).toBeNull();
    expect(parseNominatimReverseResult({})).toBeNull();
  });
});
