import { createContext, useContext } from "react";

/**
 * The theme context, kept apart from the provider component so this module
 * exports no JSX — the same split `auth.ts` / `auth-provider.tsx` uses, and what
 * keeps Fast Refresh working.
 *
 * The applied form is a `dark` class on `<html>`, which is what `index.css`
 * overrides its `--*` tokens on. Every component reads tokens, so nothing else
 * changes when the theme does.
 */

export type Theme = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

/** Where the operator's choice is kept. `index.html` reads the same key. */
export const THEME_STORAGE_KEY = "questly.admin.theme";

export interface ThemeContextValue {
  /** What the operator chose, including `system`. */
  theme: Theme;
  /** What that choice currently renders as. */
  resolvedTheme: ResolvedTheme;
  setTheme: (theme: Theme) => void;
}

export const ThemeContext = createContext<ThemeContextValue | null>(null);

export function useTheme(): ThemeContextValue {
  const value = useContext(ThemeContext);
  if (value === null) {
    // A screen rendered outside the provider is a wiring mistake, not a state to
    // recover from: there is no sensible default theme to guess.
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return value;
}
