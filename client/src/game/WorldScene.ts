import Phaser from "phaser";
import type { MovementKeys } from "../input/keyboard";
import * as p from "../net/protocol";
import { drawnFrame, FACING, FRAME, FRAMES, ITEM_SIZE, itemFrame, lookKey, paint, shape, wingbeat } from "./art";
import { FINE, FINE_FRAMES, poseFrame } from "./fine";
import { finer, type Sheet } from "./finer";
import type { Entity, GameClient } from "./GameClient";
import { follow, type Follower } from "./movement";
import { getOptions } from "./options";
import { bursts, flightMs, paintShot, shotKey } from "./shots";
import { type Skull, SKULL_COLORS, SKULL_SHAPE } from "./pvp";
import { strainColor } from "./strains";
import { enlargement, PATCH, patchesIn } from "./view";
import { findRoofs, groundTiles, type Look, objectAt, objectFrame, roofFrames } from "./worldmap";

const TILE = 32;
// Things on the same row overlap from left to right, and rows from top to
// bottom, because everything leans up and to the left.
const DEPTH = { ground: -300, flat: -200, floor: -100, roofs: 1.2e6, effects: 1.5e6, names: 2e6, bubbles: 3e6 };
const depthAt = (x: number, y: number) => (y + 1) * TILE + x * 0.05;
const ELEMENTS: Record<string, number> = {
  PHYSICAL: 0xe8e4da,
  FIRE: 0xff8a3c,
  ICE: 0x8fd6ff,
  NATURE: 0x9be06a,
  ARCANE: 0xc79bff,
  HOLY: 0xffe28a,
  HASTE: 0xffe28a,
};
const CRITICAL = 0xffa132;
const SKULL = 11; // pixels of the world

/** The skull beside the name of somebody who has attacked players, four times as large as it is shown. */
function skullOf(kind: Exclude<Skull, "">): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SKULL * 4;
  const c = canvas.getContext("2d")!;
  c.scale(canvas.width / 18, canvas.height / 18);
  c.translate(1, 1);
  const [fill, edge] = SKULL_COLORS[kind];
  const shape = new Path2D(SKULL_SHAPE);
  c.lineWidth = 2;
  c.lineJoin = "round";
  c.strokeStyle = c.fillStyle = edge;
  c.stroke(shape);
  c.fill(shape, "nonzero");
  c.fillStyle = fill;
  c.fill(shape, "evenodd");
  return canvas;
}

/** What is left of somebody: a skull on crossed bones, twice as large as it is shown. */
function bones(): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const c = canvas.getContext("2d")!;
  const glow = c.createRadialGradient(32, 36, 4, 32, 36, 30);
  glow.addColorStop(0, "rgba(110, 230, 150, 0.55)");
  glow.addColorStop(1, "rgba(110, 230, 150, 0)");
  c.fillStyle = glow;
  c.fillRect(0, 0, 64, 64);
  c.lineCap = "round";
  for (const [color, width] of [["#241d16", 9], ["#cfc5a8", 5]] as const) {
    c.strokeStyle = c.fillStyle = color;
    c.lineWidth = width;
    for (const [x1, y1, x2, y2] of [[12, 30, 52, 50], [52, 30, 12, 50], [20, 54, 44, 55]]) {
      c.beginPath();
      c.moveTo(x1, y1);
      c.lineTo(x2, y2);
      c.stroke();
      for (const [x, y] of [[x1, y1 - 2], [x1, y1 + 3], [x2, y2 - 2], [x2, y2 + 3]]) {
        c.beginPath();
        c.arc(x, y, width / 2, 0, 7);
        c.fill();
      }
    }
  }
  const skull = (color: string, more: number) => {
    c.fillStyle = color;
    c.beginPath();
    c.arc(32, 28, 13 + more, 0, 7);
    c.rect(25 - more, 34, 14 + 2 * more, 11 + more);
    c.fill();
  };
  skull("#241d16", 2);
  skull("#e8dfc4", 0);
  c.fillStyle = "#fffbe8";
  c.beginPath();
  c.ellipse(27, 21, 5, 3, -0.6, 0, 7);
  c.fill();
  c.fillStyle = "#241d16";
  for (const x of [26.5, 37.5]) {
    c.beginPath();
    c.ellipse(x, 30, 3.6, 4.2, 0, 0, 7);
    c.fill();
  }
  c.fillRect(31, 35, 2, 3);
  for (const x of [28, 31.5, 35]) c.fillRect(x, 40, 1.4, 5);
  return canvas;
}
const LIFE = 0xff5a64;
const MANA = 0x6aa8ff;
/** How many critical hits flash at the same time, and how many drops fly for each kind of leech. */
const MOST_BURSTS = 8;
const DROPS = 4;
/** How long a roof takes to come and go. */
const ROOF_MS = 180;
const BAR = 26;
/** Riders sit this far up the animal, and this many pixels of their legs are behind it. */
const SADDLE = 0.6;
const LEGS = 9;

/** Fine pictures only show when they are drawn at least this large. Below that there are more pixels in them than on the screen. */
const FINE_FROM = 1.5;
/** How many looks keep their fine pictures, apart from those in view. */
const MOST_FINE = 60;

/** The pictures of a look: as they were drawn, and finer once those are made. */
interface Skin {
  look: Look;
  texture: string;
  fine?: string;
  /** Set once the fine ones were asked for. */
  stop?: () => void;
}

