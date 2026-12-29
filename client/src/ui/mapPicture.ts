// Maps seen from far away: every tile is one pixel, in the average colour of its picture.
import type { Art } from "../game/art";
import { FRAME } from "../game/art";
import type { WorldMap } from "../game/worldmap";

const TILE = 32;
const STRIDE = TILE + 2; // ground tiles have a border of one pixel
type Color = [red: number, green: number, blue: number, cover: number];

const colors = new Map<string, Color>();
const pictures = new WeakMap<WorldMap, HTMLCanvasElement>();

function average(image: HTMLImageElement, x: number, y: number, size: number): Color {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  context.drawImage(image, x, y, size, size, 0, 0, size, size);
  const { data } = context.getImageData(0, 0, size, size);
  const sum = [0, 0, 0];
  let weight = 0;
  for (let i = 0; i < data.length; i += 4) {
    for (let c = 0; c < 3; c++) sum[c] += data[i + c] * data[i + 3];
    weight += data[i + 3];
  }
  return [...sum.map((value) => (weight ? value / weight : 0)), Math.min(1, weight / 255 / (TILE * TILE))] as Color;
}

function colorOf(art: Art, name: string): Color {
  let color = colors.get(name);
  if (!color) {
    const terrain = art.tileset.terrains[name];
    const thing = art.tileset.objects[name];
    const frame = terrain?.tiles[0] ?? thing?.frames[0];
    if (frame === undefined) color = [0, 0, 0, 0];
    else if (terrain) {
      const { columns } = art.tileset;
      color = average(art.ground, 1 + (frame % columns) * STRIDE, 1 + Math.floor(frame / columns) * STRIDE, TILE);
    } else {
      const columns = Math.floor(art.objects.width / FRAME);
      color = average(art.objects, (frame % columns) * FRAME, Math.floor(frame / columns) * FRAME, FRAME);
    }
    if (thing?.blocked) color[3] = Math.max(0.75, color[3]); // what is in the way should show
    colors.set(name, color);
  }
  return color;
}

/** One pixel for every tile. */
export function mapPicture(map: WorldMap, art: Art): HTMLCanvasElement {
  let canvas = pictures.get(map);
  if (canvas) return canvas;
  canvas = document.createElement("canvas");
  canvas.width = map.width;
  canvas.height = map.height;
  const context = canvas.getContext("2d")!;
  const picture = context.createImageData(map.width, map.height);
  const palette = map.palette.map((name) => colorOf(art, name));
  map.ground.forEach((ground, i) => {
    const below = palette[ground];
    const above = palette[map.objects[i]];
    for (let c = 0; c < 3; c++) picture.data[4 * i + c] = 1.15 * (below[c] * (1 - above[3]) + above[c] * above[3]);
    picture.data[4 * i + 3] = 255;
  });
  context.putImageData(picture, 0, 0);
  pictures.set(map, canvas);
  return canvas;
}
