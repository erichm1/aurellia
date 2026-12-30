// The wiki's knowledge: the content of the game, and everything that follows from it, such as who leaves an item behind.

import type {
  Achievement, BestiaryRules, BossRules, ClassEntry, DungeonRules, EchoEntry, EnchantEntry, EvolutionRules, ForgeRules, GemRules, Goods, ItemEntry, Chest, MapDocument, MonsterEntry, NpcEntry, PetEntry, Product, QuestEntry, RarityRules, Recipe, RefiningRules, Spawn, StrainEntry, TreeNode, TreeRules, Ultimate, Vein, VipLevel, Way, Wheel, Zone,
} from "../../net/api"; // prettier-ignore

export interface Place {
  key: string;
  name: string;
  kind: MapDocument["kind"];
  file: string;
  towns: { name: string; x: number; y: number }[];
  zones: Zone[];
  spawns: Spawn[];
  npcs: NpcEntry[];
  links: Way[];
  chests: Chest[];
  veins?: Vein[];
  dungeon?: DungeonRules | null;
}

/** A spell as it is stored. Ultimate spells of the wheel are nearly the same. */
export interface SpellEntry extends Omit<Ultimate, "words"> {
  words: string;
  vocations: string[];
  level_required: number;
  group: string;
  duration_ms?: number;
  /** What corpses become, or that it leaves one. */
  raises?: string;
}

export interface Ordeal {
  key: string;
  name: string;
  text: string;
  level: number;
  days: number;
  loot: number;
  final: string;
  /** What each beaten boss leaves on you, in this order. */
  taints: { name: string; text: string }[];
  maps: string[];
  throne: string;
  bosses: string[];
}

export interface Tide {
  low: string;
  high: string;
  seconds: number;
  warn: number;
}

export interface Stair {
  map: string;
  level: number;
  step: number;
  bonus: number;
  champion_every: number;
}

export interface Content {
  monsters: MonsterEntry[];
  items: ItemEntry[];
  spells: SpellEntry[];
  quests: QuestEntry[];
  recipes: Recipe[];
  enchants: EnchantEntry[];
  pets: PetEntry[];
  store: Product[];
  achievements: Achievement[];
  vip: VipLevel[];
  wheel: Wheel;
  forge: ForgeRules;
  refining: RefiningRules;
  rarities: RarityRules;
  gems: GemRules;
  evolution: EvolutionRules;
  bestiary: BestiaryRules;
  raids: BossRules;
  strains: { strains: StrainEntry[] };
  echoes: EchoEntry;
  endurance: Stair;
  ordeals: Ordeal[];
  tides: Tide[];
  maps: Place[];
  classes: ClassEntry[];
  tree: Omit<TreeRules, "nodes" | "links"> & { size: number; nodes: Pick<TreeNode, "id" | "kind" | "name" | "effects">[] };
  /** Percent of the monsters that the maps ask for. Already counted in `maps`. */
  density: number;
}

/** What a page is about. It is the word in its address, too. */
export type Topic = "monster" | "item" | "spell" | "class" | "place" | "person" | "quest" | "guide";

export interface Link {
  topic: Topic;
  key: string;
  name: string;
  /** A few words to tell it from others. */
  about: string;
}

/** Somewhere to get an item. */
export interface Source {
  how: "monster" | "shop" | "chest" | "quest" | "vein" | "recipe" | "start" | "store";
  link?: Link;
  /** In millionths, for monsters. */
  chance?: number;
  least: number;
  most: number;
  price?: number;
  /** Only for those who reach this rank against a boss, counted from 1. */
  rank?: number;
}

/** Something an item is good for. */
export interface Use {
  text: string;
  link?: Link;
  amount: number;
}

export interface Home {
  place: Place;
  amount: number;
  seconds: number;
}

/** Bosses that no spawn mentions come with a raid, or are called by another. */
export type Seen = { raid: string } | { calledBy: Link };

const push = <K, V>(map: Map<K, V[]>, key: K, value: V) => void (map.get(key)?.push(value) ?? map.set(key, [value]));
const byKey = <T extends { key: string }>(rows: T[]) => new Map(rows.map((row) => [row.key, row]));

export type Book = ReturnType<typeof bind>;

