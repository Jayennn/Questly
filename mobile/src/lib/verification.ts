import type { VerificationView } from "@/lib/types";

/** The length of an Indonesian national identity number. */
export const NIK_LENGTH = 16;
export const MIN_LEGAL_NAME = 3;
export const MAX_LEGAL_NAME = 150;
export const MIN_BIRTH_YEAR = 1900;

/**
 * `DD/MM/YYYY` as it is typed, rebuilt from the digits so a slash the user types
 * lands where it belongs instead of being appended twice.
 */
export function maskBirthDate(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 8);
  return [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4, 8)]
    .filter((part) => part.length > 0)
    .join("/");
}

/**
 * `DD/MM/YYYY` to the `YYYY-MM-DD` the API takes, or null when it is not a real
 * date. Checked by round-tripping through `Date`: 31/02/1990 has the right shape
 * and is not a day, and the server would reject it after a request.
 */
export function toIsoDate(value: string): string | null {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value);
  if (!match) {
    return null;
  }

  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const date = new Date(year, month - 1, day);

  if (
    date.getFullYear() !== year ||
    date.getMonth() !== month - 1 ||
    date.getDate() !== day
  ) {
    return null;
  }
  if (year < MIN_BIRTH_YEAR || date > new Date()) {
    return null;
  }

  return `${match[3]}-${match[2]}-${match[1]}`;
}

/** What a settled submission reads as. */
export function statusLabel(view: VerificationView): string {
  switch (view.status) {
    case "pending":
      return "Pending review";
    case "approved":
      return "Verified";
    case "rejected":
      return "Rejected";
    case "expired":
      return "Expired";
  }
}
