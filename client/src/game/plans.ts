// What a bot decides: where to hunt, and what to do next for a quest. No game state is kept here.

import type { GuideGoal, GuideLink, GuidePerson, GuideQuest, GuideSpawn, Spot } from "../net/api";
import type { Quest } from "../net/protocol";
import { apart, type Atlas } from "./atlas";
import { circuit, NEIGHBOUR, safeFrom, stands, worthOf } from "./caves";

/** Hunting grounds further apart than this are not walked in one round. */
const ROUND = 24;
/** People can be talked to from here. */
export const TALK = 2;

export interface Ground {
  slot: number;
  spawns: GuideSpawn[];
  /** The names of what lives there. */
  names: string[];
  /** Of the strongest. */
  level: number;
  /** Experience a minute, at best. */
  worth: number;
  steps: number;
}

type Pass = (link: GuideLink) => boolean;

/** Where somebody could hunt, the best first. `only` are the keys of the monsters that are wanted, and `there` says whether they are at home. */
export function grounds(atlas: Atlas, from: Spot, strongest: number, pass: Pass, only?: Set<string>, there: (spawn: GuideSpawn) => boolean = () => true): Ground[] {
  const { monsters, spawns } = atlas.guide;
  const level = ({ monster }: GuideSpawn) => monsters[monster].level + (monsters[monster].boss && !only?.has(monster) ? 1000 : 0);
  const possible = spawns.filter((spawn) => level(spawn) <= strongest && (!only || only.has(spawn.monster)) && there(spawn));
  const quiet = possible.filter(
    (spawn) =>
      !spawns.some(
        (other) => other.slot === spawn.slot && level(other) > strongest + NEIGHBOUR && apart(other.x, other.y, spawn.x, spawn.y) <= other.radius + spawn.radius + 4,
      ),
  );
  const wanted = quiet.length || !only ? quiet : possible; // a quest leaves no choice
  const found = new Map<string, Ground>();
  for (const centre of wanted) {
    const group = wanted.filter((other) => other.slot === centre.slot && apart(other.x, other.y, centre.x, centre.y) <= ROUND);
    const key = group.map((spawn) => spawns.indexOf(spawn)).join();
    if (found.has(key)) continue;
    const way = atlas.way(from, centre, 2, pass);
    if (!way) continue;
    found.set(key, {
      slot: centre.slot,
      spawns: group,
      names: [...new Set(group.map((spawn) => monsters[spawn.monster].name))],
      level: Math.max(...group.map(level)),
      worth: worthOf(atlas, group),
      steps: way.steps,
    });
  }
  const score = ({ worth, steps }: Ground) => worth / (1 + steps / (only ? 60 : 600));
  return [...found.values()].sort((a, b) => score(b) - score(a));
}

/** The round to walk in a hunting ground, starting close by. If it can, it keeps away from what is much stronger. */
export function patrol(atlas: Atlas, from: Spot, { slot, spawns, level }: Ground, pass: Pass): Spot[] {
  const safe = safeFrom(atlas, slot, level);
  const quiet = circuit(atlas, from, stands(atlas, from, slot, spawns, pass, safe), pass, safe);
  return quiet.length ? quiet : circuit(atlas, from, stands(atlas, from, slot, spawns, pass), pass);
}

// ------------------------------------------------------------------- quests

export type Task =
  | { do: "talk"; npc: GuidePerson; quest: GuideQuest; why: string }
  | { do: "hunt"; monsters: string[]; why: string }
  | { do: "visit"; spot: Spot; why: string }
  | { do: "open"; spot: Spot; why: string }
  | { do: "buy"; npc: GuidePerson; item: string; amount: number; why: string }
  /** Hunt anything until a level is reached. */
  | { do: "train"; level: number; why: string }
  /** Hunt anything until something can be done again, in seconds since 1970. */
  | { do: "wait"; until: number; why: string }
  | { do: "stop"; why: string };

export interface Hero {
  spot: Spot;
  level: number;
  /** The level of the strongest monsters it dares to fight. */
  strongest: number;
  quests: ReadonlyMap<string, Quest>;
  gold: number;
  /** In seconds since 1970. */
  now: number;
  /** Whether to try bosses and dungeons as well. */
  bosses: boolean;
  /** Only these quests, and what has to be done before them. All of them if there are none. */
  only?: ReadonlySet<string>;
  /** Quests and chests ("x,y" with the map in front) that led nowhere. */
  skip: ReadonlySet<string>;
  /** Maps that do not let it in for now, and until when. `pass` leaves them out. */
  closed: ReadonlyMap<number, number>;
  /** When what lives somewhere is there again, in seconds since 1970. In the past if it is there. */
  back: (spawn: GuideSpawn) => number;
  /** Bosses that have to be beaten before the door to this one opens. */
  first: (monster: string) => string[];
  /** How many of an item it could hand over. */
  spare: (item: string) => number;
  pass: Pass;
  itemName: (item: string) => string;
}

