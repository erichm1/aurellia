import { describe, expect, it } from "vitest";
import { Atlas, findPath } from "../src/game/atlas";
import { CollisionMap, DIRECTIONS } from "../src/game/movement";
import { chestKey, grounds, type Hero, nextTask, patrol } from "../src/game/plans";
import type { Guide, GuideLink } from "../src/net/api";
import type { Quest } from "../src/net/protocol";

/** "#" is a wall. */
const drawn = (rows: string[], left = 0, top = 0) => new CollisionMap(rows[0].length, rows.length, rows.flatMap((row) => [...row].map((c) => c === "#")), left, top);
const field = (size: number) => drawn(Array.from({ length: size }, () => ".".repeat(size)));

const walked = (from: readonly [number, number], path: number[]) => path.reduce(([x, y], d) => [x + DIRECTIONS[d][0], y + DIRECTIONS[d][1]] as const, from);

describe("finding a path", () => {
  const map = drawn(["......", ".####.", ".#..#.", ".#.##.", "......"], 100, 200);

  it("goes around walls", () => {
    const path = findPath(map, [100, 200], [103, 202])!;
    expect(walked([100, 200], path)).toEqual([103, 202]);
    let at: readonly [number, number] = [100, 200];
    for (const direction of path) {
      const next = map.step(...at, direction);
      expect(next).not.toBeNull();
      at = next!;
    }
  });
  it("stops within reach", () => expect(findPath(map, [100, 200], [103, 200], 2)).toEqual([2]));
  it("has nothing to do when it is there", () => expect(findPath(map, [100, 200], [101, 201], 1)).toEqual([]));
  it("says when there is no way", () => {
    expect(findPath(drawn(["..#."]), [0, 0], [3, 0])).toBeNull();
    expect(findPath(drawn(["...."]), [0, 0], [3, 0], 0, (x) => x !== 1)).toBeNull();
  });
});

const link = (part: Partial<GuideLink>): GuideLink => ({ slot: 0, x: 0, y: 0, to: { slot: 1, x: 0, y: 0 }, use: false, level: 1, item: "", quest: "", ...part });

/** A field with a town in the corner, and a cave below it that you leave with a rope. */
function world(changes: Partial<Guide> = {}): Atlas {
  const guide: Guide = {
    bots: true,
    maps: [{ slot: 0, key: "field", name: "Field", kind: "OVERWORLD", level: 1 }, { slot: 1, key: "cave", name: "Cave", kind: "CAVE", level: 1 }],
    links: [
      link({ x: 20, y: 0, to: { slot: 1, x: 5, y: 5 } }),
      link({ slot: 1, x: 0, y: 0, to: { slot: 0, x: 22, y: 0 }, use: true, item: "rope" }),
    ],
    people: [
      { key: "ann", name: "Ann", slot: 0, x: 2, y: 2, buys: true, bank: false, sells: [["rope", 10]] },
      { key: "bob", name: "Bob", slot: 1, x: 9, y: 9, buys: false, bank: false, sells: [] },
    ],
    towns: [{ slot: 0, x: 1, y: 1, name: "Town" }],
    chests: [{ slot: 1, x: 3, y: 3, items: ["ledger"], level: 1, quest: "" }],
    spawns: [
      { slot: 0, x: 15, y: 15, monster: "rat", radius: 3, amount: 4, seconds: 30 },
      { slot: 0, x: 70, y: 70, monster: "wolf", radius: 3, amount: 4, seconds: 30 },
      { slot: 0, x: 70, y: 20, monster: "king", radius: 1, amount: 1, seconds: 900 },
    ],
    places: [{ slot: 1, key: "den", x1: 7, y1: 7, x2: 9, y2: 9 }],
    monsters: {
      rat: { name: "Rat", level: 1, xp: 5, boss: false, loot: ["tail"] },
      wolf: { name: "Wolf", level: 8, xp: 40, boss: false, loot: ["pelt"] },
      king: { name: "Rat King", level: 9, xp: 900, boss: true, loot: ["crown"] },
    },
    quests: [],
    ...changes,
  };
  return new Atlas(guide, new Map([[0, field(90)], [1, field(12)]]));
}

describe("the way from map to map", () => {
  const atlas = world();
  const start = { slot: 0, x: 1, y: 1 };
  it("names the first link to take", () => {
    expect(atlas.way(start, { slot: 1, x: 9, y: 9 })?.link).toBe(atlas.guide.links[0]);
    expect(atlas.way(start, { slot: 0, x: 9, y: 9 })).toMatchObject({ link: null });
    expect(atlas.way({ slot: 1, x: 9, y: 9 }, start)?.link).toBe(atlas.guide.links[1]);
  });
  it("respects what cannot be passed", () => expect(atlas.way({ slot: 1, x: 9, y: 9 }, start, 0, ({ item }) => !item)).toBeNull());
  it("does not step into a hole on the way", () => {
    const hole = world({ links: [link({ x: 1, y: 0 })] });
    const narrow = new Atlas(hole.guide, new Map([[0, drawn(["...."])], [1, field(12)]]));
    expect(narrow.way({ slot: 0, x: 0, y: 0 }, { slot: 0, x: 3, y: 0 })).toBeNull();
    expect(narrow.way({ slot: 0, x: 0, y: 0 }, { slot: 1, x: 3, y: 0 })).not.toBeNull();
  });
});

