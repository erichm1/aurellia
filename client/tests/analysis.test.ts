import { quality } from "../src/ui/Hud";
import { describe, expect, it } from "vitest";
import { Analysis, DAMAGE, duration, MINUTES, perHour, splitLoot, splitText, XP } from "../src/game/analysis";
import type { GroupHunt, Hunt, HuntSums } from "../src/net/protocol";
import { facts } from "../src/ui/items";
import { improved, powerText } from "../src/ui/tiers";

const hunt = (seconds: number, xp: number, damage = 0): Hunt => ({ seconds, sums: [xp, 0, 0, damage, 0, 0], kills: [], found: [], used: [], elements: [] });
const MINUTE = 60_000;

describe("the hunt analyser", () => {
  it("counts by the hour, and the first minute as a whole one", () => {
    expect([perHour(1000, 1800), perHour(1000, 5), perHour(0, 0), perHour(-600, 3600)]).toEqual([2000, 60_000, 0, -600]);
    expect([duration(59), duration(61), duration(3725)]).toEqual(["59 s", "1 min 1 s", "1 h 2 min"]);
  });
  it("knows how it went lately and minute by minute", () => {
    const analysis = new Analysis();
    const t0 = 10 * MINUTE;
    // 100 xp in each of ten minutes, then nothing for five
    for (let minute = 1; minute <= 10; minute++) analysis.learn(hunt(minute * 60, minute * 100), null, t0 + minute * MINUTE);
    const end = t0 + 10 * MINUTE;
    expect(analysis.lately(XP, end)).toBe(6000);
    expect(analysis.minutes(XP, end)).toEqual(Array(10).fill(6000));
    expect(analysis.elapsed(analysis.mine, end + 30_000)).toBe(630); // the clock runs on without news
    expect(analysis.lately(XP, end + 5 * MINUTE)).toBe(0);
    expect(analysis.minutes(XP, end + 5 * MINUTE).slice(-6)).toEqual([6000, 0, 0, 0, 0, 0]);
    expect(analysis.lately(DAMAGE, end)).toBe(0);
  });
  it("forgets everything when it begins again, and does not grow for ever", () => {
    const analysis = new Analysis();
    for (let i = 1; i < 5000; i++) analysis.learn(hunt(i * 2, i), null, i * 2000);
    expect((analysis as unknown as { history: unknown[] }).history.length).toBeLessThan(MINUTES * 30 + 40);
    expect(analysis.minutes(XP, 9_998_000)).toHaveLength(MINUTES);
    analysis.learn(hunt(0, 0), null, 10_000_000);
    expect([analysis.lately(XP, 10_000_000), analysis.elapsed(analysis.mine, 10_500_000), analysis.minutes(XP, 10_000_000).length]).toEqual([0, 0, 0]);
  });
  it("shares gains and losses so that everybody ends up with the same", () => {
    const member = (id: number, name: string, loot: number, supplies: number): GroupHunt["members"][number] => [id, name, true, [0, loot, supplies, 0, 0, 0] as HuntSums];
    const members = [member(1, "Ann", 1000, 100), member(2, "Ben", 0, 300), member(3, "Cid", 0, 0)];
    const { total, each, payments } = splitLoot(members);
    expect([total, each]).toEqual([600, 200]);
    expect(payments).toEqual([{ from: "Ann", to: "Ben", gold: 500 }, { from: "Ann", to: "Cid", gold: 200 }]);
    expect(splitText(members, 90)).toContain("Ann gives Ben 500 gold.");
    expect(splitLoot([])).toEqual({ total: 0, each: 0, payments: [] });
    expect(splitLoot([member(1, "Ann", 0, 90), member(2, "Ben", 0, 10)]).payments).toEqual([{ from: "Ben", to: "Ann", gold: 40 }]);
  });
});

it("names leech wherever it turns up, and refining does not make it grow", () => {
  const fang = { key: "fang", name: "Fang", sprite: "", kind: "EQUIPMENT" as const, slot: "MAIN_HAND" as const, attack: 10, weapon_skill: "SWORD", bonuses: { STRENGTH: 4, LIFE_LEECH: 3 } } as Parameters<typeof facts>[0];
  expect(facts(fang)).toEqual(expect.arrayContaining(["Strength +4", "Life leech +3%"]));
  const shop = { refining: { levels: [{ power: 100 }] } } as unknown as Parameters<typeof improved>[1];
  expect(improved(fang, shop, 0, [1, 0, 0, [], [], 0]).bonuses).toEqual({ STRENGTH: 8, LIFE_LEECH: 3 });
  expect([powerText("MANA_LEECH", 5), powerText("LIFE_LEECH", -10)]).toEqual(["5% mana leech: part of your damage comes back as mana", "10% less life leech"]);
});

it("shows a good, a fair and a bad connection", () => {
  expect([0, 40, 41, 200, 201, 900].map(quality)).toEqual(["good", "good", "fair", "fair", "bad", "bad"]);
});
