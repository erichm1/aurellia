// Shows what somebody wears: their figure gets the colours of each piece from
// its own icon, and holds the weapon and the shield themselves.
// So whatever is added to the game can be worn without drawing it again.

import type { Visible } from "./worldmap";

const FRAME = 64;
const ICON = 32;
const STEPS = 3;
/** Darker than this is an outline. */
const INK = 22;

/** An item's picture, 32 x 32, and which sort it is in tileset.json. */
export interface Icon {
  pixels: Uint8ClampedArray;
  group: string;
}

/** The icons of what they wear. */
export type Outfit = Partial<Record<Visible, Icon>>;

/** The rows of the sheets for the figure, all as wide as a look. */
export interface Figure {
  base: Uint8ClampedArray;
  mask: Uint8ClampedArray;
  helmet: Uint8ClampedArray;
  plates: Uint8ClampedArray;
  /** The backpack with its straps. */
  pack: Uint8ClampedArray;
}

type Color = [number, number, number];
const luminance = (p: Uint8ClampedArray, i: number) => p[i] * 0.3 + p[i + 1] * 0.59 + p[i + 2] * 0.11;

/** The colours of an icon from dark to light, without its outline. */
export function shades(icon: Uint8ClampedArray, steps = 8): Color[] {
  const found: number[] = [];
  for (let i = 0; i < icon.length; i += 4) if (icon[i + 3] > 127 && luminance(icon, i) > INK) found.push(i);
  if (!found.length) return [[90, 90, 90]];
  found.sort((a, b) => luminance(icon, a) - luminance(icon, b));
  return Array.from({ length: steps }, (_, step) => {
    const part = found.slice(Math.floor((step * found.length) / steps), Math.max(1, Math.floor(((step + 1) * found.length) / steps)));
    const sum = [0, 0, 0];
    for (const i of part.length ? part : [found.at(-1)!]) for (let c = 0; c < 3; c++) sum[c] += icon[i + c];
    return sum.map((v) => Math.round(v / Math.max(1, part.length))) as Color;
  });
}

/** Paints the pixels that `chosen` picks with these colours, as light and dark as they were. */
function paintLike(pixels: Uint8ClampedArray, colors: Color[], chosen: (i: number) => boolean): void {
  const spots: number[] = [];
  for (let i = 0; i < pixels.length; i += 4) if (pixels[i + 3] && chosen(i) && luminance(pixels, i) > INK) spots.push(i);
  if (!spots.length) return;
  const lights = Float32Array.from(spots, (i) => luminance(pixels, i)).sort();
  const [low, high] = [lights[Math.floor(lights.length * 0.04)], lights[Math.floor(lights.length * 0.96)]];
  for (const i of spots) {
    const light = luminance(pixels, i);
    const at = Math.min(1, Math.max(0, (light - low) / Math.max(1, high - low))) * (colors.length - 1);
    const [under, part] = [Math.floor(at), at % 1];
    for (let c = 0; c < 3; c++) pixels[i + c] = colors[under][c] + ((colors[under + 1] ?? colors[under])[c] - colors[under][c]) * part;
  }
}

type Point = [x: number, y: number];
const solid = (icon: Uint8ClampedArray, i: number) => icon[i + 3] > 127;

/** Which way the picture of a weapon points: along one of the diagonals or straight up, always with the handle below. */
export function axisOf(icon: Uint8ClampedArray): Point {
  let [slant, count, sx, sy] = [0, 0, 0, 0];
  for (let i = 0; i < icon.length; i += 4) {
    if (!solid(icon, i)) continue;
    count++;
    sx += (i / 4) % ICON;
    sy += Math.floor(i / 4 / ICON);
  }
  const [mx, my] = [sx / Math.max(1, count), sy / Math.max(1, count)];
  for (let i = 0; i < icon.length; i += 4) if (solid(icon, i)) slant += (((i / 4) % ICON) - mx) * (Math.floor(i / 4 / ICON) - my);
  slant /= Math.max(1, count);
  return Math.abs(slant) < 12 ? [0, -1] : slant > 0 ? [-Math.SQRT1_2, -Math.SQRT1_2] : [Math.SQRT1_2, -Math.SQRT1_2];
}

