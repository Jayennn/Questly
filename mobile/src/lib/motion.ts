import { useMemo } from "react";
import {
  useReducedMotion,
  type WithSpringConfig,
} from "react-native-reanimated";

/**
 * The app's one motion vocabulary.
 *
 * Every duration, spring and stagger step lives here so two screens cannot
 * disagree about how long "quick" is. The rules the constants encode:
 *
 * - **Exit is faster than enter.** 160ms out against 280ms in is the ratio that
 *   makes a dismissal feel immediate while an entrance still reads as movement.
 * - **Stagger is a small budget.** 40ms per row, and only the first eight rows
 *   pay it. A long list that staggers row 40 has already been scrolled past
 *   before it finishes mounting, so the delay is pure latency.
 * - **Reduced Motion is a replacement, not a pause.** When the OS setting is on,
 *   `motionDuration()` returns a short opacity fade, and the components that
 *   consume it drop translation, spring and scale entirely. Nothing becomes
 *   unresponsive; it simply stops moving through space.
 *
 * Native shared-element transitions are NOT used here. Reanimated 4.7.1 gates
 * `sharedTransitionTag` behind the `ENABLE_SHARED_ELEMENT_TRANSITIONS` feature
 * flag, and the public API arrived in Reanimated 4.8.0. The installed version is
 * 4.7.1, so `components/motion/hero-transition.tsx` measures the tapped element
 * with `measureInWindow` and expands an overlay instead. That path works in Expo
 * Go and on the New Architecture without a native flag.
 */

/** Press and release on a control. Short, slightly under-damped. */
export const SPRING_SNAPPY: WithSpringConfig = {
  damping: 18,
  stiffness: 320,
  mass: 0.8,
};

/** Layout moves and anything that should settle without visible bounce. */
export const SPRING_GENTLE: WithSpringConfig = {
  damping: 22,
  stiffness: 180,
  mass: 0.9,
};

/** Bottom sheets: heavier, so a dragged sheet does not wobble. */
export const SPRING_SHEET: WithSpringConfig = {
  damping: 26,
  stiffness: 240,
  mass: 0.9,
};

/**
 * The welcome ticker wheel: a settled roll with only a hint of overshoot.
 *
 * Looser than the press spring so a word rolls in over roughly half a second
 * rather than snapping, and damped enough that it does not wobble in the slot.
 */
export const SPRING_TICKER: WithSpringConfig = {
  damping: 20,
  stiffness: 140,
  mass: 0.9,
};

/** Entrance duration for a single element, in milliseconds. */
export const ENTER_MS = 280;

/** Exit duration. Deliberately shorter than `ENTER_MS`. */
export const EXIT_MS = 160;

/** Reduced Motion uses only a quick opacity fade. */
export const REDUCED_ENTER_MS = 140;
export const REDUCED_EXIT_MS = 120;

/** The delay between two staggered rows. */
export const STAGGER_STEP_MS = 40;

/** How many rows may stagger. Index 7 is the last one that pays a delay. */
export const STAGGER_MAX_ITEMS = 8;

/** The subtle rise a staggered row starts with. */
export const STAGGER_TRANSLATE_Y = 12;

/** Scale applied while a pressable is held. */
export const PRESS_SCALE = 0.97;

/** One digit's vertical roll, in milliseconds. */
export const DIGIT_ROLL_MS = 280;

/** The measured hero fallback expands from the tapped bounds. */
export const HERO_EXPAND_MS = 260;

/** Bottom-sheet enter/exit. The exit is ~57% of the enter. */
export const SHEET_ENTER_MS = 300;
export const SHEET_EXIT_MS = 170;

export type MotionPhase = "enter" | "exit";

export interface MotionConfig {
  reduced: boolean;
  enterDuration: number;
  exitDuration: number;
  staggerTranslateY: number;
  /** Delay for a row at `index`, already capped and reduced-motion aware. */
  staggerDelay: (index: number) => number;
}

/**
 * A duration for one phase, with Reduced Motion already resolved.
 *
 * Callers should not branch on `useReducedMotion()` themselves; they ask for a
 * duration or an animation helper, and those helpers make the choice.
 */
export function motionDuration(
  reduced: boolean,
  phase: MotionPhase,
): number {
  if (reduced) {
    return phase === "enter" ? REDUCED_ENTER_MS : REDUCED_EXIT_MS;
  }
  return phase === "enter" ? ENTER_MS : EXIT_MS;
}

/**
 * The row index that is allowed to set a delay.
 *
 * Negative input collapses to zero and anything past the eighth visible row
 * shares the eighth row's delay. Both guards keep a malformed index from
 * producing a negative delay or a list that mounts a screen-length later.
 */
export function staggerIndex(index: number): number {
  if (!Number.isFinite(index) || index < 0) {
    return 0;
  }
  return Math.min(Math.floor(index), STAGGER_MAX_ITEMS - 1);
}

/** The stagger delay for a row, in milliseconds. Reduced Motion adds none. */
export function staggerDelay(index: number, reduced = false): number {
  if (reduced) {
    return 0;
  }
  return staggerIndex(index) * STAGGER_STEP_MS;
}

/**
 * Exit duration as a fraction of an entrance.
 *
 * Kept as a helper so a new transient surface can derive its exit from its own
 * entrance instead of picking a second number that drifts. The clamp holds the
 * result inside the 150–180ms band the design sets for exits.
 */
export function exitDurationFor(enterMs: number): number {
  return Math.max(150, Math.min(180, Math.round(enterMs * 0.57)));
}

/** The config every motion-aware component reads. Pure, so it is testable. */
export function motionConfigFor(reduced: boolean): MotionConfig {
  return {
    reduced,
    enterDuration: motionDuration(reduced, "enter"),
    exitDuration: motionDuration(reduced, "exit"),
    staggerTranslateY: reduced ? 0 : STAGGER_TRANSLATE_Y,
    staggerDelay: (index: number) => staggerDelay(index, reduced),
  };
}

/**
 * `useReducedMotion()` plus the constants, memoised by its boolean.
 *
 * Reanimated's hook returns a static value for the current launch; the memo
 * therefore usually computes once. It is here so a component never has to
 * import the Reanimated hook directly and risk forgetting it.
 */
export function useMotionConfig(): MotionConfig {
  const reduced = useReducedMotion();
  return useMemo(() => motionConfigFor(reduced), [reduced]);
}
