// Finding the way: on one map, and from map to map through stairs, ladders and holes.
//
// Places are given as a map and a tile on it, so that a copy of a dungeon looks
// like the original.

import type { Guide, GuideLink, Spot } from "../net/api";
import { type CollisionMap, DIRECTIONS } from "./movement";

const DIAGONAL = 1.4142;
/** What it costs to go through a link, in steps. */
const PASSAGE = 4;
/** And to wait for the tide. */
const WAIT = 60;

/** Whether a tile can be entered, apart from what the map says. */
export type Open = (x: number, y: number) => boolean;

const anywhere: Open = () => true;

/** The smallest number first. */
class Queue {
  private readonly heap: [price: number, value: number][] = [];

  get size(): number {
    return this.heap.length;
  }

  push(price: number, value: number): void {
    const { heap } = this;
    let i = heap.push([price, value]) - 1;
    while (i > 0) {
      const parent = (i - 1) >> 1;
      if (heap[parent][0] <= price) break;
      heap[i] = heap[parent];
      i = parent;
    }
    heap[i] = [price, value];
  }

  pop(): [price: number, value: number] {
    const { heap } = this;
    const first = heap[0];
    const last = heap.pop()!;
    if (!heap.length) return first;
    let i = 0;
    for (;;) {
      let child = 2 * i + 1;
      if (child >= heap.length) break;
      if (child + 1 < heap.length && heap[child + 1][0] < heap[child][0]) child++;
      if (heap[child][0] >= last[0]) break;
      heap[i] = heap[child];
      i = child;
    }
    heap[i] = last;
    return first;
  }
}

export const apart = (ax: number, ay: number, bx: number, by: number) => Math.max(Math.abs(ax - bx), Math.abs(ay - by));

/** The directions that bring you within `reach` tiles of a goal, or null if there is no way. `toll` is what a tile costs on top of the step. */
export function findPath(
  map: CollisionMap,
  from: readonly [number, number],
  to: readonly [number, number],
  reach = 0,
  open: Open = anywhere,
  limit = 60_000,
  toll?: (x: number, y: number) => number,
): number[] | null {
  const { width, height, left, top } = map;
  const at = (x: number, y: number) => (y - top) * width + x - left;
  const rest = (x: number, y: number) => Math.max(0, apart(x, y, ...to) - reach);
  if (!map.inside(...from)) return null;
  const best = new Float64Array(width * height).fill(Infinity);
  const came = new Int8Array(width * height).fill(-1);
  const done = new Uint8Array(width * height);
  const queue = new Queue();
  best[at(...from)] = 0;
  queue.push(rest(...from), at(...from));
  for (let seen = 0; queue.size && seen < limit; ) {
    const here = queue.pop()[1];
    if (done[here]) continue;
    done[here] = 1;
    seen++;
    const x = (here % width) + left;
    const y = Math.floor(here / width) + top;
    if (rest(x, y) === 0) {
      const path: number[] = [];
      for (let i = here; came[i] >= 0; ) {
        const direction = came[i];
        path.push(direction);
        i -= DIRECTIONS[direction][1] * width + DIRECTIONS[direction][0];
      }
      return path.reverse();
    }
    for (let direction = 0; direction < 8; direction++) {
      const next = map.step(x, y, direction);
      if (!next || !open(...next)) continue;
      const there = at(...next);
      const price = best[here] + (direction % 2 ? DIAGONAL : 1) + (toll?.(...next) ?? 0);
      if (done[there] || price >= best[there]) continue;
      best[there] = price;
      came[there] = direction;
      queue.push(price + rest(...next), there);
    }
  }
  return null;
}

/** How far every tile is from one of them. Infinity where there is no way. */
export function flood(map: CollisionMap, from: readonly [number, number], open: Open): Float64Array {
  const { width, left, top } = map;
  const far = new Float64Array(width * map.height).fill(Infinity);
  const queue = new Queue();
  const start = (from[1] - top) * width + from[0] - left;
  far[start] = 0;
  queue.push(0, start);
  while (queue.size) {
    const [price, here] = queue.pop();
    if (price > far[here]) continue;
    const x = (here % width) + left;
    const y = Math.floor(here / width) + top;
    if (here !== start && !open(x, y)) continue; // you can get there, but not through
    for (let direction = 0; direction < 8; direction++) {
      const next = map.step(x, y, direction);
      if (!next) continue;
      const there = (next[1] - top) * width + next[0] - left;
      const total = price + (direction % 2 ? DIAGONAL : 1);
      if (total >= far[there]) continue;
      far[there] = total;
      queue.push(total, there);
    }
  }
  return far;
}

export interface Way {
  /** In steps, all the way. */
  steps: number;
  /** The first link to take, or null if the goal is on this map. */
  link: GuideLink | null;
}