/** Where a hand takes hold of it: this far from the lower end to the upper one. */
export function gripOf(icon: Uint8ClampedArray, [ax, ay]: Point, part: number): Point {
  let [low, high] = [Infinity, -Infinity];
  const each = (act: (x: number, y: number, along: number) => void) => {
    for (let i = 0; i < icon.length; i += 4) {
      const [x, y] = [((i / 4) % ICON) + 0.5, Math.floor(i / 4 / ICON) + 0.5];
      if (solid(icon, i)) act(x, y, x * ax + y * ay);
    }
  };
  each((_x, _y, along) => ([low, high] = [Math.min(low, along), Math.max(high, along)]));
  const wanted = low + (high - low) * part;
  let [sx, sy, count] = [0, 0, 0];
  each((x, y, along) => {
    if (Math.abs(along - wanted) < 1.5) [sx, sy, count] = [sx + x, sy + y, count + 1];
  });
  return count ? [sx / count, sy / count] : [ICON / 2, ICON / 2];
}

/** A small picture, and where in it the point is that belongs into the hand. */
interface Held {
  pixels: Uint8ClampedArray;
  width: number;
  height: number;
  grip: Point;
}

/**
 * An icon as it looks when it is held: turned, made smaller, and with a dark edge.
 * `across` and `up` say where the icon's own right and top go, and how long a pixel of it gets.
 */
export function hold(icon: Uint8ClampedArray, grip: Point, across: Point, up: Point): Held {
  const [ax, ay, bx, by] = [across[0], across[1], -up[0], -up[1]];
  const corners = [[0, 0], [ICON, 0], [0, ICON], [ICON, ICON]].map(([x, y]) => [(x - grip[0]) * ax + (y - grip[1]) * bx, (x - grip[0]) * ay + (y - grip[1]) * by]);
  const reach = (n: number, pick: (...v: number[]) => number) => pick(...corners.map((corner) => corner[n]));
  const [left, top] = [Math.floor(reach(0, Math.min)) - 1, Math.floor(reach(1, Math.min)) - 1];
  const [width, height] = [Math.ceil(reach(0, Math.max)) + 1 - left, Math.ceil(reach(1, Math.max)) + 1 - top];
  const pixels = new Uint8ClampedArray(width * height * 4);
  const area = ax * by - ay * bx;
  const fine = 4; // looks at 4 x 4 points of the icon for every pixel
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      let [red, green, blue, colored] = [0, 0, 0, 0];
      for (let n = 0; n < fine * fine; n++) {
        const dx = x + left + ((n % fine) + 0.5) / fine;
        const dy = y + top + (Math.floor(n / fine) + 0.5) / fine;
        const ix = Math.floor(grip[0] + (dx * by - dy * bx) / area);
        const iy = Math.floor(grip[1] + (dy * ax - dx * ay) / area);
        if (ix < 0 || iy < 0 || ix >= ICON || iy >= ICON) continue;
        const i = (iy * ICON + ix) * 4;
        if (icon[i + 3] < 128 || luminance(icon, i) <= INK) continue;
        colored++;
        red += icon[i];
        green += icon[i + 1];
        blue += icon[i + 2];
      }
      if (colored < 5) continue;
      const to = (y * width + x) * 4;
      pixels[to] = red / colored;
      pixels[to + 1] = green / colored;
      pixels[to + 2] = blue / colored;
      pixels[to + 3] = 255;
    }
  }
  const filled = (x: number, y: number) => x >= 0 && y >= 0 && x < width && y < height && pixels[(y * width + x) * 4 + 3] === 255;
  const beside = (x: number, y: number) => filled(x + 1, y) || filled(x - 1, y) || filled(x, y + 1) || filled(x, y - 1);
  const dirt: number[] = [];
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) if (filled(x, y) && !beside(x, y)) dirt.push((y * width + x) * 4 + 3);
  for (const i of dirt) pixels[i] = 0;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) if (!filled(x, y) && beside(x, y)) pixels.set([14, 12, 12, 254], (y * width + x) * 4); // 254 so that the edge does not get an edge of its own
  }
  return { pixels, width, height, grip: [-left, -top] };
}

