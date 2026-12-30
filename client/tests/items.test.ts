import { describe, expect, it } from "vitest";
import enchants from "../../content/enchants.json";
import forge from "../../content/forge.json";
import items from "../../content/items.json";
import tileset from "../../content/tileset.json";
import { itemAction } from "../src/game/GameClient";
import type { EnchantEntry, ForgeRules, ItemEntry, ItemKind } from "../src/net/api";
import { SLOTS } from "../src/net/protocol";
import { coinWords, facts, SKILL_NAMES, SLOT_NAMES } from "../src/ui/items";
import { enchantEffect, improved, mostTiers, serves, tierEffect, tierPrice, timeLeft } from "../src/ui/tiers";

const all = items as unknown as ItemEntry[];
const find = (key: string) => all.find((item) => item.key === key)!;

describe("items", () => {
  it("all have a picture, a known slot and a known skill", () => {
    for (const item of all) {
      expect(tileset.items, item.key).toHaveProperty(item.sprite);
      if (item.slot) expect(SLOTS).toContain(item.slot);
      if (item.weapon_skill) expect(SKILL_NAMES).toHaveProperty(item.weapon_skill);
    }
    expect(Object.keys(SLOT_NAMES).sort()).toEqual([...SLOTS].sort());
  });

  it("are described in words", () => {
    expect(facts(find("hunting_bow"))).toEqual([
      "Weapon, two-handed",
      "Attack 11",
      "Distance skill, range 9",
      "Shoots arrows",
      "Needs level 8",
      "Only for ranger",
    ]);
    expect(facts(find("ward_pendant"))).toContain("Fire damage -10%");
    expect(facts(find("worm"))).toEqual([]);
  });

  it("are used like spells, unless they are worn or sold", () => {
    expect(itemAction(find("health_potion") as ItemKind)).toMatchObject({ id: "item:health_potion", group: "POTION", target: "SELF" });
    expect(itemAction(find("fire_rune") as ItemKind)).toMatchObject({ group: "ATTACK", target: "SPOT", item: "fire_rune" });
    expect(itemAction(find("mace") as ItemKind)).toBeNull();
    expect(itemAction(undefined)).toBeNull();
  });
});

describe("tiers and enchantments", () => {
  const rules = forge as ForgeRules;
  const sword = find("crypt_blade");

  it("adds power and never changes the original", () => {
    expect(improved(sword, { forge: rules }, 0)).toBe(sword);
    expect(improved(sword, { forge: rules }, 10).attack).toBe(Math.ceil(sword.attack! * 1.5));
    expect(improved(sword, { forge: rules }, 99).attack).toBe(improved(sword, { forge: rules }, rules.tiers.length).attack); // there used to be more
    expect(tierEffect(sword, 1, rules)).toBe("0.5% chance to hit for 60% more");
    expect(tierEffect(find("crypt_plate"), 0, rules)).toBeNull();
  });

  it("asks a price that fits the class", () => {
    expect(mostTiers(find("short_sword"), rules)).toBe(2);
    expect(mostTiers(find("worm"), rules)).toBe(0);
    expect(tierPrice(sword, 1, 0, rules)).toEqual({ gold: 4000, items: [{ item: "star_shard", quantity: 5 }] });
    expect(tierPrice(sword, 2, 2, rules).items).toContainEqual({ item: "star_core", quantity: 2 });
  });

  it("has words for every enchantment", () => {
    for (const enchant of enchants as EnchantEntry[]) {
      for (const { value } of enchant.levels) expect(enchantEffect(enchant, value)).toMatch(/\d/);
      expect(enchantEffect(enchant, 1)).not.toMatch(/undefined|null/);
    }
    expect([timeLeft(59), timeLeft(3600), timeLeft(5000)]).toEqual(["1 min", "1 h", "1 h 24 min"]);
  });
});

describe("coins", () => {
  it("are exchanged a hundred at a time", () => {
    expect(coinWords(0)).toBe("0 gold");
    expect(coinWords(99)).toBe("99 gold");
    expect(coinWords(100)).toBe("1 platinum");
    expect(coinWords(10_000)).toBe("1 crystal");
    expect(coinWords(1_000_000)).toBe("1 purple");
    expect(coinWords(2_345_678)).toBe("2 purple, 34 crystal, 56 platinum, 78 gold");
    expect(coinWords(10 ** 15)).toBe("1,000,000,000 purple");
  });

  it("have a picture each", () => {
    for (const sprite of ["coins", "silver_coins", "crystal_coins", "purple_coins"]) expect(tileset.items).toHaveProperty(sprite);
  });
});

describe("what is of use to whoever wears it", () => {
  const kind = (key: string) => all.find((item) => item.key === key)!;
  const skill = (target: string) => ({ effect: "SKILL", target });
  const attribute = (target: string) => ({ effect: "ATTRIBUTE", target });

  it("is only what goes with a weapon", () => {
    expect(["SWORD", "AXE", "DISTANCE"].map((target) => serves(kind("riven_blade"), skill(target)))).toEqual([true, false, false]);
    expect(["STRENGTH", "DEXTERITY", "INTELLIGENCE", "LUCK"].map((target) => serves(kind("riven_fists"), attribute(target)))).toEqual([true, true, false, true]);
    expect(serves(kind("riven_bow"), { effect: "DAMAGE", target: "FIRE" })).toBe(true);
  });
  it("is what suits the class, and anything on what everybody can wear", () => {
    expect([serves(kind("mystic_robe"), attribute("INTELLIGENCE")), serves(kind("mystic_robe"), attribute("STRENGTH"))]).toEqual([true, false]);
    expect([serves(kind("scout_hood"), skill("AXE")), serves(kind("riven_helm"), skill("AXE"))]).toEqual([false, true]);
  });
});
