import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";

import { Providers } from "@/app/providers";
import { router } from "@/app/router";

import "./index.css";

const container = document.getElementById("root");
if (!container) {
  // A missing mount point means `index.html` and this file disagree, which is a
  // build mistake rather than a runtime condition to recover from.
  throw new Error("No #root element in index.html");
}

createRoot(container).render(
  <StrictMode>
    <Providers>
      <RouterProvider router={router} />
    </Providers>
  </StrictMode>,
);
