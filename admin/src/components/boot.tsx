import { Spinner } from "@/components/ui/spinner";

/**
 * What the browser shows while the first screen's chunk arrives.
 *
 * Every screen is lazy, so a cold load has nothing to render until its chunk
 * lands. Without this, React Router warns and paints nothing — a blank white page
 * for as long as the download takes.
 */
export function Boot() {
  return (
    <div className="grid min-h-svh place-items-center">
      <Spinner className="size-5 text-muted-foreground" />
      <span className="sr-only">Loading the console…</span>
    </div>
  );
}
