// The drawing itself: pictures as one number for each pixel, and everything the sprite editor does to them.
// A number holds alpha, blue, green and red, from high to low, as canvases have them in memory.
import { FRAME, FRAMES, ITEM_SIZE } from "../game/art";

export interface Sheet {
  width: number;
  height: number;
  cells: Uint32Array;
}
export interface Area {
  x: number;
  y: number;
  width: number;
  height: number;
}
export type Spot = [x: number, y: number];

export const DIRECTIONS = ["Away", "Right", "Towards you", "Left"];
export const STEPS = ["Standing", "Left foot", "Right foot"];
/** What the colour areas are painted with: parts of an outfit that every player colours for themselves. */
export const PARTS = { "#ffff00": "Hair", "#ff0000": "Body", "#00ff00": "Legs", "#0000ff": "Details" };

export const blank = (item: boolean): Sheet => {
  const [width, height] = item ? [ITEM_SIZE, ITEM_SIZE] : [FRAME * FRAMES, FRAME];
  return { width, height, cells: new Uint32Array(width * height) };
};
export const copy = (sheet: Sheet): Sheet => ({ ...sheet, cells: sheet.cells.slice() });

/** Where a frame is. An item has only one. */
export const frameArea = (sheet: Sheet, frame: number): Area =>
  sheet.width === ITEM_SIZE ? { x: 0, y: 0, width: ITEM_SIZE, height: ITEM_SIZE } : { x: frame * FRAME, y: 0, width: FRAME, height: FRAME };

export const pack = (hex: string): number => {
  const value = Number.parseInt(hex.slice(1), 16);
  return ((0xff << 24) | ((value & 255) << 16) | (value & 0xff00) | (value >> 16)) >>> 0;
};
export const unpack = (cell: number): string => `#${[cell & 255, (cell >> 8) & 255, (cell >> 16) & 255].map((v) => v.toString(16).padStart(2, "0")).join("")}`;

/** Lighter or darker. */
export const shade = (hex: string, factor: number): string => {
  const cell = pack(hex);
  const part = (shift: number) => {
    const value = (cell >> shift) & 255;
    return Math.round(factor > 1 ? value + (255 - value) * (factor - 1) : value * factor);
  };
  return unpack(part(0) | (part(8) << 8) | (part(16) << 16));
};

const has = (area: Area, x: number, y: number) => x >= 0 && y >= 0 && x < area.width && y < area.height;

/** One dab of the brush, and with an axis the same on its other side. Everything that would be outside of the frame is left out. */
export function dab(sheet: Sheet, area: Area, [x, y]: Spot, size: number, cell: number, axis = 0): void {
  const [left, top] = [x - Math.floor((size - 1) / 2), y - Math.floor((size - 1) / 2)];
  for (let i = 0; i < size * size; i++) {
    const [px, py] = [left + (i % size), top + Math.floor(i / size)];
    if (!has(area, px, py)) continue;
    const row = (area.y + py) * sheet.width + area.x;
    sheet.cells[row + px] = cell;
    const other = 2 * axis - 1 - px;
    if (axis && other >= 0 && other < area.width) sheet.cells[row + other] = cell;
  }
}

export function line(sheet: Sheet, area: Area, from: Spot, to: Spot, size: number, cell: number, axis = 0): void {
  const steps = Math.max(Math.abs(to[0] - from[0]), Math.abs(to[1] - from[1]), 1);
  for (let i = 0; i <= steps; i++) dab(sheet, area, [Math.round(from[0] + ((to[0] - from[0]) * i) / steps), Math.round(from[1] + ((to[1] - from[1]) * i) / steps)], size, cell, axis);
}

/** Pours a colour over everything of the same colour that hangs together. */
export function fill(sheet: Sheet, area: Area, [x, y]: Spot, cell: number): void {
  if (!has(area, x, y)) return;
  const index = (px: number, py: number) => (area.y + py) * sheet.width + area.x + px;
  const old = sheet.cells[index(x, y)];
  if (old === cell) return;
  const open: Spot[] = [[x, y]];
  while (open.length) {
    const [px, py] = open.pop()!;
    if (!has(area, px, py) || sheet.cells[index(px, py)] !== old) continue;
    sheet.cells[index(px, py)] = cell;
    open.push([px + 1, py], [px - 1, py], [px, py + 1], [px, py - 1]);
  }
}

/** One colour instead of another, in all frames. */
export function swap(sheet: Sheet, from: number, to: number): void {
  for (let i = 0; i < sheet.cells.length; i++) if (sheet.cells[i] === from) sheet.cells[i] = to;
}

export function cut(sheet: Sheet, area: Area): Uint32Array {
  const found = new Uint32Array(area.width * area.height);
  for (let y = 0; y < area.height; y++) found.set(sheet.cells.subarray((area.y + y) * sheet.width + area.x, (area.y + y) * sheet.width + area.x + area.width), y * area.width);
  return found;
}

