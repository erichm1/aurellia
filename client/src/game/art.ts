// Loads the sprite sheets once and paints looks: outfit colours, tint and aura.
import { dress, type Icon } from "./dress";
import type { Look, SpriteInfo, Tileset } from "./worldmap";

export const FRAME = 64;
export const FRAMES = 12;

type Sheet = HTMLImageElement | HTMLCanvasElement;

export interface Art {
  tileset: Tileset;
  ground: HTMLImageElement;
  objects: HTMLImageElement;
  creatures: Sheet;
  masks: Sheet;
  items: Sheet;
  /** Armour to be coloured like what somebody wears: helmets, then shoulders and knees, then the backpack. */
  gear: HTMLImageElement;
  /** Another number each time the sprites were loaded again. */
  version: number;
}

/** A sprite that was drawn in the studio, as it is in content/drawn.json. Pictures are PNG in base64. */
export interface Drawing {
  key: string;
  name: string;
  kind: "outfit" | "creature" | "item";
  /** Twelve frames side by side for a look, one small one for an item. */
  picture: string;
  /** Which parts can be coloured. */
  mask?: string;
  height?: number;
  center?: number;
  flies?: boolean;
  /** For an item: what sort of thing it shows. */
  group?: string;
}

export const ITEM_COLUMNS = 16;
export const ITEM_SIZE = 32;

const image = (name: string) => picture(`/sprites/${name}.png`);

export function picture(address: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const found = new Image();
    found.onload = () => resolve(found);
    found.onerror = () => reject(new Error("The game's pictures could not be loaded."));
    found.src = address;
  });
}

/** The picture of an item, or of the two things on the ground that are not items: gold, and a bag of several. */
export function itemFrame(art: Art, kinds: Map<string, { sprite: string }>, key: string): number {
  const sprite = key === "gold" ? "coins" : key === "bag" ? "satchel" : kinds.get(key)?.sprite;
  return art.tileset.items[sprite ?? "satchel"]?.frame ?? 0;
}

/** The sprites drawn in the studio. Without them the game still works. */
async function drawings(): Promise<Drawing[]> {
  try {
    const response = await fetch("/drawn.json");
    const found = response.ok ? await response.json() : [];
    return Array.isArray(found) ? found : [];
  } catch {
    return [];
  }
}

/** Where everything goes: one row for each look and each mask, one place for each item, after those that are there already. */
export function placed(tileset: Tileset, drawn: Drawing[]): Tileset {
  const [looks, items] = [{ ...tileset.looks }, { ...tileset.items }];
  let row = Math.max(-1, ...Object.values(looks).map((it) => it.row)) + 1;
  let mask = Math.max(-1, ...Object.values(looks).map((it) => it.mask ?? -1)) + 1;
  let frame = Math.max(-1, ...Object.values(items).map((it) => it.frame)) + 1;
  for (const it of drawn) {
    if (it.kind === "item") items[it.key] = { label: it.name, group: it.group ?? "Goods", frame: frame++ };
    else looks[it.key] = { label: it.name, group: it.kind, row: row++, height: it.height ?? FRAME, center: it.center ?? FRAME / 2, ...(it.mask && { mask: mask++ }), ...(it.flies && { flies: true }) };
  }
  return { ...tileset, looks, items };
}

/** A sheet with room for more at its end. */
function longer(sheet: Sheet, height: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const canvas = document.createElement("canvas");
  canvas.width = sheet.width;
  canvas.height = Math.max(sheet.height, height);
  const context = canvas.getContext("2d")!;
  context.drawImage(sheet, 0, 0);
  return [canvas, context];
}

async function withDrawings(art: Art, drawn: Drawing[]): Promise<Art> {
  const load = (data?: string) => (data ? picture(`data:image/png;base64,${data}`) : Promise.resolve(null));
  const loaded = await Promise.all(drawn.map(async (it) => ({ it, picture: await load(it.picture).catch(() => null), mask: await load(it.mask).catch(() => null) })));
  const good = loaded.filter((entry) => entry.picture);
  if (!good.length) return art;
  const tileset = placed(art.tileset, good.map(({ it, mask }) => (mask ? it : { ...it, mask: undefined })));
  const rows = Object.values(tileset.looks);
  const most = (numbers: number[]) => Math.max(0, ...numbers.map((n) => n + 1));
  const [creatures, onCreatures] = longer(art.creatures, most(rows.map((it) => it.row)) * FRAME);
  const [masks, onMasks] = longer(art.masks, most(rows.map((it) => it.mask ?? -1)) * FRAME);
  const [items, onItems] = longer(art.items, Math.ceil(most(Object.values(tileset.items).map((it) => it.frame)) / ITEM_COLUMNS) * ITEM_SIZE);
  for (const { it, picture, mask } of good) {
    if (it.kind === "item") {
      const { frame } = tileset.items[it.key];
      onItems.drawImage(picture!, (frame % ITEM_COLUMNS) * ITEM_SIZE, Math.floor(frame / ITEM_COLUMNS) * ITEM_SIZE);
    } else {
      onCreatures.drawImage(picture!, 0, tileset.looks[it.key].row * FRAME);
      if (mask) onMasks.drawImage(mask, 0, tileset.looks[it.key].mask! * FRAME);
    }
  }
  const sheet = await new Promise<Blob | null>((resolve) => items.toBlob(resolve));
  if (sheet) document.documentElement.style.setProperty("--item-sheet", `url("${URL.createObjectURL(sheet)}")`); // for the icons in windows
  return { ...art, tileset, creatures, masks, items };
}

