import { Link, Outlet } from "react-router";

import { Button } from "@/components/ui/button";

/**
 * The shell every page renders inside.
 *
 * A layout route rather than a component each page imports: navigation stays
 * mounted across route changes, so the header does not flash and the scroll
 * position of the page body is the only thing that resets.
 */
export function RootLayout() {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center gap-6 px-6">
          <Link to="/" className="text-sm font-semibold tracking-tight">
            Questly Admin
          </Link>
          <nav className="flex items-center gap-1 text-sm">
            <Button asChild variant="ghost" size="sm">
              <Link to="/">Dashboard</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
