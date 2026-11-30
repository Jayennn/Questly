import { QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import type { ReactNode } from "react";

import { queryClient } from "@/app/query-client";
import { AuthProvider } from "@/lib/auth-provider";

/**
 * Everything that has to wrap the router.
 *
 * The auth provider sits inside the query provider because signing out clears the
 * query cache — it needs the client, and a provider that reached for it before it
 * existed would be the one place the order matters.
 *
 * The devtools are mounted here and nowhere else, so they exist in development
 * and are stripped from a production build by the bundler rather than by a
 * runtime check.
 */
export function Providers({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>{children}</AuthProvider>
      <ReactQueryDevtools initialIsOpen={false} buttonPosition="bottom-left" />
    </QueryClientProvider>
  );
}
