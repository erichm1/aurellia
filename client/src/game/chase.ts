// Chasing: with it on, you walk after whom you attack until your weapon reaches it. A key you press comes first.

import { apart, findPath, type Open } from "./atlas";
import type { Entity, GameClient } from "./GameClient";
import { WORN, SLOTS } from "../net/protocol";

const PLACE = "chase";
/** So long after a key you walk where you like. */
const HANDS_OFF_MS = 900;
/** No new way is looked for before that, unless one of you has moved. */
const AGAIN_MS = 300;

export const loadChase = (): boolean => {
  try {
    return localStorage.getItem(PLACE) === "on";
  } catch {
    return false;
  }
};

export function storeChase(on: boolean): void {
  try {
    localStorage.setItem(PLACE, on ? "on" : "off");
  } catch {
    // Then it is forgotten next time.
  }
}

/** How many tiles away your weapon hits. */
export function weaponRange(client: Pick<GameClient, "at" | "kinds">): number {
  const weapon = client.at(WORN).get(SLOTS.indexOf("MAIN_HAND"));
  return (weapon && client.kinds.get(weapon.key)?.attack_range) || 1;
}

/**
 * The way to where a weapon hits somebody: along the way that leads right up to them, as far as it takes to see them.
 * The closest tile within range would not do. It can be behind a wall, and the way around that wall leads out of range first,
 * so you would go back and forth forever. `open` leaves out tiles with others on them, `ground` does not.
 */
export function approach(client: Pick<GameClient, "position" | "ground" | "sees">, x: number, y: number, range: number, open: Open, ground: Open): number[] | null {
  let at = client.position();
  const to = (reach: number, free: Open) => findPath(client.ground, [at.x, at.y], [x, y], reach, free);
  const path = to(1, open) ?? to(1, ground) ?? to(range, open); // the last one for somebody across the water
  if (!path) return null;
  const way: number[] = [];
  for (const direction of path) {
    if (apart(at.x, at.y, x, y) <= range && client.sees(x, y, at)) break;
    way.push(direction);
    const [nextX, nextY] = client.ground.step(at.x, at.y, direction)!;
    at = { x: nextX, y: nextY };
  }
  return way;
}

export class Chase {
  private handsOff = 0;
  private tried = { from: "", at: 0 };

  constructor(private readonly client: GameClient) {}

  /** You have pressed a key to walk. */
  pause(): void {
    this.handsOff = performance.now() + HANDS_OFF_MS;
  }

  /** The next step towards your target, or null to stay where you are. */
  step(): number | null {
    const { client } = this;
    const { target } = client;
    const now = performance.now();
    if (!client.chase || !target || !(target.info.monster || client.fair(target)) || client.travelling || now < this.handsOff) return null;
    const { x, y } = client.position();
    const { info } = target;
    const range = weaponRange(client);
    if (apart(x, y, info.x, info.y) <= range && client.sees(info.x, info.y)) return null;

    const from = `${x},${y},${info.x},${info.y}`;
    if (this.tried.from === from && now - this.tried.at < AGAIN_MS) return null;
    this.tried = { from, at: now };
    const direction = approach(client, info.x, info.y, range, (tx, ty) => this.open(target, tx, ty), (tx, ty) => !this.door(tx, ty))?.[0]; // prettier-ignore
    const next = direction === undefined ? null : client.ground.step(x, y, direction);
    return next && this.open(target, ...next) ? direction! : null; // somebody can stand in the way
  }

  private door(x: number, y: number): boolean {
    const spot = this.client.spotOf(x, y);
    return !!this.client.atlas?.isDoor(spot.slot, spot.x, spot.y);
  }

  /** Not into others, not onto ground that is about to hurt, and not through a door or down a hole by accident. */
  private open(target: Entity, x: number, y: number): boolean {
    const { client } = this;
    if (client.isMarked(x, y) || this.door(x, y)) return false;
    for (const other of client.others.values()) if (other !== target && (other.info.monster || other.info.npc || other.info.echo) && other.info.x === x && other.info.y === y) return false;
    return true;
  }
}
