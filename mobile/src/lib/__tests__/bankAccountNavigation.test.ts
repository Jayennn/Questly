import { describe, expect, it, jest } from "@jest/globals";
import type { Href } from "expo-router";

import {
  type BankAccountNavigator,
  continueFromBankAccountIntro,
  finishNewBankAccountSave,
  leaveBankAccountsList,
  openVerificationFromBankAccount,
} from "../bankAccountNavigation";

interface StackEntry {
  pathname: string;
  params?: Record<string, string>;
}

function normalizeHref(href: Href): StackEntry {
  if (typeof href === "string") {
    return { pathname: href };
  }
  const params: Record<string, string> = {};
  if (href.params) {
    for (const [key, value] of Object.entries(href.params)) {
      if (value !== undefined) {
        params[key] = String(value);
      }
    }
  }
  return {
    pathname: String(href.pathname),
    params: Object.keys(params).length > 0 ? params : undefined,
  };
}

/**
 * Minimal in-memory stack mirroring Expo Router's Stack semantics for
 * `push`, `replace`, `dismissTo`, `back`, and `canGoBack`.
 */
function createStackNavigator(initial: string[]) {
  const stack: StackEntry[] = initial.map((pathname) => ({ pathname }));

  const nav: BankAccountNavigator & { push: (href: Href) => void } = {
    push: (href) => {
      stack.push(normalizeHref(href));
    },
    replace: (href) => {
      const entry = normalizeHref(href);
      if (stack.length === 0) {
        stack.push(entry);
      } else {
        stack[stack.length - 1] = entry;
      }
    },
    dismissTo: (href) => {
      const target = normalizeHref(href);
      const existingIndex = stack.findIndex(
        (item) => item.pathname === target.pathname,
      );
      if (existingIndex >= 0) {
        stack.splice(existingIndex + 1);
        stack[existingIndex] = target;
      } else if (stack.length > 0) {
        stack[stack.length - 1] = target;
      } else {
        stack.push(target);
      }
    },
    back: () => {
      if (stack.length > 1) {
        stack.pop();
      }
    },
    canGoBack: () => stack.length > 1,
  };

  return { nav, stack };
}

describe("bankAccountNavigation", () => {
  it("replaces intro with the new bank account form instead of pushing", () => {
    const replace = jest.fn();
    const dismissTo = jest.fn();
    const back = jest.fn();
    const nav: BankAccountNavigator = {
      replace,
      dismissTo,
      back,
      canGoBack: () => true,
    };

    continueFromBankAccountIntro(nav);

    expect(replace).toHaveBeenCalledTimes(1);
    expect(replace).toHaveBeenCalledWith("/bank-accounts/new");
    expect(dismissTo).not.toHaveBeenCalled();
    expect(back).not.toHaveBeenCalled();
  });

  it("dismisses back to /bank-accounts with the saved token after saving", () => {
    const replace = jest.fn();
    const dismissTo = jest.fn();
    const back = jest.fn();
    const nav: BankAccountNavigator = {
      replace,
      dismissTo,
      back,
      canGoBack: () => true,
    };

    finishNewBankAccountSave(nav, "1700000000000");

    expect(dismissTo).toHaveBeenCalledTimes(1);
    expect(dismissTo).toHaveBeenCalledWith({
      pathname: "/bank-accounts",
      params: { saved: "1700000000000" },
    });
    expect(replace).not.toHaveBeenCalled();
    expect(back).not.toHaveBeenCalled();
  });

  it("replaces /bank-accounts/new when sending an unverified user to verification", () => {
    const replace = jest.fn();
    const nav: BankAccountNavigator = {
      replace,
      dismissTo: jest.fn(),
      back: jest.fn(),
      canGoBack: () => true,
    };

    openVerificationFromBankAccount(nav);

    expect(replace).toHaveBeenCalledWith("/verification");
  });

  it("returns directly to Profile in one back press after saving from Profile -> Bank Accounts", () => {
    const { nav, stack } = createStackNavigator(["/(tabs)/profile"]);

    nav.push("/bank-accounts");
    nav.push("/bank-accounts/intro");
    continueFromBankAccountIntro(nav);
    expect(stack.map((s) => s.pathname)).toEqual([
      "/(tabs)/profile",
      "/bank-accounts",
      "/bank-accounts/new",
    ]);

    finishNewBankAccountSave(nav, "save-1");
    expect(stack).toEqual([
      { pathname: "/(tabs)/profile" },
      { pathname: "/bank-accounts", params: { saved: "save-1" } },
    ]);

    // A single Back press (header or Android hardware back) returns straight to Profile.
    leaveBankAccountsList(nav);
    expect(stack.map((s) => s.pathname)).toEqual(["/(tabs)/profile"]);
  });

  it("replaces into /bank-accounts without leaving intro/new when entered from /withdraw", () => {
    const { nav, stack } = createStackNavigator(["/(tabs)", "/withdraw"]);

    nav.push("/bank-accounts/intro");
    continueFromBankAccountIntro(nav);
    finishNewBankAccountSave(nav, "save-2");

    expect(stack).toEqual([
      { pathname: "/(tabs)" },
      { pathname: "/withdraw" },
      { pathname: "/bank-accounts", params: { saved: "save-2" } },
    ]);

    leaveBankAccountsList(nav);
    expect(stack.map((s) => s.pathname)).toEqual(["/(tabs)", "/withdraw"]);
  });

  it("falls back to replacing with /profile when /bank-accounts was deep-linked", () => {
    const { nav, stack } = createStackNavigator(["/bank-accounts"]);

    leaveBankAccountsList(nav);
    expect(stack.map((s) => s.pathname)).toEqual(["/profile"]);
  });
});
