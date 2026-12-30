// The map format and everything worked out from it. Mirrors server/game/tilemap.py.
//
// A map stores names, not sprite numbers: `palette` lists them, and `ground`
// and `objects` point into it. Borders between terrains and the shape of walls
// are not stored; they follow from what is next to what.

export interface WorldMap {
  width: number;
  height: number;
  palette: string[];
  ground: number[];
  objects: number[];
}

export interface Terrain {
  label: string;
  /** A terrain with edges spills over neighbours of a lower order. */
  order: number;
  tiles: number[];
  /** The tiles repeat as a block this size instead of being picked at random. */
  pattern?: [width: number, height: number];
  /** Border pieces for a neighbour to the N, E, S, W, NW, NE, SW and SE. */
  edges?: number[];
  blocked?: boolean;
}

export interface ObjectKind {
  label: string;
  group: string;
  /** One frame, or for walls: vertical, horizontal, pole, corner. */
  frames: number[];
  /** Walls, windows and doors with the same set join up. */
  set?: string;
  blocked?: boolean;
  opaque?: boolean;
  /** Lies on the ground, so creatures are drawn over it. */
  flat?: boolean;
  /** Opens your depot when you stand next to it. */
  depot?: boolean;
  /** Something to use when you stand next to it: a ladder, a rope spot or a treasure chest. */
  touch?: boolean;
}

export interface Look {
  sprite: string;
  /** Head, body, legs, details. */
  colors?: string[];
  tint?: string;
  strength?: number;
  /** Percent. */
  scale?: number;
  aura?: string;
  /** The pictures of what somebody wears, by slot. It is seen instead of `sprite`, see dress.ts. */
  worn?: Partial<Record<Visible, string>>;
}

/** The slots that can be seen on somebody. */
export type Visible = "HEAD" | "CHEST" | "LEGS" | "FEET" | "MAIN_HAND" | "OFF_HAND" | "BACKPACK";

export interface SpriteInfo {
  label: string;
  group: "outfit" | "creature";
  row: number;
  /** Row in masks.png, if parts of it can be coloured. */
  mask?: number;
  height: number;
  center: number;
  /** Its wings beat all the time. */
  flies?: boolean;
}

export interface Tileset {
  columns: number;
  ground_tiles: number;
  terrains: Record<string, Terrain>;
  objects: Record<string, ObjectKind>;
  looks: Record<string, SpriteInfo>;
  items: Record<string, { label: string; group: string; frame: number }>;
}

const SIDES = [
  [0, -1],
  [1, 0],
  [0, 1],
  [-1, 0],
  [-1, -1],
  [1, -1],
  [-1, 1],
  [1, 1],
] as const;
/** The two sides next to each corner, as indexes into SIDES. */
const BESIDE = [
  [0, 3],
  [0, 1],
  [2, 3],
  [2, 1],
];

const nameAt = (map: WorldMap, layer: "ground" | "objects", x: number, y: number): string =>
  x < 0 || y < 0 || x >= map.width || y >= map.height ? "" : map.palette[map[layer][y * map.width + x]];

export const groundAt = (map: WorldMap, x: number, y: number) => nameAt(map, "ground", x, y);
export const objectAt = (map: WorldMap, x: number, y: number) => nameAt(map, "objects", x, y);

/** A number that looks random but is always the same for the same tile. */
function scatter(x: number, y: number): number {
  let n = Math.imul(x, 374761393) + Math.imul(y, 668265263);
  n = Math.imul(n ^ (n >>> 13), 1274126177);
  return (n ^ (n >>> 16)) >>> 0;
}

/** The ground tiles to draw on one spot, bottom first. */
export function groundTiles(map: WorldMap, tileset: Tileset, x: number, y: number): number[] {
  const terrain = tileset.terrains[groundAt(map, x, y)];
  if (!terrain) return [];
  const { tiles, pattern } = terrain;
  const drawn = [
    pattern ? tiles[(y % pattern[1]) * pattern[0] + (x % pattern[0])] : tiles[scatter(x, y) % tiles.length],
  ];
  const around = SIDES.map(([dx, dy]) => groundAt(map, x + dx, y + dy));
  const higher = [...new Set(around)]
    .filter((name) => tileset.terrains[name]?.edges && tileset.terrains[name].order > terrain.order)
    .sort((a, b) => tileset.terrains[a].order - tileset.terrains[b].order);
  for (const name of higher) {
    const edges = tileset.terrains[name].edges!;
    around.forEach((neighbour, side) => {
      if (neighbour !== name) return;
      // A corner piece only shows where neither side beside it is already covered.
      if (side >= 4 && BESIDE[side - 4].some((beside) => around[beside] === name)) return;
      drawn.push(edges[side]);
    });
  }
  return drawn;
}

