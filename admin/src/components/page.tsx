import { useState, type ReactNode } from "react";
import {
  ChevronLeftIcon,
  ChevronRightIcon,
  CircleAlertIcon,
  CopyIcon,
  InboxIcon,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  Pagination as PaginationNav,
  PaginationContent,
  PaginationItem,
} from "@/components/ui/pagination";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "cn";

/**
 * The pieces every screen shares.
 *
 * One module so the heading scale, the three states a listing can be in, and the
 * shape of a detail sheet are stated once. A screen that writes its own version
 * is a screen that drifts by a few pixels and, worse, invents its own way of
 * reporting an error.
 */

// --------------------------------------------------------------------- header

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight break-words">
          {title}
        </h1>
        {description ? (
          <p className="max-w-3xl text-sm break-words text-muted-foreground">
            {description}
          </p>
        ) : null}
      </div>
      {actions ? (
        <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>
      ) : null}
    </div>
  );
}

// --------------------------------------------------------------------- errors

/**
 * A refusal, or the absence of one.
 *
 * Renders nothing for `null`, so a screen can place it unconditionally and let
 * the state decide. The API's prose is shown as written; `code` and the request
 * id are available for an operator reading a screenshot back to an engineer.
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
  const requestId =
    typeof error === "object" && error !== null && "requestId" in error
      ? error.requestId
      : undefined;

  return (
    <Alert variant="destructive" className={className}>
      <CircleAlertIcon />
      <AlertTitle>{message}</AlertTitle>
      {typeof code === "string" && code.length > 0 ? (
        <AlertDescription className="font-mono text-xs break-all">
          {code}
          {typeof requestId === "string" && requestId.length > 0
            ? ` · request ${requestId}`
            : ""}
        </AlertDescription>
      ) : null}
    </Alert>
  );
}

// --------------------------------------------------------------------- states

/** A queue with nothing in it. Distinct from an error, and from still loading. */
export function EmptyState({
  title = "Nothing here",
  description,
  children,
  className,
}: {
  title?: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <Empty className={cn("border", className)}>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <InboxIcon />
        </EmptyMedia>
        <EmptyTitle>{title}</EmptyTitle>
        {description ? <EmptyDescription>{description}</EmptyDescription> : null}
      </EmptyHeader>
      {children ? <EmptyContent>{children}</EmptyContent> : null}
    </Empty>
  );
}

/** Placeholder rows, shaped like the table they stand in for. */
export function TableSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-2" aria-hidden>
      {Array.from({ length: rows }, (_, index) => (
        <div
          key={index}
          className="flex items-center gap-4 rounded-lg border px-4 py-3"
        >
          <Skeleton className="h-4 w-32 shrink-0" />
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-4 w-20 shrink-0" />
        </div>
      ))}
    </div>
  );
}

/**
 * The three states a listing can be in, rendered the same way everywhere: a
 * refusal, a wait, or an honest empty. Screens place their list as `children`
 * and stop repeating the same ternary chain — which is also how an errored
 * listing stops falling through to an empty table.
 */
export function DataState({
  isPending,
  isError,
  error,
  isEmpty,
  loading,
  empty,
  skeletonRows = 6,
  children,
}: {
  isPending: boolean;
  isError: boolean;
  error: unknown;
  isEmpty: boolean;
  /** The noun being loaded, e.g. `the queue`; rendered as `Loading …`. */
  loading: string;
  empty: ReactNode;
  skeletonRows?: number;
  children: ReactNode;
}) {
  if (isError) {
    return <ErrorNotice error={error} />;
  }
  if (isPending) {
    return (
      <div className="flex flex-col gap-2">
        <span className="sr-only">Loading {loading}…</span>
        <TableSkeleton rows={skeletonRows} />
      </div>
    );
  }
  if (isEmpty) {
    // The empty sentence is the title, not a subtitle under a generic "Nothing
    // here": a queue that says "No accounts have live reports" needs no heading
    // above it repeating that it is empty.
    return <EmptyState title={empty} />;
  }
  return <>{children}</>;
}

