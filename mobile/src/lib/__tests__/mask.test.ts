import { describe, expect, it } from "@jest/globals";

import { maskEmail, maskPhone } from "@/lib/mask";

/**
 * The private rows' masking. Each case is a way the mask could silently fail:
 * leaking a character, echoing the value, or producing something unreadable.
 */

describe("maskEmail", () => {
  it("keeps the first two characters and the domain", () => {
    expect(maskEmail("gian@gmail.com")).toBe("gi***@gmail.com");
  });

  it("never returns the input", () => {
    for (const email of ["a@b.co", "ab@c.co", "someone@example.com"]) {
      expect(maskEmail(email)).not.toBe(email);
    }
  });

  it("masks a string that is not an address entirely", () => {
    expect(maskEmail("not-an-email")).toBe("****");
    expect(maskEmail("@broken")).toBe("****");
  });

  it("returns an empty string for an empty value", () => {
    expect(maskEmail("")).toBe("");
  });
});

describe("maskPhone", () => {
  it("keeps the country code and the visible prefix", () => {
    expect(maskPhone("+6281234567890")).toBe("+628123456****");
  });

  it("keeps a short number readable rather than blank", () => {
    expect(maskPhone("+62812")).toBe("+628****");
  });

  it("returns an empty string for an empty value", () => {
    expect(maskPhone("")).toBe("");
  });
});
