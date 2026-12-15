/**
 * Below are the colors that are used in the app. The colors are defined in the light and dark mode.
 * There are many other ways to style your app. For example, [Nativewind](https://www.nativewind.dev/), [Tamagui](https://tamagui.dev/), [unistyles](https://unistyl.es/), etc.
 */

import "@/global.css";

import { Platform } from "react-native";

export const Colors = {
  light: {
    text: "#000000",
    background: "#ffffff",
    backgroundElement: "#F0F0F3",
    backgroundSelected: "#E0E1E6",
    textSecondary: "#60646C",
  },
  dark: {
    text: "#ffffff",
    background: "#000000",
    backgroundElement: "#212225",
    backgroundSelected: "#2E3135",
    textSecondary: "#B0B4BA",
  },
} as const;

export type ThemeColor = keyof typeof Colors.light & keyof typeof Colors.dark;

export const colors = {
  primary: "#056dff",
  primaryVariant: "#3884ff",
  primaryDark: "#045ede",
  primaryLight: "#f0f6ff",
  background: "#ffffff",
  surface: "#f2f2f7",
  border: "#ededed",
  textPrimary: "#1e1e1e",
  // Darker than the old #8e8e93: that grey sat at ~3:1 on white, which is below
  // AA for the 11–13px captions it was used on. The hierarchy is preserved
  // (secondary > tertiary) while both now clear 4.5:1.
  textSecondary: "#5f6368",
  textTertiary: "#73767e",
  success: "#34c759",
  warning: "#fec149",
  error: "#ff3b30",
} as const;

export const radius = {
  sm: 8,
  md: 16,
  lg: 24,
  pill: 999,
  card: 16,
  sheet: 24,
} as const;

export const Fonts = Platform.select({
  ios: {
    /** iOS `UIFontDescriptorSystemDesignDefault` */
    sans: "system-ui",
    /** iOS `UIFontDescriptorSystemDesignSerif` */
    serif: "ui-serif",
    /** iOS `UIFontDescriptorSystemDesignRounded` */
    rounded: "ui-rounded",
    /** iOS `UIFontDescriptorSystemDesignMonospaced` */
    mono: "ui-monospace",
  },
  default: {
    sans: "SF Pro",
    serif: "serif",
    rounded: "normal",
    mono: "monospace",
  },
  web: {
    sans: "var(--font-display)",
    serif: "var(--font-serif)",
    rounded: "var(--font-rounded)",
    mono: "var(--font-mono)",
  },
});

export const Spacing = {
  half: 2,
  one: 4,
  two: 8,
  three: 16,
  four: 24,
  five: 32,
  six: 64,
  /** Horizontal screen gutter (`px-5`, `--spacing-gutter`). */
  gutter: 20,
  /** Vertical rhythm between screen sections (`gap-5`, `--spacing-section`). */
  section: 20,
  /** Standard card padding (`p-4`, `--spacing-card`). */
  card: 16,
  /** Sub-screen top bar height (`h-14`, `--spacing-header`). */
  header: 56,
} as const;

/**
 * The canonical layout class presets.
 *
 * Screens and layout primitives draw from these strings rather than choosing
 * their own `px-*`, `pb-*` and `gap-*` values, so a gutter or card surface is
 * defined once. They match the `--layout-*` tokens in `global.css`.
 */
export const LAYOUT = {
  /** SafeAreaView root. */
  screen: "flex-1 bg-background",
  /** Horizontal gutter shared by every screen (`px-5`). */
  gutter: "px-5",
  /** ScrollView content: uniform gutter, top/bottom padding and rhythm. */
  scrollContent: "grow gap-5 px-5 pt-2 pb-8",
  /** FlatList content when rows exist. */
  listContent: "gap-3 px-5 pt-2 pb-8",
  /** FlatList content when empty, so the status block can fill the space. */
  listContentEmpty: "grow px-5 pt-2 pb-8",
  /** Standard sub-screen bar geometry. */
  header: "h-14 flex-row items-center justify-between gap-3 px-5",
  /** Circular back/action pill used in headers. */
  headerButton:
    "h-10 w-10 items-center justify-center rounded-full bg-secondary",
  /** Top-level tab header geometry. */
  tabHeader: "items-center justify-between gap-3 px-5 pt-2 pb-3",
  /** Standard card surface. */
  card: "rounded-2xl border border-border bg-card p-4 gap-3",
  /** Muted card surface. */
  cardMuted: "rounded-2xl border border-border bg-secondary p-4 gap-3",
  /** Accent card surface. */
  cardAccent: "rounded-2xl border border-primary/20 bg-accent p-4 gap-3",
  /** Card surface without padding, for rows that own their spacing. */
  cardSurface: "rounded-2xl border border-border bg-card",
  /** Pill geometry. */
  pill: "rounded-full",
  pillHeight: "h-10",
  /** Vertical rhythm between sections. */
  sectionGap: "gap-5",
  /** Vertical rhythm inside a section. */
  stackGap: "gap-3",
  /** Vertical rhythm between labelled fields. */
  fieldGap: "gap-2",
  /** Destructive status banner. */
  statusError: "rounded-2xl bg-destructive/10 p-4",
  /** Standard modal content surface. */
  modal: "w-full max-w-[420px] gap-3 rounded-3xl bg-background p-5",
} as const;

export const BottomTabInset = Platform.select({ ios: 50, android: 80 }) ?? 0;
export const MaxContentWidth = 800;
