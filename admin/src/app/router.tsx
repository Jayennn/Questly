import type { ComponentType } from "react";
import { createBrowserRouter } from "react-router";

import { RequireAuth } from "@/app/require-auth";
import { Boot } from "@/components/boot";
import { RootLayout } from "@/routes/root-layout";

/**
 * The route table.
 *
 * Two shapes, deliberately: `/login` is public and renders without the shell, and
 * everything else hangs off `RequireAuth` → `RootLayout`. A screen added under
 * that parent is guarded by existing, so there is no second list of protected
 * paths to keep in step.
 *
 * Every screen is loaded on demand. A console is opened many times a day by
 * people who need one queue, and the identity review screen carries a document
 * viewer's worth of markup nobody else uses — so the shell ships first and each
 * screen arrives when it is asked for. A navigation between screens keeps the old
 * one on display while the next loads; only the first load has nothing to show,
 * which is what `Boot` is for.
 */
export const router = createBrowserRouter([
  {
    path: "/login",
    lazy: () => load(() => import("@/routes/login"), "LoginRoute"),
    HydrateFallback: Boot,
  },
  {
    path: "/",
    element: <RequireAuth />,
    HydrateFallback: Boot,
    children: [
      {
        element: <RootLayout />,
        children: [
          {
            index: true,
            lazy: () => load(() => import("@/routes/dashboard"), "DashboardRoute"),
          },
          {
            path: "verifications",
            lazy: () =>
              load(
                () => import("@/routes/verifications"),
                "VerificationQueueRoute",
              ),
          },
          {
            path: "moderation",
            lazy: () =>
              load(() => import("@/routes/moderation"), "ModerationRoute"),
          },
          {
            path: "users",
            lazy: () => load(() => import("@/routes/users"), "UserDirectoryRoute"),
          },
          {
            path: "withdrawals",
            lazy: () =>
              load(() => import("@/routes/withdrawals"), "WithdrawalsRoute"),
          },
          {
            path: "audit-logs",
            lazy: () => load(() => import("@/routes/audit-logs"), "AuditLogRoute"),
          },
          {
            path: "*",
            lazy: () => load(() => import("@/routes/not-found"), "NotFoundRoute"),
          },
        ],
      },
    ],
  },
]);

/**
 * A route module as React Router's `lazy` expects it.
 *
 * The screens export named components rather than a default `Component`, and
 * spelling the mapping once keeps each route entry to a line and the export names
 * checked by the compiler — a typo in a string here would otherwise be a blank
 * screen at runtime.
 */
async function load<K extends string>(
  module: () => Promise<Record<K, ComponentType>>,
  name: K,
) {
  const loaded = await module();
  return { Component: loaded[name] };
}
