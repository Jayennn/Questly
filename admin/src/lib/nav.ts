import {
  BadgeCheck,
  LayoutDashboard,
  ScrollText,
  ShieldAlert,
  Users,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

/**
 * The console's navigation, in one place.
 *
 * The sidebar, the breadcrumb and the command palette all read this list, so a
 * screen that exists is a screen reachable from all three, and there is no second
 * table of routes to drift. `router.tsx` is still the authority on what renders;
 * this is only how it is named.
 */
export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  /** True only for the index route, so `/` is not marked on every page. */
  end: boolean;
  /**
   * The live count that decorates this entry.
   *
   * Only queues carry one: a badge is a "how much is waiting" signal, and the
   * size of the account table is not work an operator has to do.
   */
  countKey?:
    | "pendingVerifications"
    | "openReports"
    | "pendingWithdrawals";
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
    ],
  },
  {
    label: "Queues",
    items: [
      {
        to: "/verifications",
        label: "Verifications",
        icon: BadgeCheck,
        end: false,
        countKey: "pendingVerifications",
      },
      {
        to: "/moderation",
        label: "Moderation",
        icon: ShieldAlert,
        end: false,
        countKey: "openReports",
      },
      {
        to: "/withdrawals",
        label: "Withdrawals",
        icon: Wallet,
        end: false,
        countKey: "pendingWithdrawals",
      },
    ],
  },
  {
    label: "People",
    items: [
      { to: "/users", label: "Accounts", icon: Users, end: false },
    ],
  },
  {
    label: "System",
    items: [
      { to: "/audit-logs", label: "Audit log", icon: ScrollText, end: false },
    ],
  },
];

/** Every entry, flattened — for lookups that do not care about grouping. */
export const NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((group) => group.items);

/**
 * The label for a pathname, longest prefix first.
 *
 * `/verifications/abc` is still "Verifications", and `/` is only matched exactly
 * so every route is not labelled "Dashboard".
 */
export function navLabel(pathname: string): string | null {
  const match = NAV_ITEMS.filter((item) =>
    item.end ? pathname === item.to : pathname.startsWith(item.to),
  ).sort((a, b) => b.to.length - a.to.length)[0];

  return match?.label ?? null;
}