/** The same for a weapon: `way` is where it points, and `flip` turns its other side to us. */
function wield(icon: Uint8ClampedArray, part: number, scale: number, way: Point, flip: boolean): Held {
  const axis = axisOf(icon);
  const length = Math.hypot(...way);
  const [wx, wy] = [way[0] / length, way[1] / length];
  // The icon's direction along the weapon goes to `way`, and the one beside it to the side.
  const side: Point = flip ? [wy, -wx] : [-wy, wx];
  const own: Point = [-axis[1], axis[0]];
  const size = axis[0] ? scale : scale * 1.25; // those that stand upright are shorter in their picture
  const go = (x: number, y: number): Point => {
    const [along, beside] = [x * axis[0] + y * axis[1], x * own[0] + y * own[1]];
    return [(along * wx + beside * side[0]) * size, (along * wy + beside * side[1]) * size];
  };
  return hold(icon, gripOf(icon, axis, part), go(1, 0), go(0, -1));
}

/** On which side of its string a bow is bent. */
function bend(icon: Uint8ClampedArray): boolean {
  const axis = axisOf(icon);
  const [from, to, middle] = [gripOf(icon, axis, 0.04), gripOf(icon, axis, 0.96), gripOf(icon, axis, 0.5)];
  return (to[0] - from[0]) * (middle[1] - from[1]) - (to[1] - from[1]) * (middle[0] - from[0]) > 0;
}

/**
 * How the figure holds things: north, east, south, west. The pack draws everybody leaning: what is higher is further up
 * and to the left. So weapons and shields follow that, the way its own skeleton knight carries them.
 * The hands are where the arms of the figure end, standing and with the left and the right foot in front.
 */
interface Stance {
  weapon: Point[];
  /** The other hand, for those who fight with both fists. */
  other: Point[];
  /** Where the weapon points. */
  way: Point;
  /** Where a bow points, or a staff, which are held in the middle. */
  upright: Point;
  shield: Point[];
  /** How wide and how high a shield is seen. */
  seen: Point;
  /** What the body hides. */
  hidden: { weapon: boolean; shield: boolean };
}
const STANCES: Stance[] = [
  { weapon: [[57, 46], [56, 49], [57, 43]], other: [[34, 45], [33, 43], [35, 47]], way: [0.12, -1], upright: [-0.2, -1], shield: [[35, 44], [34, 43], [35, 46]], seen: [0.7, 1], hidden: { weapon: false, shield: true } },
  { weapon: [[48, 36], [45, 34], [49, 37]], other: [[47, 58], [49, 55], [44, 58]], way: [0.42, -1], upright: [0.1, -1], shield: [[43, 53], [45, 52], [42, 54]], seen: [0.8, 1], hidden: { weapon: true, shield: false } },
  { weapon: [[36, 47], [35, 45], [37, 49]], other: [[58, 48], [56, 50], [59, 44]], way: [-1, 0.12], upright: [-1, -0.25], shield: [[56, 46], [54, 47], [57, 43]], seen: [0.85, 1], hidden: { weapon: false, shield: false } },
  { weapon: [[46, 58], [49, 56], [43, 57]], other: [[46, 34], [45, 33], [46, 34]], way: [-1, -0.3], upright: [-0.9, -0.5], shield: [[48, 37], [47, 36], [49, 38]], seen: [0.7, 1], hidden: { weapon: false, shield: true } },
];

/** How large each sort of thing is, compared to its picture, and how far from its lower end it is held. */
const HELD: Record<string, { scale: number; grip: number }> = {
  Swords: { scale: 0.56, grip: 0.12 },
  Axes: { scale: 0.56, grip: 0.2 },
  Clubs: { scale: 0.56, grip: 0.18 },
  Bows: { scale: 0.58, grip: 0.5 },
  "Wands and staves": { scale: 0.6, grip: 0.42 },
};
const FIST = 0.36;
const SHIELD = 0.5;
const BOOK = 0.36;
/** The hand closes around what it holds: this much of it stays in front. */
const HAND = 2.6;

const SOFT = /cap|hood|hat|crown/;

