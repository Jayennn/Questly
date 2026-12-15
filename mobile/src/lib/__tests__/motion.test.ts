import { describe, expect, it, jest } from "@jest/globals";

import {
  ENTER_MS,
  EXIT_MS,
  REDUCED_ENTER_MS,
  REDUCED_EXIT_MS,
  STAGGER_MAX_ITEMS,
  STAGGER_STEP_MS,
  SPRING_GENTLE,
  SPRING_SHEET,
  SPRING_SNAPPY,
  SPRING_TICKER,
  exitDurationFor,
  motionConfigFor,
  motionDuration,
  staggerDelay,
  staggerIndex,
} from "@/lib/motion";

// `motion.ts` imports the Reanimated hook; the pure half under test does not
// need the native module. The mock keeps this suite a unit test rather than an
// incidental renderer test. Jest hoists this above the imports.
jest.mock("react-native-reanimated", () => ({
  useReducedMotion: () => false,
}));

describe("motion timings", () => {
  it("keeps enter and exit inside the design band", () => {
    expect(ENTER_MS).toBeGreaterThanOrEqual(260);
    expect(ENTER_MS).toBeLessThanOrEqual(320);
    expect(EXIT_MS).toBeGreaterThanOrEqual(150);
    expect(EXIT_MS).toBeLessThanOrEqual(180);
  });

  it("always exits faster than it enters", () => {
    expect(EXIT_MS).toBeLessThan(ENTER_MS);
    expect(REDUCED_EXIT_MS).toBeLessThan(REDUCED_ENTER_MS);
  });

  it("uses a short fade when reduced motion is on", () => {
    expect(motionDuration(true, "enter")).toBe(REDUCED_ENTER_MS);
    expect(motionDuration(true, "exit")).toBe(REDUCED_EXIT_MS);
    expect(REDUCED_ENTER_MS).toBeGreaterThanOrEqual(120);
    expect(REDUCED_ENTER_MS).toBeLessThanOrEqual(150);
    expect(REDUCED_EXIT_MS).toBeGreaterThanOrEqual(120);
    expect(REDUCED_EXIT_MS).toBeLessThanOrEqual(150);
  });

  it("returns the normal durations when reduced motion is off", () => {
    expect(motionDuration(false, "enter")).toBe(ENTER_MS);
    expect(motionDuration(false, "exit")).toBe(EXIT_MS);
  });

  it("derives an exit inside the band from any entrance", () => {
    expect(exitDurationFor(260)).toBeGreaterThanOrEqual(150);
    expect(exitDurationFor(260)).toBeLessThanOrEqual(180);
    expect(exitDurationFor(320)).toBeGreaterThanOrEqual(150);
    expect(exitDurationFor(320)).toBeLessThanOrEqual(180);
    expect(exitDurationFor(ENTER_MS)).toBe(EXIT_MS);
  });
});

describe("stagger", () => {
  it("steps 40ms per row", () => {
    expect(STAGGER_STEP_MS).toBe(40);
    expect(staggerDelay(0)).toBe(0);
    expect(staggerDelay(1)).toBe(40);
    expect(staggerDelay(3)).toBe(120);
  });

  it("caps the delay at the first eight rows", () => {
    expect(STAGGER_MAX_ITEMS).toBe(8);
    expect(staggerIndex(7)).toBe(7);
    expect(staggerIndex(8)).toBe(7);
    expect(staggerIndex(500)).toBe(7);
    expect(staggerDelay(7)).toBe(280);
    expect(staggerDelay(8)).toBe(280);
    expect(staggerDelay(500)).toBe(280);
  });

  it("treats a malformed index as the first row", () => {
    expect(staggerIndex(-1)).toBe(0);
    expect(staggerIndex(Number.NaN)).toBe(0);
    expect(staggerIndex(Number.POSITIVE_INFINITY)).toBe(0);
    expect(staggerDelay(-4)).toBe(0);
  });

  it("adds no delay when reduced motion is on", () => {
    expect(staggerDelay(0, true)).toBe(0);
    expect(staggerDelay(4, true)).toBe(0);
    expect(staggerDelay(500, true)).toBe(0);
  });
});

describe("motionConfigFor", () => {
  it("carries the durations and no translation under reduced motion", () => {
    const config = motionConfigFor(true);

    expect(config.reduced).toBe(true);
    expect(config.enterDuration).toBe(REDUCED_ENTER_MS);
    expect(config.exitDuration).toBe(REDUCED_EXIT_MS);
    expect(config.staggerTranslateY).toBe(0);
    expect(config.staggerDelay(5)).toBe(0);
  });

  it("carries the full vocabulary when motion is allowed", () => {
    const config = motionConfigFor(false);

    expect(config.reduced).toBe(false);
    expect(config.enterDuration).toBe(ENTER_MS);
    expect(config.exitDuration).toBe(EXIT_MS);
    expect(config.staggerTranslateY).toBe(12);
    expect(config.staggerDelay(5)).toBe(200);
  });
});

describe("spring presets", () => {
  it("are distinct, positively configured springs", () => {
    const presets = [
      SPRING_SNAPPY,
      SPRING_GENTLE,
      SPRING_SHEET,
      SPRING_TICKER,
    ];

    for (const preset of presets) {
      expect(preset.damping).toBeGreaterThan(0);
      expect(preset.stiffness).toBeGreaterThan(0);
      expect(preset.mass).toBeGreaterThan(0);
    }

    expect(new Set(presets.map((preset) => JSON.stringify(preset))).size).toBe(4);
  });
});
