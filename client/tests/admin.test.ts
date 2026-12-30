import { describe, expect, it } from "vitest";
import { roundUp } from "../src/admin/LineChart";
import { change, moveDay, story } from "../src/admin/RankingPage";
import { dayName, describe as say, duration, short } from "../src/admin/words";

describe("the staff log in words", () => {
  it("shows what was there before and after", () => {
    expect(say({ level: [1, 20], strength: [10, 4000] })).toBe("level: 1 → 20; strength: 10 → 4,000");
    expect(say({ position: [[48, 46], [45, 45]] })).toBe("position: 48, 46 → 45, 45");
    expect(say({ roles: [[], ["CM", "EDITOR"]] })).toBe("roles: nothing → CM, EDITOR");
  });
  it("shows single facts", () => {
    expect(say({ gave: { item: "Gem", quantity: 3, test: true } })).toBe("gave: 3x Gem (test)");
    expect(say({ to: [45, 45] })).toBe("to: 45, 45");
    expect(say({ kind: "BAN", minutes: null })).toBe("kind: BAN; for good");
    expect(say({ "ended event": "Weekend", kind: "XP" })).toBe("ended event: Weekend; kind: XP");
  });
  it("shows rates", () => {
    const one = [{ level_min: 1, level_max: null, multiplier: 1 }];
    const two = [{ level_min: 1, level_max: 99, multiplier: 3 }, { level_min: 100, level_max: null, multiplier: 1.5 }];
    expect(say({ XP: [one, two] })).toBe("XP: level 1+ ×1 → level 1–99 ×3, level 100+ ×1.5");
  });
});

it("goes through the days of the ranking", () => {
  expect([moveDay("2026-12-28", -7), moveDay("2026-12-28", 7), moveDay("2026-03-01", -1)]).toEqual(["2026-12-21", "2027-01-04", "2026-02-28"]);
  expect(dayName("2026-12-28")).toBe("Mon 28 Dec");
  expect([0, 950, 1_240_000_000].map(short)).toEqual(["0", "950", "1.24B"]);
});

it("points up or down in the ranking", () => {
  expect(change(1_240_000, 0)).toEqual({ by: 1_240_000, text: "1.24M", tone: "up" });
  expect(change(2, 5)).toEqual({ by: -3, text: "3", tone: "down" });
  expect([change(0, 0), change(7, 7)]).toEqual([null, null]);
  expect(story([1500, 1, 0, 0])).toBe("Up 1,500 experience\nUp 1 level");
  expect(story([100, 0, 400, 2])).toBe("Down 300 experience (100 gained, 400 lost by dying)\nDown 2 levels (0 gained, 2 lost by dying)");
});

it("writes durations", () => {
  expect([40, 60, 3900, 90000].map(duration)).toEqual(["40 s", "1 min", "1 h 5 min", "1 d 1 h"]);
});

it("picks round tops for the axis", () => {
  expect([0, 7, 20, 101, 480].map(roundUp)).toEqual([1, 10, 20, 200, 500]);
});