/** Works everything out once. */
export function bind(content: Content) {
  const monsters = byKey(content.monsters);
  const items = byKey(content.items);
  const spells = byKey(content.spells);
  const quests = byKey(content.quests);
  const places = byKey(content.maps);
  const classes = byKey(content.classes);
  const people = new Map(content.maps.flatMap((place) => place.npcs.map((npc) => [npc.key, { ...npc, place }] as const)));

  const className = (key: string) => classes.get(key)?.name ?? key;
  const monster = (key: string): Link => {
    const it = monsters.get(key);
    return { topic: "monster", key, name: it?.name ?? key, about: it ? `${it.is_boss ? "Boss, level" : "Level"} ${it.level}` : "" };
  };
  const item = (key: string): Link => ({ topic: "item", key, name: items.get(key)?.name ?? key, about: items.has(key) ? sortOf(items.get(key)!) : "" });
  const place = (key: string): Link => ({ topic: "place", key, name: places.get(key)?.name ?? key, about: levels(key) });
  const person = (key: string): Link => ({ topic: "person", key, name: people.get(key)?.name ?? key, about: people.get(key)?.place.name ?? "" });
  const quest = (key: string): Link => ({ topic: "quest", key, name: quests.get(key)?.name ?? key, about: `From level ${quests.get(key)?.level ?? 1}` });
  const spell = (key: string): Link => ({ topic: "spell", key, name: spells.get(key)?.name ?? key, about: (spells.get(key)?.vocations ?? []).map(className).join(", ") });
  const kind = (key: string): Link => ({ topic: "class", key, name: className(key), about: `Tier ${classes.get(key)?.tier ?? 1}` });

  /** "Level 6 to 20" of what lives there, without bosses if there is anything else. */
  function levels(key: string): string {
    const all = (places.get(key)?.spawns ?? []).map((spawn) => monsters.get(spawn.monster)!).filter(Boolean);
    const usual = all.filter((it) => !it.is_boss);
    const some = (usual.length ? usual : all).map(({ level }) => level);
    if (!some.length) return "Nothing hostile";
    const [low, high] = [Math.min(...some), Math.max(...some)];
    return low === high ? `Level ${low}` : `Level ${low} to ${high}`;
  }

  // ------------------------------------------------------- where they live

  const homes = new Map<string, Home[]>();
  for (const there of content.maps) {
    for (const spawn of there.spawns) {
      const known = homes.get(spawn.monster)?.find((home) => home.place === there);
      if (known) {
        known.amount += spawn.amount;
        known.seconds = Math.min(known.seconds, spawn.respawn_seconds);
      } else push(homes, spawn.monster, { place: there, amount: spawn.amount, seconds: spawn.respawn_seconds });
    }
  }
  const seen = new Map<string, Seen[]>();
  for (const { name, waves } of content.raids.raids) for (const key of new Set(waves.map((wave) => wave.monster))) push(seen, key, { raid: name });
  for (const it of content.monsters) for (const key of new Set((it.phases ?? []).map(({ summon }) => summon))) if (key) push(seen, key, { calledBy: monster(it.key) });

  // -------------------------------------------- where items come from and go

  const sources = new Map<string, Source[]>();
  const uses = new Map<string, Use[]>();
  const need = (goods: Goods[] | undefined, text: string, link?: Link) => {
    for (const { item: key, quantity } of goods ?? []) push(uses, key, { text, link, amount: quantity });
  };
  for (const it of content.monsters) {
    for (const { item: key, chance_ppm, quantity_min = 1, quantity_max = 1, rank } of it.loot ?? []) {
      push(sources, key, { how: "monster", link: monster(it.key), chance: chance_ppm, least: quantity_min, most: quantity_max, rank });
    }
  }
  for (const npc of people.values()) for (const { item: key, price } of npc.sells) push(sources, key, { how: "shop", link: person(npc.key), least: 1, most: 1, price });
  for (const there of content.maps) {
    for (const chest of there.chests) for (const { item: key, quantity } of chest.items ?? []) push(sources, key, { how: "chest", link: place(there.key), least: quantity, most: quantity });
    for (const { item: key, least = 1, most = 1 } of there.veins ?? []) push(sources, key, { how: "vein", link: place(there.key), least, most });
    for (const { item: key, to_map, consumes } of there.links) if (key) push(uses, key, { text: consumes ? "Opens the way to, and is used up" : "Opens the way to", link: place(to_map), amount: 1 });
  }
  for (const it of content.quests) {
    for (const { item: key, quantity } of it.items ?? []) push(sources, key, { how: "quest", link: quest(it.key), least: quantity, most: quantity });
    for (const goal of it.stages.flatMap(({ objectives }) => objectives)) if (goal.kind === "DELIVER" && goal.target) push(uses, goal.target, { text: "Wanted for the quest", link: quest(it.key), amount: goal.amount ?? 1 });
  }
  for (const it of content.classes) for (const { item: key, quantity } of it.starting_items ?? []) push(sources, key, { how: "start", link: kind(it.key), least: quantity, most: quantity });
  for (const it of content.store) for (const { item: key, quantity } of it.items ?? []) push(sources, key, { how: "store", least: quantity, most: quantity, price: it.price });
  for (const it of content.recipes) {
    push(sources, it.item, { how: "recipe", link: { topic: "guide", key: "recipes", name: "Crafting", about: "" }, least: it.quantity, most: it.quantity });
    need(it.items, "To make", item(it.item));
  }
  for (const it of content.enchants) it.levels.forEach((step, i) => need(step.items, `For the enchantment ${it.name}, step ${i + 1}`, { topic: "guide", key: "enchantments", name: "Enchantments", about: "" }));
  content.refining.levels.forEach((step, i) => need(step.items, `To refine to +${i + 1}`, { topic: "guide", key: "refining", name: "Refining", about: "" }));
  content.evolution.stages.forEach((step, i) => need(step.items, `To evolve an item, step ${i + 1}`, { topic: "guide", key: "evolution", name: "Evolution", about: "" }));
  content.evolution.pets.forEach((step, i) => need(step.items, `To evolve a pet, step ${i + 1}`, { topic: "guide", key: "pets", name: "Pets", about: "" }));
  content.evolution.ascensions.forEach((step) => need(step.items, `To ascend at level ${step.level}`, { topic: "guide", key: "evolution", name: "Ascension", about: "" }));
  for (const it of content.pets) push(uses, it.item, { text: `Wins over the pet ${it.name}`, link: { topic: "guide", key: "pets", name: "Pets", about: "" }, amount: 1 });
  const tiers: Link = { topic: "guide", key: "tiers", name: "Tiers", about: "" };
  push(uses, content.forge.dust, { text: "Every step to a higher tier", link: tiers, amount: content.forge.tiers[0]?.dust ?? 1 });
  push(uses, content.forge.core, { text: "Better odds for a higher tier", link: tiers, amount: 1 });
  push(uses, content.refining.ward, { text: "Protects what you refine", link: { topic: "guide", key: "refining", name: "Refining", about: "" }, amount: 1 });
  for (const list of sources.values()) list.sort((a, b) => ORDER.indexOf(a.how) - ORDER.indexOf(b.how) || (b.chance ?? 0) - (a.chance ?? 0));

  // --------------------------------------------------------------- the rest

  const wanted = new Map<string, Link[]>();
  for (const it of content.quests) for (const goal of it.stages.flatMap(({ objectives }) => objectives)) if (goal.kind === "KILL" && goal.target) push(wanted, goal.target, quest(it.key));
  const entrances = new Map<string, { from: Place; way: Way }[]>();
  for (const from of content.maps) for (const way of from.links) push(entrances, way.to_map, { from, way });

  /** Everything with a page of its own. */
  const all: Link[] = [
    ...content.monsters.map(({ key }) => monster(key)), ...content.items.map(({ key }) => item(key)), ...content.spells.map(({ key }) => spell(key)), ...content.classes.map(({ key }) => kind(key)),
    ...content.maps.map(({ key }) => place(key)), ...[...people.keys()].map(person), ...content.quests.map(({ key }) => quest(key)),
  ]; // prettier-ignore

  return {
    content, monsters, items, spells, quests, places, classes, people, homes, seen, sources, uses, wanted, entrances, all,
    link: { monster, item, place, person, quest, spell, class: kind }, className, levels,
  }; // prettier-ignore
}

