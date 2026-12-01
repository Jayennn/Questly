import { cn } from "cn";

/**
 * The title block every screen starts with.
 *
 * One component so the heading scale and the gap under it are stated once; a
 * screen that writes its own `<h1>` is a screen that drifts by a few pixels.
 */
export function PageHeader({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description ? (
          <p className="max-w-2xl text-sm text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {children ? <div className="flex items-center gap-2">{children}</div> : null}
    </div>
  );
}

/**
 * A refusal, or the absence of one.
 *
 * Renders nothing for `null`, so a screen can place it unconditionally and let
 * the state decide. The API's prose is shown as written; `code` is available for
 * an operator reading a screenshot back to an engineer.
 */
export function ErrorNotice({
  error,
  className,
}: {
  error: unknown;
  className?: string;
}) {
  if (!error) {
    return null;
  }

  const message =
    error instanceof Error ? error.message : "Something went wrong. Try again.";
  const code =
    typeof error === "object" && error !== null && "code" in error
      ? error.code
      : undefined;
  // The id the operator quotes when reporting a failure. Shown beside the code
  // because that is where they already look for the machine-readable half.
  const requestId =
    typeof error === "object" && error !== null && "requestId" in error
      ? error.requestId
      : undefined;

  return (
    <div
      role="alert"
      className={cn(
        "rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive",
        className,
      )}
    >
      {message}
      {typeof code === "string" && code.length > 0 ? (
        <span className="ml-2 font-mono text-xs opacity-70">{code}</span>
      ) : null}
      {typeof requestId === "string" && requestId.length > 0 ? (
        <span
          className="ml-2 font-mono text-xs opacity-70"
          title="Request id — quote this when reporting the failure"
        >
          {requestId}
        </span>
      ) : null}
    </div>
  );
}

/** A queue with nothing in it. Distinct from an error, and from still loading. */
export function EmptyState({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
      {children}
    </div>
  );
}

/**
 * Previous/next paging.
 *
 * The API pages every listing the same way (`page`, `page_size`,
 * `total_pages`), so one control serves all of them. It is hidden when there is
 * nothing to page, which keeps a single-page queue from carrying dead buttons.
 */
export function Pagination({
  page,
  totalPages,
  onChange,
  busy = false,
}: {
  page: number;
  totalPages: number;
  onChange: (page: number) => void;
  busy?: boolean;
}) {
  if (totalPages <= 1) {
    return null;
  }

  return (
    <div className="flex items-center justify-between gap-3 text-sm text-muted-foreground">
      <span>
        Page {page} of {totalPages}
      </span>
      <div className="flex items-center gap-2">
        <button
          type="button"
          className="rounded-lg border px-2 py-1 disabled:opacity-50"
          onClick={() => onChange(page - 1)}
          disabled={busy || page <= 1}
        >
          Previous
        </button>
        <button
          type="button"
          className="rounded-lg border px-2 py-1 disabled:opacity-50"
          onClick={() => onChange(page + 1)}
          disabled={busy || page >= totalPages}
        >
          Next
        </button>
      </div>
    </div>
  );
}
