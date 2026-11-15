import { Link } from "react-router";

import { Button } from "@/components/ui/button";

/** An unmatched path. A console that renders nothing here reads as broken. */
export function NotFoundRoute() {
  return (
    <div className="flex flex-col items-start gap-4">
      <h1 className="text-2xl font-semibold tracking-tight">Page not found</h1>
      <p className="text-sm text-muted-foreground">
        There is no console screen at this address.
      </p>
      <Button asChild variant="outline">
        <Link to="/">Back to the dashboard</Link>
      </Button>
    </div>
  );
}
