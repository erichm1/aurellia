import { describe, expect, it } from "vitest";
import { axisOf, dress, gripOf, type Icon, shades } from "../src/game/dress";

const FRAME = 64;
const WIDTH = 12 * FRAME;
type Paint = (x: number, y: number) => [number, number, number] | null;

function picture(width: number, height: number, paint: Paint): Uint8ClampedArray {
  const pixels = new Uint8ClampedArray(width * height * 4);
  for (let i = 0; i < width * height; i++) {
    const color = paint(i % width, Math.floor(i / width));
    if (color) pixels.set([...color, 255], i * 4);
  }
  return pixels;
}
const icon = (group: string, paint: Paint): Icon => ({ group, pixels: picture(32, 32, paint) });
const at = (pixels: Uint8ClampedArray, frame: number, x: number, y: number) => [...pixels.slice((y * WIDTH + frame * FRAME + x) * 4, (y * WIDTH + frame * FRAME + x) * 4 + 4)];

/** Four stripes: head, body, legs and feet, in a grey that gets lighter to the right. */
const STRIPES = [[255, 255, 0], [255, 0, 0], [0, 255, 0], [0, 0, 255]] as [number, number, number][];
const inside = (x: number, y: number) => x % FRAME >= 20 && x % FRAME < 28 && y >= 10 && y < 50;
const figure = () => ({
  base: picture(WIDTH, FRAME, (x, y) => (inside(x, y) ? [60 + (x % 8) * 10, 60 + (x % 8) * 10, 60 + (x % 8) * 10] : null)),
  mask: picture(WIDTH, FRAME, (x, y) => (inside(x, y) ? STRIPES[Math.floor((y - 10) / 10)] : null)),
  helmet: picture(WIDTH, FRAME, (x, y) => (x % FRAME === 22 && y === 9 ? [120, 120, 120] : null)),
  plates: picture(WIDTH, FRAME, (x, y) => (x % FRAME === 30 && y === 25 ? [120, 120, 120] : null)),
  pack: picture(WIDTH, FRAME, (x, y) => (x % FRAME === 31 && y === 27 ? [120, 120, 120] : null)),
});
const RED = icon("Body", (x) => [120 + x * 4, 10, 10]);
const BLUE = icon("Legs", (x) => [10, 10, 120 + x * 4]);

describe("what somebody wears", () => {
  it("has the colours of the item, from dark to light and without its outline", () => {
    const found = shades(icon("Body", (x) => (x < 4 ? [0, 0, 0] : [x * 8, 0, 0])).pixels, 4);
    expect(found).toHaveLength(4);
    expect(found.every((color, i) => !i || color[0] > found[i - 1][0])).toBe(true);
    expect(shades(new Uint8ClampedArray(32 * 32 * 4))).toEqual([[90, 90, 90]]);
  });

  it("colours only the part of the body it is worn on, in every frame", () => {
    const pixels = dress(figure(), { CHEST: RED, LEGS: BLUE }, { CHEST: "plate_armor", LEGS: "plate_legs" });
    for (let frame = 0; frame < 12; frame++) {
      const [head, chest, legs, feet] = [15, 25, 35, 45].map((y) => at(pixels, frame, 24, y));
      expect(chest[0]).toBeGreaterThan(chest[2] * 3);
      expect(legs[2]).toBeGreaterThan(legs[0] * 3);
      expect([head, feet].every(([r, g, b]) => r === g && g === b)).toBe(true);
    }
  });

  it("adds shoulders to metal but not to cloth, and a helmet but not over a hood", () => {
    const solid = (names: { CHEST: string; HEAD: string }) => {
      const pixels = dress(figure(), { CHEST: RED, HEAD: RED }, names);
      return [at(pixels, 6, 30, 25)[3], at(pixels, 6, 22, 9)[3]];
    };
    expect(solid({ CHEST: "plate_armor", HEAD: "iron_helmet" })).toEqual([255, 255]);
    expect(solid({ CHEST: "blue_robe", HEAD: "hood" })).toEqual([0, 0]);
  });

  it("carries the backpack on the back, in its colours", () => {
    const pixels = dress(figure(), { BACKPACK: icon("Bags", (x) => [120 + x * 3, 60, 10]) }, { BACKPACK: "backpack" });
    const [r, g, b, a] = at(pixels, 0, 31, 27);
    expect(a).toBe(255);
    expect(r).toBeGreaterThan(g);
    expect(g).toBeGreaterThan(b);
    expect(at(dress(figure(), {}, {}), 0, 31, 27)[3]).toBe(0);
  });

  /** A blade along a diagonal, whose lower end is red. */
  const blade = (x: number, y: number): [number, number, number] | null => (Math.abs(x - y) < 3 && x > 1 && y > 1 && x < 30 && y < 30 ? (x + y > 50 ? [220, 30, 30] : [200, 200, 200]) : null);

  it("knows which way a weapon points and where its handle is", () => {
    const left = icon("Swords", blade).pixels;
    const right = icon("Swords", (x, y) => blade(31 - x, y)).pixels;
    const up = icon("Clubs", (x, y) => (Math.abs(x - 15.5) < 2 && y > 2 && y < 30 ? [200, 200, 200] : null)).pixels;
    expect(axisOf(left).map(Math.sign)).toEqual([-1, -1]);
    expect(axisOf(right).map(Math.sign)).toEqual([1, -1]);
    expect(axisOf(up)).toEqual([0, -1]);
    const [x, y] = gripOf(left, axisOf(left), 0.1);
    expect(Math.min(x, y)).toBeGreaterThan(25);
  });

  it("has the handle in the hand, wherever the picture points", () => {
    const hands = [[57, 46], [48, 36], [36, 47], [46, 58]]; // where the arms of the figure end
    for (const mirrored of [false, true]) {
      const sword = icon("Swords", (x, y) => blade(mirrored ? 31 - x : x, y));
      const pixels = dress({ ...figure(), base: new Uint8ClampedArray(WIDTH * FRAME * 4) }, { MAIN_HAND: sword }, { MAIN_HAND: "sword" });
      hands.forEach(([hx, hy], facing) => {
        const red: number[] = [];
        for (let x = 0; x < FRAME; x++) {
          for (let y = 0; y < FRAME; y++) {
            const [r, g, , a] = at(pixels, facing * 3, x, y);
            if (a && r > 150 && g < 80) red.push(Math.hypot(x + 0.5 - hx, y + 0.5 - hy));
          }
        }
        expect(red.length).toBeGreaterThan(4);
        expect(Math.max(...red)).toBeLessThan(6); // nothing of the handle is away from the hand
      });
    }
  });

  it("closes the hand around it, and holds the shield behind the body when it goes away", () => {
    const fist = { ...figure(), base: picture(WIDTH, FRAME, (x, y) => (Math.hypot((x % FRAME) - 57, y - 46) < 2 || (x % FRAME) === 35 ? [210, 150, 110] : null)) };
    const pixels = dress(fist, { MAIN_HAND: icon("Swords", blade), OFF_HAND: icon("Shields", () => [40, 60, 200]) }, { MAIN_HAND: "sword", OFF_HAND: "shield" });
    expect(at(pixels, 0, 57, 46)).toEqual([210, 150, 110, 255]);
    expect(at(pixels, 0, 35, 44)).toEqual([210, 150, 110, 255]); // the body hides the shield
    expect(at(pixels, 0, 33, 44)[2]).toBeGreaterThan(150); // and beside it one sees it
    expect(at(pixels, 6, 56, 46)[2]).toBeGreaterThan(150);
  });
});
