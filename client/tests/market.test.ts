import { describe, expect, it } from "vitest";
import type { Wheel } from "../src/net/api";
import type { GameClient, Owned } from "../src/game/GameClient";
import { chosenToSell, readChoice } from "../src/ui/AutoSell";
import type { Market } from "../src/net/protocol";
import { shows } from "../src/ui/Chat";
import { goodsFor, marketFee } from "../src/ui/MarketWindow";
import { powerText } from "../src/ui/tiers";
import { progress } from "../src/ui/WheelWindow";

describe("the market window", () => {
  const names = new Map([["gem", "Gem"], ["sword", "Sword"], ["great_sword", "Great Sword"]]);
  const goods: Market["goods"] = [["sword", 2, 90, 1, 0, 0], ["gem", 0, 5, 10, 4, 3]];
  it("lists what is on offer, and everything else once you search", () => {
    expect(goodsFor("", goods, names).map(([key, tier]) => `${key}${tier}`)).toEqual(["gem0", "sword2"]);
    expect(goodsFor(" SWORD", goods, names).map(([key, tier]) => `${key}${tier}`)).toEqual(["sword2", "great_sword0", "sword0"]);
    expect(goodsFor("axe", goods, names)).toEqual([]);
  });
  it("knows the fee", () => {
    expect([marketFee(800, [2, 100_000]), marketFee(1, [2, 100_000]), marketFee(1e9, [2, 100_000])]).toEqual([16, 1, 100_000]);
  });
});

it("sells at once what somebody ticked, but never what took work or is a treasure", () => {
  const kinds = { blade: { slot: "MAIN_HAND" }, pack: { slot: "BACKPACK" }, arrow: { slot: "AMMO" }, ruby: { gem: {} }, potion: { kind: "POTION" }, hide: {}, heart: { value: 1500 }, exercise_sword: { exercise: "SWORD" } };
  const client = { kinds: new Map(Object.entries(kinds).map(([key, kind]) => [key, { key, kind: "GOODS", value: 5, ...kind }])), isLocked: ({ id }: { id: number }) => id === 99 } as unknown as GameClient;
  const goes = (key: string, more: Partial<Owned> = {}, choice = readChoice(null)) => chosenToSell(client, { key, tier: 0, enchants: [], craft: null, ...more } as Owned, choice);
  expect(Object.keys(kinds).filter((key) => goes(key))).toEqual(["blade", "hide"]);
  expect(Object.keys(kinds).filter((key) => goes(key, {}, { sorts: ["gems", "supplies"], rarity: 0 }))).toEqual(["arrow", "ruby", "potion"]);
  const made = (...craft: number[]) => goes("blade", { craft: [craft[0], craft[1], craft[2], [], craft[3] ? ["ruby"] : [], 1] });
  expect([made(0, 3, 0), made(0, 4, 0), made(1, 0, 0), made(0, 0, 1), made(0, 0, 0, 1), goes("blade", { tier: 1 }), goes("blade", { enchants: [["x", 1, 5]] })]).toEqual([true, false, false, false, false, false, false]);
  expect(readChoice('{"sorts":["gear",4],"rarity":5}')).toEqual({ sorts: ["gear"], rarity: 5 });
  expect(readChoice("[")).toEqual(readChoice('{"sorts":3}'));
});

it("fills the wheel in quarters", () => {
  const spell = { name: "Blow" } as Wheel["classes"][string][number]["spell"];
  const wheel: Wheel = { full: 3000, per_level: 5, bonuses: { STRENGTH: { effect: "POWER", percent: 15 }, LUCK: { effect: "CRIT", percent: 12 } }, classes: {} };
  const slices = [{ attribute: "STRENGTH", spell }, { attribute: "LUCK", spell }];
  expect(progress(wheel, slices, [749, 0, 0, 0, 0, 1500]).map((s) => [s.quarters, s.percent, s.next])).toEqual([[0, 0, 750], [2, 6, 2250]]);
  expect(progress(wheel, slices, [3000, 0, 0, 0, 0, 0])[0]).toMatchObject({ quarters: 4, percent: 15 });
});

it("says what every bonus of the wheel does", () => {
  for (const effect of ["POWER", "HEALTH", "MANA", "GUARD", "HEALING", "CRIT", "DODGE", "CLARITY", "DEADLY", "LIFE_LEECH", "MANA_LEECH", "SPEED"]) {
    expect(powerText(effect, 10)).toMatch(/10%/);
  }
});

it("sorts what is said into channels", () => {
  expect([0, 1, 4].map((tab) => shows(tab, { channel: 4 }))).toEqual([true, false, true]);
  expect(shows(4, { channel: "notice" })).toBe(true);
  expect(shows(4, { channel: "note" })).toBe(false);
});
