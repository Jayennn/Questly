import type { VariantProps } from "class-variance-authority";

import { Badge, badgeVariants } from "@/components/ui/badge";
import { humanize } from "@/lib/format";

/**
 * A status, coloured by what it means for the operator.
 *
 * The API's statuses are stable identifiers; this maps the ones this console
 * renders onto the three accents that carry meaning — settled, waiting, refused —
 * and leaves anything unknown neutral. An unknown value is a backend addition
 * this file has not learned yet, and showing it plainly is better than guessing
 * a colour for it.
 */
type Variant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>;

const VARIANTS: Record<string, Variant> = {
  // Settled, or nothing to do.
  active: "success",
  approved: "success",
  verified: "success",
  succeeded: "success",
  resolved: "success",
  released: "success",

  // Waiting on a person.
  open: "warning",
  pending: "warning",
  pending_review: "warning",
  processing: "warning",
  forwarded: "secondary",
  held: "secondary",

  // Refused, or taken away.
  banned: "destructive",
  rejected: "destructive",
  failed: "destructive",
  suspended: "destructive",
  cancelled: "destructive",
  expired: "outline",
  reversed: "outline",
  unverified: "outline",
};

export function StatusBadge({
  value,
  label,
  className,
}: {
  value: string | null | undefined;
  /** Overrides the humanized value, for a status with a better short name. */
  label?: string;
  className?: string;
}) {
  if (!value) {
    return (
      <Badge variant="outline" className={className}>
        —
      </Badge>
    );
  }

  return (
    <Badge variant={VARIANTS[value] ?? "outline"} className={className}>
      {label ?? humanize(value)}
    </Badge>
  );
}
