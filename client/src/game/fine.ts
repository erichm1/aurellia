// Makes the figures finer than they were drawn: edges without steps, and pictures in between for the walk.
// Only numbers go in and out, so that a worker can do it while the game goes on.

/** Pixels of the finished picture for each one that was drawn. */
export const FINE = 3;
/** Pictures between standing and a step. */
export const BETWEEN = 2;
/** For each way to face: standing, then up to the left foot, then up to the right one. */
export const FINE_FRAMES = 1 + 2 * (BETWEEN + 1);

/** Which picture shows somebody in the middle of a step: 1 is as far as the left foot goes, -1 the right one, and 0 is standing. */
export const poseFrame = (pose: number): number => {
  const far = Math.round(Math.abs(pose) * (BETWEEN + 1));
  return far && pose < 0 ? far + BETWEEN + 1 : far;
};

const OPAQUE = 128;
/** As different as a drawn pixel is from an empty one. */
const APART = 400;

/** How different two pixels look, 0 to 400. */
function differ(p: Uint8ClampedArray, a: number, b: number): number {
  if (a === b) return 0;
  const [seen, other] = [p[a + 3] >= OPAQUE, p[b + 3] >= OPAQUE];
  if (!seen || !other) return seen === other ? 0 : APART;
  const [r, g, u] = [p[a] - p[b], p[a + 1] - p[b + 1], p[a + 2] - p[b + 2]];
  const light = 0.3 * r + 0.59 * g + 0.11 * u;
  return Math.abs(light) + 0.35 * Math.abs(u - light) + 0.35 * Math.abs(r - light);
}

/** How much of each small pixel is beyond a line that cuts off the lower right corner: steep, flat, or in the middle. */
const cut = (beyond: (x: number, y: number) => boolean): number[] =>
  Array.from({ length: FINE * FINE }, (_, i) => {
    const parts = 8;
    let count = 0;
    for (let n = 0; n < parts * parts; n++) if (beyond(((i % FINE) + ((n % parts) + 0.5) / parts) / FINE, (Math.floor(i / FINE) + (Math.floor(n / parts) + 0.5) / parts) / FINE)) count++;
    return count / parts / parts;
  });
const MIDDLE = cut((x, y) => x + y > 1.5);
const FLAT = cut((x, y) => x * 0.5 + y > 1);
const STEEP = cut((x, y) => x * 2 + y > 2);
/** The small pixel that is at `i` once the square was turned by a quarter, this many times. */
const TURNED = Array.from({ length: 4 }, (_, turns) =>
  Array.from({ length: FINE * FINE }, (_, i) => {
    let [x, y] = [i % FINE, Math.floor(i / FINE)];
    for (let n = 0; n < turns; n++) [x, y] = [y, FINE - 1 - x];
    return y * FINE + x;
  }),
);

/**
 * Enlarges a picture by FINE. Where an edge runs across the corner of a pixel, that corner gets the colour from beyond it
 * (this is the xBR method of Hyllian), and shading that was drawn with single pixels becomes even.
 */