/** Dresses the figure. What kind of hat or armour it is, the `names` of the pictures tell. */
export function dress(figure: Figure, worn: Outfit, names: Partial<Record<Visible, string>>): Uint8ClampedArray {
  const { mask } = figure;
  const body = figure.base.slice();
  const width = body.length / 4 / FRAME;
  const [head, chest, legs, feet] = [
    (i: number) => mask[i + 3] > 0 && mask[i] > 127 && mask[i + 1] > 127,
    (i: number) => mask[i + 3] > 0 && mask[i] > 127 && mask[i + 1] <= 127,
    (i: number) => mask[i + 3] > 0 && mask[i] <= 127 && mask[i + 1] > 127,
    (i: number) => mask[i + 3] > 0 && mask[i] <= 127 && mask[i + 1] <= 127 && mask[i + 2] > 127,
  ];
  const robe = /robe/.test(names.CHEST ?? "");
  const armored = worn.CHEST && !robe && !/leather|scout/.test(names.CHEST ?? "");
  if (worn.LEGS) paintLike(body, shades(worn.LEGS.pixels), legs);
  if (worn.CHEST) paintLike(body, shades(worn.CHEST.pixels), robe ? (i) => chest(i) || legs(i) : chest);
  if (worn.FEET) paintLike(body, shades(worn.FEET.pixels), feet);
  const hard = worn.HEAD && !SOFT.test(names.HEAD ?? "");
  if (worn.HEAD && !hard) paintLike(body, shades(worn.HEAD.pixels), head);
  const over = (layer: Uint8ClampedArray, icon: Icon) => {
    const colored = layer.slice();
    paintLike(colored, shades(icon.pixels), () => true);
    for (let i = 0; i < body.length; i += 4) {
      if (!colored[i + 3]) continue;
      for (let c = 0; c < 4; c++) body[i + c] = colored[i + c];
    }
  };
  if (armored) over(figure.plates, worn.CHEST!);
  if (hard) over(figure.helmet, worn.HEAD!);

  if (worn.BACKPACK) over(figure.pack, worn.BACKPACK);

  const ready = new Map<string, Held>();
  const once = (key: string, make: () => Held) => {
    const found = ready.get(key) ?? make();
    ready.set(key, found);
    return found;
  };
  const put = (held: Held, frame: number, [hx, hy]: Point, behind: boolean, inHand = false) => {
    const [left, top] = [Math.round(hx - held.grip[0]), Math.round(hy - held.grip[1])];
    for (let y = 0; y < held.height; y++) {
      for (let x = 0; x < held.width; x++) {
        const from = (y * held.width + x) * 4;
        const [px, py] = [left + x, top + y];
        if (!held.pixels[from + 3] || px < 0 || py < 0 || px >= FRAME || py >= FRAME) continue;
        const to = (py * width + frame * FRAME + px) * 4;
        if (body[to + 3] && (behind || (inHand && Math.hypot(px - hx, py - hy) < HAND))) continue;
        for (let c = 0; c < 3; c++) body[to + c] = held.pixels[from + c];
        body[to + 3] = 255;
      }
    }
  };
  const { MAIN_HAND: main, OFF_HAND: off } = worn;
  const upright = main && (main.group === "Wands and staves" || (main.group === "Bows" && !/crossbow/.test(names.MAIN_HAND ?? "")));
  const lean = Math.SQRT1_2;
  for (let frame = 0; frame < 4 * STEPS; frame++) {
    const [facing, step] = [Math.floor(frame / STEPS), frame % STEPS];
    const { weapon, other, way, upright: high, shield, seen, hidden } = STANCES[facing];
    if (off) {
      const scale = off.group === "Books" ? BOOK : SHIELD;
      const picture = once(`off${facing}`, () => hold(off.pixels, [ICON / 2, ICON / 2], [lean * scale * seen[0], -lean * scale * seen[0]], [-lean * scale * seen[1], -lean * scale * seen[1]]));
      put(picture, frame, shield[step], hidden.shield);
    }
    if (!main) continue;
    if (main.group === "Fist weapons") {
      const fist = once("fist", () => hold(main.pixels, [ICON / 2, ICON / 2], [FIST, 0], [0, FIST]));
      put(fist, frame, other[step], hidden.shield);
      put(fist, frame, weapon[step], hidden.weapon);
      continue;
    }
    const held = HELD[main.group];
    if (!held) continue;
    const grip = upright ? held.grip : main.group === "Bows" ? 0.25 : held.grip;
    const flip = main.group === "Bows" && !!upright && bend(main.pixels) !== (facing === 0 || facing === 1);
    put(once(`main${facing}`, () => wield(main.pixels, grip, held.scale, upright ? high : way, flip)), frame, weapon[step], hidden.weapon, true);
  }
  return body;
}
