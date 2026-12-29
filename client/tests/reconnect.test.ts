import { expect, it } from "vitest";
import { size } from "../src/admin/words";
import { canComeBack, waitBefore } from "../src/game/reconnect";

it("comes back only when that can help", () => {
  expect([1000, 1001, 1006, 1011, 4005].every(canComeBack)).toBe(true); // lost, or a restart
  expect([4000, 4001, 4002, 4003, 4004, 4006, 4007].some(canComeBack)).toBe(false); // the server's decision
});

it("waits longer each time, and not everybody equally long", () => {
  expect([0, 1, 2, 3, 4, 50].map((attempt) => waitBefore(attempt, 0))).toEqual([1, 2, 4, 6, 10, 10]);
  expect(waitBefore(0, 0.99)).toBe(3);
});

it("writes sizes", () => {
  expect([100, 5000, 3_500_000].map(size)).toEqual(["1 KB", "5 KB", "3.3 MB"]);
});