interface Avatar {
  skin?: Skin;
  sprite: Phaser.GameObjects.Sprite;
  label: Phaser.GameObjects.Text;
  barBack: Phaser.GameObjects.Rectangle;
  bar: Phaser.GameObjects.Rectangle;
  headroom: number;
  /** Where the middle of the drawing is, from the tile's right edge. */
  middle: number;
  look: Look | null;
  /** The sign over somebody with a quest for you. */
  mark?: Phaser.GameObjects.Text;
  skull?: Phaser.GameObjects.Image;
  /** Around the feet of an echo. */
  ring?: Phaser.GameObjects.Ellipse;
  bubble?: { text: Phaser.GameObjects.Text; until: number };
  /** What walks behind them, and what they ride. */
  pet?: { beast: Beast; at: Follower };
  mount?: Beast;
}

/** An animal that belongs to somebody. */
interface Beast {
  look: Look;
  skin: Skin;
  sprite: Phaser.GameObjects.Sprite;
  height: number;
}

const nameOf = ({ title, name, guild, ascension }: p.EntityInfo) => `${title ? `${title} ` : ""}${"★".repeat(ascension ?? 0)}${name}${guild ? ` [${guild}]` : ""}`;

/** While you hold a mouse button, how often the way is worked out again. */
const LEAD_MS = 150;
/** While you hold the button, a walk begins this much later, because the other button may follow: then you look instead. */
const BOTH_MS = 120;
/** How close to walk to somebody to talk to them: they move a little. */
const NEXT_TO = 2;

export class WorldScene extends Phaser.Scene {
  private avatars = new Map<Entity, Avatar>();
  private skins = new Map<string, Skin>();
  /** Whether to show the fine pictures. */
  private fine = false;
  private stopListening: (() => void)[] = [];
  private grounds: Phaser.GameObjects.GameObject[] = [];
  /** Trees, walls and the like. Only those in view have a picture, because each one costs time in every frame. */
  private roofs: { picture: Phaser.GameObjects.Image }[] = [];
  /** Which roof lies over a tile, by its place on the map. */
  private roofOf = new Map<number, number>();
  /** The roof you are under. */
  private inside?: number;
  private things = new Map<string, { x: number; y: number; frame: number; flat: boolean }[]>();
  private pictures = new Map<string, Phaser.GameObjects.Image[]>();
  private spare: Phaser.GameObjects.Image[] = [];
  private patches = "";
  private signs: Phaser.GameObjects.Text[] = [];
  private piles = new Map<string, { icon: string; picture: Phaser.GameObjects.Image }>();
  private targetMark!: Phaser.GameObjects.Rectangle;
  private aimMark!: Phaser.GameObjects.Rectangle;
  private pointMark!: Phaser.GameObjects.Rectangle;

  constructor(
    private readonly client: GameClient,
    private readonly keys: MovementKeys,
    private readonly steer: () => number | null,
    /** Walks to a tile, or next to it, and then does something. */
    private readonly walk: (x: number, y: number, reach: number, then?: () => void) => void,
    /** Not there after all. */
    private readonly halt: () => void,
  ) {
    super("world");
  }

  create(): void {
    this.textures.addImage("ground", this.client.art.ground);
    this.textures.addSpriteSheet("objects", this.client.art.objects, { frameWidth: FRAME, frameHeight: FRAME });
    this.drawMap();
    const mark = (color: number) =>
      this.add.rectangle(0, 0, TILE - 2, TILE - 2).setStrokeStyle(2, color).setDepth(DEPTH.floor).setVisible(false);
    this.targetMark = mark(0xe5523f);
    this.aimMark = mark(0xffe28a).setDepth(DEPTH.effects);
    this.pointMark = mark(0xffffff).setDepth(DEPTH.effects);

    this.fitCamera();
    void this.client.loadWays().catch(() => undefined); // then the portals just have no signs
    this.scale.on("resize", this.fitCamera, this);
    this.input.mouse?.disableContextMenu();
    this.input.on("pointerdown", this.onPointer, this);
    this.stopListening = [
      this.client.on("chat", (line) => {
        if (line.channel === p.CHAT_LOCAL && line.id !== undefined) this.say(line.id, line.text);
      }),
      this.client.on("effect", (event) => document.hidden || this.play(event)), // nobody would see it, and it would all pile up
      this.client.on("map", () => this.drawMap()),
      this.client.on("ways", () => this.putSigns()),
      this.client.on("place", () => this.keys.clear()), // or a held key could walk you straight back
    ];
    this.events.once("destroy", () => {
      for (const stop of this.stopListening) stop();
      this.scale.off("resize", this.fitCamera, this);
      for (const { stop } of this.skins.values()) stop?.();
    });
    this.time.addEvent({ delay: 5000, loop: true, callback: () => this.tidy() });
  }

  // Everything is drawn as if the map you are on began at 0, 0.
  private left = (x: number) => (x - this.client.origin[0]) * TILE;
  private top = (y: number) => (y - this.client.origin[1]) * TILE;