const name = ({ slot, x, y }: Spot) => `${slot},${x},${y}`;

export class Atlas {
  private readonly doors = new Set<string>();
  private readonly floods = new Map<string, Float64Array>();
  /** Where links arrive. Every way between maps leads over these, so what is known about them is kept. */
  private readonly arrivals = new Map<string, Float64Array | null>();
  private readonly links = new Map<number, GuideLink[]>();

  constructor(
    readonly guide: Guide,
    /** By slot, each with its corner at 0,0. */
    readonly maps: Map<number, CollisionMap>,
  ) {
    for (const link of guide.links) {
      if (!link.use && !link.tide) this.doors.add(name(link));
      this.arrivals.set(name(link.to), null);
      this.links.set(link.slot, [...(this.links.get(link.slot) ?? []), link]);
    }
  }

  /** Whether stepping on a tile would take you somewhere else. */
  isDoor = (slot: number, x: number, y: number): boolean => this.doors.has(`${slot},${x},${y}`);

  /** The map that the tide opens when it closes this one, or null if there is none. */
  otherSide = (slot: number): number | null => this.links.get(slot)?.find((link) => link.tide)?.to.slot ?? null;

  private from(spot: Spot): Float64Array | null {
    const map = this.maps.get(spot.slot);
    if (!map?.inside(spot.x, spot.y)) return null;
    const known = this.arrivals.has(name(spot)) ? this.arrivals : this.floods;
    let far = known.get(name(spot));
    if (!far) {
      if (this.floods.size > 60) this.floods.clear();
      far = flood(map, [spot.x, spot.y], (x, y) => !this.isDoor(spot.slot, x, y));
      known.set(name(spot), far);
    }
    return far;
  }

  /** How many steps to within `reach` of a tile on the same map. */
  private near(far: Float64Array, { slot, x, y }: Spot, reach: number): number {
    const map = this.maps.get(slot)!;
    let best = Infinity;
    for (let ty = Math.max(0, y - reach); ty <= Math.min(map.height - 1, y + reach); ty++) {
      for (let tx = Math.max(0, x - reach); tx <= Math.min(map.width - 1, x + reach); tx++) best = Math.min(best, far[ty * map.width + tx]);
    }
    return best;
  }

  /** The shortest way through links that `pass` allows, or null if there is none. */
  way(from: Spot, goal: Spot, reach = 0, pass: (link: GuideLink) => boolean = () => true): Way | null {
    const waiting: { spot: Spot; steps: number; link: GuideLink | null }[] = [{ spot: from, steps: 0, link: null }];
    const visited = new Set<string>();
    const shut = this.otherSide(from.slot);
    let found: Way | null = null;
    while (waiting.length) {
      waiting.sort((a, b) => b.steps - a.steps);
      const { spot, steps, link: first } = waiting.pop()!;
      if (found && steps >= found.steps) break;
      if (visited.has(name(spot))) continue;
      visited.add(name(spot));
      const far = this.from(spot);
      if (!far) continue;
      if (spot.slot === goal.slot) {
        const total = steps + this.near(far, goal, reach);
        if (total < (found?.steps ?? Infinity)) found = { steps: total, link: first };
      }
      for (const link of this.links.get(spot.slot) ?? []) {
        if (!pass(link)) continue;
        const total = steps + (link.tide ? WAIT : PASSAGE) + this.near(far, link, link.use ? 1 : 0);
        // Doors lead to the side of a tide that is open, so going out and in again is no way to the other one.
        const to = link.to.slot === shut && !link.tide ? { ...link.to, slot: from.slot } : link.to;
        if (total < Infinity) waiting.push({ spot: to, steps: total, link: first ?? link });
      }
    }
    return found;
  }

  /** The tile closest to the middle of an area that can be reached from somewhere, or null. */
  inside(from: Spot, area: { slot: number; x1: number; y1: number; x2: number; y2: number }, pass?: (link: GuideLink) => boolean): Spot | null {
    const x = Math.round((area.x1 + area.x2) / 2);
    const y = Math.round((area.y1 + area.y2) / 2);
    const tiles: Spot[] = [];
    for (let ty = area.y1; ty <= area.y2; ty++) for (let tx = area.x1; tx <= area.x2; tx++) tiles.push({ slot: area.slot, x: tx, y: ty });
    tiles.sort((a, b) => apart(a.x, a.y, x, y) - apart(b.x, b.y, x, y));
    const map = this.maps.get(area.slot);
    return tiles.find((tile) => map?.walkable(tile.x, tile.y) && !this.isDoor(tile.slot, tile.x, tile.y) && this.way(from, tile, 0, pass)) ?? null;
  }
}
