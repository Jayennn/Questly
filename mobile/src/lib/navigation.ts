import type { Href } from "expo-router";

/**
 * Minimal router surface shared by stack-safe navigation helpers.
 *
 * Kept decoupled from Expo Router's runtime singleton so every navigation rule
 * (auth boundaries, multi-step wizards, modal/form dismissal, tab switching)
 * can be unit-tested deterministically.
 */
export interface AppNavigator {
  replace: (href: Href) => void;
  navigate: (href: Href) => void;
  dismissTo: (href: Href) => void;
  dismissAll: () => void;
  canDismiss: () => boolean;
  back: () => void;
  canGoBack: () => boolean;
}

/**
 * Cross an authentication boundary (signed-out -> `/(tabs)` or signed-in ->
 * `/welcome`) with a completely clean stack.
 *
 * `router.replace` alone only swaps the top screen, leaving earlier stack
 * entries (`welcome`, `login`, `my-profile`, `(tabs)`) underneath so pressing
 * Android hardware Back can bounce across the auth boundary. Dismissing the
 * stack first guarantees the destination is the sole root screen.
 */
export function resetToRoot(
  nav: Pick<AppNavigator, "canDismiss" | "dismissAll" | "replace">,
  href: "/(tabs)" | "/welcome",
): void {
  if (nav.canDismiss()) {
    nav.dismissAll();
  }
  nav.replace(href);
}

/**
 * Switch between signed-out auth screens (`login` <-> `register` -> `verify-otp`)
 * without piling intermediate auth steps onto the back stack.
 */
export function replaceAuthStep(
  nav: Pick<AppNavigator, "replace">,
  href: Href,
): void {
  nav.replace(href);
}

/**
 * Return from a pushed flow (such as `/top-up` or `/withdraw`) back to the
 * existing Home tab without pushing a duplicate `/(tabs)` entry onto the stack.
 */
export function returnToHomeTab(
  nav: Pick<AppNavigator, "dismissTo">,
): void {
  nav.dismissTo("/(tabs)");
}

/**
 * Go back one screen when history exists, or fall back to a safe destination
 * when the screen was opened directly via deep link.
 */
export function goBackOrReplace(
  nav: Pick<AppNavigator, "canGoBack" | "back" | "replace">,
  fallback: Href,
): void {
  if (nav.canGoBack()) {
    nav.back();
  } else {
    nav.replace(fallback);
  }
}

/**
 * Switch directly to a sibling tab inside `(tabs)` without pushing a duplicate
 * stack entry.
 */
export function switchTab(
  nav: Pick<AppNavigator, "navigate">,
  tab: "/(tabs)/history" | "/(tabs)/explore" | "/(tabs)/profile" | "/(tabs)",
): void {
  nav.navigate(tab);
}
