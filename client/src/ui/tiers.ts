// What tiers, refining, rarity, gems and enchantments do, in numbers and words. The numbers follow server/game/gear.py.
import type { Bonus, ForgeRules, ItemEntry, Workshop } from "../net/api";
import { capital } from "./words";

export type Enchanted = [key: string, level: number, secondsLeft: number];
/** What makes an item different from others of its kind, besides its tier. Null for something plain. */
export type Craft = [plus: number, rarity: number, stage: number, affixes: [key: string, value: number][], gems: string[], level: number] | null;
/** Something plain. The last number is the item level, which only rare things have. */
export const PLAIN: Exclude<Craft, null> = [0, 0, 0, [], [], 0];

/** In the order of the server's numbers. */
export const RARITIES = ["Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic"];
export const STAGES = ["I", "II", "III", "Awakened"];
export const MOST_PLUS = 15;
/** Everything you wear except ammunition and backpacks. */
export const WEARABLE = ["HEAD", "NECK", "MAIN_HAND", "CHEST", "OFF_HAND", "RING", "LEGS", "FEET"];

export const STRENGTHS = ["Minor", "Greater", "Grand"];
/** What the highest tier of something you wear can do, by where it is worn. */
const TIER_EFFECTS: Record<string, string> = {
  MAIN_HAND: "chance to hit for 60% more",
  CHEST: "chance to dodge an attack",
  HEAD: "chance to halve the wait after a spell",
};
export const CLASSES = ["No tiers", "Class 1", "Class 2", "Class 3", "Class 4"];
export const IMPROVABLE = ["MAIN_HAND", "OFF_HAND", "HEAD", "CHEST", "LEGS", "FEET"];

/** The full name of an item, as the server writes it. */
export function titled(name: string, tier = 0, craft: Craft = null): string {
  const [plus, rarity, stage] = craft ?? PLAIN;
  const evolved = stage === 3 ? `${STAGES[3]} ${name}` : stage ? `${name} ${STAGES[stage]}` : name;
  return [rarity && RARITIES[rarity], evolved, plus && `+${plus}`, tier && `(tier ${tier})`].filter(Boolean).join(" ");
}

/** What items can have among their own bonuses besides attributes, in percent. It does not grow with refining. */
export const LEECHES = ["LIFE_LEECH", "MANA_LEECH"];

/** The highest tier an item can reach. */
export const mostTiers = (kind: ItemEntry | undefined, forge: ForgeRules) => (kind?.tier_class ? Math.min(forge.most[kind.tier_class - 1], forge.tiers.length) : 0);

/** What reaching a tier costs. */
export function tierPrice(kind: ItemEntry, tier: number, cores: number, forge: ForgeRules) {
  const step = forge.tiers[tier - 1];
  return { gold: step.gold * forge.cost[kind.tier_class! - 1], items: [{ item: forge.dust, quantity: step.dust }, { item: forge.core, quantity: cores }].filter((i) => i.quantity) };
}

/** The power of the last step reached, in percent. */
const power = (steps: { power: number }[] | undefined, reached: number) => (reached && steps?.length ? steps[Math.min(reached, steps.length) - 1].power : 0);

/** Decides how strong its bonuses are. That of common things is the usual one of their kind. */
export const itemLevel = (kind: ItemEntry, craft: Craft = null) => Math.max(craft?.[5] ?? 0, kind.level_required ?? 1);

/** An item with everything that was done to it, and the level it takes to wear it. Rules that are left out add nothing. */
export function improved<T extends ItemEntry>(kind: T, shop: Partial<Workshop> | null, tier: number, craft: Craft = null): T {
  const [plus, rarity, stage] = craft ?? PLAIN;
  const [level, usual, rules] = [itemLevel(kind, craft), kind.level_required ?? 1, shop?.rarities];
  const more = power(shop?.refining?.levels, plus) + power(shop?.evolution?.stages, stage) + (rules?.ranks[rarity]?.power ?? 0) + (rules?.level_power ?? 0) * (level - usual);
  const all = more + power(shop?.forge?.tiers, tier);
  const needed = Math.max(usual, level - (rules?.ahead ?? Infinity));
  if (!all && needed === usual) return kind;
  const grow = (value = 0, percent = all) => Math.ceil((value * (100 + percent)) / 100);
  const bonuses = Object.fromEntries(Object.entries(kind.bonuses ?? {}).map(([key, value]) => [key, value > 0 && !LEECHES.includes(key) ? grow(value, more) : value]));
  return { ...kind, level_required: needed, attack: grow(kind.attack), armor: grow(kind.armor), bonuses };
}