describe("choosing where to hunt", () => {
  const atlas = world();
  const start = { slot: 0, x: 1, y: 1 };
  const names = (level: number) => grounds(atlas, start, level, () => true).map((ground) => ground.names);
  it("takes only what is not too strong, the best first", () => {
    expect(names(3)).toEqual([["Rat"]]);
    expect(names(8)).toEqual([["Wolf"], ["Rat"]]);
  });
  it("never picks a boss, and keeps away from what is much stronger", () => {
    expect(names(50).flat()).not.toContain("Rat King");
    const near = world({ spawns: [...atlas.guide.spawns, { slot: 0, x: 17, y: 17, monster: "wolf", radius: 3, amount: 1, seconds: 60 }] });
    expect(grounds(near, start, 2, () => true)).toEqual([]);
  });
  it("walks rounds in it", () => {
    const [ground] = grounds(atlas, start, 3, () => true);
    const round = patrol(atlas, start, ground, () => true);
    expect(round.length).toBe(5);
    expect(round.every(({ x, y }) => Math.abs(x - 15) <= 3 && Math.abs(y - 15) <= 3)).toBe(true);
  });
});

describe("planning quests", () => {
  const quest = (key: string, goals: Guide["quests"][0]["stages"][0], more: Partial<Guide["quests"][0]> = {}) =>
    ({ key, name: key, level: 1, requires: "", repeat: "NEVER", giver: "ann", receiver: "ann", stages: [goals], ...more }) as Guide["quests"][0];
  const goal = (kind: "KILL" | "DELIVER" | "EXPLORE" | "TALK", target: string, amount = 1, npc = "") => ({ kind, target, amount, npc });
  const state = (part: Partial<Quest>): Quest => ({ name: "", state: "ACTIVE", repeat: "NEVER", text: "", stage: 0, goals: [["", 0, 1]], again: 0, ...part });
  const plan = (quests: Guide["quests"], mine: Record<string, Quest> = {}, more: { [K in keyof Hero]?: Hero[K] } = {}, bag: Record<string, number> = {}) =>
    nextTask(world({ quests }), {
      spot: { slot: 0, x: 1, y: 1 }, level: 3, strongest: 4, quests: new Map(Object.entries(mine)), gold: 100, now: 1000, bosses: false, skip: new Set(), closed: new Map(), back: () => 0, first: () => [],
      spare: (item) => bag[item] ?? 0, pass: (link) => !link.item || !!bag[link.item], itemName: (item) => item, ...more,
    }); // prettier-ignore

  it("fetches rewards first, then new quests, then works on them", () => {
    const quests = [quest("a", [goal("KILL", "rat", 5)]), quest("b", [goal("KILL", "rat", 5)])];
    expect(plan(quests, { a: state({ state: "READY" }) })).toMatchObject({ do: "talk", quest: { key: "a" }, npc: { key: "ann" } });
    expect(plan(quests, { a: state({}) })).toMatchObject({ do: "talk", quest: { key: "b" } });
    expect(plan(quests, { a: state({}), b: state({ state: "DONE" }) })).toMatchObject({ do: "hunt", monsters: ["rat"] });
  });
  it("finds places, chests and people", () => {
    expect(plan([quest("a", [goal("EXPLORE", "den")])], { a: state({}) })).toMatchObject({ do: "visit", spot: { slot: 1, x: 8, y: 8 } });
    const bring = [quest("a", [goal("DELIVER", "ledger", 1, "bob")])];
    expect(plan(bring, { a: state({}) })).toMatchObject({ do: "open", spot: { slot: 1, x: 3, y: 3 } });
    expect(plan(bring, { a: state({}) }, {}, { ledger: 1 })).toMatchObject({ do: "talk", npc: { key: "bob" } });
    expect(plan(bring, { a: state({}) }, { skip: new Set([chestKey({ slot: 1, x: 3, y: 3 })]) })).toMatchObject({ do: "stop" });
  });
  it("hunts for what has to be brought, and buys what nothing drops", () => {
    expect(plan([quest("a", [goal("DELIVER", "tail", 3, "ann")])], { a: state({ goals: [["", 0, 3]] }) }, {}, { tail: 1 })).toMatchObject({ do: "hunt", monsters: ["rat"], why: "Collecting tail: 2 to go" });
    expect(plan([quest("a", [goal("DELIVER", "rope", 1, "ann")])], { a: state({}) })).toMatchObject({ do: "buy", item: "rope", amount: 1 });
  });
  it("trains for what is too hard", () => {
    expect(plan([quest("a", [goal("KILL", "wolf")])], { a: state({}) })).toMatchObject({ do: "train", level: 7 });
    expect(plan([quest("a", [goal("KILL", "rat")], { level: 6 })])).toMatchObject({ do: "train", level: 6 });
  });
  it("leaves bosses alone unless told otherwise", () => {
    const quests = [quest("a", [goal("KILL", "king")])];
    expect(plan(quests)).toMatchObject({ do: "stop" });
    expect(plan(quests, { a: state({}) }, { bosses: true, strongest: 9 })).toMatchObject({ do: "hunt", monsters: ["king"] });
  });
  it("does daily quests again only when they are due", () => {
    const quests = [quest("a", [goal("KILL", "rat")], { repeat: "DAILY" })];
    expect(plan(quests, { a: state({ state: "DONE", again: 2000 }) })).toMatchObject({ do: "wait", until: 2000, why: "Hunting until a can be done again" });
    expect(plan(quests, { a: state({ state: "DONE", again: 900 }) })).toMatchObject({ do: "talk" });
  });
  it("does another quest while a boss is away or a dungeon is closed", () => {
    const quests = [quest("a", [goal("KILL", "king")]), quest("b", [goal("KILL", "rat", 5)]), quest("c", [goal("EXPLORE", "den")])];
    const [a, b, c] = [state({}), state({}), state({})];
    const brave = { bosses: true, strongest: 9 };
    const gone = { ...brave, back: ({ monster }: { monster: string }) => (monster === "king" ? 1600 : 0) };
    expect(plan(quests.slice(0, 1), { a }, brave)).toMatchObject({ do: "hunt", monsters: ["king"] });
    expect(plan(quests, { a, b, c: state({ state: "DONE" }) }, gone)).toMatchObject({ do: "hunt", monsters: ["rat"] });
    const done = state({ state: "DONE" });
    expect(plan(quests, { a, b: done, c: done }, gone)).toEqual({ do: "wait", until: 1600, why: "Hunting until Rat King is back" });
    expect(plan(quests, { a, b: done, c: done }, { ...gone, now: 1601 })).toMatchObject({ do: "hunt", monsters: ["king"] });
    const shut = { ...brave, closed: new Map([[1, 5000]]), pass: (link: GuideLink) => link.to.slot !== 1 };
    expect(plan(quests, { a: done, b, c }, shut)).toMatchObject({ do: "hunt", monsters: ["rat"] });
    expect(plan(quests, { a: done, b: done, c }, shut)).toEqual({ do: "wait", until: 5000, why: "Hunting until Cave is open" });
    expect(plan(quests, { a, b: done, c }, { ...shut, back: gone.back })).toMatchObject({ do: "wait", until: 1600 }); // whatever comes first
    expect(plan(quests, { a: done, b: done, c }, { ...shut, closed: new Map() })).toMatchObject({ do: "stop" }); // that door never opens
  });
  it("waits for the quest before", () => {
    const quests = [quest("a", [goal("KILL", "rat")]), quest("b", [goal("KILL", "rat")], { requires: "a" })];
    expect(plan(quests, { a: state({}) })).toMatchObject({ do: "hunt" });
    expect(plan(quests, { a: state({ state: "DONE" }) })).toMatchObject({ do: "talk", quest: { key: "b" } });
  });
  it("does only the quests that were chosen, and what comes before them", () => {
    const quests = [quest("a", [goal("KILL", "rat")]), quest("b", [goal("KILL", "rat")], { requires: "a" }), quest("c", [goal("TALK", "", 1, "bob")]), quest("d", [goal("KILL", "rat")], { repeat: "ALWAYS" })];
    const only = (...keys: string[]) => ({ only: new Set(keys) });
    const done = state({ state: "DONE" });
    expect(plan(quests, { a: done, b: state({}), c: state({}) }, only("c"))).toMatchObject({ do: "talk", npc: { key: "bob" } });
    expect(plan(quests, {}, only("b"))).toMatchObject({ do: "talk", quest: { key: "a" } });
    expect(plan(quests, { a: done }, only("b"))).toMatchObject({ do: "talk", quest: { key: "b" } });
    expect(plan(quests, { a: done, b: done }, only("b"))).toEqual({ do: "stop", why: "What you chose is done." });
    expect(plan(quests, { a: done, b: done, c: done })).toMatchObject({ do: "stop" }); // what can be done any time only if it is asked for
    expect(plan(quests, {}, only("d"))).toMatchObject({ do: "talk", quest: { key: "d" } });
  });
});