export function enlarge(source: Uint8ClampedArray, width: number, height: number): Uint8ClampedArray<ArrayBuffer> {
  // Room of two empty pixels around it, so that nothing has to look whether it is outside.
  const wide = width + 4;
  const p = new Uint8ClampedArray(wide * (height + 4) * 4);
  for (let y = 0; y < height; y++) p.set(source.subarray(y * width * 4, (y + 1) * width * 4), ((y + 2) * wide + 2) * 4);
  const out = new Uint8ClampedArray(width * height * FINE * FINE * 4);
  const cell = new Float32Array(FINE * FINE * 4);
  const line = width * FINE * 4;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const e = ((y + 2) * wide + x + 2) * 4;
      let near = p[e + 3];
      for (let dy = -1; dy <= 1 && !near; dy++) for (let dx = -1; dx <= 1; dx++) near ||= p[e + (dy * wide + dx) * 4 + 3];
      if (!near) continue;
      const alpha = p[e + 3] / 255;
      for (let i = 0; i < cell.length; i += 4) {
        for (let c = 0; c < 3; c++) cell[i + c] = p[e + c] * alpha;
        cell[i + 3] = alpha;
      }
      for (let turn = 0; turn < 4; turn++) {
        // Right and down, as seen by this corner.
        const right = [4, -wide * 4, -4, wide * 4][turn];
        const down = [wide * 4, 4, -wide * 4, -4][turn];
        const [f, h, i, b, d] = [e + right, e + down, e + right + down, e - down, e - right];
        const [toF, toH] = [differ(p, e, f), differ(p, e, h)];
        if (!toF || !toH) continue;
        const [c, g] = [f - down, h - right];
        const across = differ(p, e, c) + differ(p, e, g) + differ(p, i, f + right) + differ(p, i, h + down) + 4 * differ(p, h, f);
        const along = differ(p, h, d) + differ(p, h, i + down) + differ(p, f, i + right) + differ(p, f, b) + 4 * differ(p, e, i);
        if (across >= along) continue;
        const [flat, steep] = [differ(p, f, g), differ(p, h, c)];
        const isFlat = 2 * flat <= steep && differ(p, e, g) > 0 && differ(p, d, g) > 0;
        const isSteep = flat >= 2 * steep && differ(p, e, c) > 0 && differ(p, b, c) > 0;
        const from = toF <= toH ? f : h;
        const strength = p[from + 3] / 255;
        for (let n = 0; n < FINE * FINE; n++) {
          const part = Math.max(MIDDLE[n], isFlat ? FLAT[n] : 0, isSteep ? STEEP[n] : 0);
          if (!part) continue;
          const at = TURNED[turn][n] * 4;
          for (let k = 0; k < 3; k++) cell[at + k] += (p[from + k] * strength - cell[at + k]) * part;
          cell[at + 3] += (strength - cell[at + 3]) * part;
        }
      }
      for (let n = 0; n < FINE * FINE; n++) {
        const to = (y * FINE + Math.floor(n / FINE)) * line + (x * FINE + (n % FINE)) * 4;
        const seen = cell[n * 4 + 3];
        if (seen < 0.004) continue;
        for (let k = 0; k < 3; k++) out[to + k] = cell[n * 4 + k] / seen;
        out[to + 3] = seen * 255;
      }
    }
  }
  return out;
}

/** Enlarges a sheet of pictures that have nothing to do with each other, each on its own. */
export function enlargeTiles(sheet: Uint8ClampedArray, width: number, height: number, tile: number): Uint8ClampedArray<ArrayBuffer> {
  const out = new Uint8ClampedArray(width * height * FINE * FINE * 4);
  const one = new Uint8ClampedArray(tile * tile * 4);
  const [wide, line] = [tile * FINE, width * FINE];
  for (let top = 0; top < height; top += tile) {
    for (let left = 0; left < width; left += tile) {
      for (let y = 0; y < tile; y++) one.set(sheet.subarray(((top + y) * width + left) * 4, ((top + y) * width + left + tile) * 4), y * tile * 4);
      const large = enlarge(one, tile, tile);
      for (let y = 0; y < wide; y++) out.set(large.subarray(y * wide * 4, (y + 1) * wide * 4), ((top * FINE + y) * line + left * FINE) * 4);
    }
  }
  return out;
}

/** How far a hand or a foot can move from one picture to the next, in pixels. */
const REACH = 7;
/** What it costs to say that something moved, so that what looks the same stays where it is. */
const MOVING = 1.2;

/** The mean of what is around each place, two to every side, in a square picture. */
function around(from: Float32Array, to: Float32Array, spare: Float32Array, size: number): void {
  // First across and then down: each sum is the last one with a value more at its end and one less at its start.
  for (const [source, target, next, line] of [[from, spare, 1, size], [spare, to, size, 1]] as const) {
    for (let row = 0; row < size; row++) {
      const start = row * line;
      let sum = source[start] + source[start + next];
      for (let n = 0; n < size; n++) {
        const i = start + n * next;
        if (n + 2 < size) sum += source[i + 2 * next];
        target[i] = sum / 5;
        if (n >= 2) sum -= source[i - 2 * next];
      }
    }
  }
}

/** Light, blue and red of a picture and whether there is anything, with REACH empty pixels around it. */
function planes(p: Uint8ClampedArray, size: number) {
  const wide = size + 2 * REACH;
  const [light, blue, red, solid] = Array.from({ length: 4 }, () => new Float32Array(wide * wide));
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = (y * size + x) * 4;
      if (p[i + 3] < OPAQUE) continue;
      const to = (y + REACH) * wide + x + REACH;
      light[to] = 0.3 * p[i] + 0.59 * p[i + 1] + 0.11 * p[i + 2];
      blue[to] = 0.35 * (p[i + 2] - light[to]);
      red[to] = 0.35 * (p[i] - light[to]);
      solid[to] = 1;
    }
  }
  return { light, blue, red, solid };
}

