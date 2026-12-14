import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import {
  THEME_STORAGE_KEY,
  ThemeContext,
  type ResolvedTheme,
  type Theme,
  type ThemeContextValue,
} from "@/lib/theme";

/**
 * Light, dark, or whatever the operating system says.
 *
 * Deliberately small and local. `next-themes` does this too, but it renders a
 * `<script>` to stop a flash of the wrong theme, and a script inside a React
 * component is never executed on the client — React says so in the console on
 * every render. The no-flash job belongs in `index.html`, where a real script runs
 * before the first paint; this provider only owns the state behind it.
 */
export function ThemeProvider({ children }: { children: ReactNode }) {
  // Read during the first render, not in an effect: the class has to be right on
  // the first paint, and an effect runs after it.
  const [theme, setThemeState] = useState<Theme>(readTheme);
  const [system, setSystem] = useState<ResolvedTheme>(readSystemTheme);

  const resolvedTheme: ResolvedTheme = theme === "system" ? system : theme;

  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setSystem(query.matches ? "dark" : "light");
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", resolvedTheme === "dark");
  }, [resolvedTheme]);

  const setTheme = useCallback((next: Theme) => {
    setThemeState(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Storage can be unavailable (private mode, a quota, a disabled API). The
      // choice still applies to this page; it just does not outlive it.
    }
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({ theme, resolvedTheme, setTheme }),
    [theme, resolvedTheme, setTheme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

/** The stored choice, or `system` when there is none or storage is unavailable. */
function readTheme(): Theme {
  try {
    const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
    return stored === "light" || stored === "dark" || stored === "system"
      ? stored
      : "system";
  } catch {
    return "system";
  }
}

/** What the operating system currently prefers. */
function readSystemTheme(): ResolvedTheme {
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}
