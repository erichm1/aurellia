import { describe, expect, it } from "vitest";
import evolution from "../../content/evolution.json";
import gems from "../../content/gems.json";
import items from "../../content/items.json";
import pets from "../../content/pets.json";
import rarities from "../../content/rarities.json";
import recipes from "../../content/recipes.json";
import refining from "../../content/refining.json";
import tileset from "../../content/tileset.json";
import { follow } from "../src/game/movement";
import type { ItemEntry, Workshop } from "../src/net/api";
import { EFFECTS, MOST } from "../src/studio/EffectFields";
import { summed } from "../src/ui/AnvilParts";
import { facts, precious } from "../src/ui/items";
import { enchantEffect, improved, itemLevel, melted, powerText, refineOdds, titled } from "../src/ui/tiers";

const all = items as unknown as ItemEntry[];
const find = (key: string) => all.find((item) => item.key === key)!;
const shop = { refining, rarities, evolution, gems, pets, recipes } as unknown as Workshop;

describe("equipment that was worked on", () => {
  it("has the same name as on the server", () => {
    expect(titled("Blade", 2, [7, 3, 1, [], [], 0])).toBe("Epic Blade II +7 (tier 2)");
    expect(titled("Blade", 0, [0, 0, 3, [], [], 0])).toBe("Awakened Blade");
    expect(titled("Blade")).toBe("Blade");
  });
  it("is stronger by all of it together, but what weakens you does not grow", () => {
    const sword = { ...find("crypt_blade"), attack: 100, bonuses: { STRENGTH: 10, LUCK: -5 } };
    const [plus, rank, stage] = [refining.levels[6].power, rarities.ranks[3].power, evolution.stages[0].power];
    const better = improved(sword, shop, 0, [7, 3, 1, [], [], 0]);
    expect(better.attack).toBe(100 + plus + rank + stage);
    expect(better.bonuses).toEqual({ STRENGTH: Math.ceil((10 * (100 + plus + rank + stage)) / 100), LUCK: -5 });
    expect(improved(sword, shop, 0, [0, 0, 0, [], ["ruby"], 0])).toBe(sword);
  });
  it("is stronger with a higher item level, but takes more to wear", () => {
    const sword = { ...find("crypt_blade"), attack: 100, level_required: 10 };
    const better = improved(sword, shop, 0, [0, 1, 0, [], [], 30]);
    expect([itemLevel(sword), itemLevel(sword, [0, 1, 0, [], [], 30])]).toEqual([10, 30]);
    expect(better.attack).toBe(100 + rarities.ranks[1].power + 20 * rarities.level_power);
    expect(better.level_required).toBe(30 - rarities.ahead);
    expect(improved(sword, shop, 0, [0, 1, 0, [], [], 12]).level_required).toBe(10);
  });
  it("is not sold without asking once it is worth more", () => {
    const made = (craft: [number, number, number, [], string[]]) => precious({ key: "x", craft: [...craft, 0] });
    expect([made([1, 0, 0, [], []]), made([0, 2, 0, [], []]), made([0, 0, 0, [], ["ruby"]]), made([0, 1, 0, [], []]), precious({ key: "x" })]).toEqual([true, true, true, false, false]);
  });
  it("shows odds that add up, with and without protection", () => {
    for (const level of refining.levels) {
      for (const ward of [true, false]) expect(refineOdds(level, ward).reduce((sum, [, percent]) => sum + percent, 0)).toBeCloseTo(100);
      expect(refineOdds(level, true).some(([, , good]) => good === false)).toBe(false);
    }
  });
  it("melts into scrap, and essence if it was rare", () => {
    expect(melted({ ...find("mace"), level_required: 12 }, 0, shop.rarities)).toEqual([{ item: "scrap", quantity: 3 }]);
    expect(melted({ ...find("mace"), level_required: 1 }, 5, shop.rarities)[1]).toEqual({ item: "vivid_essence", quantity: 30 });
    expect(summed([{ item: "a", quantity: 1 }, { item: "a", quantity: 2 }])).toEqual([{ item: "a", quantity: 3 }]);
  });
});

it("has words for everything gems, bonuses, pets and ascension do", () => {
  const bonuses = [...shop.rarities.affixes, ...shop.pets.flatMap((pet) => pet.bonuses), ...all.flatMap((item) => (item.gem ? [item.gem.weapon, item.gem.armor] : []))];
  for (const bonus of bonuses) expect(enchantEffect(bonus, 7)).toMatch(/^[^_]*7[^_]*$/);
  for (const { powers } of evolution.ascensions) for (const { effect, percent } of powers) expect(powerText(effect, percent)).toContain(`${percent}%`);
  expect(Object.keys(MOST).sort()).toEqual([...Object.keys(EFFECTS), "RIDE"].sort());
  expect(facts(find("ruby"))).toEqual(["In a weapon: 5% more damage, as fire", "In anything else: 4% less fire damage"]);
  for (const pet of pets) expect(tileset.looks).toHaveProperty(pet.look.sprite);
});

describe("a pet", () => {
  it("starts behind its owner and never falls more than a tile behind", () => {
    let pet = follow(null, { x: 5, y: 5, direction: 2 });
    expect([pet.x, pet.y]).toEqual([4, 5]);
    for (let i = 1; i <= 40; i++) {
      pet = follow(pet, { x: 5 + i / 10, y: 5, direction: 2 });
      expect(5 + i / 10 - pet.x).toBeLessThanOrEqual(1.0001);
    }
    expect(pet).toMatchObject({ direction: 2, moving: true });
    pet = follow(pet, { x: 9, y: 5, direction: 6 });
    expect(pet.moving).toBe(false);
    expect(follow(pet, { x: 8.2, y: 5, direction: 6 }).x).toBe(pet.x); // it waits while its owner turns back
  });
  it("comes along when its owner is suddenly somewhere else", () => {
    const pet = follow(follow(null, { x: 5, y: 5, direction: 0 }), { x: 900, y: 40, direction: 4 });
    expect([pet.x, pet.y]).toEqual([900, 39]);
  });
});
