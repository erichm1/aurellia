import { describe, expect, it } from "vitest";
import { inOrder } from "../src/game/battle";
import { GameClient } from "../src/game/GameClient";
import * as p from "../src/net/protocol";
import { sellsItself } from "../src/ui/AutoSell";
import { EFFECTS, matching, nameOf, progress } from "../src/ui/BestiaryWindow";
import { readLayout } from "../src/ui/layout";

const row = (key: string, more: Partial<p.BestiaryRow> = {}): p.BestiaryRow => ({ key, boss: false, group: "Easy", level: 5, kills: 0, step: 0, needs: [10, 50, 100], points: [0, 0, 10], ...more });

describe("bestiary", () => {
  it("shows the way to the next step", () => {
    expect(progress(0, [10, 50, 100])).toEqual({ step: 0, goal: 10, percent: 0 });
    expect(progress(10, [10, 50, 100])).toEqual({ step: 1, goal: 50, percent: 20 });
    expect(progress(500, [10, 50, 100])).toEqual({ step: 3, goal: 100, percent: 100 });
  });
  it("finds creatures", () => {
    const rows = [row("wolf", { name: "Wolf", kills: 3 }), row("bear", { name: "Bear", kills: 100, step: 3 }), row("ghost", { level: 20 })];
    const keys = (search: string, show: Parameters<typeof matching>[2]) => matching(rows, search, show).map(({ key }) => key);
    expect(nameOf(rows[2])).toBe("Unknown, level 20");
    expect(keys("", "all")).toEqual(["wolf", "bear", "ghost"]);
    expect(keys(" WO", "all")).toEqual(["wolf"]);
    expect(keys("ghost", "all")).toEqual([]); // that would give the name away
    expect(keys("", "done")).toEqual(["bear"]);
    expect(keys("", "open")).toEqual(["wolf", "ghost"]);
    expect(keys("", "new")).toEqual(["ghost"]);
  });
  it("can say what every mark does", () => {
    for (const effect of ["DAMAGE", "GUARD", "LOOT", "XP"]) expect(EFFECTS[effect](8)).toContain("8%");
  });
  it("offers the tracker to newcomers and leaves the panels of others alone", () => {
    expect(readLayout(null).open).toContain("tracker");
    expect(readLayout('{"open":["battle"],"left":[],"folded":[]}').open).not.toContain("tracker");
  });
});

describe("echoes", () => {
  it("are nobody to fight", () => {
    const echo = { info: { id: -5, x: 1, y: 0, name: "Echo of Wolf", hp: 1000, level: 5, echo: true } as p.EntityInfo };
    expect(inOrder([echo], { x: 0, y: 0 }, { monsters: true, players: true, people: true, group: true, sort: "near" }, [])).toEqual([]);
  });
});

describe("containers", () => {
  const thing = (id: number, key: string, place: number, slot: number) => ({ id, key, quantity: 1, place, slot, test: false, tier: 0, enchants: [], craft: null });
  const client = new GameClient();
  client.kinds = new Map(Object.entries({ bag: { room: 8, slot: "BACKPACK", value: 4 }, pack: { room: 20, slot: "BACKPACK", value: 15 }, helmet: { slot: "HEAD", value: 9 }, bone: { value: 2 }, dust: {} })) as never;
  const put = (...things: ReturnType<typeof thing>[]) => (client.owned.clear(), things.forEach((one) => client.owned.set(one.id, one as never)));

  it("have slots of their own", () => {
    put();
    expect(client.slots().length).toBe(p.POCKETS);
    put(thing(1, "pack", p.WORN, p.SLOTS.indexOf("BACKPACK")), thing(2, "bag", p.PACKS, 1), thing(3, "bone", p.BAG, 21));
    expect(client.packs().map(({ number, room }) => [number, room])).toEqual([[0, 20], [1, 8]]); // prettier-ignore
    expect(client.slots().slice(-8)).toEqual([20, 21, 22, 23, 24, 25, 26, 27]);
    expect(client.loose().map(({ id }) => id)).toEqual([3]); // what is not empty stays
    put(thing(2, "bag", p.PACKS, 1));
    expect(client.loose().map(({ id }) => id)).toEqual([2]);
  });

  it("mark what is sold by itself", () => {
    const sells = (key: string, more = {}) => sellsItself(client, { ...thing(1, key, p.BAG, 0), ...more } as never);
    client.autosell = { mode: 0, common: true, keys: new Set(["bone"]), percent: 80, wear: true, locked: new Set(), full: false, show: true };
    expect(sells("bone")).toBe(false);
    client.autosell = { ...client.autosell, mode: 1 };
    expect([sells("bone"), sells("helmet"), sells("bag"), sells("dust")]).toEqual([true, true, false, false]);
    expect([sells("helmet", { craft: [0, 1, 0, [], [], 3] }), sells("bone", { test: true }), sells("helmet", { tier: 1 })]).toEqual([false, false, false]);
    client.autosell = { ...client.autosell, locked: new Set([1]) };
    expect([sells("bone"), sells("helmet"), sells("bone", { id: 2 })]).toEqual([false, false, true]);
  });
});
