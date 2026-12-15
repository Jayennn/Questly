/**
 * Learn more about light and dark modes:
 * https://docs.expo.dev/guides/color-schemes/
 */

import { Colors } from '@/constants/theme';

export function useTheme() {
  // The app is pinned to the light palette — `GluestackUIProvider mode="light"`
  // and `userInterfaceStyle: "light"` — so the legacy template components that
  // call this hook must not follow the OS colour scheme either.
  return Colors.light;
}