const ORDER: Source["how"][] = ["shop", "monster", "vein", "recipe", "quest", "chest", "start", "store"];

/** The families of items, in the order they are listed. */
export const SORTS = ["Weapons", "Armor", "Jewellery", "Backpacks", "Ammunition", "Potions", "Runes", "Gems", "Materials"] as const;
export type Sort = (typeof SORTS)[number];

export function sortOf(item: ItemEntry): Sort {
  if (item.gem) return "Gems";
  if (item.kind === "POTION") return "Potions";
  if (item.kind === "RUNE") return "Runes";
  if (item.kind !== "EQUIPMENT") return "Materials";
  switch (item.slot) {
    case "MAIN_HAND":
      return "Weapons";
    case "AMMO":
      return "Ammunition";
    case "BACKPACK":
      return "Backpacks";
    case "NECK":
    case "RING":
      return "Jewellery";
    default:
      return "Armor";
  }
}

const plain = (text: string) => text.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

/** What fits best first: names that begin with it, then words that do, then anything that holds it. */
export function search(links: Link[], text: string, most = 60): Link[] {
  const wanted = plain(text.trim());
  if (!wanted) return [];
  const rank = ({ name }: Link) => {
    const it = plain(name);
    return it.startsWith(wanted) ? 0 : it.includes(` ${wanted}`) ? 1 : it.includes(wanted) ? 2 : 3;
  };
  return links.map((link) => ({ link, at: rank(link) })).filter(({ at }) => at < 3).sort((a, b) => a.at - b.at || a.link.name.length - b.link.name.length).slice(0, most).map(({ link }) => link); // prettier-ignore
}

/** "12.5%", "0.04%" for a number of millionths. */
export function chance(ppm: number): string {
  const percent = ppm / 10_000;
  return `${percent >= 10 ? Math.round(percent) : Number(percent.toPrecision(2))}%`;
}

/** How hard the bestiary calls a monster, and how many kills complete it. */
export function ladder(rules: BestiaryRules, monster: MonsterEntry) {
  return (monster.is_boss ? rules.bosses : rules.creatures).findLast(({ from_level }) => from_level <= monster.level) ?? null;
}
