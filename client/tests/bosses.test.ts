import { describe, expect, it } from "vitest";
import { type BattleOptions, inOrder } from "../src/game/battle";
import { GameClient } from "../src/game/GameClient";
import type { EntityInfo } from "../src/net/protocol";
import * as p from "../src/net/protocol";
import { readNumbers, readTimes } from "../src/studio/RaidEditor";
import { clock, when } from "../src/ui/BossWindow";
import { FIRST, flip, floated, freeSpot, MAIN, onSide, placed, readLayout, settled, toggled } from "../src/ui/layout";

const entity = (id: number, x: number, more: Partial<EntityInfo> = {}) => ({ info: { id, x, y: 0, name: `N${id}`, hp: 1000, level: 1, ...more } as EntityInfo });
const options: BattleOptions = { monsters: true, players: true, people: false, group: true, sort: "near" };
const rat = entity(-2, 5, { monster: true, name: "Rat", hp: 300 });
const bear = entity(-1, 5, { monster: true, name: "Bear", level: 9 });
const far = entity(-3, 9, { monster: true, name: "Ant", hp: 900, level: 4 });
const friend = entity(7, 1);
const smith = entity(-9, 2, { npc: true });
const all = [far, smith, rat, friend, bear];
const ids = (change: Partial<BattleOptions>, group: number[] = []) => inOrder(all, { x: 0, y: 0 }, { ...options, ...change }, group).map(({ info }) => info.id);

describe("battle list", () => {
  it("has the nearest first, and those equally near in a fixed order", () => expect(ids({})).toEqual([7, -1, -2, -3]));
  it("can be sorted in other ways", () => {
    expect(ids({ sort: "weak", players: false })).toEqual([-2, -3, -1]);
    expect(ids({ sort: "strong", players: false })).toEqual([-1, -3, -2]);
    expect(ids({ sort: "name", players: false })).toEqual([-3, -1, -2]);
  });
  it("leaves out what you do not want to see", () => {
    expect(ids({ monsters: false })).toEqual([7]);
    expect(ids({ monsters: false, group: false }, [7])).toEqual([]);
    expect(ids({ monsters: false, group: false })).toEqual([7]);
    expect(ids({ monsters: false, players: false, people: true })).toEqual([-9]);
  });
});

describe("panels", () => {
  it("adds and removes", () => {
    expect(flip(["a"], "b")).toEqual(["a", "b"]);
    expect(flip(["a", "b"], "a")).toEqual(["b"]);
    expect(flip(["a"], "a", true)).toEqual(["a"]);
    expect(flip(["a"], "b", false)).toEqual(["a"]);
  });
  it("survives whatever was stored", () => {
    for (const text of [null, "", "null", "[1", "7"]) expect(readLayout(text)).toEqual(FIRST);
    expect(readLayout('{"open":["skills","gone"],"left":"x","folded":["chat",3]}')).toEqual({ ...FIRST, open: ["skills", "inventory"], folded: ["chat"] });
    expect(readLayout('{"free":{"skills":{"x":4,"y":5},"battle":{"x":4},"tracker":null},"open":[]}')).toMatchObject({ free: { skills: { x: 4, y: 5 } }, open: [] });
    expect(readLayout('{"packs":["pack:7","battle",3],"heights":{"pack:7":200,"x":"y"},"order":["skills"]}')).toMatchObject({ packs: ["pack:7"], heights: { "pack:7": 200 } });
    expect([...readLayout('{"order":["skills"]}').order].sort()).toEqual([...FIRST.order].sort());
  });
  it("shows what you wear to those who had it among the other panels, and has the list of backpacks there instead", () => {
    expect(readLayout('{"open":[],"left":["skills"],"folded":[]}')).toMatchObject({ open: ["inventory"], left: ["skills"] });
    expect(readLayout('{"open":["battle"],"left":["inventory"],"folded":[]}').left).toContain("backpacks");
    expect(readLayout('{"open":["battle"],"free":{}}').open).toEqual(["battle"]); // closed since
  });
  it("opens each backpack at a free place, and later where it was", () => {
    const first = settled(FIRST, 1600, 1000);
    const two = settled(toggled(first, "pack:5"), 1600, 1000);
    expect(two.packs).toEqual([MAIN, "pack:5"]);
    expect(two.free["pack:5"]).not.toEqual(two.free[MAIN]);
    const moved = floated(two, "pack:5", { x: 700, y: 300 });
    const again = settled(toggled(toggled(moved, "pack:5"), "pack:5"), 1600, 1000);
    expect(again.free["pack:5"]).toEqual({ x: 700, y: 300 });
    expect(again.order.at(-1)).toBe("pack:5"); // in front
  });
  it("still shows every title when there are more than fit", () => {
    const spots = Array.from({ length: 14 }).reduce<{ x: number; y: number }[]>((taken) => [...taken, freeSpot(taken, 1280, 720)], []);
    expect(new Set(spots.map(({ x, y }) => `${x},${y}`)).size).toBeGreaterThan(9);
  });
  it("docks a free panel and takes a docked one out, with its size", () => {
    const free = floated(floated(settled(FIRST, 1600, 1000), "battle", { x: 9, y: 9 }), "battle", { width: 300 });
    expect(free.free.battle).toEqual({ x: 9, y: 9, width: 300 });
    expect(onSide(free, ["battle", "tracker", MAIN], false)).toEqual(["tracker"]);
    const docked = placed(placed(free, "battle", false, "tracker"), MAIN, false, null);
    expect(onSide(docked, ["battle", "tracker", MAIN], false)).toEqual(["battle", "tracker", MAIN]);
    expect(settled(toggled(toggled(docked, MAIN), MAIN), 1600, 1000).free[MAIN]).toBeUndefined(); // stays docked
  });
  it("can be moved to a place in front of another one, or to the end", () => {
    const moved = placed(FIRST, "skills", false, "tracker");
    expect(moved.order[0]).toBe("skills");
    expect(moved.left).not.toContain("skills");
    expect(placed(moved, "skills", true, null).order.at(-1)).toBe("skills");
    expect(placed(FIRST, "skills", true, "skills").order).toEqual(FIRST.order);
  });
});