// ----------------------------------------------------------------- pagination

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
    <PaginationNav className="mx-0 w-full justify-between">
      <p className="text-sm text-muted-foreground">
        Page {page} of {totalPages}
      </p>
      <PaginationContent>
        <PaginationItem>
          <Button
            variant="outline"
            size="sm"
            onClick={() => onChange(page - 1)}
            disabled={busy || page <= 1}
          >
            <ChevronLeftIcon data-icon="inline-start" />
            Previous
          </Button>
        </PaginationItem>
        <PaginationItem>
          <Button
            variant="outline"
            size="sm"
            onClick={() => onChange(page + 1)}
            disabled={busy || page >= totalPages}
          >
            Next
            <ChevronRightIcon data-icon="inline-end" />
          </Button>
        </PaginationItem>
      </PaginationContent>
    </PaginationNav>
  );
}

// -------------------------------------------------------------------- sheets

/**
 * A detail panel that slides over the listing.
 *
 * The listing stays mounted behind it, which is the point: an operator deciding a
 * row is comparing it with its neighbours, and a full-page detail would replace
 * the queue with one item. The body scrolls, the header and footer stay put.
 */
export function DetailSheet({
  open,
  onOpenChange,
  title,
  description,
  footer,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 p-0 sm:max-w-xl">
        <SheetHeader className="border-b p-4 pr-12">
          <SheetTitle className="break-words">{title}</SheetTitle>
          {description ? (
            <SheetDescription className="break-words">
              {description}
            </SheetDescription>
          ) : null}
        </SheetHeader>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">{children}</div>
        {footer ? (
          <SheetFooter className="border-t p-4">{footer}</SheetFooter>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}

// ---------------------------------------------------------------------- atoms

/** One labelled fact in a definition list. */
export function DetailRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-xs tracking-wide text-muted-foreground uppercase">
        {label}
      </dt>
      <dd
        className={cn(
          // `wrap-anywhere`, not `break-words`: an email or a URL has no space
          // to break at, and `break-words` only helps once the line is already
          // wider than its column — which is how a long address pushes the
          // second column of the grid off the edge of a sheet.
          "min-w-0 text-sm wrap-anywhere",
          mono && "font-mono text-xs",
        )}
      >
        {value}
      </dd>
    </div>
  );
}

/** The grid those facts sit in. */
export function DetailGrid({ children }: { children: ReactNode }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
      {children}
    </dl>
  );
}

/**
 * An identifier, truncated to whatever its column allows, copied in full.
 *
 * Ids are the only handle the audit log stores on a target, so an operator
 * reading one out of a screenshot is a real task: the tooltip and the clipboard
 * hold the whole value, and the cell shows as much as fits. Not a fixed prefix —
 * a provider reference starts with a constant like `withdrawal_`, so the first
 * eight characters of two different payouts are the same eight characters.
 */
export function CopyId({
  value,
  className,
}: {
  value: string | null;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);

  if (value === null) {
    return <span className="text-muted-foreground">—</span>;
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // A clipboard the browser refuses (insecure context, denied permission) is
      // not worth an error toast: the id is still on screen and selectable.
    }
  };

  return (
    <button
      type="button"
      onClick={() => void copy()}
      title={value}
      className={cn(
        "group inline-flex min-w-0 max-w-full items-center gap-1 font-mono text-xs text-muted-foreground transition-colors hover:text-foreground",
        className,
      )}
    >
      {/* 22ch shows a UUID's first two groups — enough to match a row against a
          screenshot — without letting a long reference push a table's columns. */}
      <span className="max-w-[22ch] truncate">{value}</span>
      <CopyIcon className="size-3 shrink-0 opacity-0 transition-opacity group-hover:opacity-100" />
      <span className="sr-only">{copied ? "Copied" : "Copy id"}</span>
    </button>
  );
}
