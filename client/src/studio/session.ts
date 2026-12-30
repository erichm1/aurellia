// One map being edited: the document, undo and redo, and the painting tools.
import { groundTiles, type Layer, paletteIndex, resize, sameGround, type Tileset, type WorldMap } from "../game/worldmap";
import type { MapDocument } from "../net/api";

export const MOST_UNDO = 60;
/** The group of objects that show ways and chests. */
export const WAYS = "Ways";
export type { Layer };
export type Tile = [x: number, y: number];

export class MapSession {
  /** Changes with every edit, so that views know when to draw again. */
  revision = 0;
  private past: MapDocument[] = [];
  private future: MapDocument[] = [];
  private stroke: MapDocument | null = null;
  private tiles: (number[] | undefined)[] = [];

  constructor(
    public doc: MapDocument,
    private readonly tileset: Tileset,
    private saved = doc,
  ) {}

  get map(): WorldMap {
    return this.doc.map;
  }

  get dirty(): boolean {
    return this.doc !== this.saved;
  }

  get canUndo(): boolean {
    return this.past.length > 0;
  }

  get canRedo(): boolean {
    return this.future.length > 0;
  }

  /** Call with the document that was sent, which may be older than the one on screen. */
  markSaved(doc: MapDocument): void {
    this.saved = doc;
  }

  /** The ground tiles to draw at a spot, remembered until something near it changes. */
  groundAt(x: number, y: number): number[] {
    return (this.tiles[y * this.map.width + x] ??= groundTiles(this.map, this.tileset, x, y));
  }

  /** Everything between begin() and end() is undone in one go. */
  begin(): void {
    if (this.stroke) return;
    this.stroke = this.doc;
    const { map } = this.doc;
    this.doc = { ...this.doc, map: { ...map, palette: [...map.palette], ground: [...map.ground], objects: [...map.objects], ...(map.roofs && { roofs: [...map.roofs] }) } };
  }

  /** `name` is "" to erase, which the ground cannot be. */
  paint(layer: Layer, name: string, tiles: Tile[]): void {
    const { map } = this;
    if (!this.stroke || (layer === "ground" && !name)) return;
    if (layer === "roofs" && !map.roofs) {
      if (!name) return;
      map.roofs = new Array<number>(map.width * map.height).fill(0);
    }
    const value = name ? paletteIndex(map, name) : 0;
    const grid = map[layer]!;
    for (const [x, y] of tiles) {
      if (x < 0 || y < 0 || x >= map.width || y >= map.height) continue;
      grid[y * map.width + x] = value;
      if (layer !== "ground") continue;
      for (let ny = Math.max(0, y - 1); ny <= Math.min(map.height - 1, y + 1); ny++) {
        for (let nx = Math.max(0, x - 1); nx <= Math.min(map.width - 1, x + 1); nx++) {
          this.tiles[ny * map.width + nx] = undefined;
        }
      }
    }
    this.revision++;
  }

  end(): void {
    const before = this.stroke;
    if (!before) return;
    this.stroke = null;
    const { map } = this.doc;
    const changed = (["ground", "objects", "roofs"] as const).some((layer) =>
      map[layer]?.some((value, i) => map.palette[value] !== before.map.palette[before.map[layer]?.[i] ?? 0]),
    );
    if (changed) this.remember(before);
    else this.doc = before;
    this.revision++;
  }

  fill(name: string, x: number, y: number): void {
    const { width } = this.map;
    const tiles = sameGround(this.map, x, y).map((i): Tile => [i % width, Math.floor(i / width)]);
    this.begin();
    this.paint("ground", name, tiles);
    this.end();
  }

  /** Spawns, zones, towns, people and the name. */
  edit(part: Partial<Omit<MapDocument, "map">>): void {
    this.remember(this.doc);
    this.doc = { ...this.doc, ...part };
    this.revision++;
  }

  /**
   * Changes ways, chests or ore together with the picture that shows them. `from` null: a new one.
   * `to` null: it is removed. Other objects stay as they are.
   */
  place(part: Partial<Omit<MapDocument, "map">>, picture: string, from: Tile | null, to: Tile | null): void {
    this.remember(this.doc);
    const map = { ...this.map, palette: [...this.map.palette], objects: [...this.map.objects] };
    const index = ([x, y]: Tile) => y * map.width + x;
    let shown = from ? map.palette[map.objects[index(from)]] : picture;
    if (from && (this.tileset.objects[shown]?.group === WAYS || (part.veins && this.tileset.objects[shown]?.touch))) map.objects[index(from)] = 0;
    else if (from) shown = "";
    if (shown && to && !map.objects[index(to)]) map.objects[index(to)] = paletteIndex(map, shown);
    this.doc = { ...this.doc, ...part, map };
    this.revision++;
  }

  /** Swaps the picture on one tile, as one step with the change it belongs to. */
  repaint(part: Partial<Omit<MapDocument, "map">>, picture: string, [x, y]: Tile): void {
    this.remember(this.doc);
    const map = { ...this.map, palette: [...this.map.palette], objects: [...this.map.objects] };
    map.objects[y * map.width + x] = paletteIndex(map, picture);
    this.doc = { ...this.doc, ...part, map };
    this.revision++;
  }

  resize(width: number, height: number, filler: string): void {
    const { spawns, zones, npcs, links, chests, veins } = this.doc;
    this.remember(this.doc);
    this.doc = {
      ...this.doc,
      map: resize(this.map, width, height, filler),
      spawns: spawns.filter((s) => s.x < width && s.y < height),
      npcs: npcs.filter((n) => n.x < width && n.y < height),
      links: links.filter((l) => l.x < width && l.y < height),
      chests: chests.filter((c) => c.x < width && c.y < height),
      veins: veins.filter((v) => v.x < width && v.y < height),
      zones: zones
        .filter((z) => z.x1 < width && z.y1 < height)
        .map((z) => ({ ...z, x2: Math.min(z.x2, width - 1), y2: Math.min(z.y2, height - 1) })),
    };
    this.tiles = [];
    this.revision++;
  }

  undo(): void {
    this.swap(this.past, this.future);
  }

  redo(): void {
    this.swap(this.future, this.past);
  }

  private swap(from: MapDocument[], to: MapDocument[]): void {
    this.end();
    const next = from.pop();
    if (!next) return;
    to.push(this.doc);
    this.doc = next;
    this.tiles = [];
    this.revision++;
  }

  private remember(before: MapDocument): void {
    this.past.push(before);
    if (this.past.length > MOST_UNDO) this.past.shift();
    this.future = [];
  }
}

/** A square of tiles around a point. Even sizes reach one further right and down. */
export function square(x: number, y: number, size: number): Tile[] {
  const start = Math.floor((size - 1) / 2);
  return Array.from({ length: size * size }, (_, i) => [x - start + (i % size), y - start + Math.floor(i / size)]);
}

export function rectangle([ax, ay]: Tile, [bx, by]: Tile): Tile[] {
  const tiles: Tile[] = [];
  for (let y = Math.min(ay, by); y <= Math.max(ay, by); y++) {
    for (let x = Math.min(ax, bx); x <= Math.max(ax, bx); x++) tiles.push([x, y]);
  }
  return tiles;
}

/** The tiles between two points, so that a fast mouse leaves no gaps. */
export function between([ax, ay]: Tile, [bx, by]: Tile): Tile[] {
  const steps = Math.max(Math.abs(bx - ax), Math.abs(by - ay), 1);
  return Array.from({ length: steps + 1 }, (_, i) => [
    Math.round(ax + ((bx - ax) * i) / steps),
    Math.round(ay + ((by - ay) * i) / steps),
  ]);
}