/** What a gem does in some item. */
export const gemEffect = (gem: ItemEntry, slot: string | undefined): Bonus => gem.gem![slot === "MAIN_HAND" ? "weapon" : "armor"];

/** The attributes and skills that go with each kind of weapon, and what each class is good at. */
const WEAPONS: Record<string, string[]> = { SWORD: ["STRENGTH", "SWORD"], AXE: ["STRENGTH", "AXE"], CLUB: ["STRENGTH", "CLUB"], MELEE: ["STRENGTH", "DEXTERITY", "MELEE"], DISTANCE: ["DEXTERITY", "DISTANCE"], MAGIC: ["INTELLIGENCE", "MAGIC"] };
const GOOD_AT: Record<string, string[]> = { vanguard: ["STRENGTH", "SWORD", "AXE", "CLUB", "SHIELDING"], ranger: WEAPONS.DISTANCE, arcanist: WEAPONS.MAGIC, warden: WEAPONS.MAGIC, monk: WEAPONS.MELEE, necromancer: WEAPONS.MAGIC };
const SPECIAL = new Set(Object.values(GOOD_AT).flat());

/** Whether a gem or an enchantment is of any use to somebody who can use an item. The server has the last word. */
export function serves(kind: ItemEntry, { effect, target = "" }: { effect: string; target?: string }): boolean {
  if ((effect !== "ATTRIBUTE" && effect !== "SKILL") || !SPECIAL.has(target)) return true;
  if (kind.weapon_skill && WEAPONS[kind.weapon_skill]) return WEAPONS[kind.weapon_skill].includes(target);
  return !kind.vocations?.length || kind.vocations.some((key) => !GOOD_AT[key] || GOOD_AT[key].includes(target));
}

/** The odds of a step of refining, in percent. A ward turns every harm into "nothing happens". */
export function refineOdds(step: Workshop["refining"]["levels"][number], ward: boolean): [text: string, percent: number, good: boolean | null][] {
  const [fail, down, broken] = [step.fail_bp, step.downgrade_bp, step.break_bp];
  const odds: [string, number, boolean | null][] = [
    ["It works", step.success_bp, true],
    ["Nothing happens", ward ? fail + down + broken : fail, null],
    ["It loses a step", ward ? 0 : down, false],
    ["It breaks", ward ? 0 : broken, false],
  ];
  return odds.filter(([, chance]) => chance).map(([text, chance, good]) => [text, chance / 100, good]);
}

/** What melting gives. */
export function melted(kind: ItemEntry, rarity: number, { scrap, scrap_levels, essence, ranks }: Workshop["rarities"]) {
  const parts = [{ item: scrap, quantity: 1 + Math.floor((kind.level_required ?? 1) / scrap_levels) }, { item: essence, quantity: ranks[rarity].essence }];
  return parts.filter(({ quantity }) => quantity);
}

export function tierEffect(kind: ItemEntry, tier: number, forge: ForgeRules | null): string | null {
  const step = forge?.tiers[Math.min(tier, forge.tiers.length) - 1];
  const effect = TIER_EFFECTS[kind.slot ?? ""];
  return step?.effect_bp && effect ? `${step.effect_bp / 100}% ${effect}` : null;
}

