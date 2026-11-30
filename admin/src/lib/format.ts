/**
 * Display formatters.
 *
 * Dates are rendered with `Intl.DateTimeFormat` rather than by slicing the ISO
 * string: every timestamp in this API is UTC, and an operator reading a queue
 * needs the local time, not the server's.
 */

const dateTime = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

/** An ISO 8601 timestamp in the operator's locale, or an em dash when absent. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : dateTime.format(parsed);
}

/** Whole rupiah with a thousands separator. Amounts arrive as decimal strings. */
export function formatRupiah(value: string | number): string {
  const amount = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(amount)) {
    return String(value);
  }
  return new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(amount);
}

/**
 * `in_progress` → `In progress`.
 *
 * The API's statuses are stable identifiers a client branches on; this is only
 * how they read in a table, so it never feeds a decision.
 */
export function humanize(value: string): string {
  const spaced = value.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}