/** The frame of the object on a tile, or null. Walls pick the piece that joins their neighbours. */
export function objectFrame(map: WorldMap, tileset: Tileset, x: number, y: number): number | null {
  const kind = tileset.objects[objectAt(map, x, y)];
  if (!kind) return null;
  if (!kind.set) return kind.frames[0];
  const joins = (dx: number, dy: number) => tileset.objects[objectAt(map, x + dx, y + dy)]?.set === kind.set;
  const north = joins(0, -1);
  const west = joins(-1, 0);
  if (kind.frames.length === 2) return kind.frames[north && !west ? 0 : 1]; // windows and doors
  return kind.frames[north && west ? 3 : north ? 0 : west ? 1 : 2];
}

/** For each tile, whether it stops walking. */
export function blockedTiles(map: WorldMap, tileset: Tileset): boolean[] {
  return map.ground.map((ground, i) => {
    const terrain = tileset.terrains[map.palette[ground]];
    return !terrain || !!terrain.blocked || !!tileset.objects[map.palette[map.objects[i]]]?.blocked;
  });
}

/** Whether no wall stands between two tiles. The same as in server/game/tilemap.py. */
export function inSight(map: WorldMap, tileset: Tileset, x1: number, y1: number, x2: number, y2: number): boolean {
  const [dx, dy] = [Math.abs(x2 - x1), -Math.abs(y2 - y1)];
  const [sx, sy] = [x1 < x2 ? 1 : -1, y1 < y2 ? 1 : -1];
  let error = dx + dy;
  let [x, y] = [x1, y1];
  while (x !== x2 || y !== y2) {
    if ((x !== x1 || y !== y1) && tileset.objects[objectAt(map, x, y)]?.opaque) return false;
    const doubled = 2 * error;
    if (doubled >= dy) {
      error += dy;
      x += sx;
    }
    if (doubled <= dx) {
      error += dx;
      y += sy;
    }
  }
  return true;
}

// ------------------------------------------------------------------ editing

/** Finds a name in the palette, adding it if it is new. */
export function paletteIndex(map: WorldMap, name: string): number {
  const found = map.palette.indexOf(name);
  return found >= 0 ? found : map.palette.push(name) - 1;
}

/** Drops palette entries nothing uses any more, for saving. */
export function compact(map: WorldMap): WorldMap {
  const used = [...new Set([...map.ground, ...map.objects])].filter((i) => map.palette[i]).sort((a, b) => a - b);
  const renumber = new Map<number, number>(used.map((old, i) => [old, i + 1]));
  const move = (i: number) => renumber.get(i) ?? 0;
  return {
    ...map,
    palette: ["", ...used.map((i) => map.palette[i])],
    ground: map.ground.map(move),
    objects: map.objects.map(move),
  };
}

export function resize(map: WorldMap, width: number, height: number, fill: string): WorldMap {
  const next: WorldMap = { ...map, width, height, palette: [...map.palette], ground: [], objects: [] };
  const filler = paletteIndex(next, fill);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const inside = x < map.width && y < map.height;
      next.ground.push(inside ? map.ground[y * map.width + x] : filler);
      next.objects.push(inside ? map.objects[y * map.width + x] : 0);
    }
  }
  return next;
}

/** Every tile connected to this one with the same ground, for the fill tool. */
export function sameGround(map: WorldMap, x: number, y: number): number[] {
  const wanted = map.ground[y * map.width + x];
  const seen = new Uint8Array(map.width * map.height);
  const found: number[] = [];
  const queue = [y * map.width + x];
  seen[queue[0]] = 1;
  while (queue.length) {
    const i = queue.pop()!;
    found.push(i);
    const column = i % map.width;
    for (const [next, ok] of [
      [i - 1, column > 0],
      [i + 1, column < map.width - 1],
      [i - map.width, i >= map.width],
      [i + map.width, i + map.width < seen.length],
    ] as const) {
      if (!ok || seen[next] || map.ground[next] !== wanted) continue;
      seen[next] = 1;
      queue.push(next);
    }
  }
  return found;
}