/** For each pixel of the picture in the middle between `a` and `b`: how far what is seen there moves from one to the other, right and down. */
function motion(a: Uint8ClampedArray, b: Uint8ClampedArray, size: number): [Float32Array, Float32Array] {
  const [p, q, wide, count] = [planes(a, size), planes(b, size), size + 2 * REACH, size * size];
  const [here, mean, spare, right, down] = Array.from({ length: 5 }, () => new Float32Array(count));
  const least = new Float32Array(count).fill(Number.POSITIVE_INFINITY);
  for (let dy = -REACH; dy <= REACH; dy++) {
    for (let dx = -REACH; dx <= REACH; dx++) {
      const [ax, ay] = [dx >> 1, dy >> 1];
      const [toA, toB] = [-ay * wide - ax, (dy - ay) * wide + dx - ax];
      for (let y = 0, i = 0; y < size; y++) {
        for (let x = 0, at = (y + REACH) * wide + REACH; x < size; x++, i++, at++) {
          const [m, n] = [at + toA, at + toB];
          if (p.solid[m] !== q.solid[n]) here[i] = APART;
          else here[i] = p.solid[m] && Math.abs(p.light[m] - q.light[n]) + Math.abs(p.blue[m] - q.blue[n]) + Math.abs(p.red[m] - q.red[n]);
        }
      }
      around(here, mean, spare, size);
      const price = MOVING * Math.hypot(dx, dy);
      for (let i = 0; i < count; i++) {
        if (mean[i] + price >= least[i]) continue;
        least[i] = mean[i] + price;
        right[i] = dx;
        down[i] = dy;
      }
    }
  }
  for (const way of [right, down]) for (let n = 0; n < 2; n++) around(way, way, spare, size);
  return [right, down];
}

const ease = (n: number) => (n <= 0 ? 0 : n >= 1 ? 1 : n * n * (3 - 2 * n));

/**
 * The enlarged pictures on the way from one to another, where each limb is as far as it would be by then.
 * `a` and `b` are the two as they were drawn, and `large` are the same, enlarged.
 */
export function between(a: Uint8ClampedArray, b: Uint8ClampedArray, large: [Uint8ClampedArray, Uint8ClampedArray], size: number): Uint8ClampedArray[] {
  const [right, down] = motion(a, b, size);
  const wide = size * FINE;
  const [ways, seen] = [[right, down].map((way) => enlargeWay(way, size)), new Float32Array(8)];
  /** The colour of an enlarged picture between its pixels, times how solid it is there. */
  const sample = (p: Uint8ClampedArray, x: number, y: number, to: number) => {
    const [left, top] = [Math.floor(x), Math.floor(y)];
    seen[to] = seen[to + 1] = seen[to + 2] = seen[to + 3] = 0;
    if (left < 0 || top < 0 || left + 1 >= wide || top + 1 >= wide) return;
    for (let n = 0; n < 4; n++) {
      const i = ((top + (n >> 1)) * wide + left + (n & 1)) * 4;
      if (!p[i + 3]) continue;
      const weight = ((n & 1 ? x - left : 1 - x + left) * (n >> 1 ? y - top : 1 - y + top) * p[i + 3]) / 255;
      for (let c = 0; c < 3; c++) seen[to + c] += p[i + c] * weight;
      seen[to + 3] += weight;
    }
  };
  return Array.from({ length: BETWEEN }, (_, step) => {
    const part = (step + 1) / (BETWEEN + 1);
    const later = ease(part); // so that where the two do not fit together, the closer one is seen
    const out = new Uint8ClampedArray(wide * wide * 4);
    for (let y = 0, at = 0; y < wide; y++) {
      for (let x = 0; x < wide; x++, at++) {
        const [dx, dy] = [ways[0][at], ways[1][at]];
        sample(large[0], x - dx * part, y - dy * part, 0);
        sample(large[1], x + dx * (1 - part), y + dy * (1 - part), 4);
        const both = seen[3] * (1 - later) + seen[7] * later;
        const solid = ease((both - 0.28) / 0.44); // what only the other one has does not show through
        if (solid < 0.004) continue;
        for (let c = 0; c < 3; c++) out[at * 4 + c] = (seen[c] * (1 - later) + seen[4 + c] * later) / both;
        out[at * 4 + 3] = solid * 255;
      }
    }
    return out;
  });
}

