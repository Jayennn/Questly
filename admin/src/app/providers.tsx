import { QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import type { ReactNode } from "react";

import { queryClient } from "@/app/query-client";
import { ThemeProvider } from "@/app/theme-provider";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/lib/auth-provider";

/**
 * Everything that has to wrap the router.
 *
 * Order matters in three places:
 *
 * - The theme provider is outermost because the toast host reads the resolved
 *   theme to pick its own colours.
 * - The auth provider sits inside the query provider because signing out clears
 *   the query cache — it needs the client, and a provider that reached for it
 *   before it existed would be the one place the order matters.
 * - `TooltipProvider` wraps the shell, because the sidebar's collapsed rail is
 *   labelled entirely by tooltips.
 *
 * The devtools are mounted here and nowhere else, so they exist in development
 * and are stripped from a production build by the bundler rather than by a
 * runtime check.
 */
export function Providers({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <TooltipProvider delayDuration={300}>
            {children}
            {/*
             * Bottom-right, lifted clear of the devtools button that sits in that
             * corner: a toast covering the only control that opens the query
             * inspector is a control an operator stops finding.
             */}
            <Toaster
              position="bottom-right"
              closeButton
              offset={{ bottom: 56, right: 16 }}
            />
          </TooltipProvider>
        </AuthProvider>
        <ReactQueryDevtools initialIsOpen={false} buttonPosition="bottom-right" />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
