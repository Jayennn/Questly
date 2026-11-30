import { ApiError } from "@/lib/api";

/**
 * One sentence for the operator.
 *
 * Every failure that reaches a screen is an `ApiError` — the client normalises
 * `AxiosError`, timeouts and cancellations in one interceptor — so there is no
 * second shape to handle. `message` is shown as the API wrote it: this console is
 * English, and so is the API's prose. Screens that *decide* something branch on
 * `code` instead, because a branch on prose breaks silently when the wording
 * changes.
 */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return "Something went wrong. Try again.";
}

/** The first problem the API recorded against one field, if any. */
export function fieldError(error: unknown, path: string): string | undefined {
  return error instanceof ApiError ? error.fieldError(path) : undefined;
}

/** Whether the refusal was a refusal at all, rather than an unreachable API. */
export function isRefusal(error: unknown, code: string): boolean {
  return error instanceof ApiError && error.code === code;
}
