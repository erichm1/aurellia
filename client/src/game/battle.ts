// The battle list: who is around you, in which order, and which of them to leave out.

import type { EntityInfo } from "../net/protocol";

export const SORTS = { near: "Nearest first", weak: "Least health first", strong: "Highest level first", name: "By name" };

export interface BattleOptions {
  monsters: boolean;
  players: boolean;
  /** People in town. */
  people: boolean;
  /** Members of your group, if players are shown at all. */
  group: boolean;
  sort: keyof typeof SORTS;
}

const DEFAULTS: BattleOptions = { monsters: true, players: true, people: false, group: true, sort: "near" };
const PLACE = "battle";

export function loadBattle(): BattleOptions {
  try {
    const stored = JSON.parse(localStorage.getItem(PLACE) ?? "{}");
    return { ...DEFAULTS, ...stored, ...(stored.sort in SORTS ? {} : { sort: DEFAULTS.sort }) };
  } catch {
    return DEFAULTS;
  }
}

export function storeBattle(options: BattleOptions): void {
  try {
    localStorage.setItem(PLACE, JSON.stringify(options));
  } catch {
    // Then it is forgotten next time.
  }
}

/** How many steps away. */
export const steps = (info: Pick<EntityInfo, "x" | "y">, from: { x: number; y: number }) => Math.max(Math.abs(info.x - from.x), Math.abs(info.y - from.y));

/** Those to show, in the chosen order. Equal ones keep a fixed order, so that the list does not jump about under the mouse. */
export function inOrder<T extends { info: EntityInfo }>(all: T[], from: { x: number; y: number }, options: BattleOptions, group: number[]): T[] {
  const { sort } = options;
  const shown = all.filter(({ info }) => {
    if (info.echo || info.servant) return false;
    if (info.monster) return options.monsters;
    if (info.npc) return options.people;
    return options.players && (options.group || !group.includes(info.id));
  });
  const compare = (a: EntityInfo, b: EntityInfo) =>
    sort === "weak" ? a.hp - b.hp : sort === "strong" ? b.level - a.level : sort === "name" ? a.name.localeCompare(b.name) : steps(a, from) - steps(b, from);
  // Monsters have ids below zero; those that came first have the highest.
  return shown.sort((a, b) => compare(a.info, b.info) || Math.abs(a.info.id) - Math.abs(b.info.id));
}
