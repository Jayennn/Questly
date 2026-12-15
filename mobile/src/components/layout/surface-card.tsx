import type { ReactNode } from "react";
import type { ViewProps } from "react-native";

import { Box } from "@/components/ui/box";
import { LAYOUT } from "@/constants/theme";

export type SurfaceCardVariant = "default" | "muted" | "accent";

const SURFACE_BASE: Record<SurfaceCardVariant, string> = {
  default: LAYOUT.cardSurface,
  muted: "rounded-2xl border border-border bg-secondary",
  accent: "rounded-2xl border border-primary/20 bg-accent",
};

const SURFACE_PADDED: Record<SurfaceCardVariant, string> = {
  default: LAYOUT.card,
  muted: LAYOUT.cardMuted,
  accent: LAYOUT.cardAccent,
};

/**
 * The standard card surface.
 *
 * `rounded-2xl border border-border bg-card p-4 gap-3` for the default variant,
 * with `muted` (`bg-secondary`) and `accent` (`bg-accent border-primary/20`)
 * variants. `padded={false}` drops `p-4 gap-3` for row-group cards whose rows
 * own their vertical padding; the border, radius and background stay standard.
 */
export function SurfaceCard({
  variant = "default",
  padded = true,
  className,
  children,
  ...props
}: ViewProps & {
  variant?: SurfaceCardVariant;
  padded?: boolean;
  className?: string;
  children?: ReactNode;
}) {
  const classes = padded ? SURFACE_PADDED[variant] : SURFACE_BASE[variant];

  return (
    <Box className={`${classes} ${className ?? ""}`} {...props}>
      {children}
    </Box>
  );
}
