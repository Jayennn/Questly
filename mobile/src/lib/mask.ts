/**
 * Masking for the private rows on My Profile.
 *
 * The screen holds the real values — they came from the API — and masks them for
 * display until the eye toggle says otherwise. Kept pure and tested because a
 * mask that leaks is silent: an email rendered in full by an off-by-one looks
 * exactly like a mask until someone reads it.
 */

/**
 * `gi***************@gmail.com`: the first two characters of the local part, and
 * stars for the rest.
 *
 * A one-character local part keeps that character and gains a star, so the
 * result is never the original string. A string that is not an address is masked
 * entirely rather than echoed: the caller's intent was "hide this".
 */
export function maskEmail(email: string): string {
  const at = email.indexOf("@");
  if (at <= 0) {
    return email ? "****" : "";
  }

  const local = email.slice(0, at);
  const domain = email.slice(at);
  const visible = Math.min(2, local.length);
  const hidden = Math.max(local.length - visible, 3);

  return `${local.slice(0, visible)}${"*".repeat(hidden)}${domain}`;
}

/**
 * `+628123456****`: everything but the last four characters, then four stars.
 *
 * The tail is what a person recognises their own number by, and it is not enough
 * to dial. The prefix keeps the country code readable so the row is not a row of
 * stars with no meaning.
 */
export function maskPhone(phone: string): string {
  if (!phone) {
    return "";
  }

  const visible = Math.min(10, Math.max(phone.length - 4, 4));
  return `${phone.slice(0, visible)}****`;
}
