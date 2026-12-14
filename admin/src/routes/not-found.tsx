import { Link } from "react-router";

import { PageHeader } from "@/components/page";
import { Button } from "@/components/ui/button";

/** An unmatched path. A console that renders nothing here reads as broken. */
export function NotFoundRoute() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Page not found"
        description="There is no console screen at this address."
      />
      <Button asChild variant="outline" className="self-start">
        <Link to="/">Back to the dashboard</Link>
      </Button>
    </div>
  );
}