let loading: Promise<Art> | null = null;
let version = 0;
export function loadArt(): Promise<Art> {
  loading ??= (async () => {
    const response = await fetch("/tileset.json");
    if (!response.ok) throw new Error("The game's pictures could not be loaded.");
    const [tileset, drawn, ground, objects, creatures, masks, items, gear] = await Promise.all([
      response.json(),
      drawings(),
      image("ground"),
      image("objects"),
      image("creatures"),
      image("masks"),
      image("items"),
      image("gear"),
    ]);
    return withDrawings({ tileset, ground, objects, creatures, masks, items, gear, version: ++version }, drawn);
  })().catch((error) => {
    loading = null; // so that trying again can work
    throw error;
  });
  return loading;
}

const watching = new Set<() => void>();

/** Calls back whenever there are new sprites. */
export function watchArt(call: () => void): () => void {
  watching.add(call);
  return () => watching.delete(call);
}

/** Loads the sprites again, because somebody drew new ones. */
export async function refreshArt(): Promise<Art> {
  loading = null;
  const art = await loadArt();
  painted.clear();
  for (const call of watching) call();
  return art;
}

export const parseColor = (hex: string): [number, number, number] => {
  const value = Number.parseInt(hex.slice(1), 16);
  return [value >> 16, (value >> 8) & 255, value & 255];
};

/** Identifies a painted strip. Size is not part of it, because that is only applied when drawing. */
export const lookKey = ({ sprite, colors, tint, strength, aura, worn }: Look) =>
  [sprite, colors?.join(""), tint, tint && (strength ?? 60), aura, worn && Object.entries(worn).join()].join("|");

/** Which of the four colours a mask pixel stands for: yellow head, red body, green legs, blue details. */
const partOf = (r: number, g: number, b: number) => (r > 127 ? (g > 127 ? 0 : 1) : g > 127 ? 2 : b > 127 ? 3 : -1);

/** Recolours RGBA pixels in place. `mask` has the same size. */
export function recolor(pixels: Uint8ClampedArray, look: Look, mask?: Uint8ClampedArray): void {
  const parts = mask && look.colors?.map(parseColor);
  const tint = look.tint ? parseColor(look.tint) : null;
  const strength = (look.strength ?? 60) / 100;
  for (let i = 0; i < pixels.length; i += 4) {
    if (!pixels[i + 3]) continue;
    const light = (pixels[i] * 0.3 + pixels[i + 1] * 0.59 + pixels[i + 2] * 0.11) / 255;
    const part = parts && mask[i + 3] ? partOf(mask[i], mask[i + 1], mask[i + 2]) : -1;
    if (parts && part >= 0) {
      // Outfits are drawn in greys; brighten so that a colour looks like the one picked.
      for (let c = 0; c < 3; c++) pixels[i + c] = Math.min(255, parts[part][c] * light * 1.7 + light * light * 40);
    }
    if (tint) {
      for (let c = 0; c < 3; c++) {
        const tinted = Math.min(255, tint[c] * light * 1.5 + light * light * light * 70);
        pixels[i + c] += (tinted - pixels[i + c]) * strength;
      }
    }
  }
}

/** Draws a glowing outline around every frame, without leaking into the next frame. */
export function outline(pixels: Uint8ClampedArray, width: number, height: number, color: string): void {
  const [r, g, b] = parseColor(color);
  const solid = new Uint8Array(width * height);
  for (let i = 0; i < solid.length; i++) solid[i] = pixels[i * 4 + 3] > 40 ? 1 : 0;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (solid[y * width + x]) continue;
      let nearest = 3;
      for (let dy = -2; dy <= 2; dy++) {
        for (let dx = -2; dx <= 2; dx++) {
          const [nx, ny] = [x + dx, y + dy];
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
          if (Math.floor(nx / FRAME) !== Math.floor(x / FRAME) || !solid[ny * width + nx]) continue;
          nearest = Math.min(nearest, Math.abs(dx) + Math.abs(dy));
        }
      }
      if (nearest < 3) pixels.set([r, g, b, nearest === 1 ? 210 : 90], (y * width + x) * 4);
    }
  }
}

