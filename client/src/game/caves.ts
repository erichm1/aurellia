// Where a cavebot can hunt, which of these places suits a level, and the waypoints to walk there.

import type { GuideLink, GuideSpawn, Spot } from "../net/api";
import { apart, type Atlas, findPath, flood, type Open } from "./atlas";
import { DIRECTIONS } from "./movement";

/** Out in the open, monsters further apart than this are not one hunting place. In a cave, a floor is. */
const TOGETHER = 24;
/** More kills a minute than anybody manages, so more monsters are not better. */
export const MOST_KILLS = 6;
/** How much stronger the neighbours of a hunting place may be. */
export const NEIGHBOUR = 4;
/** A boss is about as hard as an ordinary monster this many levels above it. */
const BOSS = 15;
/** From the middle of their home, monsters further out than this are not always seen. */
const NEAR = 6;
/** How far from their home monsters notice somebody. */
const NOTICE = 5;
/** The most steps from one waypoint to the next. */
const STRIDE = 16;
/** What a new tile costs on top of the step, so that the way back is the way in. */
const NEW = 0.25;
/** And one next to a wall, so that the way keeps to the middle of a corridor. */
const EDGE = 1;
/** How far a waypoint moves to be on one that is there already. */
const SNAP = 3;
/** How many steps longer a way may be to save a new waypoint. */
const FRESH = 4;

type Pass = (link: GuideLink) => boolean;

export interface Cave {
  /** The same every time, as long as nobody changes the world. */
  key: string;
  slot: number;
  name: string;
  /** Not out in the open. */
  underground: boolean;
  spawns: GuideSpawn[];
  /** The names of what lives there, the weakest first. */
  monsters: string[];
  /** For characters from this level, which is that of the strongest monster there, to this one. */
  from: number;
  to: number;
  /** Experience a minute, at best. */
  worth: number;
  /** The maps to walk, in this order. */
  floors: number[];
  /** Everything on all floors, bosses too, however strong it is. Then `from` and `to` are the levels of the weakest and the strongest. */
  whole: boolean;
}

/** Experience a minute from these monsters, at best. */
export function worthOf({ guide }: Atlas, spawns: GuideSpawn[]): number {
  let kills = 0;
  let worth = 0;
  for (const spawn of [...spawns].sort((a, b) => guide.monsters[b.monster].xp - guide.monsters[a.monster].xp)) {
    const more = Math.min(MOST_KILLS - kills, (spawn.amount * 60) / spawn.seconds);
    kills += more;
    worth += more * guide.monsters[spawn.monster].xp;
  }
  return worth;
}

/** Every hunting place in the world, the easiest first. Dungeons are for groups, and bosses are not hunted. */
export function caves(atlas: Atlas): Cave[] {
  const { maps, monsters, spawns } = atlas.guide;
  const level = ({ monster }: GuideSpawn) => monsters[monster].level;
  const found: Cave[] = [];
  for (const map of maps) {
    if (map.kind === "DUNGEON") continue;
    const underground = map.kind === "CAVE";
    // Low and high water are one place. Every door leads to low water.
    const other = atlas.otherSide(map.slot);
    if (other !== null && !atlas.guide.links.some((link) => link.to.slot === map.slot && !link.tide)) continue;
    const floors = other === null ? [map.slot] : [map.slot, other];
    let left = spawns.filter((spawn) => floors.includes(spawn.slot) && !monsters[spawn.monster].boss).sort((a, b) => level(a) - level(b));
    while (left.length) {
      // What is about as strong as the weakest that is left, and not too far from it.
      const place = [left[0]];
      const alike = left.filter((spawn) => level(spawn) <= level(left[0]) * 1.25 + 2);
      for (const spawn of place) place.push(...alike.filter((other) => !place.includes(other) && (underground || apart(other.x, other.y, spawn.x, spawn.y) <= TOGETHER)));
      left = left.filter((spawn) => !place.includes(spawn));
      const from = Math.max(...place.map(level));
      found.push({
        key: `${map.key} ${place[0].monster} ${place[0].x},${place[0].y}`,
        slot: map.slot,
        name: map.name,
        underground,
        spawns: place,
        monsters: [...new Set([...place].sort((a, b) => level(a) - level(b)).map((spawn) => monsters[spawn.monster].name))],
        from,
        to: Math.round(from * 1.6) + 3,
        worth: worthOf(atlas, place),
        floors,
        whole: false,
      });
    }
  }
  return found.sort((a, b) => a.from - b.from || b.worth - a.worth);
}

