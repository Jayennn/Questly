import { createBrowserRouter } from "react-router";

import { RequireAuth } from "@/app/require-auth";
import { AuditLogRoute } from "@/routes/audit-logs";
import { DashboardRoute } from "@/routes/dashboard";
import { LoginRoute } from "@/routes/login";
import { ModerationRoute } from "@/routes/moderation";
import { NotFoundRoute } from "@/routes/not-found";
import { RootLayout } from "@/routes/root-layout";
import { UserDirectoryRoute } from "@/routes/users";
import { VerificationQueueRoute } from "@/routes/verifications";
import { WithdrawalsRoute } from "@/routes/withdrawals";

/**
 * The route table.
 *
 * Two shapes, deliberately: `/login` is public and renders without the shell, and
 * everything else hangs off `RequireAuth` → `RootLayout`. A screen added under
 * that parent is guarded by existing, so there is no second list of protected
 * paths to keep in step.
 */
export const router = createBrowserRouter([
  { path: "/login", element: <LoginRoute /> },
  {
    path: "/",
    element: <RequireAuth />,
    children: [
      {
        element: <RootLayout />,
        children: [
          { index: true, element: <DashboardRoute /> },
          { path: "verifications", element: <VerificationQueueRoute /> },
          { path: "moderation", element: <ModerationRoute /> },
          { path: "users", element: <UserDirectoryRoute /> },
          { path: "withdrawals", element: <WithdrawalsRoute /> },
          { path: "audit-logs", element: <AuditLogRoute /> },
          { path: "*", element: <NotFoundRoute /> },
        ],
      },
    ],
  },
]);
