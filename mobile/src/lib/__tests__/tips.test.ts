import { expect, it } from "@jest/globals";

import { showTip, tipError } from "@/lib/tips";

it("only offers tipping to the giver after completion", () => {
  expect(showTip({ my_role: "quest_giver", status: "completed" })).toBe(true);
  expect(showTip({ my_role: "quest_giver", status: "paid" })).toBe(true);
  expect(showTip({ my_role: "quest_giver", status: "in_progress" })).toBe(false);
  expect(showTip({ my_role: "accepted_adventurer", status: "paid" })).toBe(false);
  expect(showTip({ my_role: "viewer", status: "completed" })).toBe(false);
});

it("accepts whole rupiah through the available balance", () => {
  for (const value of ["", "-1", "0", "1.5", "2e3", "5001", "1000000000000"]) {
    expect(tipError(value, 5000)).toBeDefined();
  }
  expect(tipError("5000", 5000)).toBeUndefined();
  expect(tipError("123", 5000)).toBeUndefined();
});