/**
 * Every place with all its floors and everything that lives there: dungeons, lairs and bosses too.
 * Floors belong together if one leads to the other, unless the way down takes a level: then somewhere much harder begins. Each respawn of the world is in exactly one place.
 */
export function places(atlas: Atlas): Cave[] {
  const { links, maps, monsters, spawns } = atlas.guide;
  const inhabited = new Set(spawns.map(({ slot }) => slot));
  const indoors = new Set(maps.filter(({ slot, kind }) => kind !== "OVERWORLD" && inhabited.has(slot)).map(({ slot }) => slot));
  const divided = new Set(links.filter(({ level }) => level > 1).flatMap(({ slot, to }) => [`${slot} ${to.slot}`, `${to.slot} ${slot}`]));
  const inner = ({ slot, to }: Pick<GuideLink, "slot" | "to">) => indoors.has(slot) && indoors.has(to.slot) && !divided.has(`${slot} ${to.slot}`);
  // Whoever comes from outside begins at the floor that leads out.
  const doors = new Set(links.filter((link) => indoors.has(link.to.slot) && !inner(link)).map(({ to }) => to.slot));
  const placed = new Set<number>();
  const found: Cave[] = [];
  for (const map of [...maps].sort((a, b) => Number(doors.has(b.slot)) - Number(doors.has(a.slot)))) {
    if (!inhabited.has(map.slot) || placed.has(map.slot)) continue;
    const floors = [map.slot];
    for (const floor of floors) {
      for (const { slot, to } of links) if (slot === floor && inner({ slot, to }) && !floors.includes(to.slot)) floors.push(to.slot);
    }
    for (const floor of floors) placed.add(floor);
    const here = spawns.filter(({ slot }) => floors.includes(slot));
    const kinds = [...new Set(here.map(({ monster }) => monster))].map((key) => monsters[key]).sort((a, b) => a.level - b.level);
    found.push({
      key: `all ${map.key}`, slot: map.slot, name: map.name, underground: map.kind !== "OVERWORLD", spawns: here, monsters: kinds.map(({ name }) => name),
      from: kinds[0].level, to: kinds.at(-1)!.level, worth: worthOf(atlas, here), floors, whole: true,
    }); // prettier-ignore
  }
  return found.sort((a, b) => a.from - b.from || a.to - b.to);
}

/** Whether somebody of a level can take on what lives there alone. */
export const dares = ({ guide }: Atlas, level: number) => ({ monster }: GuideSpawn): boolean => {
  const { level: its, boss } = guide.monsters[monster];
  return its <= (boss ? level - BOSS : level + NEIGHBOUR);
}; // prettier-ignore

/** A cave with all the other floors of its place, and with everything there that somebody of a level can take on. */
export function widen(atlas: Atlas, cave: Cave, level: number): Cave {
  const place = cave.underground && !cave.whole ? places(atlas).find(({ floors }) => floors.includes(cave.slot)) : null;
  if (!place) return cave;
  const can = dares(atlas, level);
  return { ...cave, floors: place.floors, spawns: place.spawns.filter((spawn) => cave.spawns.includes(spawn) || can(spawn)) };
}

export const suits = ({ from, to }: Cave, level: number) => level >= from && level <= to;

/** Bosses, and everything much stronger than `strongest`, apart from what is `hunted`. */
export const tooStrong = ({ guide }: Atlas, slot: number, strongest: number, hunted: readonly GuideSpawn[] = []): GuideSpawn[] =>
  guide.spawns.filter(
    (spawn) => spawn.slot === slot && (guide.monsters[spawn.monster].boss || guide.monsters[spawn.monster].level > strongest + NEIGHBOUR) && !hunted.includes(spawn),
  );

/** Which tiles are out of the reach of all that. */
export function safeFrom(atlas: Atlas, slot: number, strongest: number, hunted: readonly GuideSpawn[] = []): Open {
  const strong = tooStrong(atlas, slot, strongest, hunted);
  return (x, y) => !strong.some((spawn) => apart(spawn.x, spawn.y, x, y) <= spawn.radius + NOTICE);
}

