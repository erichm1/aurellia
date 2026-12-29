// Loads the sprite sheets once and paints looks: outfit colours, tint and aura.
import type { Look, Tileset } from "./worldmap";

export const FRAME = 64;
export const FRAMES = 12;

export interface Art {
  tileset: Tileset;
  ground: HTMLImageElement;
  objects: HTMLImageElement;
  creatures: HTMLImageElement;
  masks: HTMLImageElement;
  items: HTMLImageElement;
}

export const ITEM_COLUMNS = 16;
export const ITEM_SIZE = 32;

function image(name: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const picture = new Image();
    picture.onload = () => resolve(picture);
    picture.onerror = () => reject(new Error("The game's pictures could not be loaded."));
    picture.src = `/sprites/${name}.png`;
  });
}

/** The picture of an item, or of the two things on the ground that are not items: gold, and a bag of several. */
export function itemFrame(art: Art, kinds: Map<string, { sprite: string }>, key: string): number {
  const sprite = key === "gold" ? "coins" : key === "bag" ? "satchel" : kinds.get(key)?.sprite;
  return art.tileset.items[sprite ?? "satchel"]?.frame ?? 0;
}

let loading: Promise<Art> | null = null;
export function loadArt(): Promise<Art> {
  loading ??= (async () => {
    const response = await fetch("/tileset.json");
    if (!response.ok) throw new Error("The game's pictures could not be loaded.");
    const [tileset, ground, objects, creatures, masks, items] = await Promise.all([
      response.json(),
      image("ground"),
      image("objects"),
      image("creatures"),
      image("masks"),
      image("items"),
    ]);
    return { tileset, ground, objects, creatures, masks, items };
  })().catch((error) => {
    loading = null; // so that trying again can work
    throw error;
  });
  return loading;
}

export const parseColor = (hex: string): [number, number, number] => {
  const value = Number.parseInt(hex.slice(1), 16);
  return [value >> 16, (value >> 8) & 255, value & 255];
};

/** Identifies a painted strip. Size is not part of it, because that is only applied when drawing. */
export const lookKey = ({ sprite, colors, tint, strength, aura }: Look) =>
  [sprite, colors?.join(""), tint, tint && (strength ?? 60), aura].join("|");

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

/** All twelve frames of a look side by side: north, east, south, west, each standing, left and right. */
export function paint(art: Art, look: Look): HTMLCanvasElement {
  const key = lookKey(look);
  const known = painted.get(key);
  if (known) return known;
  const { looks } = art.tileset;
  const info = looks[look.sprite] ?? Object.values(looks)[0];
  const canvas = document.createElement("canvas");
  canvas.width = FRAME * FRAMES;
  canvas.height = FRAME;
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  const row = (sheet: HTMLImageElement, index: number) => {
    context.clearRect(0, 0, canvas.width, FRAME);
    context.drawImage(sheet, 0, index * FRAME, canvas.width, FRAME, 0, 0, canvas.width, FRAME);
    return context.getImageData(0, 0, canvas.width, FRAME);
  };
  const mask = look.colors && info.mask !== undefined ? row(art.masks, info.mask).data : undefined;
  const picture = row(art.creatures, info.row);
  if (mask || look.tint) recolor(picture.data, look, mask);
  if (look.aura) outline(picture.data, canvas.width, FRAME, look.aura);
  context.putImageData(picture, 0, 0);
  if (painted.size >= MOST_PAINTED) painted.delete(painted.keys().next().value!);
  painted.set(key, canvas);
  return canvas;
}

/** Eight directions onto the four that are drawn: north, east, south, west. */
export const FACING = [0, 1, 1, 1, 2, 3, 3, 3];
