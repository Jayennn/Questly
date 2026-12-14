import { useSyncExternalStore } from 'react';
import type { ColorSchemeName } from 'react-native';

/**
 * The colour scheme on web, read from the browser instead of mirrored into state.
 *
 * The previous version hydrated a `hasHydrated` flag from an effect and returned
 * `'light'` until it flipped. That is a synchronous `setState` in an effect — the
 * cascade `react-hooks/set-state-in-effect` exists to prevent — and it produced a
 * second render on every mount for a value the browser already knows.
 *
 * `useSyncExternalStore` is the API for exactly this: an external source that can
 * change outside React. `getServerSnapshot` returns `'light'`, so a statically
 * rendered page has a definite colour instead of a hydration mismatch, and the
 * first client render reads the live media query without an extra pass.
 *
 * `window.matchMedia` rather than `react-native`'s `useColorScheme`: on web that
 * hook is a thin wrapper over this same query, and reading it directly keeps the
 * subscription explicit.
 *
 * This reads the OS preference, not the app's theme. `GluestackUIProvider` pins
 * the app to light (`mode="light"`), so a caller that wants the colour actually
 * on screen should read a token from `global.css`, not this.
 */

const QUERY = '(prefers-color-scheme: dark)';

function subscribe(onChange: () => void): () => void {
  const media = window.matchMedia(QUERY);
  media.addEventListener('change', onChange);
  return () => media.removeEventListener('change', onChange);
}

function getSnapshot(): ColorSchemeName {
  return window.matchMedia(QUERY).matches ? 'dark' : 'light';
}

function getServerSnapshot(): ColorSchemeName {
  // Static rendering has no media query to ask. `'light'` is the same default the
  // app used before hydration, now stated once rather than as a render branch.
  return 'light';
}

export function useColorScheme(): ColorSchemeName {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
