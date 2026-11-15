import { useQuery } from "@tanstack/react-query";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ApiError, request } from "@/lib/api";

/**
 * Dashboard.
 *
 * Currently a single live read, and that is deliberate: it is the cheapest
 * thing that proves the whole client stack end to end — the router renders it,
 * Tailwind styles it, TanStack Query fetches through the dev proxy, and the
 * backend's response reaches the screen. The real console replaces the body of
 * this file; nothing else has to change.
 */
export function DashboardRoute() {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => request<{ status: string }>("/health/"),
  });

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="text-sm text-muted-foreground">
          Questly operations console.
        </p>
      </div>

      <Card className="max-w-md">
        <CardHeader>
          <CardTitle>API</CardTitle>
          <CardDescription>
            <code className="text-xs">GET /api/v1/health/</code>, through the dev
            proxy.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex items-center gap-2 text-sm">
          {health.isPending && (
            <Badge variant="outline">Checking…</Badge>
          )}

          {health.isSuccess && (
            <>
              <Badge variant="secondary">Reachable</Badge>
              <span className="text-muted-foreground">
                {health.data.status}
              </span>
            </>
          )}

          {health.isError && (
            <>
              <Badge variant="destructive">Unreachable</Badge>
              <span className="text-muted-foreground">
                {describeError(health.error)}
              </span>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/**
 * One sentence for the operator.
 *
 * Every failure reaching a screen is an `ApiError` — the client normalises
 * `AxiosError`, timeouts and cancellations in one interceptor — so there is no
 * second shape to handle here. `message` is shown as the API wrote it: this
 * console is English, and so is the API's prose. Screens that *decide*
 * something branch on `code` instead, because a branch on prose breaks silently
 * when the wording changes.
 */
function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return "Something went wrong. Try again.";
}