/** Where to stand to fight what lives in these places. If that is a single spot, it is walked around in. */
export function stands(atlas: Atlas, from: Spot, slot: number, spawns: GuideSpawn[], pass: Pass, safe: Open = () => true): Spot[] {
  const stops: Spot[] = [];
  const add = (x: number, y: number) => {
    const stop = atlas.inside(from, { slot, x1: x - 2, y1: y - 2, x2: x + 2, y2: y + 2 }, pass);
    if (stop && safe(stop.x, stop.y) && !stops.some((other) => apart(other.x, other.y, stop.x, stop.y) < 3)) stops.push(stop);
  };
  for (const { x, y, radius } of spawns) {
    add(x, y);
    const far = Math.ceil(radius / 2);
    if (radius > NEAR) for (const [dx, dy] of [[-far, -far], [far, -far], [far, far], [-far, far]]) add(x + dx, y + dy); // prettier-ignore
  }
  if (stops.length < 2) {
    for (const { x, y, radius } of spawns) for (const [dx, dy] of [[radius, 0], [0, radius], [-radius, 0], [0, -radius]]) add(x + dx, y + dy); // prettier-ignore
  }
  return stops;
}

/**
 * The shortest round through all stops, and back to the first, with a waypoint at every bend, so that
 * nothing is in the way between one and the next. It begins with the stop closest to `from`.
 * With `back` off it ends at the last stop.
 */
export function circuit(atlas: Atlas, from: Spot, stops: Spot[], pass: Pass, safe: Open = () => true, back = true): Spot[] {
  const map = stops.length ? atlas.maps.get(stops[0].slot) : undefined;
  if (!map) return [];
  const { slot } = stops[0];
  const open: Open = (x, y) => safe(x, y) && !atlas.isDoor(slot, x, y);
  const floods = stops.map(({ x, y }) => flood(map, [x, y], open));
  const far = (a: number, b: number) => floods[a][stops[b].y * map.width + stops[b].x];
  // Danger or a wall may lie between them. Then it is the part with the most stops.
  const parts = stops.map((_, a) => stops.map((_, b) => b).filter((b) => far(a, b) < Infinity));
  const part = parts.reduce((most, other) => (other.length > most.length ? other : most));
  const steps = new Map(part.map((i) => [i, atlas.way(from, stops[i], 0, pass)?.steps ?? Infinity]));
  const order = [part.reduce((best, i) => (steps.get(i)! < steps.get(best)! ? i : best))];
  while (order.length < part.length) {
    const here = order.at(-1)!;
    order.push(part.filter((i) => !order.includes(i)).reduce((best, i) => (far(here, i) < far(here, best) ? i : best)));
  }
  // Turning a stretch around is shorter wherever the round crosses itself.
  const at = (i: number) => order[i % order.length];
  for (let better = true; better; ) {
    better = false;
    for (let i = 1; i < order.length - 1; i++) {
      for (let j = i + 1; j < order.length; j++) {
        if (far(at(i - 1), at(j)) + far(at(i), at(j + 1)) >= far(at(i - 1), at(i)) + far(at(j), at(j + 1)) - 0.01) continue;
        order.splice(i, j - i + 1, ...order.slice(i, j + 1).reverse());
        better = true;
      }
    }
  }
  if (order.length === 1) return [stops[order[0]]];
  const free: Open = (x, y) => map.walkable(x, y) && open(x, y);
  const trodden = new Set<number>();
  const edge: Open = (x, y) => DIRECTIONS.some(([dx, dy]) => !map.walkable(x + dx, y + dy));
  const toll = (x: number, y: number) => (trodden.has(y * map.width + x) ? 0 : NEW) + (edge(x, y) ? EDGE : 0);
  const round: Spot[] = [];
  const known = order.map((i) => stops[i]);
  for (const [i, stop] of order.entries()) {
    const start = stops[stop];
    const goal = stops[at(i + 1)];
    round.push(start);
    if (!back && i === order.length - 1) break;
    const tiles = [start];
    for (const direction of findPath(map, [start.x, start.y], [goal.x, goal.y], 0, open, undefined, toll) ?? []) {
      const { x, y } = tiles.at(-1)!;
      tiles.push({ slot, x: x + DIRECTIONS[direction][0], y: y + DIRECTIONS[direction][1] });
    }
    for (const { x, y } of tiles) trodden.add(y * map.width + x);
    const between = tidy(tiles, known, free, edge).slice(1, -1);
    round.push(...between);
    known.push(...between);
  }
  return round;
}

/** Whether nothing is in the way on the straight line between two tiles, nor close beside it. */
function clear(a: Spot, b: Spot, free: Open): boolean {
  const [dx, dy] = [b.x - a.x, b.y - a.y];
  const parts = 4 * Math.max(Math.abs(dx), Math.abs(dy));
  const length = Math.hypot(dx, dy);
  for (let i = 0; i <= parts; i++) {
    for (const side of [-0.3, 0.3]) {
      const x = Math.round(a.x + (dx * i) / parts - (side * dy) / length);
      const y = Math.round(a.y + (dy * i) / parts + (side * dx) / length);
      if (!free(x, y)) return false;
    }
  }
  return true;
}