/** How far each small pixel moves, in small pixels. */
function enlargeWay(way: Float32Array, size: number): Float32Array {
  const wide = size * FINE;
  const out = new Float32Array(wide * wide);
  const place = (n: number) => Math.min(size - 1.001, Math.max(0, (n + 0.5) / FINE - 0.5));
  for (let y = 0; y < wide; y++) {
    const [top, q] = [Math.floor(place(y)), place(y) % 1];
    for (let x = 0; x < wide; x++) {
      const [left, p] = [Math.floor(place(x)), place(x) % 1];
      const i = top * size + left;
      out[y * wide + x] = ((way[i] * (1 - p) + way[i + 1] * p) * (1 - q) + (way[i + size] * (1 - p) + way[i + size + 1] * p) * q) * FINE;
    }
  }
  return out;
}

/** The finished pictures of a look, cut to what is drawn of it: a row for each way to face, as many pictures in it as FINE_FRAMES. */
export interface Fine {
  pixels: Uint8ClampedArray<ArrayBuffer>;
  /** Of one picture. */
  width: number;
  height: number;
  /** Where that is in a whole enlarged frame. */
  left: number;
  top: number;
}

/** The smallest square that has everything that is drawn in any of the twelve pictures, with an empty pixel around it. */
function windowOf(strip: Uint8ClampedArray, frame: number): { x: number; y: number; size: number } {
  let [left, top, right, bottom] = [frame, frame, 0, 0];
  for (let y = 0, i = 3; y < frame; y++) {
    for (let x = 0; x < frame * 12; x++, i += 4) {
      if (!strip[i]) continue;
      const column = x % frame;
      [left, top, right, bottom] = [Math.min(left, column), Math.min(top, y), Math.max(right, column + 1), Math.max(bottom, y + 1)];
    }
  }
  return { x: left - 1, y: top - 1, size: Math.max(4, right - left + 2, bottom - top + 2) };
}

/** All pictures of a look, made from its twelve that stand side by side, each `frame` wide and high. */
export function refine(strip: Uint8ClampedArray, frame: number): Fine {
  const { x: x0, y: y0, size } = windowOf(strip, frame);
  const wide = size * FINE;
  const frames: Uint8ClampedArray[] = [];
  for (let facing = 0; facing < 4; facing++) {
    const drawn = [0, 1, 2].map((step) => {
      const picture = new Uint8ClampedArray(size * size * 4);
      const [from, to] = [Math.max(0, x0), Math.min(frame, x0 + size)];
      for (let y = Math.max(0, y0); y < Math.min(frame, y0 + size); y++) {
        const start = (y * 12 + facing * 3 + step) * frame;
        picture.set(strip.subarray((start + from) * 4, (start + to) * 4), ((y - y0) * size + from - x0) * 4);
      }
      return picture;
    });
    const large = drawn.map((picture) => enlarge(picture, size, size));
    frames.push(large[0]);
    for (const step of [1, 2]) {
      frames.push(...between(drawn[0], drawn[step], [large[0], large[step]], size), large[step]);
    }
  }
  let [left, top, right, bottom] = [wide, wide, 0, 0];
  for (const picture of frames) {
    for (let y = 0; y < wide; y++) {
      for (let x = 0; x < wide; x++) {
        if (!picture[(y * wide + x) * 4 + 3]) continue;
        [left, top, right, bottom] = [Math.min(left, x), Math.min(top, y), Math.max(right, x + 1), Math.max(bottom, y + 1)];
      }
    }
  }
  if (right <= left) [left, top, right, bottom] = [0, 0, 1, 1];
  // An empty pixel around each, so that none shows a bit of the next one.
  const [width, height] = [right - left + 2, bottom - top + 2];
  const pixels = new Uint8ClampedArray(width * FINE_FRAMES * height * 4 * 4);
  frames.forEach((picture, i) => {
    const [across, below] = [(i % FINE_FRAMES) * width + 1, Math.floor(i / FINE_FRAMES) * height + 1];
    for (let y = top; y < bottom; y++) pixels.set(picture.subarray((y * wide + left) * 4, (y * wide + right) * 4), ((y - top + below) * width * FINE_FRAMES + across) * 4);
  });
  return { pixels, width, height, left: left - 1 + x0 * FINE, top: top - 1 + y0 * FINE };
}
