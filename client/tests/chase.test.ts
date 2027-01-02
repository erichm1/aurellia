import { beforeEach, describe, expect, it, vi } from "vitest";
import { Chase } from "../src/game/chase";
import type { GameClient } from "../src/game/GameClient";
import { CollisionMap } from "../src/game/movement";

const EAST = 2;
const NORTH_EAST = 1;

/** You at 5, 5 and an ogre at 10, 5, on open ground. */
function hunt(range = 1, walls: [number, number][] = []) {
  const blocked = new Array(400).fill(false);
  for (const [x, y] of walls) blocked[y * 20 + x] = true;
  const at = { x: 5, y: 5 };
  const ogre = { info: { id: 1, x: 10, y: 5, monster: true } };
  const client = {
    chase: true, fair: () => false, travelling: false, target: ogre as unknown, atlas: null, ground: new CollisionMap(20, 20, blocked), others: new Map<number, unknown>([[1, ogre]]),
    position: () => at, sees: () => true, isMarked: (_x: number, _y: number) => false, spotOf: (x: number, y: number) => ({ slot: 0, x, y }),
    at: () => new Map([[0, { key: "weapon" }], [1, { key: "weapon" }], [2, { key: "weapon" }], [3, { key: "weapon" }], [4, { key: "weapon" }], [5, { key: "weapon" }], [6, { key: "weapon" }], [7, { key: "weapon" }], [8, { key: "weapon" }], [9, { key: "weapon" }]]),
    kinds: new Map([["weapon", { attack_range: range }]]),
  }; // prettier-ignore
  const chase = new Chase(client as unknown as GameClient);
  const walk = () => {
    let steps = 0;
    for (; steps < 30; steps++) {
      vi.advanceTimersByTime(400);
      const direction = chase.step();
      if (direction === null) break;
      [at.x, at.y] = client.ground.step(at.x, at.y, direction)!;
    }
    return steps;
  };
  return { chase, client, at, ogre, walk };
}

describe("chasing", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["performance", "setTimeout"] });
    vi.advanceTimersByTime(5000);
  });

  it("walks up to the target with a blade, and after it when it moves on", () => {
    const { at, ogre, walk } = hunt();
    expect(walk()).toBe(4);
    expect(at).toEqual({ x: 9, y: 5 });
    ogre.info.x = 14;
    expect(walk()).toBe(4);
    expect(at.x).toBe(13);
  });

  it("stops where a bow reaches", () => {
    const { at, walk } = hunt(3);
    walk();
    expect(at).toEqual({ x: 7, y: 5 });
  });

  it("comes closer if a wall is in between", () => {
    const { client, at, walk } = hunt(9);
    client.sees = () => at.x >= 8;
    walk();
    expect(at.x).toBe(8);
  });

  it("does nothing when it is off, without a target, or for somebody who is no monster", () => {
    const { chase, client, ogre } = hunt();
    client.chase = false;
    expect(chase.step()).toBeNull();
    Object.assign(client, { chase: true, target: null });
    expect(chase.step()).toBeNull();
    client.target = { info: { ...ogre.info, monster: false } };
    expect(chase.step()).toBeNull();
    client.target = ogre;
    expect(chase.step()).toBe(EAST);
  });

  it("leaves you alone for a moment after a key", () => {
    const { chase } = hunt();
    chase.pause();
    expect(chase.step()).toBeNull();
    vi.advanceTimersByTime(1000);
    expect(chase.step()).toBe(EAST);
  });

  it("goes around marked ground, others and doors, and waits if there is no way", () => {
    const { chase, client } = hunt(1, [[6, 6]]);
    client.isMarked = (x, y) => x === 6 && y === 5;
    expect(chase.step()).toBe(NORTH_EAST);
    client.isMarked = (x) => x === 6;
    vi.advanceTimersByTime(400);
    expect(chase.step()).toBeNull();
    client.isMarked = () => false;
    client.others.set(2, { info: { id: 2, x: 6, y: 5, npc: true } });
    Object.assign(client, { atlas: { isDoor: (_slot: number, x: number, y: number) => x === 6 && y === 4 } });
    vi.advanceTimersByTime(400);
    const [first] = [chase.step()];
    expect(first).not.toBe(EAST);
    expect(first).not.toBe(NORTH_EAST);
  });
});
