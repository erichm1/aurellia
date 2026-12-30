import { describe, expect, it } from "vitest";
import { CollisionMap, Glide, NOWHERE, Predictor } from "../src/game/movement";

/** "#" is a wall. */
function mapOf(...rows: string[]): CollisionMap {
  return new CollisionMap(rows[0].length, rows.length, [...rows.join("")].map((c) => c === "#"));
}

describe("CollisionMap", () => {
  it("stops at walls and at the edge", () => {
    const map = mapOf("..#", "...");
    expect(map.step(1, 0, 2)).toBeNull();
    expect(map.step(0, 0, 0)).toBeNull();
    expect(map.step(1, 0, 6)).toEqual([0, 0]);
  });
  it("does not cut corners", () => expect(mapOf("..", "#.").step(0, 0, 3)).toBeNull());
});

describe("Predictor", () => {
  it("keeps its position when the server agrees", () => {
    const me = new Predictor(mapOf("....."), 0, 0);
    me.move(2);
    me.move(2);
    expect(me.acknowledge(1, 1, 0)).toBe(false);
    expect(me.x).toBe(2);
  });
  it("replays unanswered moves on top of a correction", () => {
    const me = new Predictor(mapOf("....."), 0, 0);
    me.move(2);
    me.move(2);
    expect(me.acknowledge(1, 0, 0)).toBe(true); // the first step was refused
    expect(me.x).toBe(1);
    expect(me.acknowledge(2, 1, 0)).toBe(false);
  });
  it("slides along a wall when a diagonal is blocked", () => {
    const me = new Predictor(mapOf("...", "###"), 0, 0);
    expect(me.move(3)?.direction).toBe(2);
    expect([me.x, me.y]).toEqual([1, 0]);
  });
  it("lets staff walk through walls, but not off the map", () => {
    const me = new Predictor(mapOf("..", "##"), 0, 0, () => true);
    expect(me.move(4)).toBeNull();
    me.free = true;
    expect(me.move(3)?.direction).toBe(3);
    expect(me.acknowledge(0, 0, 0)).toBe(false); // replayed through the wall as well
    expect(me.move(2)).toBeNull();
    expect([me.x, me.y]).toEqual([1, 1]);
  });
});

describe("Glide", () => {
  it("interpolates and returns leftover time", () => {
    const glide = new Glide(0, 0, 4);
    glide.push({ x: 1, y: 0, direction: 2, ms: 200 });
    expect(glide.advance(50)).toBe(0);
    expect(glide.x).toBeCloseTo(0.25);
    expect(glide.advance(170)).toBeCloseTo(20);
    expect([glide.x, glide.moving]).toEqual([1, false]);
  });
  it("puts one leg forward, then the other, whichever way it goes", () => {
    for (const [direction, dx, dy] of [[2, 1, 0], [3, 1, 1]]) {
      const glide = new Glide(0, 0, 4);
      const feet: number[] = [glide.stride];
      for (let i = 1; i <= 4; i++) {
        glide.push({ x: dx * i, y: dy * i, direction, ms: 200 });
        glide.advance(100);
        feet.push(glide.stride);
        glide.advance(99.999);
        feet.push(Math.round(glide.stride * 100) / 100 + 0);
        glide.advance(0.001);
      }
      expect(feet).toEqual([0, 1, 0, -1, 0, 1, 0, -1, 0]);
    }
  });
  it("does not stop between steps that come a little late, and does not fall further behind", () => {
    const glide = new Glide(0, 0, 4, 60);
    const arrivals = [0, 450, 800, 1250, 1600]; // every 400 ms, give or take a tick
    let [next, stops, before] = [0, 0, 0];
    for (let now = 0; now < 2000; now += 10) {
      if (arrivals[next] === now) glide.push({ x: ++next, y: 0, direction: 2, ms: 400 });
      glide.advance(10);
      if (now > 80 && glide.x === before) stops++;
      before = glide.x;
    }
    expect(stops).toBe(0);
    glide.advance(70);
    expect([glide.x, glide.moving]).toEqual([5, false]);
  });
  it("jumps to the end when far behind", () => {
    const glide = new Glide(0, 0, 4);
    for (let x = 1; x <= 6; x++) glide.push({ x, y: 0, direction: 2, ms: 200 });
    expect([glide.x, glide.moving]).toEqual([6, false]);
  });
});

it("knows where on the plane a map lies", () => {
  const map = new CollisionMap(3, 2, [false, true, false, false, false, false], 1024, 2048);
  expect([map.walkable(1024, 2048), map.walkable(1025, 2048), map.walkable(0, 0), map.walkable(1027, 2048)]).toEqual([true, false, false, false]);
  expect(map.step(1024, 2048, 4)).toEqual([1024, 2049]);
  expect(map.step(1024, 2048, 2)).toBeNull();
  expect(map.step(1024, 2048, 2, true)).toEqual([1025, 2048]);
  expect(map.step(1024, 2048, 0, true)).toBeNull();
});

it("goes nowhere while a map is loading, and picks up from where the server says", () => {
  const predictor = new Predictor(new CollisionMap(9, 9, Array(81).fill(false)), 1, 1);
  predictor.move(2);
  predictor.map = NOWHERE;
  expect(predictor.acknowledge(2 ** 32 - 1, 1030, 1030)).toBe(true);
  expect([predictor.x, predictor.y, predictor.move(4)]).toEqual([1030, 1030, null]);
});
