import { describe, expect, it } from "vitest";
import { drawnFrame, wingbeat } from "../src/game/art";
import { BETWEEN, enlarge, enlargeTiles, FINE, FINE_FRAMES, poseFrame, refine } from "../src/game/fine";

const SIZE = 16;
/** Twelve frames side by side, each drawn by `draw`, which says what is at a place. */
function strip(draw: (x: number, y: number, frame: number) => number[] | null, frames = 12): Uint8ClampedArray {
  const pixels = new Uint8ClampedArray(SIZE * SIZE * frames * 4);
  for (let y = 0; y < SIZE; y++) for (let x = 0; x < SIZE * frames; x++) pixels.set(draw(x % SIZE, y, Math.floor(x / SIZE)) ?? [0, 0, 0, 0], (y * SIZE * frames + x) * 4);
  return pixels;
}
const RED = [200, 40, 30, 255];

describe("the fine pictures", () => {
  it("leave plain areas as they are, and what is empty empty", () => {
    const large = enlarge(strip((x) => (x < 8 ? RED : null), 1), SIZE, SIZE);
    const at = (x: number, y: number) => [...large.subarray((y * SIZE * FINE + x) * 4, (y * SIZE * FINE + x) * 4 + 4)];
    expect(large.length).toBe(SIZE * SIZE * FINE * FINE * 4);
    expect([at(10, 20), at(8 * FINE - 1, 20), at(8 * FINE, 20)]).toEqual([RED, RED, [0, 0, 0, 0]]);
  });
  it("make a slope of steps smooth", () => {
    const large = enlarge(strip((x, y) => (x <= y ? RED : null), 1), SIZE, SIZE);
    const soft = Array.from({ length: SIZE * SIZE * FINE * FINE }, (_, i) => large[i * 4 + 3]).filter((alpha) => alpha > 0 && alpha < 255);
    expect(soft.length).toBeGreaterThan(SIZE); // pixels that are partly covered
  });
  it("move a limb step by step, and know where it belongs in the frame", () => {
    // A post that stands at 6, and is at 10 with the left foot in front and at 2 with the right one.
    const post = (frame: number) => [6, 10, 2][frame % 3];
    const made = refine(strip((x, y, frame) => (y >= 4 && y < 12 && x >= post(frame) && x < post(frame) + 3 ? RED : null)), SIZE);
    const middle = (frame: number) => {
      let [sum, count] = [0, 0];
      const row = Math.floor(made.height / 2) * made.width * FINE_FRAMES;
      for (let x = 0; x < made.width; x++) if (made.pixels[(row + frame * made.width + x) * 4 + 3] > 127) [sum, count] = [sum + x + 0.5, count + 1];
      return (sum / count + made.left) / FINE;
    };
    const way = Array.from({ length: FINE_FRAMES }, (_, frame) => middle(frame));
    expect(way[0]).toBeCloseTo(7.5, 0);
    expect(way[BETWEEN + 1]).toBeCloseTo(11.5, 0);
    expect(way[FINE_FRAMES - 1]).toBeCloseTo(3.5, 0);
    for (let n = 1; n <= BETWEEN + 1; n++) {
      expect(way[n]).toBeGreaterThan(way[n - 1]);
      expect(way[BETWEEN + 1 + n]).toBeLessThan(n === 1 ? way[0] : way[BETWEEN + n]);
    }
    expect(made.top).toBe(4 * FINE - 1);
  });
  it("keep the pictures of a sheet apart", () => {
    // Two icons side by side: a red one and an empty one. Nothing of the first may run over into the second.
    const large = enlargeTiles(strip((_x, _y, frame) => (frame ? null : RED), 2), SIZE * 2, SIZE, SIZE);
    const at = (x: number) => [...large.subarray((20 * SIZE * 2 * FINE + x) * 4, (20 * SIZE * 2 * FINE + x) * 4 + 4)];
    expect(large.length).toBe(SIZE * 2 * SIZE * FINE * FINE * 4);
    expect([at(5), at(SIZE * FINE - 1), at(SIZE * FINE), at(SIZE * FINE + 9)]).toEqual([RED, RED, [0, 0, 0, 0], [0, 0, 0, 0]]);
  });
  it("survive a look with nothing in it", () => {
    expect(refine(strip(() => null), SIZE).width).toBeGreaterThan(0);
  });
});

it("chooses the picture for each moment of a step", () => {
  expect([0, 0.1, 0.4, 0.7, 1].map(poseFrame)).toEqual([0, 0, 1, 2, 3]);
  expect([-0.1, -0.4, -0.7, -1].map(poseFrame)).toEqual([0, 4, 5, 6]);
  expect([0, 0.4, 1, -1, -0.4].map(drawnFrame)).toEqual([0, 0, 1, 2, 0]);
  expect(drawnFrame(wingbeat(130))).toBe(1);
  expect(drawnFrame(wingbeat(390))).toBe(2);
});