/** Puts a frame there that was cut out, moved or mirrored if you like. What is moved out is gone. */
export function paste(sheet: Sheet, area: Area, cells: Uint32Array, { dx = 0, dy = 0, flip = false } = {}): void {
  for (let y = 0; y < area.height; y++) {
    for (let x = 0; x < area.width; x++) {
      const [fx, fy] = [flip ? area.width - 1 - x + dx : x - dx, y - dy];
      sheet.cells[(area.y + y) * sheet.width + area.x + x] = has(area, fx, fy) ? cells[fy * area.width + fx] : 0;
    }
  }
}

/** The edges of what is drawn in a frame, or null if there is nothing. */
export function edges(sheet: Sheet, area: Area): { left: number; right: number; top: number; bottom: number } | null {
  const found = { left: area.width, right: 0, top: area.height, bottom: 0 };
  cut(sheet, area).forEach((cell, i) => {
    if (!(cell >>> 24)) return;
    const [x, y] = [i % area.width, Math.floor(i / area.width)];
    found.left = Math.min(found.left, x);
    found.right = Math.max(found.right, x + 1);
    found.top = Math.min(found.top, y);
    found.bottom = Math.max(found.bottom, y + 1);
  });
  return found.right ? found : null;
}

/** The other frames of one direction mirrored: whoever goes left looks like whoever goes right. */
export function mirrorSide(sheet: Sheet, from: number, to: number): void {
  // The left foot becomes the right one, and everybody keeps standing where they stood.
  for (const [step, other] of [[0, 0], [1, 2], [2, 1]]) {
    const [source, target] = [frameArea(sheet, from * 3 + step), frameArea(sheet, to * 3 + other)];
    const found = edges(sheet, frameArea(sheet, from * 3));
    paste(sheet, target, cut(sheet, source), { flip: true, dx: found ? found.left + found.right - source.width : 0 });
  }
}

/** The colours that are used, the most frequent first. */
export function palette(sheet: Sheet, most = 32): string[] {
  const count = new Map<number, number>();
  for (const cell of sheet.cells) if (cell >>> 24) count.set(cell, (count.get(cell) ?? 0) + 1);
  return [...new Set([...count].sort((a, b) => b[1] - a[1]).slice(0, most * 2).map(([cell]) => unpack(cell)))].slice(0, most);
}

/** What the game has to know about a look: how high it is, and where its middle is. The same as in tools/make_sprites.py. */
export function measure(sheet: Sheet): { height: number; center: number } {
  const found = edges(sheet, frameArea(sheet, 6));
  return found ? { height: FRAME - found.top, center: Math.floor((found.left + found.right) / 2) } : { height: FRAME, center: FRAME / 2 };
}

const alike = (a: Uint32Array, b: Uint32Array) => a.every((cell, i) => cell === b[i]);

/** What is still missing, in words. Whatever is in `stop` has to be drawn before it can be saved. */
export function missing(sheet: Sheet): { stop: string[]; hints: string[] } {
  if (sheet.width === ITEM_SIZE) return { stop: edges(sheet, frameArea(sheet, 0)) ? [] : ["Nothing is drawn yet."], hints: [] };
  const frames = Array.from({ length: FRAMES }, (_, n) => cut(sheet, frameArea(sheet, n)));
  const empty = frames.flatMap((cells, n) => (cells.some((cell) => cell >>> 24) ? [] : [`${DIRECTIONS[Math.floor(n / 3)]}, ${STEPS[n % 3].toLowerCase()}`]));
  const still = DIRECTIONS.filter((_, d) => frames[d * 3].some((cell) => cell >>> 24) && (alike(frames[d * 3], frames[d * 3 + 1]) || alike(frames[d * 3], frames[d * 3 + 2])));
  return {
    stop: empty.length === FRAMES ? ["Nothing is drawn yet."] : empty.length ? [`Still empty: ${empty.join("; ")}.`] : [],
    hints: still.length ? [`It does not move its legs when it walks: ${still.join(", ").toLowerCase()}.`] : [],
  };
}

/** Pixels of an image file as a sheet, or into one frame of it. Says in words what size it has to be. */
export function place(sheet: Sheet, frame: number, from: Sheet): string {
  const area = frameArea(sheet, frame);
  if (from.width === sheet.width && from.height === sheet.height) sheet.cells.set(from.cells);
  else if (from.width === area.width && from.height === area.height) paste(sheet, area, from.cells);
  else if (sheet.width !== ITEM_SIZE && from.width === FRAME * 3 && from.height === FRAME * 4) {
    for (let n = 0; n < FRAMES; n++) paste(sheet, frameArea(sheet, n), cut(from, { x: (n % 3) * FRAME, y: Math.floor(n / 3) * FRAME, width: FRAME, height: FRAME }));
  } else {
    return sheet.width === ITEM_SIZE
      ? `The picture is ${from.width} by ${from.height} pixels. An item has ${ITEM_SIZE} by ${ITEM_SIZE}.`
      : `The picture is ${from.width} by ${from.height} pixels. It takes ${FRAME} by ${FRAME} for this frame, ${sheet.width} by ${FRAME} for all twelve side by side, or ${FRAME * 3} by ${FRAME * 4} with a row for each direction.`;
  }
  return "";
}