  private drawMap(): void {
    for (const part of this.grounds) part.destroy();
    for (const key of this.pictures.keys()) this.clearPatch(key);
    this.things.clear();
    this.patches = "";
    for (const { picture } of this.piles.values()) picture.destroy();
    this.piles.clear();
    const { map, art } = this.client;
    const { width, height } = map;
    // Ground and its borders become a stack of tile layers, as many as the busiest tile needs.
    const layers: number[][] = [];
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        groundTiles(map, art.tileset, x, y).forEach((tile, i) => {
          (layers[i] ??= new Array(width * height).fill(0))[y * width + x] = tile + 1;
        });
      }
    }
    const { columns, ground_tiles } = art.tileset;
    const tiled = {
      type: "map", version: "1.10", orientation: "orthogonal", renderorder: "right-down", infinite: false,
      width, height, tilewidth: TILE, tileheight: TILE,
      layers: layers.map((data, i) => ({
        id: i + 1, name: `${i}`, type: "tilelayer", width, height, x: 0, y: 0, opacity: 1, visible: true, data,
      })),
      tilesets: [{
        firstgid: 1, name: "ground", image: "ground", tilewidth: TILE, tileheight: TILE, margin: 1, spacing: 2, columns,
        tilecount: ground_tiles, imagewidth: art.ground.width, imageheight: art.ground.height,
      }],
    };
    this.cache.tilemap.remove("map");
    this.cache.tilemap.add("map", { format: Phaser.Tilemaps.Formats.TILED_JSON, data: tiled });
    const tilemap = this.make.tilemap({ key: "map" });
    const tiles = tilemap.addTilesetImage("ground", "ground")!;
    this.grounds = layers.map((_, i) => tilemap.createLayer(`${i}`, tiles)!.setDepth(DEPTH.ground + i));
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const frame = objectFrame(map, art.tileset, x, y);
        if (frame === null) continue;
        const { flat } = art.tileset.objects[objectAt(map, x, y)];
        const key = `${Math.floor(x / PATCH)},${Math.floor(y / PATCH)}`;
        if (!this.things.has(key)) this.things.set(key, []);
        this.things.get(key)!.push({ x, y, frame, flat: Boolean(flat) });
      }
    }
    this.drawRoofs();
    this.putSigns();
  }

  /** One picture for each house, so that all of its roof can go at once. */
  private drawRoofs(): void {
    for (const { picture } of this.roofs) picture.destroy();
    this.roofs.forEach((_, i) => this.textures.remove(`roof:${i}`));
    this.roofOf.clear();
    const { map, art } = this.client;
    this.roofs = findRoofs(map, art.tileset).map((roof, i) => {
      const texture = this.textures.createCanvas(`roof:${i}`, (roof.x2 - roof.x1 + 1) * TILE, (roof.y2 - roof.y1 + 1) * TILE)!;
      // Pieces reach over their neighbours, so those further down and right come later.
      for (const [x, y] of roof.tiles) this.roofOf.set(y * map.width + x, i);
      for (let y = roof.y1; y <= roof.y2; y++) {
        for (let x = roof.x1; x <= roof.x2; x++) {
          if (this.roofOf.get(y * map.width + x) !== i) continue;
          for (const frame of roofFrames(map, art.tileset, x, y)) texture.drawFrame("objects", frame, (x - roof.x1 - 1) * TILE, (y - roof.y1 - 1) * TILE);
        }
      }
      texture.refresh();
      const picture = this.add.image((roof.x1 - 1) * TILE, (roof.y1 - 1) * TILE, `roof:${i}`).setOrigin(0, 0).setDepth(DEPTH.roofs);
      return { picture };
    });
  }

  private houseAt(x: number, y: number): number | undefined {
    const [left, top] = this.client.origin;
    return this.roofOf.get((Math.round(y) - top) * this.client.map.width + Math.round(x) - left);
  }

  /** The roof over you goes away, and comes back once you have left. */
  private liftRoofs(ms: number): void {
    const { x, y } = this.client.me.glide;
    this.inside = this.houseAt(x, y);
    this.roofs.forEach(({ picture }, i) => {
      const wanted = i === this.inside ? 0 : 1;
      if (picture.alpha === wanted) return;
      const step = ms / ROOF_MS;
      picture.setAlpha(wanted ? Math.min(1, picture.alpha + step) : Math.max(0, picture.alpha - step)).setVisible(picture.alpha > 0);
    });
  }

  private clearPatch(key: string): void {
    for (const picture of this.pictures.get(key)!) this.spare.push(picture.setVisible(false));
    this.pictures.delete(key);
  }

  /** Gives what comes into view a picture, and takes it from what is out of it. */
  private drawThings(): void {
    const { scrollX, scrollY, width, height, zoom } = this.cameras.main;
    const [x, y, across, down] = [scrollX + width / 2, scrollY + height / 2, width / zoom / 2, height / zoom / 2];
    const [left, top, right, bottom] = patchesIn(x - across, y - down, x + across, y + down);
    const patches = `${left},${top},${right},${bottom}`;
    if (patches === this.patches) return;
    this.patches = patches;
    const seen = new Set<string>();
    for (let row = top; row <= bottom; row++) for (let column = left; column <= right; column++) seen.add(`${column},${row}`);
    for (const key of [...this.pictures.keys()]) if (!seen.has(key)) this.clearPatch(key);
    for (const key of seen) {
      const things = this.things.get(key);
      if (!things || this.pictures.has(key)) continue;
      this.pictures.set(key, things.map(({ x, y, frame, flat }) =>
        (this.spare.pop() ?? this.add.image(0, 0, "objects")).setFrame(frame).setOrigin(1, 1).setVisible(true)
          .setPosition((x + 1) * TILE, (y + 1) * TILE).setDepth(flat ? DEPTH.flat : depthAt(x, y)),
      )); // prettier-ignore
    }
  }

  /** Above every portal to another map: where it leads, and from which level. */
  private putSigns(): void {
    for (const sign of this.signs) sign.destroy();
    const { map, place, ways } = this.client;
    this.signs = ways
      .filter((way) => !way.tide)
      .filter(({ slot, x, y, to }) => slot === place?.slot && to.slot !== slot && objectAt(map, x, y) === "portal")
      .map(({ x, y, name, level }) =>
        this.text(level > 1 ? `${name}\nlevel ${level}` : name, "#d9c8ff", 8).setPosition((x + 0.5) * TILE, y * TILE).setDepth(DEPTH.names),
      );
  }

  update(time: number, ms: number): void {
    const now = performance.now();
    this.follow(now);
    this.fine = getOptions().fullHd && this.cameras.main.zoom >= FINE_FROM;
    this.client.frame(this.steer, time);

    this.liftRoofs(ms);
    const visible = new Set<Entity>([this.client.me, ...this.client.others.values()]);
    for (const [entity, avatar] of this.avatars) if (!visible.has(entity)) this.dismiss(entity, avatar);
    for (const entity of visible) this.draw(entity, now);

    const { x, y } = this.client.me.glide;
    this.cameras.main.centerOn(this.snap(this.left(x + 1)) - TILE / 2, this.snap(this.top(y + 1)) - TILE / 2);
    this.drawThings();
    this.drawPiles();
    this.drawCorpses(now);
    this.drawMarks();
  }

  private corpses = new Map<string, Phaser.GameObjects.Image>();

  /** Bones with a green shimmer, for as long as somebody can wake them. */
  private drawCorpses(now: number): void {
    const { corpses } = this.client;
    for (const [tile, picture] of this.corpses) {
      if ((corpses.get(tile)?.until ?? 0) > now) continue;
      picture.destroy();
      this.corpses.delete(tile);
    }
    for (const [tile, { x, y, until }] of corpses) {
      if (until <= now) continue;
      let picture = this.corpses.get(tile);
      if (!picture) {
        if (!this.textures.exists("corpse")) this.textures.addCanvas("corpse", bones());
        picture = this.add.image(this.left(x + 0.5), this.top(y + 0.6), "corpse").setDepth(DEPTH.floor + 0.5).setScale(0.5).setAngle(((x * 7 + y * 13) % 5) * 8 - 16);
        this.corpses.set(tile, picture);
      }
      picture.setAlpha(0.86 + 0.14 * Math.sin(now / 400 + x));
    }
  }

  private drawPiles(): void {
    const { piles, kinds, art } = this.client;
    for (const [tile, { icon, picture }] of this.piles) {
      if (piles.get(tile)?.icon === icon) continue;
      picture.destroy();
      this.piles.delete(tile);
    }
    for (const [tile, { x, y, icon }] of piles) {
      if (this.piles.has(tile)) continue;
      const frame = itemFrame(art, kinds, icon);
      const picture = this.add.image(this.left(x + 0.5), this.top(y + 0.55), this.itemSheet(), frame).setDepth(DEPTH.floor + 1);
      this.piles.set(tile, { icon, picture });
    }
  }

  // ------------------------------------------------------------------ mouse

  private tileUnder(pointer: Phaser.Input.Pointer): p.Tile {
    const point = this.cameras.main.getWorldPoint(pointer.x, pointer.y);
    const [left, top] = this.client.origin;
    return [left + Math.floor(point.x / TILE), top + Math.floor(point.y / TILE)];
  }

  private led = { to: "", at: 0 };
  /** When a button went down that means a walk, unless the other one follows. */
  private pressed = 0;

  /** As long as the button is held, you walk to wherever the pointer is. */
  private follow(now: number): void {
    const pointer = this.input.activePointer;
    if (this.pressed) {
      if (now - this.pressed < BOTH_MS && (pointer.leftButtonDown() || pointer.rightButtonDown())) return;
      this.pressed = 0;
      this.leadTo(pointer, now);
      return;
    }
    if (!this.led.to || now - this.led.at < LEAD_MS) return;
    if (!pointer.leftButtonDown() && !pointer.rightButtonDown()) this.led.to = "";
    else this.leadTo(pointer, now);
  }

  private leadTo(pointer: Phaser.Input.Pointer, now: number): void {
    const [x, y] = this.tileUnder(pointer);
    if (this.led.to === `${x},${y}` || !this.client.ground.inside(x, y)) return;
    this.led = { to: `${x},${y}`, at: now };
    // Whoever clicks on a wall, a tree or somebody means the ground next to it.
    const taken = [...this.client.others.values()].some(({ info }) => info.x === x && info.y === y && !info.echo && !info.servant);
    this.walk(x, y, taken || !this.client.ground.walkable(x, y) ? 1 : 0);
  }

  /** Who stands under the pointer. `all`: also yourself, and whom a necromancer has woken. */
  private whoIsUnder(pointer: Phaser.Input.Pointer, all: boolean): Entity | null {
    const { x, y } = this.cameras.main.getWorldPoint(pointer.x, pointer.y);
    let best: Entity | null = null;
    for (const [entity, { sprite, headroom, middle }] of this.avatars) {
      if ((!all && (entity === this.client.me || entity.info.servant)) || Math.abs(x - sprite.x + middle) > Math.max(15, headroom / 2)) continue;
      if (y > sprite.y || y < sprite.y - headroom) continue;
      if (!best || sprite.y > this.avatars.get(best)!.sprite.y) best = entity; // the one drawn in front
    }
    return best;
  }

  /** What is aimed at: whoever is on the tile, or whose picture reaches over it, or the tile itself. */
  private aimedAt(pointer: Phaser.Input.Pointer): p.Tile {
    const [x, y] = this.tileUnder(pointer);
    const { aiming, others } = this.client;
    const mine = this.client.position();
    if (aiming?.target === "SPOT" || (x === mine.x && y === mine.y) || [...others.values()].some(({ info }) => info.x === x && info.y === y)) return [x, y];
    const who = this.whoIsUnder(pointer, true);
    if (!who) return [x, y];
    return who === this.client.me ? [mine.x, mine.y] : [who.info.x, who.info.y];
  }

  /** Both buttons walk. The left one together with Ctrl or Shift does something: attack, talk, open. Both at once look. */
  private onPointer(pointer: Phaser.Input.Pointer): void {
    if (pointer.button !== 0 && pointer.button !== 2) return;
    const began = this.led.to;
    this.led.to = "";
    this.pressed = 0;
    if (pointer.leftButtonDown() && pointer.rightButtonDown()) {
      if (began) this.halt(); // the first of the two has sent you there
      const who = this.whoIsUnder(pointer, true);
      if (who) this.client.look(who);
      else this.client.lookAt(...this.tileUnder(pointer));
      return;
    }
    if (this.client.aiming) {
      if (pointer.button) this.client.setAiming(null);
      else this.client.castAt(...this.aimedAt(pointer));
      return;
    }
    if (pointer.button || !(pointer.event.ctrlKey || pointer.event.shiftKey)) {
      this.pressed = performance.now();
      return;
    }
    const best = this.whoIsUnder(pointer, false);
    if (best?.info.echo) this.client.explain(`An echo of ${best.info.name.replace("Echo of ", "")}. Step on it to call up more of its kind.`);
    else if (best?.info.npc) {
      const { id, x, y } = best.info;
      if (this.client.canTalkTo(best)) this.client.talk(id);
      else this.walk(x, y, NEXT_TO, () => this.client.talk(id));
    }
    else if (best) this.client.pick(best);
    else {
      const [x, y] = this.tileUnder(pointer);
      if (this.client.outOfReach(x, y)) this.walk(x, y, 1, () => this.client.touch(x, y));
      else this.client.touch(x, y);
    }
  }

  private drawMarks(): void {
    const { target, aiming, pointed } = this.client;
    this.pointMark.setVisible(pointed !== null);
    if (pointed) this.pointMark.setPosition(this.left(pointed.glide.x + 0.5), this.top(pointed.glide.y + 0.5));
    this.targetMark.setVisible(target !== null);
    if (target) this.targetMark.setPosition(this.left(target.glide.x + 0.5), this.top(target.glide.y + 0.5));
    this.aimMark.setVisible(aiming !== null);
    if (aiming) {
      const [x, y] = this.tileUnder(this.input.activePointer);
      this.aimMark.setPosition(this.left(x + 0.5), this.top(y + 0.5));
    }
  }

  // ---------------------------------------------------------------- avatars

  private fitCamera(): void {
    this.cameras.main.setZoom(enlargement(this.scale.width, this.scale.height));
    for (const sign of this.signs) sign.setResolution(this.textResolution());
    for (const { label, bubble } of this.avatars.values()) {
      label.setResolution(this.textResolution());
      bubble?.text.setResolution(this.textResolution());
    }
  }

  /** So that letters are drawn as large as they are shown. */
  private textResolution = () => Math.max(1, this.cameras.main.zoom);

  /** To a whole pixel of the screen. The view and everybody in it move by the same ones, so nobody trembles on the ground. */
  private snap = (pixels: number) => Math.round(pixels * this.cameras.main.zoom) / this.cameras.main.zoom;

  private draw(entity: Entity, now: number): void {
    const { info, glide } = entity;
    const avatar = this.avatars.get(entity) ?? this.introduce(entity);
    if (avatar.look !== info.look) this.dress(avatar, entity);
    const right = this.snap(this.left(glide.x + 1));
    const py = this.snap(this.top(glide.y + 1));
    const px = right - avatar.middle;

    const pose = this.client.art.tileset.looks[info.look.sprite]?.flies ? wingbeat(now + info.id * 97) : glide.stride;
    const larger = (info.look.scale ?? 100) / 100 - 1;
    const depth = depthAt(glide.x - this.client.origin[0], glide.y - this.client.origin[1]) + 0.02;
    if (info.servant && !avatar.ring) avatar.ring = this.add.ellipse(0, 0, 26, 16, 0x6fe09a, 0.22).setStrokeStyle(1, 0x9ff0bd, info.servant === this.client.me.info.id ? 0.8 : 0.3);
    const alpha = entity === this.client.me && this.client.modes.includes("ghost") ? 0.45 : info.echo ? 0.4 + 0.15 * Math.sin(now / 350) : 1;
    avatar.mount = this.beast(avatar.mount, info.mount);
    if (avatar.mount) this.place(avatar.mount, glide.x, glide.y, glide.direction, glide.stride).setDepth(depth - 0.005).setAlpha(alpha);
    const raised = avatar.mount ? Math.round(avatar.mount.height * SADDLE) : 0;
    const pixels = this.show(avatar.sprite, avatar.skin!, info.look, glide.direction, raised ? 0 : pose); // whoever rides keeps their legs still
    avatar.sprite
      .setCrop(0, 0, FRAME * pixels, (raised ? FRAME - LEGS : FRAME) * pixels)
      .setPosition(right + larger * 10, py - raised + (raised && LEGS))
      .setDepth(depth)
      .setAlpha(alpha);
    const top = py - avatar.headroom - (raised && raised - LEGS);
    avatar.ring?.setPosition(this.left(glide.x + 0.5), this.top(glide.y + 0.6)).setDepth(depth - 0.01).setScale(0.9 + 0.12 * Math.sin(now / 350));
    this.leash(avatar, entity, alpha);
    avatar.barBack.setPosition(px, top - 2);
    avatar.bar.setPosition(px - BAR / 2 + 1, top - 2).setFillStyle(info.hp > 600 ? 0x5fc04c : info.hp > 250 ? 0xe0b23c : 0xdc4a3a);
    avatar.bar.width = ((BAR - 2) * info.hp) / 1000;
    avatar.label.setPosition(px, top - 4);
    avatar.label.setText(nameOf(info)); // somebody may have joined a guild
    const house = this.houseAt(glide.x, glide.y);
    const seen = house === undefined || house === this.inside; // under a roof nobody sees them
    for (const part of [avatar.barBack, avatar.bar, avatar.label]) part.setVisible(seen);
    if (info.skull && !avatar.skull) avatar.skull = this.add.image(0, 0, this.skullTexture(info.skull)).setDepth(DEPTH.names);
    avatar.skull?.setVisible(seen && !!info.skull);
    if (info.skull) {
      avatar.skull!.setTexture(this.skullTexture(info.skull)).setDisplaySize(SKULL, SKULL);
      avatar.skull!.setPosition(px - avatar.label.displayWidth / 2 - SKULL / 2 - 1, top - 4 - avatar.label.displayHeight / 2);
    }
    const sign = this.client.marks.get(info.id) ?? "";
    if (sign && !avatar.mark) avatar.mark = this.text(sign, "#ffd84a", 18).setDepth(DEPTH.names);
    avatar.mark?.setText(sign).setPosition(px, top - 15).setVisible(seen);
    if (avatar.bubble) {
      avatar.bubble.text.setPosition(px, top - 17);
      if (now > avatar.bubble.until) {
        avatar.bubble.text.destroy();
        avatar.bubble = undefined;
      }
    }
  }

  private skullTexture(kind: Exclude<Skull, "">): string {
    const key = `skull:${kind}`;
    if (!this.textures.exists(key)) this.textures.addCanvas(key, skullOf(kind));
    return key;
  }

  /** Puts an animal on a tile, like everything that stands on the ground. */
  private place({ sprite, skin, look }: Beast, x: number, y: number, direction: number, pose: number): Phaser.GameObjects.Sprite {
    const [right, bottom] = [this.snap(this.left(x + 1)), this.snap(this.top(y + 1))];
    this.show(sprite, skin, look, direction, pose);
    return sprite.setPosition(right + ((look.scale ?? 100) / 100 - 1) * 10, bottom);
  }

  /** Shows somebody facing this way, in the middle of a step. Returns how many pixels the picture has for each one that was drawn. */
  private show(sprite: Phaser.GameObjects.Sprite, skin: Skin, look: Look, direction: number, pose: number): number {
    if (this.fine && !skin.stop) skin.stop = finer(this.client.art, skin.look, (sheet) => this.addFine(skin, sheet));
    const fine = this.fine && skin.fine;
    const [texture, frame, pixels] = fine ? [fine, FACING[direction] * FINE_FRAMES + poseFrame(pose), FINE] : [skin.texture, FACING[direction] * 3 + drawnFrame(pose), 1];
    if (sprite.texture.key !== texture) sprite.setTexture(texture, frame);
    else sprite.setFrame(frame);
    sprite.setScale((look.scale ?? 100) / 100 / pixels);
    return pixels;
  }

  private addFine(skin: Skin, { picture, width, height, left, top }: Sheet): void {
    const key = `${skin.texture}:fine`;
    const texture = this.textures.addCanvas(key, picture)!;
    for (let i = 0; i < FINE_FRAMES * 4; i++) {
      // Only what is drawn is in the sheet, but it behaves like the whole frame.
      texture.add(i, 0, (i % FINE_FRAMES) * width, Math.floor(i / FINE_FRAMES) * height, width, height)!.setTrim(FRAME * FINE, FRAME * FINE, left, top, width, height);
    }
    skin.fine = key;
  }

  /** Lets go of the fine pictures of those who are gone, once there are many. */
  private tidy(): void {
    if (this.skins.size <= MOST_FINE) return;
    const used = new Set<Skin | undefined>();
    for (const { skin, pet, mount } of this.avatars.values()) used.add(skin).add(pet?.beast.skin).add(mount?.skin);
    for (const [key, skin] of this.skins) {
      if (this.skins.size <= MOST_FINE) break;
      if (used.has(skin)) continue;
      skin.stop?.();
      if (skin.fine) this.textures.remove(skin.fine);
      this.skins.delete(key);
    }
  }

  /** The animal for a look: the one there is, another one, or none. */
  private beast(old: Beast | undefined, look: Look | undefined): Beast | undefined {
    if (old?.look === look) return old;
    old?.sprite.destroy();
    if (!look) return undefined;
    const skin = this.skinOf(look);
    const sprite = this.add.sprite(0, 0, skin.texture, 0).setOrigin(1, 1);
    return { look, skin, sprite, height: ((this.client.art.tileset.looks[look.sprite]?.height ?? 40) * (look.scale ?? 100)) / 100 };
  }

  /** Lets a pet walk after its owner. */
  private leash(avatar: Avatar, { info, glide }: Entity, alpha: number): void {
    const beast = this.beast(avatar.pet?.beast, info.pet);
    if (!beast) {
      avatar.pet = undefined;
      return;
    }
    const at = follow(avatar.pet?.at ?? null, glide);
    avatar.pet = { beast, at };
    const flies = this.client.art.tileset.looks[beast.look.sprite]?.flies;
    const pose = flies ? wingbeat(this.time.now) : at.moving ? Math.sin(at.walked * Math.PI) : 0;
    this.place(beast, at.x, at.y, at.direction, pose).setAlpha(alpha);
    beast.sprite.setDepth(depthAt(at.x - this.client.origin[0], at.y - this.client.origin[1]) + 0.01);
  }

  private introduce(entity: Entity): Avatar {
    const { monster, boss, npc, echo, servant, title } = entity.info;
    const color = title === "CPU" ? "#bcb3d6" : title ? "#8fe3ff" : entity === this.client.me ? "#ffe9a8" : boss ? "#ff7a5c" : entity.info.strain ? strainColor(entity.info)! : monster ? "#ffb59c" : echo ? "#c3adff" : servant ? "#9fe8b4" : npc ? "#9fe0b0" : "#ffffff";
    const avatar: Avatar = {
      sprite: this.add.sprite(0, 0, "objects").setOrigin(1, 1),
      label: this.text(nameOf(entity.info), color, boss || entity.info.strain ? 11 : 9).setDepth(DEPTH.names),
      barBack: this.add.rectangle(0, 0, BAR, 4, 0x14110f).setDepth(DEPTH.names),
      bar: this.add.rectangle(0, 0, BAR - 2, 2, 0xffffff).setOrigin(0, 0.5).setDepth(DEPTH.names),
      headroom: 0,
      middle: 0,
      look: null,
    };
    if (echo) {
      avatar.sprite.setTint(0xa78bff);
      avatar.ring = this.add.ellipse(0, 0, 34, 24, 0xa78bff, 0.35).setStrokeStyle(2, 0xd9ccff, 0.9);
    }
    if (npc || echo) for (const part of [avatar.barBack, avatar.bar]) part.setVisible(false); // nobody can hurt them
    this.dress(avatar, entity);
    this.avatars.set(entity, avatar);
    return avatar;
  }

  /** Gives an avatar the sprite, colours and size of its look. */
  private dress(avatar: Avatar, { info: { look } }: Entity): void {
    avatar.look = look;
    const scale = (look.scale ?? 100) / 100;
    const info = shape(this.client.art, look);
    avatar.skin = this.skinOf(look);
    avatar.headroom = info.height * scale + 2;
    avatar.middle = (FRAME - info.center) * scale - (scale - 1) * 10;
  }

  /** The name of the texture with all items. There is another one once somebody has drawn new ones. */
  private itemSheet(): string {
    const { items, version } = this.client.art;
    const key = `items:${version}`;
    if (!this.textures.exists(key)) this.textures.addSpriteSheet(key, items as HTMLImageElement, { frameWidth: ITEM_SIZE, frameHeight: ITEM_SIZE });
    return key;
  }

  /** The pictures of a look, without its size. */
  private skinOf(look: Look): Skin {
    const key = `look:${this.client.art.version}:${lookKey(look)}`;
    let skin = this.skins.get(key);
    if (skin) this.skins.delete(key); // to the end, as the one used last
    else {
      if (!this.textures.exists(key)) {
        const texture = this.textures.addCanvas(key, paint(this.client.art, look))!;
        for (let i = 0; i < FRAMES; i++) texture.add(i, 0, i * FRAME, 0, FRAME, FRAME);
      }
      skin = { look, texture: key };
    }
    this.skins.set(key, skin);
    return skin;
  }

  private dismiss(entity: Entity, avatar: Avatar): void {
    for (const part of [avatar.pet?.beast.sprite, avatar.mount?.sprite, avatar.sprite, avatar.label, avatar.barBack, avatar.bar, avatar.mark, avatar.skull, avatar.ring, avatar.bubble?.text]) part?.destroy();
    this.avatars.delete(entity);
  }

  private say(id: number, words: string): void {
    const entity = id === this.client.me.info.id ? this.client.me : this.client.others.get(id);
    const avatar = entity && this.avatars.get(entity);
    if (!avatar) return;
    avatar.bubble?.text.destroy();
    const text = this.text(words, "#fff3c4", 9).setDepth(DEPTH.bubbles).setWordWrapWidth(170);
    avatar.bubble = { text, until: performance.now() + 3000 + words.length * 60 };
  }

  private text(content: string, color: string, size: number): Phaser.GameObjects.Text {
    return this.add
      .text(0, 0, content, {
        fontFamily: "Verdana, Geneva, sans-serif",
        fontSize: size,
        fontStyle: "bold",
        color,
        stroke: "#14110f",
        strokeThickness: 3,
        align: "center",
      })
      .setOrigin(0.5, 1)
      .setResolution(this.textResolution());
  }

  // ---------------------------------------------------------------- effects

  /** Until when something flies to a tile. What it does there only shows once it arrives. */
  private landings = new Map<string, number>();

  private play(event: p.GameEvent): void {
    const wait = this.untilLanding(event);
    if (wait > 0) this.time.delayedCall(wait, () => this.effect(event));
    else this.effect(event);
  }

  private untilLanding(event: p.GameEvent): number {
    if (!this.landings.size) return 0;
    let tiles: [number, number][] = [];
    switch (event[0]) {
      case p.E_HIT:
      case p.E_HEAL:
      case p.E_SPARK:
      case p.E_TEXT:
      case p.E_DEATH:
        tiles = [[event[1], event[2]]];
        break;
      case p.E_AREA:
        tiles = event[2];
    }
    return Math.max(0, ...tiles.map(([x, y]) => (this.landings.get(`${x},${y}`) ?? 0) - performance.now()));
  }

  /** Something flies from one tile to another: an arrow, a bolt or magic. */
  private shoot([, x1, y1, x2, y2, element, look]: p.ProjectileEvent): void {
    const key = shotKey(element, look);
    const detail = Math.ceil(this.textResolution()); // as sharp as the screen can show it
    const texture = `shot:${key}:${detail}`;
    if (!this.textures.exists(texture)) this.textures.addCanvas(texture, paintShot(key, detail));
    const [x, y] = [this.left(x2 + 0.5), this.top(y2 + 0.3)];
    const duration = flightMs(x2 - x1, y2 - y1);
    const shot = this.add.image(this.left(x1 + 0.5), this.top(y1 + 0.3), texture).setScale(1 / detail).setDepth(DEPTH.effects);
    shot.rotation = Math.atan2(y2 - y1, x2 - x1);
    const tile = `${x2},${y2}`;
    const landing = performance.now() + duration;
    this.landings.set(tile, Math.max(landing, this.landings.get(tile) ?? 0));
    shot.once("destroy", () => (this.landings.get(tile) ?? 0) <= landing && this.landings.delete(tile));
    if (bursts(key)) this.time.delayedCall(duration, () => this.splash(x, y, ELEMENTS[element] ?? 0xffffff));
    this.fade(shot, { x, y, duration });
  }

  /** Magic that lands: a ring of light that grows and goes. */
  private splash(x: number, y: number, color: number): void {
    const ring = this.add.circle(x, y, 9, color, 0.55).setStrokeStyle(2, 0xffffff, 0.7).setDepth(DEPTH.effects).setScale(0.4);
    this.fade(ring, { scale: 1.5, alpha: { value: 0, ease: "Quad.easeIn" }, duration: 220 });
  }

  private effect(event: p.GameEvent): void {
    switch (event[0]) {
      case p.E_HIT: {
        const [, x, y, amount, element, critical] = event;
        this.float(x, y, critical ? `${amount}!` : `${amount}`, critical ? CRITICAL : (ELEMENTS[element] ?? 0xffffff), critical ? 14 : 10);
        if (critical) this.burst(this.left(x + 0.5), this.top(y + 0.4));
        break;
      }
      case p.E_HEAL:
        if (event[3] > 0) this.float(event[1], event[2], `+${event[3]}`, 0x8ff08a, 10);
        break;
      case p.E_SPARK:
        this.burst(this.left(event[1] + 0.5), this.top(event[2] + 0.4));
        break;
      case p.E_TEXT:
        this.float(event[1], event[2], event[3], 0xffe28a, 11);
        break;
      case p.E_XP: {
        const { x, y } = this.client.me.glide;
        this.float(x, y - 0.6, `${event[1]} xp`, 0xffffff, 9);
        break;
      }
      case p.E_PROJECTILE:
        this.shoot(event);
        break;
      case p.E_LEECH:
        this.leech(event[1], LIFE, -0.35);
        this.leech(event[2], MANA, 0.35);
        break;
      case p.E_AREA:
        for (const [x, y] of event[2]) {
          this.fade(this.tile(x, y, ELEMENTS[event[1]] ?? 0xffffff, 0.6), { alpha: 0, scale: 0.7, duration: 420 });
        }
        break;
      case p.E_WARNING:
        for (const [x, y] of event[1]) {
          this.tile(x, y, 0xd8281c, 0.22, event[2]);
          this.fade(this.tile(x, y, 0xd8281c, 0.45).setScale(0), { scale: 1, duration: event[2] });
        }
        break;
      case p.E_FIELD:
        for (const [x, y] of event[2]) this.fade(this.tile(x, y, ELEMENTS[event[1]] ?? 0xffffff, 0.38), { alpha: 0.2, duration: event[3] });
        break;
      case p.E_DEATH: {
        const puff = this.add.circle(this.left(event[1] + 0.5), this.top(event[2] + 0.4), 7, 0xe8e4da, 0.8).setDepth(DEPTH.effects);
        this.fade(puff, { alpha: 0, scale: 2.4, duration: 380 });
        break;
      }
    }
  }

  private bursts = 0;

  /** A critical hit: a flash, and rays that fly apart. */
  private burst(x: number, y: number): void {
    if (this.bursts >= MOST_BURSTS) return; // a spell can hit a whole room at once
    this.bursts++;
    const flash = this.add.star(x, y, 8, 4, 13, 0xfff3c4, 0.95).setDepth(DEPTH.effects).setScale(0.3);
    flash.once("destroy", () => this.bursts--);
    this.fade(flash, { scale: 1.3, angle: 40, alpha: { value: 0, ease: "Quad.easeIn" }, duration: 260 });
    for (let i = 0; i < 6; i++) {
      const angle = (i / 6) * 2 * Math.PI + 0.3;
      const ray = this.add.rectangle(x, y, 9, 2, CRITICAL).setRotation(angle).setDepth(DEPTH.effects);
      this.fade(ray, { x: x + Math.cos(angle) * 24, y: y + Math.sin(angle) * 24, scaleX: 0.2, alpha: { value: 0, ease: "Quad.easeIn" }, duration: 340 });
    }
  }

  /** What leech gives back: drops fly from whoever you fight to you, and the number rises beside you. */
  private leech(gained: number, color: number, aside: number): void {
    if (!gained) return;
    const { me, target } = this.client;
    const [x, y] = [this.left(me.glide.x + 0.5), this.top(me.glide.y + 0.35)];
    const from = target ? [this.left(target.glide.x + 0.5), this.top(target.glide.y + 0.4)] : [x, y - 30];
    for (let i = 0; i < DROPS; i++) {
      const drop = this.add.circle(from[0] + Phaser.Math.Between(-9, 9), from[1] + Phaser.Math.Between(-9, 9), 2.6, color, 0.95).setStrokeStyle(1, 0xffffff, 0.5).setDepth(DEPTH.effects);
      this.fade(drop, { x: { value: x, ease: "Quad.easeIn" }, y: { value: y, ease: "Sine.easeInOut" }, scale: 0.5, delay: i * 45, duration: 330 });
    }
    this.float(me.glide.x + aside, me.glide.y + 0.25, `+${gained}`, color, 9);
  }

  private tile(x: number, y: number, color: number, alpha: number, lifetime?: number): Phaser.GameObjects.Rectangle {
    const mark = this.add.rectangle(this.left(x + 0.5), this.top(y + 0.5), TILE, TILE, color, alpha).setDepth(DEPTH.floor);
    if (lifetime) this.time.delayedCall(lifetime, () => mark.destroy());
    return mark;
  }

  private fade(target: Phaser.GameObjects.GameObject, change: object): void {
    this.tweens.add({ targets: target, ...change, onComplete: () => target.destroy() });
  }

  /** A number or word that rises and disappears. Slightly scattered, so quick hits stay readable. */
  private float(x: number, y: number, content: string, color: number, size: number): void {
    const text = this.text(content, `#${color.toString(16).padStart(6, "0")}`, size)
      .setPosition(this.left(x + 0.5) + Phaser.Math.Between(-7, 7), this.top(y + 0.1))
      .setDepth(DEPTH.bubbles);
    this.fade(text, { y: text.y - 26, alpha: { value: 0, ease: "Expo.easeIn" }, duration: 1100 });
  }
}
