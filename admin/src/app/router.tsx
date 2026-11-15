import { createBrowserRouter } from "react-router";

import { DashboardRoute } from "@/routes/dashboard";
import { NotFoundRoute } from "@/routes/not-found";
import { RootLayout } from "@/routes/root-layout";

/**
 * The route table.
 *
 * Every screen is a child of `RootLayout`, so the shell is declared once. A
 * route added here gets the header, the container width and the page padding
 * without repeating any of it.
 */
export const router = createBrowserRouter([
  {
    path: "/",
    element: <RootLayout />,
    children: [
      { index: true, element: <DashboardRoute /> },
      { path: "*", element: <NotFoundRoute /> },
    ],
  },
]);