describe("times", () => {
  it("reads as a clock", () => {
    expect(clock(75.4)).toBe("1:15");
    expect(clock(3675)).toBe("1:01:15");
    expect(clock(-3)).toBe("0:00");
  });
  it("counts down only when it is near", () => {
    const noon = new Date(2026, 5, 3, 12).getTime() / 1000;
    expect(when(noon + 90, noon)).toBe("in 1:30");
    expect(when(noon + 5 * 3600, noon)).toBe("at 17:00");
    expect(when(noon + 29 * 3600, noon)).toBe("Thursday at 17:00");
  });
  it("are understood as typed", () => {
    expect(readTimes("20:30, 9:05 25:00;20:30 x")).toEqual(["09:05", "20:30"]);
    expect(readNumbers("3, 10 min, 0, 9999")).toEqual([10, 3]);
  });
});

describe("a boss fight", () => {
  const hear = (...events: p.GameEvent[]) => {
    const client = new GameClient();
    for (const event of events) (client as unknown as { applyEvent(e: p.GameEvent): void }).applyEvent(event);
    return client;
  };
  it("knows which ground is dangerous", () => {
    const client = hear([p.E_WARNING, [[3, 4]], 1000] as p.GameEvent, [p.E_FIELD, "FIRE", [[5, 6]], 0]);
    expect([client.isMarked(3, 4), client.isMarked(5, 6), client.isMarked(4, 4)]).toEqual([true, true, false]);
  });
  it("keeps the longer warning", () => {
    const client = hear([p.E_FIELD, "FIRE", [[1, 1]], 5000], [p.E_FIELD, "FIRE", [[1, 1]], 10]);
    expect(client.marked.get("1,1")! - performance.now()).toBeGreaterThan(4000);
  });
  it("remembers phase, protection, rage and what is being cast", () => {
    const { fights } = hear([p.E_FIGHT, -5, 1, true, 60], [p.E_CAST, -5, "Quake", 1500]);
    const fight = fights.get(-5)!;
    expect([fight.phase, fight.guarded, fight.cast?.name]).toEqual([1, true, "Quake"]);
    expect(fight.rage! - performance.now()).toBeGreaterThan(55_000);
    expect(hear([p.E_FIGHT, -5, 1, false, 0]).fights.get(-5)?.rage).toBe(0);
    expect(hear([p.E_FIGHT, -5, 1, false, null]).fights.get(-5)?.rage).toBeNull();
  });
  it("tells a choice of your own from any other", () => {
    const client = new GameClient();
    const heard: unknown[] = [];
    client.on("picked", (who) => heard.push(who?.info.id ?? null));
    const boar = entity(-4, 0, { monster: true }) as never;
    client.setTarget(boar);
    client.pick(boar); // again: stop
    client.pick(boar);
    expect(heard).toEqual([null, -4]);
  });
});
