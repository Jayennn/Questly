import { describe, expect, it, jest } from "@jest/globals";
import type { Href } from "expo-router";

import {
  type AppNavigator,
  goBackOrReplace,
  replaceAuthStep,
  resetToRoot,
  returnToHomeTab,
  switchTab,
} from "../navigation";

function pathnameOf(href: Href): string {
  return typeof href === "string" ? href : String(href.pathname);
}

/**
 * In-memory stack matching Expo Router's Stack navigator semantics for
 * `push`, `replace`, `navigate`, `dismissTo`, `dismissAll`, `canDismiss`,
 * `back`, and `canGoBack`.
 */
function createMockStack(initial: string[]) {
  const stack = [...initial];

  const nav: AppNavigator & { push: (href: Href) => void } = {
    push: (href) => {
      stack.push(pathnameOf(href));
    },
    replace: (href) => {
      const next = pathnameOf(href);
      if (stack.length === 0) {
        stack.push(next);
      } else {
        stack[stack.length - 1] = next;
      }
    },
    navigate: (href) => {
      const next = pathnameOf(href);
      const existing = stack.indexOf(next);
      if (existing >= 0) {
        stack.splice(existing + 1);
      } else {
        stack.push(next);
      }
    },
    dismissTo: (href) => {
      const target = pathnameOf(href);
      const existing = stack.indexOf(target);
      if (existing >= 0) {
        stack.splice(existing + 1);
      } else if (stack.length > 0) {
        stack[stack.length - 1] = target;
      } else {
        stack.push(target);
      }
    },
    dismissAll: () => {
      if (stack.length > 1) {
        stack.splice(1);
      }
    },
    canDismiss: () => stack.length > 1,
    back: () => {
      if (stack.length > 1) {
        stack.pop();
      }
    },
    canGoBack: () => stack.length > 1,
  };

  return { nav, stack };
}

describe("navigation", () => {
  describe("resetToRoot (auth boundaries)", () => {
    it("clears the entire signed-out stack before entering /(tabs)", () => {
      const { nav, stack } = createMockStack([
        "/welcome",
        "/login",
        "/verify-otp",
      ]);

      resetToRoot(nav, "/(tabs)");

      expect(stack).toEqual(["/(tabs)"]);
      expect(nav.canGoBack()).toBe(false);
    });

    it("clears the entire signed-in stack when signing out from /my-profile", () => {
      const { nav, stack } = createMockStack(["/(tabs)", "/my-profile"]);

      resetToRoot(nav, "/welcome");

      expect(stack).toEqual(["/welcome"]);
      expect(nav.canGoBack()).toBe(false);
    });

    it("does not call dismissAll when already on a single-screen stack", () => {
      const dismissAll = jest.fn();
      const replace = jest.fn();

      resetToRoot(
        { canDismiss: () => false, dismissAll, replace },
        "/(tabs)",
      );

      expect(dismissAll).not.toHaveBeenCalled();
      expect(replace).toHaveBeenCalledWith("/(tabs)");
    });
  });

  describe("replaceAuthStep (login <-> register -> verify-otp)", () => {
    it("never piles intermediate auth screens when switching or advancing", () => {
      const { nav, stack } = createMockStack(["/welcome"]);

      nav.push("/login");
      replaceAuthStep(nav, "/register");
      replaceAuthStep(nav, "/login");
      replaceAuthStep(nav, {
        pathname: "/verify-otp",
        params: { email: "a@b.com" },
      });

      expect(stack).toEqual(["/welcome", "/verify-otp"]);
    });
  });

  describe("returnToHomeTab (top-up / withdraw completion)", () => {
    it("dismisses /top-up back to the existing /(tabs) without duplicating it", () => {
      const { nav, stack } = createMockStack(["/(tabs)", "/top-up"]);

      returnToHomeTab(nav);

      expect(stack).toEqual(["/(tabs)"]);
      expect(nav.canGoBack()).toBe(false);
    });

    it("dismisses /withdraw back to the existing /(tabs) without duplicating it", () => {
      const { nav, stack } = createMockStack(["/(tabs)", "/withdraw"]);

      returnToHomeTab(nav);

      expect(stack).toEqual(["/(tabs)"]);
      expect(nav.canGoBack()).toBe(false);
    });

    it("replaces into /(tabs) when /top-up was opened via deep link", () => {
      const { nav, stack } = createMockStack(["/top-up"]);

      returnToHomeTab(nav);

      expect(stack).toEqual(["/(tabs)"]);
    });
  });

  describe("goBackOrReplace", () => {
    it("pops when history exists", () => {
      const { nav, stack } = createMockStack(["/(tabs)", "/top-up"]);

      goBackOrReplace(nav, "/(tabs)");

      expect(stack).toEqual(["/(tabs)"]);
    });

    it("replaces with fallback on a deep-linked screen", () => {
      const { nav, stack } = createMockStack(["/withdraw"]);

      goBackOrReplace(nav, "/(tabs)");

      expect(stack).toEqual(["/(tabs)"]);
    });
  });

  describe("switchTab", () => {
    it("uses navigate rather than push for sibling tabs", () => {
      const navigate = jest.fn();

      switchTab({ navigate }, "/(tabs)/history");
      switchTab({ navigate }, "/(tabs)/explore");

      expect(navigate).toHaveBeenNthCalledWith(1, "/(tabs)/history");
      expect(navigate).toHaveBeenNthCalledWith(2, "/(tabs)/explore");
    });
  });
});