const MOST_ACTIVE = 20;
export const chestKey = ({ slot, x, y }: Spot) => `chest ${slot},${x},${y}`;

/** These quests, and all that have to be done before them. */
export function withEarlier(quests: GuideQuest[], chosen: Iterable<string>): Set<string> {
  const all = new Set(chosen);
  for (const key of all) {
    const before = quests.find((quest) => quest.key === key)?.requires;
    if (before) all.add(before);
  }
  return all;
}

/** What can be done now, with how far it is; or the level it takes; or when it can be done again; or why it cannot be done. */
type Option = { task: Task; steps: number } | { level: number } | { again: number; what: string } | { problem: string };

export function nextTask(atlas: Atlas, hero: Hero): Task {
  const { guide } = atlas;
  const steps = (spot: Spot, reach: number) => atlas.way(hero.spot, spot, reach, hero.pass)?.steps ?? Infinity;
  /** When there is a way again to a place behind a closed door, or Infinity. */
  const opens = (spot: Spot, reach: number): number => {
    if (!hero.closed.size || !atlas.way(hero.spot, spot, reach, (link) => hero.pass(link) || hero.closed.has(link.to.slot))) return Infinity;
    return hero.closed.get(spot.slot) ?? Math.min(...hero.closed.values());
  };
  const person = (key: string) => guide.people.find((npc) => npc.key === key);
  const state = (quest: GuideQuest) => hero.quests.get(quest.key);
  const finished = (key: string) => hero.quests.get(key)?.state === "DONE";
  const isBoss = (key: string) => !!guide.monsters[key]?.boss;

  const talk = (key: string, quest: GuideQuest, why: string): Option => {
    const npc = person(key);
    const far = npc ? steps(npc, TALK) : Infinity;
    return far < Infinity ? { task: { do: "talk", npc: npc!, quest, why }, steps: far } : { problem: `there is no way to ${npc?.name ?? "somebody"}` };
  };

  /** What is needed to get somewhere: an item that opens the way, or nothing if there is no way at all. */
  const missing = (spot: Spot): string | null => {
    let here = hero.spot;
    for (let i = 0; i < 8; i++) {
      const link = atlas.way(here, spot, 2, (link) => link.level <= hero.level && (!link.quest || finished(link.quest)))?.link;
      if (!link) return null;
      if (link.item && !hero.pass(link)) return link.item;
      here = link.to;
    }
    return null;
  };

  const buy = (item: string, amount: number): Option | null => {
    const offers = guide.people.flatMap((npc) => npc.sells.filter(([key]) => key === item).map(([, price]) => ({ npc, price, far: steps(npc, TALK) })));
    const offer = offers.filter(({ price, far }) => far < Infinity && price * amount <= hero.gold).sort((a, b) => a.price - b.price)[0];
    return offer ? { task: { do: "buy", npc: offer.npc, item, amount, why: `Buying ${hero.itemName(item)}` }, steps: offer.far } : null;
  };

  const hunt = (keys: string[], why: string): Option => {
    if (!keys.length) return { problem: "nothing in the world has it" };
    const allowed = keys.filter((key) => hero.bosses || !isBoss(key));
    if (!allowed.length) return { problem: "that takes a boss" };
    const easy = allowed.filter((key) => guide.monsters[key].level <= hero.strongest);
    if (!easy.length) return { level: hero.level + Math.min(...allowed.map((key) => guide.monsters[key].level)) - hero.strongest };
    const homes = guide.spawns.filter((spawn) => easy.includes(spawn.monster));
    const there = homes.filter((spawn) => hero.back(spawn) <= hero.now);
    const far = Math.min(...there.map((spawn) => steps(spawn, 2)));
    if (far < Infinity) return { task: { do: "hunt", monsters: easy, why }, steps: far };
    const key = hero.bosses && there.filter(({ slot }) => !hero.closed.has(slot)).map(missing).find(Boolean);
    const bought = key && buy(key, 1);
    if (bought) return bought;
    const next = homes
      .map((spawn) => ({ spawn, at: Math.max(hero.back(spawn), steps(spawn, 2) < Infinity ? 0 : opens(spawn, 2)) }))
      .sort((a, b) => a.at - b.at)[0];
    if (next && next.at < Infinity) return { again: next.at, what: `${guide.monsters[next.spawn.monster].name} is back` };
    return { problem: "there is no way there" };
  };

  const option = (quest: GuideQuest, goal: GuideGoal, left: number): Option => {
    if (goal.kind === "TALK") return talk(goal.npc, quest, `Talking to ${person(goal.npc)?.name}`);
    if (goal.kind === "KILL") {
      const first = hero.first(goal.target);
      const name = guide.monsters[goal.target]?.name;
      return first.length ? hunt(first, `Opening the way to ${name}: ${first.length} to beat`) : hunt([goal.target], `Hunting ${name}: ${left} to go`);
    }
    if (goal.kind === "EXPLORE") {
      const place = guide.places.find(({ key }) => key === goal.target);
      const spot = place && atlas.inside(hero.spot, place, hero.pass);
      if (spot) return { task: { do: "visit", spot, why: "Looking for the place" }, steps: steps(spot, 0) };
      const at = place ? opens({ slot: place.slot, x: Math.round((place.x1 + place.x2) / 2), y: Math.round((place.y1 + place.y2) / 2) }, 3) : Infinity;
      return at < Infinity ? { again: at, what: `${guide.maps.find(({ slot }) => slot === place!.slot)?.name} is open` } : { problem: "there is no way there" };
    }
    const thing = hero.itemName(goal.target);
    if (hero.spare(goal.target) >= left) return talk(goal.npc, quest, `Bringing ${thing} to ${person(goal.npc)?.name}`);
    const more = left - hero.spare(goal.target);
    const chests = guide.chests.filter(
      (chest) => chest.items.includes(goal.target) && chest.level <= hero.level && (!chest.quest || finished(chest.quest)) && !hero.skip.has(chestKey(chest)),
    );
    const chest = chests.find((chest) => steps(chest, 1) < Infinity);
    if (chest) return { task: { do: "open", spot: chest, why: `Fetching ${thing}` }, steps: steps(chest, 1) };
    const droppers = Object.keys(guide.monsters).filter((key) => guide.monsters[key].loot.includes(goal.target) && guide.spawns.some((spawn) => spawn.monster === key));
    const found = hunt(droppers, `Collecting ${thing}: ${more} to go`);
    const instead = "task" in found ? found : buy(goal.target, more);
    if (instead) return instead;
    const shut = chests.map((chest) => ({ chest, at: opens(chest, 1) })).sort((a, b) => a.at - b.at)[0];
    if (shut?.at < Infinity && !("again" in found && found.again <= shut.at)) return { again: shut.at, what: `${guide.maps.find(({ slot }) => slot === shut.chest.slot)?.name} is open` };
    return found;
  };

  const now: { task: Task; steps: number; urgent: number }[] = [];
  const later: { level: number; name: string }[] = [];
  const waiting: { again: number; what: string }[] = [];
  const problems: string[] = [];
  const consider = (quest: GuideQuest, found: Option, urgent: number) => {
    if ("task" in found) now.push({ ...found, urgent });
    else if ("level" in found) later.push({ level: found.level, name: quest.name });
    else if ("again" in found) waiting.push(found);
    else problems.push(`${quest.name}: ${found.problem}`);
  };

  const active = [...hero.quests.values()].filter((quest) => quest.state !== "DONE").length;
  const only = hero.only?.size ? withEarlier(guide.quests, hero.only) : null;
  for (const quest of guide.quests) {
    if (only && !only.has(quest.key)) continue;
    if (only && !hero.only!.has(quest.key) && finished(quest.key)) continue; // once is enough for what comes before
    if (hero.skip.has(quest.key)) {
      problems.push(`${quest.name}: it did not work out`);
      continue;
    }
    const mine = state(quest);
    if (mine?.state === "READY") consider(quest, talk(quest.receiver, quest, `Getting the reward for ${quest.name}`), 0);
    else if (mine?.state === "ACTIVE") {
      quest.stages[mine.stage]?.forEach((goal, i) => {
        const [, done, needed] = mine.goals[i] ?? [];
        if (done < needed) consider(quest, option(quest, goal, needed - done), 2);
      });
    } else {
      if (mine && quest.repeat === "NEVER") continue;
      if ((quest.repeat === "ALWAYS" && !only) || (quest.requires && !finished(quest.requires))) continue;
      const boss = quest.stages.flat().some((goal) => goal.kind === "KILL" && isBoss(goal.target));
      if (boss && !hero.bosses) problems.push(`${quest.name}: that takes a boss`);
      else if (mine && mine.again > hero.now) waiting.push({ again: mine.again, what: `${quest.name} can be done again` });
      else if (quest.level > hero.level) later.push({ level: quest.level, name: quest.name });
      else if (active < MOST_ACTIVE) consider(quest, talk(quest.giver, quest, `Asking for ${quest.name}`), 1);
    }
  }
  if (now.length) return now.sort((a, b) => a.urgent - b.urgent || a.steps - b.steps)[0].task;
  if (later.length) {
    const { level, name } = later.sort((a, b) => a.level - b.level)[0];
    return { do: "train", level: Math.max(level, hero.level + 1), why: `Training for ${name}` };
  }
  if (waiting.length) {
    const { again, what } = waiting.sort((a, b) => a.again - b.again)[0];
    return { do: "wait", until: again, why: `Hunting until ${what}` };
  }
  return { do: "stop", why: problems.length ? `Nothing left that I can do alone. ${problems.join(". ")}.` : only ? "What you chose is done." : "Every quest is done." };
}
