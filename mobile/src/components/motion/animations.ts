import { Platform } from "react-native";
import {
  FadeIn,
  FadeInDown,
  FadeOut,
  LinearTransition,
  ReduceMotion,
} from "react-native-reanimated";

import {
  ENTER_MS,
  EXIT_MS,
  REDUCED_ENTER_MS,
  REDUCED_EXIT_MS,
  STAGGER_TRANSLATE_Y,
  staggerDelay,
} from "@/lib/motion";

/**
 * Reanimated builders for the motion vocabulary.
 *
 * Web is excluded from `entering`, `exiting` and `layout` entirely:
 * Reanimated 4.7.1's CSS-keyframe path does not complete on WebKit — the
 * custom keyframe it generates for `withInitialValues` never lands in the
 * stylesheet, so an element can stay stuck at its `opacity: 0` start state
 * under `animation-fill-mode: backwards`. Every pattern that matters on web —
 * springs, the odometer roll, sheet drag, modal fades — is a style animation
 * driven from JS and keeps working. A surface that needs an exit on web gets
 * one through `MotionModal` or `BankPickerSheet`, which own their own fade and
 * unmount timing.
 *
 * Native is never excluded: `Platform.OS !== "web"` is what keeps these
 * builders live on iOS and Android.
 */
const LAYOUT_ANIMATIONS_ENABLED = Platform.OS !== "web";

/*
 * The builders live here, not in `lib/motion.ts`, so that module stays
 * importable by a plain unit test. They all use `ReduceMotion.Never`: this app
 * has already resolved the OS setting in `useMotionConfig()` and chosen a fade
 * instead. Letting Reanimated also apply its default would double-apply a
 * decision and, on some platforms, skip the fade entirely.
 */

/**
 * An entrance that cascades, capped by `staggerDelay`.
 *
 * Reduced Motion keeps an opacity fade (no translation, no delay): the entrance
 * still reads as an appearance, without the spatial move the setting disables.
 */
export function staggerEnter(index: number, reduced: boolean) {
  if (!LAYOUT_ANIMATIONS_ENABLED) {
    return undefined;
  }
  if (reduced) {
    return FadeIn.duration(REDUCED_ENTER_MS).reduceMotion(ReduceMotion.Never);
  }
  return FadeInDown.delay(staggerDelay(index, false))
    .duration(ENTER_MS)
    .withInitialValues({ translateY: STAGGER_TRANSLATE_Y })
    .reduceMotion(ReduceMotion.Never);
}

/** A plain opacity entrance for something already in place. */
export function enterFade(reduced: boolean) {
  if (!LAYOUT_ANIMATIONS_ENABLED) {
    return undefined;
  }
  return FadeIn.duration(reduced ? REDUCED_ENTER_MS : ENTER_MS).reduceMotion(
    ReduceMotion.Never,
  );
}

/** A plain opacity exit, always faster than the matching entrance. */
export function exitFade(reduced: boolean) {
  if (!LAYOUT_ANIMATIONS_ENABLED) {
    return undefined;
  }
  return FadeOut.duration(reduced ? REDUCED_EXIT_MS : EXIT_MS).reduceMotion(
    ReduceMotion.Never,
  );
}

/**
 * The layout transition for a list that inserts, filters or removes rows.
 *
 * `undefined` under Reduced Motion is intentional: a layout animation is a
 * spatial move, so the correct reduced-motion behaviour is the final layout with
 * no transition at all. The remaining `reduceMotion` override keeps Reanimated
 * from making a second decision for the normal case.
 */
export function layoutTransition(reduced: boolean) {
  if (reduced || !LAYOUT_ANIMATIONS_ENABLED) {
    return undefined;
  }
  return LinearTransition.springify()
    .damping(22)
    .stiffness(180)
    .reduceMotion(ReduceMotion.Never);
}

/** Layout-only fill, for an overlay that paints its colour with a token child. */
export const ABSOLUTE_FILL = {
  position: "absolute" as const,
  top: 0,
  left: 0,
  right: 0,
  bottom: 0,
};
