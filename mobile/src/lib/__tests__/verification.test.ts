import { afterEach, beforeEach, describe, expect, it, jest } from "@jest/globals";

import {
  maskBirthDate,
  MIN_BIRTH_YEAR,
  NIK_LENGTH,
  statusLabel,
  toIsoDate,
} from "@/lib/verification";
import type { VerificationView } from "@/lib/types";

/**
 * The birth-date helpers, and the cases that make them worth having.
 *
 * Both exist because the server is the authority: `toIsoDate` refuses a date the
 * server would refuse, so a person sees the problem beside the field instead of
 * after a request, and `maskBirthDate` rebuilds what is typed so the slashes land
 * where they belong rather than being appended twice.
 */

const NOW = new Date(2026, 11, 1, 12, 0, 0);

beforeEach(() => {
  // `toIsoDate` refuses a date in the future, which it decides against the clock.
  jest.useFakeTimers({ now: NOW });
});

afterEach(() => {
  jest.useRealTimers();
});

describe("maskBirthDate", () => {
  it("builds the slashes as digits arrive", () => {
    expect(maskBirthDate("")).toBe("");
    expect(maskBirthDate("1")).toBe("1");
    expect(maskBirthDate("12")).toBe("12");
    expect(maskBirthDate("123")).toBe("12/3");
    expect(maskBirthDate("1203")).toBe("12/03");
    expect(maskBirthDate("12031")).toBe("12/03/1");
    expect(maskBirthDate("12031990")).toBe("12/03/1990");
  });

  it("rebuilds a value that already has its slashes", () => {
    // Re-typing over a pre-filled field must not produce "12/03/1990/".
    expect(maskBirthDate("12/03/1990")).toBe("12/03/1990");
  });

  it("ignores everything that is not a digit", () => {
    expect(maskBirthDate("ab12cd03ef1990")).toBe("12/03/1990");
    expect(maskBirthDate("12-03-1990")).toBe("12/03/1990");
  });

  it("stops at eight digits", () => {
    expect(maskBirthDate("120319901234")).toBe("12/03/1990");
  });
});

describe("toIsoDate", () => {
  it("converts DD/MM/YYYY to the date the API takes", () => {
    expect(toIsoDate("12/03/1990")).toBe("1990-03-12");
  });

  it("accepts a leap day in a leap year", () => {
    expect(toIsoDate("29/02/2000")).toBe("2000-02-29");
  });

  it("refuses a leap day that does not exist", () => {
    // 1900 is not a leap year, and 31/02 is never a day. Both have the right
    // shape, which is why the shape check alone is not enough.
    expect(toIsoDate("29/02/1900")).toBeNull();
    expect(toIsoDate("31/02/1990")).toBeNull();
  });

  it("refuses a day or month that rolls over", () => {
    expect(toIsoDate("00/01/1990")).toBeNull();
    expect(toIsoDate("12/13/1990")).toBeNull();
  });

  it("requires the exact masked shape", () => {
    expect(toIsoDate("12/3/1990")).toBeNull();
    expect(toIsoDate("1990-03-12")).toBeNull();
    expect(toIsoDate(" 12/03/1990")).toBeNull();
    expect(toIsoDate("")).toBeNull();
  });

  it("refuses a birth year before the floor", () => {
    expect(toIsoDate(`12/03/${MIN_BIRTH_YEAR - 1}`)).toBeNull();
    expect(toIsoDate(`12/03/${MIN_BIRTH_YEAR}`)).toBe("1900-03-12");
  });

  it("refuses a date in the future", () => {
    expect(toIsoDate("02/12/2026")).toBeNull();
    expect(toIsoDate("01/12/2026")).toBe("2026-12-01");
  });
});

describe("NIK_LENGTH", () => {
  it("is the length of an Indonesian identity number", () => {
    expect(NIK_LENGTH).toBe(16);
  });
});

describe("statusLabel", () => {
  // `statusLabel` reads one field; the cast is the fixture for it.
  const view = (status: VerificationView["status"]) =>
    ({ status }) as VerificationView;

  it("names each submission state as a person reads it", () => {
    expect(statusLabel(view("pending"))).toBe("Pending review");
    expect(statusLabel(view("approved"))).toBe("Verified");
    expect(statusLabel(view("rejected"))).toBe("Rejected");
    expect(statusLabel(view("expired"))).toBe("Expired");
  });
});
