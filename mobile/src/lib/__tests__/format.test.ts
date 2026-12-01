import { afterEach, beforeEach, describe, expect, it, jest } from "@jest/globals";

import {
  formatDate,
  formatLocation,
  formatRelative,
  formatRemaining,
  formatRupiah,
  formatSchedule,
  formatSignedRupiah,
} from "@/lib/format";

/**
 * The formatters, and the edge of each one.
 *
 * Two rules the assertions follow:
 *
 * - **Locale-dependent output is asserted by its parts, not its spelling.**
 *   `formatDate` and `formatSchedule` call `toLocaleDateString(undefined, …)`,
 *   which is the device's locale by design — a test that pinned "Oct 21, 2026"
 *   would fail on a phone set to Indonesian, which is the market this app is for.
 * - **Time-dependent functions run on a fixed clock.** `formatRelative`,
 *   `formatRemaining` and `formatSchedule` read `Date.now()`, so a test without
 *   fake timers asserts whatever time the suite happens to run at.
 */

const NOW = new Date(2026, 11, 1, 12, 0, 0);

beforeEach(() => {
  jest.useFakeTimers({ now: NOW });
});

afterEach(() => {
  jest.useRealTimers();
});

describe("formatRupiah", () => {
  it("groups thousands the Indonesian way", () => {
    expect(formatRupiah(50000)).toBe("Rp 50.000");
    expect(formatRupiah(1234567)).toBe("Rp 1.234.567");
  });

  it("renders zero without a separator", () => {
    expect(formatRupiah(0)).toBe("Rp 0");
  });

  it("keeps the currency prefix attached to a negative amount", () => {
    // Not a value the API sends — a balance cannot go negative — but a screen
    // that computed one would print this rather than "Rp -5.000".
    expect(formatRupiah(-5000)).toBe("Rp -5.000");
  });
});

describe("formatSignedRupiah", () => {
  it("marks a credit and a debit with their sign", () => {
    expect(formatSignedRupiah("25000.00")).toBe("+Rp 25.000");
    expect(formatSignedRupiah("-25000.00")).toBe("-Rp 25.000");
  });

  it("treats zero as a credit", () => {
    expect(formatSignedRupiah("0")).toBe("+Rp 0");
  });

  it("returns the input when it is not a number", () => {
    // A statement row that cannot be parsed should show the raw value rather
    // than "Rp NaN", which hides which row is broken.
    expect(formatSignedRupiah("not-an-amount")).toBe("not-an-amount");
  });
});

describe("formatDate", () => {
  it("renders a calendar day with the month spelled out", () => {
    const rendered = formatDate(new Date(2026, 9, 21, 12, 0).toISOString());

    expect(rendered).toContain("21");
    expect(rendered).toContain("Oct");
    expect(rendered).toContain("2026");
  });

  it("returns the input when it is not a date", () => {
    expect(formatDate("not-a-date")).toBe("not-a-date");
  });

  it("returns an empty string for an empty value", () => {
    expect(formatDate("")).toBe("");
  });
});

describe("formatRelative", () => {
  const ago = (ms: number) => new Date(NOW.getTime() - ms).toISOString();

  it("calls anything under a minute just now", () => {
    expect(formatRelative(ago(30_000))).toBe("Posted just now");
  });

  it("counts minutes, then hours, then days", () => {
    expect(formatRelative(ago(5 * 60_000))).toBe("Posted 5m ago");
    expect(formatRelative(ago(59 * 60_000))).toBe("Posted 59m ago");
    expect(formatRelative(ago(2 * 3_600_000))).toBe("Posted 2h ago");
    expect(formatRelative(ago(23 * 3_600_000))).toBe("Posted 23h ago");
    expect(formatRelative(ago(3 * 86_400_000))).toBe("Posted 3d ago");
  });

  it("rolls a boundary up rather than showing 60m", () => {
    expect(formatRelative(ago(60 * 60_000))).toBe("Posted 1h ago");
    expect(formatRelative(ago(24 * 3_600_000))).toBe("Posted 1d ago");
  });

  it("returns an empty string when the timestamp is unreadable", () => {
    expect(formatRelative("nope")).toBe("");
  });
});

describe("formatRemaining", () => {
  const from = (ms: number) => new Date(NOW.getTime() + ms).toISOString();

  it("counts days and hours when the deadline is far away", () => {
    expect(formatRemaining(from(2 * 86_400_000 + 5 * 3_600_000))).toBe("2d 5h");
  });

  it("counts hours and minutes inside a day", () => {
    expect(formatRemaining(from(3 * 3_600_000 + 20 * 60_000))).toBe("3h 20m");
  });

  it("counts minutes alone inside an hour", () => {
    expect(formatRemaining(from(45 * 60_000))).toBe("45m");
  });

  it("reports a passed deadline as expired", () => {
    expect(formatRemaining(from(-1))).toBe("Expired");
    expect(formatRemaining(from(0))).toBe("Expired");
  });

  it("returns an empty string when the timestamp is unreadable", () => {
    expect(formatRemaining("nope")).toBe("");
  });
});

describe("formatSchedule", () => {
  const at = (day: number, hour: number) =>
    new Date(2026, 11, day, hour, 0).toISOString();

  it("names today", () => {
    expect(formatSchedule(at(1, 16)).startsWith("Today, ")).toBe(true);
  });

  it("names tomorrow", () => {
    expect(formatSchedule(at(2, 9)).startsWith("Tomorrow, ")).toBe(true);
  });

  it("prints the day and month for anything further out", () => {
    const rendered = formatSchedule(at(6, 9));

    expect(rendered.startsWith("Today")).toBe(false);
    expect(rendered.startsWith("Tomorrow")).toBe(false);
    expect(rendered).toContain("6");
    expect(rendered).toContain("Dec");
  });

  it("returns an empty string when the timestamp is unreadable", () => {
    expect(formatSchedule("nope")).toBe("");
  });
});

describe("formatLocation", () => {
  it("prefers a label when the payload carries one", () => {
    expect(
      formatLocation({
        label: "Jl. Merdeka 10",
        precision: "fuzzy",
        center: { latitude: "-6.2", longitude: "106.8" },
        radius_m: 500,
      }),
    ).toBe("Jl. Merdeka 10");
  });

  it("rounds a precise point to about a metre", () => {
    expect(
      formatLocation({
        label: null,
        precision: "precise",
        point: { latitude: "-6.2000004", longitude: "106.8166666" },
      }),
    ).toBe("-6.20000, 106.81667");
  });

  it("describes an approximate area by its radius", () => {
    expect(
      formatLocation({
        label: null,
        precision: "fuzzy",
        center: { latitude: "-6.2", longitude: "106.8" },
        radius_m: 500,
      }),
    ).toBe("Approximate area, within 500 m");
  });
});