export function enchantEffect({ effect, target }: { effect: Bonus["effect"]; target?: string }, value: number): string {
  switch (effect) {
    case "LIFE_LEECH":
      return `${value}% life leech: part of your damage heals you`;
    case "MANA_LEECH":
      return `${value}% mana leech: part of your damage comes back as mana`;
    case "CRIT":
      return `${value}% more critical hits`;
    case "SPEED":
      return `Walk ${value}% faster`;
    case "RIDE":
      return `Ride ${value}% faster than on foot`;
    case "HEALTH":
      return `${value}% more health`;
    case "MANA":
      return `${value}% more mana`;
    case "GUARD":
      return `${value}% less damage taken`;
    case "DAMAGE":
      return `${value}% more damage, as ${target?.toLowerCase()}`;
    case "RESIST":
      return `${value}% less ${target?.toLowerCase()} damage`;
    case "SKILL":
      return `${target === "MELEE" ? "Fist" : capital(target ?? "")} skill +${value}`;
    default:
      return `${capital(target ?? "")} +${value}`;
  }
}

const POWERS: Record<string, (percent: number) => string> = {
  DEADLY: (percent) => `${percent}% chance to hit for 60% more`,
  DODGE: (percent) => `${percent}% chance to dodge an attack`,
  CLARITY: (percent) => `${percent}% chance to halve the wait after a spell`,
  POWER: (percent) => `${percent}% more damage`,
  HEALTH: (percent) => `${percent}% more health`,
  MANA: (percent) => `${percent}% more mana`,
  GUARD: (percent) => `${percent}% less damage taken`,
  HEALING: (percent) => `${percent}% more healing from your spells`,
  ARMOR: (percent) => `${percent}% more armor`,
  REGEN: (percent) => `${percent}% faster recovery of health and mana`,
  SWIFT: (percent) => `${percent}% more attack speed`,
  COOLDOWN: (percent) => `${percent}% shorter waits after spells`,
  RAGE: (percent) => `Up to ${percent}% more damage, the more health you have lost`,
  EXECUTE: (percent) => `${percent}% more damage to monsters below 30% health`,
  OPENING: (percent) => `${percent}% more damage to unhurt monsters`,
  LEGION: (percent) => `${percent}% stronger servants, for necromancers`,
  SERVANTS: (more) => `${more} more ${more === 1 ? "servant" : "servants"}, for necromancers`,
  SHIELD: (percent) => `${percent}% of the damage you take costs mana instead of health`,
  BLOOD: (percent) => (percent >= 100 ? "Spells cost health instead of mana" : `${percent}% of the mana for spells is paid with health`),
};
/** How the drawbacks of keystones read. */
const DRAWBACKS: Record<string, string> = {
  POWER: "less damage", HEALTH: "less health", MANA: "less mana", ARMOR: "less armor", HEALING: "less healing from your spells", SWIFT: "less attack speed",
  REGEN: "slower recovery of health and mana", COOLDOWN: "longer waits after spells", SPEED: "slower walking", GUARD: "more damage taken", DODGE: "less chance to dodge",
  CRIT: "fewer critical hits", EXECUTE: "less damage to monsters below 30% health", OPENING: "less damage to unhurt monsters", LIFE_LEECH: "less life leech",
  MANA_LEECH: "less mana leech", LEGION: "weaker servants",
}; // prettier-ignore

/** What tiers, enchantments and the wheel of destiny add up to. */
export function powerText(effect: string, percent: number): string {
  if (percent < 0 && effect === "SERVANTS") return `${-percent} fewer servants, for necromancers`;
  if (percent < 0 && DRAWBACKS[effect]) return `${-percent}% ${DRAWBACKS[effect]}`;
  return POWERS[effect]?.(percent) ?? enchantEffect({ effect: effect as Bonus["effect"] }, percent);
}

/** The same for anything the passive tree does. */
export function bonusText(effect: string, target: string, value: number): string {
  if (!target) return powerText(effect, value);
  return enchantEffect({ effect: effect as Bonus["effect"], target }, value).replace("+-", "−").replace(/^-(\d+)% (more|less)/, (_, size, word) => `${size}% ${word === "more" ? "less" : "more"}`);
}

export function timeLeft(seconds: number): string {
  const minutes = Math.ceil(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60 ? `${minutes % 60} min` : ""}`.trim();
}
