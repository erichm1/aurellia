// Players against players: what the server says about it, whom you can attack, and the skulls.

import type { EntityInfo } from "../net/protocol";

export type World = "OFF" | "OPEN" | "HARDCORE";
export type Skull = "" | "white" | "red" | "black";

export interface Pvp {
  world: World;
  /** Below it nobody attacks or is attacked. */
  level: number;
  /** Your own. */
  skull: Skull;
  /** Until when you cannot enter a safe zone, by performance.now(). */
  lockedUntil: number;
  /** How many players you have killed. */
  kills: number;
  /** Those who have attacked you or your group a moment ago. */
  foes: ReadonlySet<number>;
  /** Whether you only hit those who have attacked you. */
  secure: boolean;
}

/** As the server sends it. */
export type PvpState = [world: World, level: number, skull: Skull, lockedMs: number, kills: number, foes: number[], secure: boolean];

export const PEACE: Pvp = { world: "OFF", level: 1, skull: "", lockedUntil: 0, kills: 0, foes: new Set(), secure: true };

export const pvpFrom = ([world, level, skull, lockedMs, kills, foes, secure]: PvpState, now: number): Pvp => ({ world, level, skull, lockedUntil: lockedMs ? now + lockedMs : 0, kills, foes: new Set(foes), secure });

type Somebody = Pick<EntityInfo, "id" | "level" | "monster" | "npc" | "echo" | "servant" | "skull">;

/** Whether somebody is a player whom the rules let you attack at all, if secure mode is off. Safe zones aside. */
export function canFight(pvp: Pvp, level: number, other: Somebody, group: number[]): boolean {
  if (pvp.world === "OFF" || other.monster || other.npc || other.echo || other.servant || group.includes(other.id)) return false;
  return Math.min(level, other.level) >= pvp.level && (pvp.skull !== "black" || hasAsked(pvp, other));
}

/** Whether they have attacked you, or wear a skull. */
export const hasAsked = (pvp: Pvp, other: Pick<EntityInfo, "id" | "skull">): boolean => pvp.foes.has(other.id) || !!other.skull;

/** Whether choosing them attacks them right now. */
export const mayAttack = (pvp: Pvp, level: number, other: Somebody, group: number[]): boolean => canFight(pvp, level, other, group) && (!pvp.secure || hasAsked(pvp, other));

const PLACE = "secure";

/** It is on until you switch it off, as in Tibia. */
export const loadSecure = (): boolean => {
  try {
    return localStorage.getItem(PLACE) !== "off";
  } catch {
    return true;
  }
};

export function storeSecure(on: boolean): void {
  try {
    localStorage.setItem(PLACE, on ? "on" : "off");
  } catch {
    // Then it is on again next time.
  }
}

/** In a square of 16. The holes are for the eyes and the nose. */
export const SKULL_SHAPE =
  "M8 1C4.1 1 1.5 3.6 1.5 7c0 2 .9 3.5 2.3 4.4V14c0 .6.4 1 1 1h6.4c.6 0 1-.4 1-1v-2.6C13.6 10.5 14.5 9 14.5 7 14.5 3.6 11.9 1 8 1ZM5.2 6a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6ZM10.8 6a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6ZM8 9.8l-1 1.7h2Z";
export const SKULL_COLORS: Record<Exclude<Skull, "">, [fill: string, edge: string]> = { white: ["#f6f2e4", "#1b1713"], red: ["#f0392c", "#2a0705"], black: ["#17171b", "#d9d9e2"] };
export const SKULL_SAYS: Record<Exclude<Skull, "">, string> = {
  white: "White skull: has attacked or killed a player without a reason",
  red: "Red skull: has killed many players without a reason",
  black: "Black skull: has killed far too many players without a reason",
};