const painted = new Map<string, HTMLCanvasElement>();
const MOST_PAINTED = 400; // about 80 MB; the oldest are painted again if needed

/** Whoever wears something is drawn as this figure, which has a colour mask for each part of the body. */
const FIGURE = "soldier";

/** How large the picture of a look is, and where. */
export function shape({ tileset: { looks } }: Art, look: Look): SpriteInfo {
  return looks[look.worn ? FIGURE : look.sprite] ?? Object.values(looks)[0];
}

/** Colours for an outfit that cannot be coloured: those it is drawn in. */
function colorsOf(pixels: Uint8ClampedArray): string[] {
  const sum = [0, 0, 0];
  let count = 0;
  for (let i = 0; i < pixels.length; i += 4) {
    if (pixels[i + 3] < 128 || pixels[i] + pixels[i + 1] + pixels[i + 2] < 90) continue;
    count++;
    for (let c = 0; c < 3; c++) sum[c] += pixels[i + c];
  }
  const hex = (scale: number) => `#${sum.map((v) => Math.min(255, Math.round((v / Math.max(1, count)) * scale)).toString(16).padStart(2, "0")).join("")}`;
  return ["#8a5a2b", hex(1.15), hex(0.8), "#5a3a22"];
}

function icon({ tileset, items }: Art, name: string): Icon | null {
  const found = tileset.items[name];
  if (!found) return null;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = ITEM_SIZE;
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  context.drawImage(items, (found.frame % ITEM_COLUMNS) * ITEM_SIZE, Math.floor(found.frame / ITEM_COLUMNS) * ITEM_SIZE, ITEM_SIZE, ITEM_SIZE, 0, 0, ITEM_SIZE, ITEM_SIZE);
  return { pixels: context.getImageData(0, 0, ITEM_SIZE, ITEM_SIZE).data, group: found.group };
}

/** All twelve frames of a look side by side: north, east, south, west, each standing, left and right. */
export function paint(art: Art, look: Look): HTMLCanvasElement {
  const key = lookKey(look);
  const known = painted.get(key);
  if (known) return known;
  const info = shape(art, look);
  const canvas = document.createElement("canvas");
  canvas.width = FRAME * FRAMES;
  canvas.height = FRAME;
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  const row = (sheet: Sheet, index: number) => {
    context.clearRect(0, 0, canvas.width, FRAME);
    context.drawImage(sheet, 0, index * FRAME, canvas.width, FRAME, 0, 0, canvas.width, FRAME);
    return context.getImageData(0, 0, canvas.width, FRAME);
  };
  const colors = look.worn && !look.colors ? colorsOf(row(art.creatures, art.tileset.looks[look.sprite]?.row ?? info.row).data) : look.colors;
  const mask = colors && info.mask !== undefined ? row(art.masks, info.mask).data : undefined;
  const picture = row(art.creatures, info.row);
  if (mask || look.tint) recolor(picture.data, { ...look, colors }, mask);
  if (look.worn && mask) {
    const icons = Object.entries(look.worn).map(([slot, name]) => [slot, icon(art, name)]);
    const [helmet, plates, pack, hood, hat, crown, wings, horns, crest] = Array.from({ length: 9 }, (_, index) => row(art.gear, index).data);
    picture.data.set(dress({ base: picture.data, mask, helmet, plates, pack, hood, hat, crown, wings, horns, crest }, Object.fromEntries(icons.filter(([, found]) => found)), look.worn));
  }
  if (look.aura) outline(picture.data, canvas.width, FRAME, look.aura);
  context.putImageData(picture, 0, 0);
  if (painted.size >= MOST_PAINTED) painted.delete(painted.keys().next().value!);
  painted.set(key, canvas);
  return canvas;
}

const WINGBEAT_MS = 520;

/** How far up (1) or down (-1) the wings of a flying creature are. They also move when it stays in place. */
export const wingbeat = (ms: number) => Math.sin((ms / WINGBEAT_MS) * 2 * Math.PI);

/** Which of the three drawn pictures is closest to this: 1 is the left foot in front, -1 the right one, and 0 is standing. */
export const drawnFrame = (pose: number) => (pose >= 0.5 ? 1 : pose <= -0.5 ? 2 : 0);

/** Eight directions onto the four that are drawn: north, east, south, west. */
export const FACING = [0, 1, 1, 1, 2, 3, 3, 3];