/**
 * As few waypoints as it takes for a way, so that nothing is in the way between one and the next: from its
 * first tile to its last, preferably on those that are `known`, and not next to a wall.
 */
function tidy(tiles: Spot[], known: Spot[], free: Open, edge: Open): Spot[] {
  const near = (a: Spot, b: Spot) => apart(a.x, a.y, b.x, b.y);
  const last = tiles.length - 1;
  if (last < 2) return [tiles[0], tiles[last]];
  const some = tiles.map((spot, at) => ({ spot, at, own: true, price: at % last ? FRESH + (edge(spot.x, spot.y) ? EDGE : 0) : 0 }));
  for (const spot of new Set(known)) {
    let at = 1;
    for (let i = 2; i < last; i++) if (near(tiles[i], spot) < near(tiles[at], spot)) at = i;
    if (near(tiles[at], spot) <= SNAP) some.push({ spot, at, own: false, price: 1 });
  }
  some.sort((a, b) => a.at - b.at);
  const best = some.map((_, i) => ({ total: i ? Infinity : 0, from: 0 }));
  for (let i = 1; i < some.length; i++) {
    for (let j = i - 1; j >= 0 && some[i].at - some[j].at <= STRIDE + 2 * SNAP; j--) {
      const [a, b] = [some[j].spot, some[i].spot];
      const far = near(a, b);
      const step = some[i].own && some[j].own && some[i].at - some[j].at === 1;
      // Of two that are equally good, the one with even steps.
      const total = best[j].total + some[i].price + Math.hypot(a.x - b.x, a.y - b.y) + (far / STRIDE) ** 2;
      if (far && far <= STRIDE && total < best[i].total && (step || clear(a, b, free))) best[i] = { total, from: j };
    }
  }
  const line: Spot[] = [];
  for (let i = some.length - 1; i > 0; i = best[i].from) line.push(some[i].spot);
  return [tiles[0], ...line.reverse()];
}

/** What decides about the round through a cave. As long as this is the same, a new one would only begin elsewhere. */
export function outline(atlas: Atlas, cave: Cave, level: number, pass: Pass): string {
  const { links, spawns } = atlas.guide;
  const list = (some: GuideSpawn[]) => some.map((spawn) => spawns.indexOf(spawn)).join();
  const open = cave.floors.filter((slot, i) => !i || links.some((link) => link.to.slot === slot && link.slot !== slot && pass(link)));
  const avoided = cave.whole ? "" : cave.floors.map((slot) => list(tooStrong(atlas, slot, Math.max(level, cave.from), cave.spawns))).join(";");
  return `${cave.key} ${open.join()} ${list(cave.spawns)} ${avoided}`;
}

/** The waypoints for a cave, floor after floor, or none if there is no way there, or none back. Floors that are closed are left out. */
export function route(atlas: Atlas, from: Spot, cave: Cave, level: number, pass: Pass): Spot[] {
  const round: Spot[] = [];
  // Each side of a tide is a round of its own, because the water keeps you there for a while.
  for (const slot of cave.floors) {
    const spawns = cave.spawns.filter((spawn) => spawn.slot === slot);
    if (!spawns.length) continue;
    const start = round.at(-1) ?? from;
    const safe = cave.whole ? () => true : safeFrom(atlas, slot, Math.max(level, cave.from), cave.spawns);
    round.push(...circuit(atlas, start, stands(atlas, start, slot, spawns, pass, safe), pass, safe, cave.floors.length === 1 || atlas.otherSide(slot) !== null));
  }
  const { towns } = atlas.guide;
  return round.length && (!towns.length || towns.some((town) => atlas.way(round[0], town, 2, pass))) ? round : [];
}

export interface Plan {
  cave: Cave;
  round: Spot[];
}

/**
 * The cave for a level: one whose range it is in, and among those the hardest. Without a cave
 * in range it is a place out in the open, and for whoever has outgrown everything the hardest there is.
 */
export function bestCave(atlas: Atlas, from: Spot, level: number, pass: Pass, avoid: (cave: Cave) => boolean = () => false): Plan | null {
  const possible = caves(atlas).filter((cave) => cave.from <= level && !avoid(cave));
  const rank = (cave: Cave) => (suits(cave, level) ? 2 : 0) + (cave.underground ? 1 : 0);
  possible.sort((a, b) => rank(b) - rank(a) || b.from - a.from || b.worth - a.worth);
  for (const cave of possible) {
    const round = route(atlas, from, cave, level, pass);
    if (round.length) return { cave, round };
  }
  return null;
}
