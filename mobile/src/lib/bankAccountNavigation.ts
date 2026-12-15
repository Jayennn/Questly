import type { Href } from "expo-router";

/**
 * Minimal router surface used by the bank-account flow.
 *
 * Kept small so the navigation transitions (which prevent multi-step stack
 * piling between Profile -> Bank Accounts -> Intro -> New) can be unit-tested
 * without mounting Expo Router.
 */
export interface BankAccountNavigator {
  replace: (href: Href) => void;
  dismissTo: (href: Href) => void;
  back: () => void;
  canGoBack: () => boolean;
}

/**
 * Step 1 -> Step 2: replace the intro notice with the form so the intro screen
 * is never left behind on the back stack.
 */
export function continueFromBankAccountIntro(nav: BankAccountNavigator): void {
  nav.replace("/bank-accounts/new");
}

/**
 * After saving a new bank account: dismiss back to the existing `/bank-accounts`
 * list (or replace into it if reached directly from `/withdraw`) with a fresh
 * `saved` token for the confirmation banner.
 *
 * Never uses `push` or `navigate`, which can stack a duplicate `/bank-accounts`
 * on top of `/bank-accounts/new` and force multiple Back taps to reach Profile.
 */
export function finishNewBankAccountSave(
  nav: BankAccountNavigator,
  savedToken: string = String(Date.now()),
): void {
  nav.dismissTo({
    pathname: "/bank-accounts",
    params: { saved: savedToken },
  });
}

/**
 * Send an unverified user to e-KTP verification without leaving the unusable
 * `/bank-accounts/new` screen on the back stack.
 */
export function openVerificationFromBankAccount(
  nav: BankAccountNavigator,
): void {
  nav.replace("/verification");
}

/**
 * Leave the bank-accounts list in a single step: pop back to the previous
 * screen (Profile or Withdraw), or fall back to Profile on a deep link.
 */
export function leaveBankAccountsList(nav: BankAccountNavigator): void {
  if (nav.canGoBack()) {
    nav.back();
  } else {
    nav.replace("/profile");
  }
}
