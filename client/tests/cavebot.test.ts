import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Atlas } from "../src/game/atlas";
import { Bot } from "../src/game/bot";
import { caves, places } from "../src/game/caves";
import { CollisionMap } from "../src/game/movement";
import type { GameClient } from "../src/game/GameClient";
import type { Guide, GuideLink, Spot } from "../src/net/api";

const link = (slot: number, x: number, to: Spot, more: Partial<GuideLink> = {}): GuideLink => ({ slot, x, y: 0, to, use: false, level: 1, item: "", quest: "", ...more });
const spawn = (slot: number, x: number, monster: string) => ({ slot, x, y: 10, monster, radius: 2, amount: 1, seconds: 60 });

/** A town (0), a cave (1) with a floor below it (2), and a boss in a dungeon (3) behind that; and a crypt (4) that takes a key. */
const guide: Guide = {
  bots: true, people: [], chests: [], places: [], quests: [],
  maps: ["OVERWORLD", "CAVE", "CAVE", "DUNGEON", "DUNGEON"].map((kind, slot) => ({ slot, key: `m${slot}`, name: `Map ${slot}`, kind: kind as "CAVE", level: 1 })),
  towns: [{ slot: 0, x: 5, y: 5, name: "Town" }],
  links: [
    link(0, 20, { slot: 1, x: 1, y: 2 }), link(1, 0, { slot: 0, x: 20, y: 2 }),
    link(1, 38, { slot: 2, x: 1, y: 2 }), link(2, 0, { slot: 1, x: 36, y: 2 }),
    link(2, 38, { slot: 3, x: 1, y: 2 }), link(3, 0, { slot: 2, x: 36, y: 2 }),
    link(0, 30, { slot: 4, x: 1, y: 2 }, { item: "key" }), link(4, 0, { slot: 0, x: 30, y: 2 }),
  ],
  spawns: [spawn(1, 10, "rat"), spawn(1, 30, "rat"), spawn(2, 10, "bat"), spawn(2, 30, "bat"), spawn(3, 20, "king"), spawn(4, 10, "ghost"), spawn(4, 30, "ghost")],
  monsters: Object.fromEntries([["rat", 5], ["bat", 7], ["king", 40], ["ghost", 9]].map(([key, level]) => [key, { name: `${key}`, level: Number(level), xp: 9, boss: key === "king", loot: [] }])),
}; // prettier-ignore

function player(level: number, bag: string[] = [], known: Guide = guide) {
  const heard = new Map<string, (value: never) => void>();
  const at: Spot = { slot: 0, x: 5, y: 5 };
  const maps = new Map(known.maps.map(({ slot }) => [slot, new CollisionMap(40, 20, new Array(800).fill(false))]));
  const client = {
    atlas: new Atlas(known, maps), travelling: false, sheet: { level, xp: 0, skills: Array.from({ length: 7 }, () => [10, 0]) }, vitals: [100, 100, 100, 100, 200, false],
    pvp: { secure: true, foes: new Set<number>() }, fair: ({ info }: { info: { monster: boolean } }) => !info.monster,
    gold: 0, bank: 0, owned: new Map(), others: new Map(), fights: new Map(), piles: new Map(), spells: new Map(), kinds: new Map(), quests: new Map(), workshop: null, target: null,
    on: (event: string, listener: (value: never) => void) => (heard.set(event, listener), () => undefined),
    loadAtlas: async () => client.atlas, board: null as unknown, askBosses: () => undefined, at: (_place: number) => new Map(), slots: () => Array(10).fill(0), count: (_key: string) => 0, spare: (item: string) => (bag.includes(item) ? 1 : 0),
    cooldown: () => null, mastered: () => true, setTarget: () => undefined, sees: () => true, isMarked: () => false, isLocked: (_: { id: number }) => false, makeTrips: (_: boolean) => undefined, autosell: { full: true, percent: 80 },
    get ground() { return maps.get(at.slot); },
    here: () => ({ ...at }), position: () => ({ x: at.x, y: at.y }), spotOf: (x: number, y: number) => ({ slot: at.slot, x, y }), onPlane: ({ x, y }: Spot) => [x, y],
  }; // prettier-ignore
  const bot = new Bot(client as unknown as GameClient);
  Object.assign(bot.settings, { trips: false });
  /** Goes to where the bot wants to be, again and again, and says which maps that led to. */
  const walk = (steps: number, each: () => void = () => undefined): number[] => {
    const slots: number[] = [];
    for (let i = 0; i < steps && bot.running; i++) {
      vi.advanceTimersByTime(100);
      bot.tick();
      const { pass, errand } = bot as unknown as { pass: () => boolean; errand: { failed?: () => void } | null };
      if (bot.running && bot.goal) {
        if (client.atlas.way({ ...at }, bot.goal, 0, pass)) Object.assign(at, { slot: bot.goal.slot, x: bot.goal.x, y: bot.goal.y });
        else errand?.failed?.(); // a closed door
      }
      if (slots.at(-1) !== at.slot) slots.push(at.slot);
      each();
    }
    return slots;
  };
  return { bot, client, at, walk, say: (text: string) => heard.get("hint")!(text as never), tell: (event: string) => heard.get(event)!(undefined as never) };
}
const monster = (name: string, x: number, more = {}) => ({ info: { id: x, name, x, y: 10, level: 5, hp: 1000, monster: true, ...more } });

describe("a cavebot in a whole place", () => {
  beforeEach(() => void vi.useFakeTimers({ toFake: ["performance", "setTimeout", "Date"] }));
  afterEach(() => void vi.useRealTimers());

  it("walks all floors, and a dungeon only until it is empty", async () => {
    const { bot, walk } = player(5);
    bot.settings.cave = "all m1";
    await bot.start("route");
    expect(walk(400).slice(0, 8)).toEqual([1, 2, 3, 1, 2, 1, 2, 1]);
    expect(bot.running).toBe(true);
    expect(bot.closedFloors).toEqual([{ slot: 3, why: "Map 3 is empty." }]);
  });
  it("walks a dungeon again as long as there was somebody", async () => {
    const { bot, client, at, walk } = player(5, ["key"]);
    bot.settings.cave = "all m4";
    await bot.start("route");
    let rounds = 0;
    walk(400, () => {
      const there = at.slot === 4 && at.x > 25;
      if (there && !client.others.size && rounds < 2) client.others.set(1, monster("ghost", at.x, { y: at.y }));
      else if (client.others.size) (client.others.clear(), rounds++);
    });
    expect(rounds).toBe(2);
    expect(bot.running).toBe(false);
    expect(bot.doing).toBe("Map 4 is empty.");
  });
  it("walks to where you click, and then goes on with its round", async () => {
    const { bot, at, walk } = player(5);
    const live = bot as unknown as { steer: (pressed: number | null) => number | null };
    bot.settings.cave = "all m1";
    await bot.start("route");
    walk(4);
    const stop = bot.stopNumber;
    const target = { slot: at.slot, x: at.x + 3, y: at.y };
    let done = 0;
    bot.lead(target, 0, () => done++);
    for (let i = 0; i < 3; i++) {
      vi.advanceTimersByTime(300);
      bot.tick();
      expect(bot.goal).toEqual(target);
      expect(live.steer(null)).toBe(2); // to the right
      at.x++;
    }
    expect(live.steer(null)).toBe(null);
    expect([done, bot.mode, bot.goal]).toEqual([1, "route", null]);
    vi.advanceTimersByTime(3000);
    bot.tick();
    expect(bot.stopNumber).toBe(stop);
    expect(bot.goal).not.toBeNull();
    // A key you press ends it at once.
    bot.lead(target);
    expect(live.steer(6)).toBe(6);
    expect(live.steer(null)).toBe(null);
  });
  it("goes straight on through marked ground, unless it is told to step out of it", async () => {
    const { bot, client, at, walk } = player(5);
    bot.settings.cave = "all m1";
    await bot.start("route");
    walk(4);
    client.isMarked = () => true;
    bot.lead({ slot: at.slot, x: at.x + 3, y: at.y });
    vi.advanceTimersByTime(500);
    expect(bot.steer(null)).toBe(2);
    bot.settings.dodge = true;
    vi.advanceTimersByTime(500);
    expect(bot.steer(null)).toBe(null); // it waits at the edge
    (client as { isMarked: (x: number, y: number) => boolean }).isMarked = (x, y) => x === at.x && y === at.y;
    vi.advanceTimersByTime(500);
    expect(bot.steer(null)).not.toBe(null);
  });
  it("walks to where you click when it is off, and does not come back through a portal", async () => {
    const { bot, at } = player(5);
    Object.assign(at, { slot: 0, x: 18, y: 0 });
    bot.lead({ slot: 0, x: 20, y: 0 });
    expect(bot.mode).toBe("walk");
    expect(bot.steer(null)).toBe(2);
    at.x++;
    expect(bot.steer(null)).toBe(2);
    expect(bot.mode).toBe("off");
  });
  it("says what it takes to get in", async () => {
    const { bot, walk } = player(5);
    bot.settings.cave = "all m4";
    await bot.start("route");
    walk(3);
    expect(bot.doing).toBe("You need this to go there: key.");
  });
  it("leaves out a floor that the server keeps closed", async () => {
    const { bot, at, walk, say } = player(5);
    bot.settings.cave = "all m1";
    await bot.start("route");
    walk(2);
    Object.assign(at, { slot: 2, x: 38, y: 0 });
    Object.assign(bot, { entering: guide.links[4] });
    say("You have cleared Map 3. You can go in again in 19 hours.");
    walk(2);
    expect(bot.closedFloors[0].why).toContain("19 hours");
    expect(walk(200)).not.toContain(3);
  });
  it("does not begin again when it looks for something better meanwhile", async () => {
    const { bot, at, client, walk } = player(5);
    bot.settings.cave = "all m1";
    await bot.start("route");
    while (at.slot !== 2) walk(1);
    walk(3);
    const [round, stop] = [bot.route, bot.stopNumber];
    vi.advanceTimersByTime(10 * 60_000);
    client.sheet.level = 6;
    expect(bot.chooseCave()).toBe(true);
    expect([bot.route, bot.stopNumber]).toEqual([round, stop]);
  });
  it("goes on where it was after a visit to the town", async () => {
    const { bot, at, client, walk } = player(5);
    bot.settings.cave = "all m1";
    await bot.start("route");
    while (at.slot !== 2) walk(1);
    const stop = bot.stopNumber;
    client.vitals[0] = 10; // hurt
    walk(3);
    expect(at.slot).toBe(0);
    client.vitals[0] = 100;
    walk(1);
    expect(bot.stopNumber).toBe(stop);
    expect(bot.goal?.slot).toBe(2);
  });
  it("runs from what kills with one blow, and leaves out that corner for a while", async () => {
    const { bot, at, client, walk } = player(30);
    bot.settings.cave = "all m1";
    await bot.start("route");
    while (at.slot !== 1 || at.x < 20) walk(1);
    const [corner, stop] = [{ ...at }, bot.stopNumber];
    client.others.set(7, monster("Infernal rat", at.x, { y: at.y, level: 5, strain: ["Infernal", 10] }));
    walk(1);
    expect(bot.doing).toContain("Running from Infernal rat");
    client.others.clear();
    client.vitals[5] = true as never;
    vi.advanceTimersByTime(60_000);
    walk(1);
    client.vitals[5] = false as never;
    walk(1);
    expect(bot.stopNumber).not.toBe(stop);
    walk(60, () => expect(bot.goal && bot.goal.slot === 1 && Math.abs(bot.goal.x - corner.x) <= 16).toBeFalsy());
    // An elite of the same kind is no reason to run.
    client.others.set(8, monster("Elite rat", at.x, { y: at.y, level: 5, strain: ["Elite", 3] }));
    walk(1);
    expect(bot.doing).toBe("Fighting Elite rat");
  });
  it("hits back when a player attacks it, before any monster", () => {
    const { bot, client, at, walk } = player(30);
    client.others.set(7, monster("rat", at.x + 1, { y: at.y }) as never);
    client.others.set(50, { info: { id: 50, name: "Ann", monster: false, x: at.x + 2, y: at.y, level: 30, hp: 1000 } } as never);
    bot.start("hunt");
    walk(1);
    expect(bot.doing).toBe("Fighting rat");
    client.pvp.foes.add(50);
    walk(1);
    expect(bot.doing).toBe("Fighting Ann");
  });
  it("keeps the chosen haste spell going, but not on the mana for healing", () => {
    const { bot, client } = player(30);
    const spell = (id: number, key: string, effect: string, mana_cost: number, level_required = 1) => [key, { id, key, effect, mana_cost, level_required, magic_required: 0, duration_ms: 12_000, group: effect === "HEAL" ? "HEAL" : "SUPPORT" }];
    const cast: string[] = [];
    let ready = 0;
    Object.assign(client, {
      spells: new Map([spell(1, "slow", "HASTE", 20), spell(2, "fast", "HASTE", 40), spell(3, "faster", "HASTE", 40, 99), spell(4, "mend", "HEAL", 30)] as never),
      cooldown: ({ id }: { id: number }) => (id === 2 && performance.now() < ready ? { until: ready, total: 5000 } : null),
      useHotkey: ({ steps }: { steps: { spell: string }[] }) => (cast.push(steps[0].spell), (ready = performance.now() + 5000)),
    });
    bot.start("hunt");
    const wait = (ms: number) => {
      for (let i = 0; i < ms / 100; i++) (vi.advanceTimersByTime(100), bot.tick());
    };
    wait(2000);
    expect(cast).toEqual([]); // none until you choose one
    bot.change({ haste: "fast" });
    wait(11_000);
    expect(cast).toEqual(["fast"]); // it still lasts, although it could be cast again
    wait(2000);
    expect(cast).toEqual(["fast", "fast"]);
    client.vitals = [100, 100, 60, 100, 200, false];
    wait(20_000);
    expect(cast.length).toBe(2);
    client.vitals = [100, 100, 100, 100, 200, false];
    bot.change({ haste: "faster" }); // not learned yet
    wait(3000);
    expect(cast.length).toBe(2);
  });
  it("wakes corpses as a necromancer until there is no room for more servants, and then blows them up", () => {
    const { bot, client, at } = player(30);
    const spell = (id: number, key: string, effect: string, mana_cost: number, size = 0) => [key, { id, key, effect, mana_cost, size, level_required: 1, magic_required: 0, group: "SUPPORT" }];
    const cast: string[] = [];
    const servants: number[] = [];
    const corpses = new Map([["near", { x: at.x + 2, y: at.y, until: performance.now() + 60_000 }]]);
    Object.assign(client, {
      corpses, servants: () => servants, spells: new Map([spell(1, "wake", "RAISE", 20), spell(2, "blow", "BURST", 20, 3)] as never),
      useHotkey: ({ steps }: { steps: { spell: string }[] }) => cast.push(steps[0].spell),
    }); // prettier-ignore
    const live = bot as unknown as { wake: () => void; bursts: (spell: unknown) => boolean };
    const bursts = () => live.bursts((client.spells as Map<string, unknown>).get("blow"));
    bot.start("hunt");
    live.wake();
    expect(cast).toEqual([]); // any other class has no servants
    Object.assign(client.sheet, { servants: 2 });
    client.others.set(9, monster("rat", at.x + 3, { y: at.y }) as never);
    expect(bursts()).toBe(false); // it is still needed
    live.wake();
    expect(cast).toEqual(["wake"]);
    servants.push(1, 2);
    vi.advanceTimersByTime(3000);
    live.wake();
    expect(cast).toEqual(["wake"]);
    expect(bursts()).toBe(true);
    client.others.set(9, monster("rat", at.x + 9, { y: at.y }) as never);
    expect(bursts()).toBe(false); // nobody stands beside it
    servants.length = 0;
    corpses.set("near", { x: at.x + 9, y: at.y, until: performance.now() + 60_000 });
    live.wake();
    expect(cast).toEqual(["wake"]); // too far away
  });
  it("sells all plain loot when there is no room, and buys backpacks up to the limit", async () => {
    const { bot, client, at, walk } = player(30);
    const kinds = { hide: { kind: "GOODS", value: 6 }, ruby: { kind: "GOODS", value: 200, gem: {} }, heart: { kind: "GOODS", value: 1500 }, mace: { kind: "EQUIPMENT", slot: "MAIN_HAND", value: 95 },
      seal: { kind: "GOODS", value: 1 }, backpack: { kind: "EQUIPMENT", slot: "BACKPACK", room: 20, value: 15 }, bag: { kind: "EQUIPMENT", slot: "BACKPACK", room: 8, value: 10 } }; // prettier-ignore
    let next = 0;
    const owned = new Map<number, Record<string, unknown>>();
    const add = (key: string, quantity = 1, more = {}) => void owned.set(++next, { id: next, key, quantity, place: 0, slot: next, test: false, tier: 0, enchants: [], craft: null, ...more });
    const merchant = { key: "ann", name: "Ann", slot: 0, x: 6, y: 6, buys: true, bank: false, sells: [["bag", 30], ["backpack", 100]] as [string, number][] };
    guide.people = [merchant];
    guide.quests = [{ key: "q", name: "Q", level: 1, giver: "ann", receiver: "ann", requires: "", repeat: "NEVER", stages: [[{ kind: "DELIVER", target: "seal", npc: "ann", amount: 2 }]] } as never];
    Object.assign(client, {
      gold: 1550, kinds: new Map(Object.entries(kinds).map(([key, kind]) => [key, { key, name: key, level_required: 1, vocations: [], ...kind }])), workshop: { recipes: ["heart", "hide"] }, owned,
      at: (place: number) => new Map([...owned.values()].filter((item) => item.place === place).map((item) => [item.slot, item])),
      slots: () => Array(9).fill(0), count: (key: string) => [...owned.values()].filter((item) => item.key === key).reduce((sum, item) => sum + (item.quantity as number), 0),
      sell: (_: unknown, id: number, quantity: number) => { const item = owned.get(id)!; if ((item.quantity as number) > quantity) item.quantity = (item.quantity as number) - quantity; else owned.delete(id); },
      sellMany: (_: unknown, ids: number[]) => ids.forEach((id) => owned.delete(id)),
      buy: (_: unknown, key: string) => (add(key, 1, { place: 3 }), (client.gold -= 100)),
    }); // prettier-ignore
    client.others.set(50, { info: { id: 50, name: "Ann", npc: true, x: 6, y: 6 } });
    add("mace"); // they had this one already
    add("mace", 1, { place: 1, craft: [0, 1, 0, [], [], 1] }); // and this one, which they wear
    Object.assign(bot.settings, { trips: true, everything: false, stock: 0, cave: "all m1" });
    await bot.start("route");
    for (const key of ["hide", "hide", "ruby", "heart", "mace", "mace"]) add(key);
    add("mace", 1, { tier: 1 });
    add("seal", 5);
    expect([...owned.values()].filter(({ place }) => place === 0).length).toBe(9);
    walk(300);
    expect([...owned.values()].filter(({ place }) => place === 0).map(({ key, quantity }) => `${quantity} ${key}`).sort()).toEqual(["1 heart", "1 mace", "1 mace", "1 ruby", "2 seal"]);
    expect(client.count("backpack")).toBe(15); // as many as the gold was enough for
    expect(client.count("bag")).toBe(0);
    client.gold = 5000;
    add("mace", 1, { craft: [0, 2, 0, [], [], 9] }); // rare
    for (const craft of [[0, 3, 0, [], [], 9], [0, 1, 0, [], [], 90], [1, 1, 0, [], [], 9]]) add("mace", 1, { craft }); // epic, for later, refined
    walk(300);
    expect([...owned.values()].filter(({ craft, place }) => craft && place === 0).length).toBe(3);
    expect(client.count("backpack")).toBe(20);
    expect(client.gold).toBe(4500);
    expect(at.slot).not.toBe(0); // and on it goes
    [guide.people, guide.quests] = [[], []];
  });
  it("sells everything that is not locked when there is no room, and goes back", async () => {
    const { bot, client, at, walk } = player(30);
    const kinds = { ruby: { kind: "GOODS", value: 200, gem: {} }, heart: { kind: "GOODS", value: 1500 }, mace: { kind: "EQUIPMENT", slot: "MAIN_HAND", value: 95 }, relic: { kind: "GOODS", value: 0 }, wand: { kind: "GOODS", value: 1, exercise: "MAGIC" },
      key: { kind: "GOODS", value: 5 }, seal: { kind: "GOODS", value: 1 }, potion: { kind: "POTION", value: 5, use: { effect: "HEAL", power: 50, cooldown_ms: 1000 } } }; // prettier-ignore
    let next = 0;
    const owned = new Map<number, Record<string, unknown>>();
    const add = (key: string, quantity = 1, more = {}) => void owned.set(++next, { id: next, key, quantity, place: 0, slot: next, test: false, tier: 0, enchants: [], craft: null, ...more });
    guide.people = [{ key: "ann", name: "Ann", slot: 0, x: 6, y: 6, buys: true, bank: false, sells: [["potion", 10]] }];
    guide.quests = [{ key: "q", name: "Q", level: 1, giver: "ann", receiver: "ann", requires: "", repeat: "NEVER", stages: [[{ kind: "DELIVER", target: "seal", npc: "ann", amount: 2 }]] } as never];
    const told: boolean[] = [];
    const kept: [string, number][][] = [];
    const all: boolean[] = [];
    Object.assign(client, {
      gold: 1000, kinds: new Map(Object.entries(kinds).map(([key, kind]) => [key, { key, name: key, level_required: 1, vocations: [], ...kind }])), owned, isLocked: ({ id }: { id: number }) => id === 1,
      at: (place: number) => new Map([...owned.values()].filter((item) => item.place === place).map((item) => [item.slot, item])),
      slots: () => Array(10).fill(0), count: (key: string) => [...owned.values()].filter((item) => item.key === key).reduce((sum, item) => sum + (item.quantity as number), 0),
      sell: (_: unknown, id: number, quantity: number) => { const item = owned.get(id)!; if ((item.quantity as number) > quantity) item.quantity = (item.quantity as number) - quantity; else owned.delete(id); client.gold += 1; },
      sellMany: (_: unknown, ids: number[], everything: boolean) => (all.push(everything), (client.gold += 1), ids.forEach((id) => owned.delete(id))), makeTrips: (on: boolean, keeps: [string, number][]) => (told.push(on), kept.push(keeps)),
    }); // prettier-ignore
    client.others.set(50, { info: { id: 50, name: "Ann", npc: true, x: 6, y: 6 } });
    add("mace", 1, { craft: [0, 4, 0, [], [], 9] }); // locked
    add("relic"); // nobody buys it
    add("wand", 5000); // for exercise, bought with crowns
    for (const key of ["ruby", "heart", "key"]) add(key, 3);
    add("mace", 1, { tier: 2, craft: [3, 4, 0, [], ["ruby"], 9] });
    add("seal", 2);
    add("potion", 100);
    Object.assign(bot.settings, { trips: true, town: true, stock: 30, packs: false, cave: "all m1" });
    await bot.start("route");
    walk(20);
    expect(owned.size).toBe(9); // there is still room
    add("heart", 50);
    walk(100);
    expect([...owned.values()].map(({ key, quantity }) => `${quantity} ${key}`).sort()).toEqual(["1 mace", "1 relic", "3 key", "30 potion", "5000 wand"]);
    expect(new Set(all)).toEqual(new Set([true]));
    expect(at.slot).not.toBe(0); // back in its cave
    expect(bot.running).toBe(true);
    expect(told).toEqual([true]);
    const people = guide.people;
    guide.people = []; // nobody left to sell to: then it is sold on the spot, and it goes on
    add("heart", 50);
    for (let i = 0; i < 5; i++) add("heart", 50);
    walk(20);
    expect(told).toEqual([true, false]);
    expect(bot.running).toBe(true);
    guide.people = people;
    vi.advanceTimersByTime(6 * 60_000);
    walk(100);
    expect(told.at(-1)).toBe(true); // it tries again later
    expect(client.count("heart")).toBe(0);
    bot.change({ town: false }); // on the spot from now on: the server does it, and leaves what it needs
    for (let i = 0; i < 6; i++) add("heart", 50);
    walk(100);
    expect([told.at(-1), kept.at(-1)]).toEqual([false, [["potion", 30], ["key", 1_000_000]]]); // prettier-ignore
    expect(client.count("heart")).toBe(300);
    expect(at.slot).not.toBe(0);
    client.autosell.full = false; // not wanted, so it has to walk after all
    walk(100);
    expect(told.at(-1)).toBe(true);
    expect(client.count("heart")).toBe(0);
    bot.stop();
    bot.tick();
    expect([told.at(-1), kept.at(-1)]).toEqual([false, []]);
    [guide.people, guide.quests] = [[], []];
  });
  it("comes back into its dungeon without another key, for a few minutes", async () => {
    const bag = ["key"];
    const { bot, client, at, walk } = player(5, bag);
    bot.settings.cave = "all m4";
    await bot.start("route");
    while (at.slot !== 4) walk(1);
    bag.length = 0; // the door took it
    client.vitals[0] = 10;
    walk(3);
    expect(at.slot).toBe(0);
    client.vitals[0] = 100;
    walk(3);
    expect(at.slot).toBe(4);
    client.vitals[0] = 10;
    walk(3);
    vi.advanceTimersByTime(6 * 60_000);
    client.vitals[0] = 100;
    walk(3);
    walk(400);
    expect(at.slot).toBe(0);
    expect([bot.running, bot.doing]).toEqual([false, "You need this to go there: key."]);
  });
  it("fights the boss there, but not one that it comes across on the way", async () => {
    const { bot, client, walk } = player(5);
    bot.settings.cave = "all m1";
    await bot.start("route");
    const king = monster("king", 0, { boss: true, level: 40 });
    client.others.set(0, king);
    Object.assign(king.info, { x: 6, y: 5 });
    vi.advanceTimersByTime(100);
    bot.tick();
    expect(bot.doing).toBe("Running from king, far too strong for you");
    client.others.clear();
    client.vitals[5] = true as never; // in town
    vi.advanceTimersByTime(60_000);
    bot.tick();
    client.vitals[5] = false as never;
    const fought: number[] = [];
    walk(60, () => {
      const { x, y, slot } = client.here();
      Object.assign(king.info, { x: x + 1, y });
      client.others.set(0, king);
      if (bot.doing === "Fighting king") (fought.push(slot), client.others.clear());
    });
    expect(new Set(fought)).toEqual(new Set([1, 2, 3]));
    bot.stop();
    expect(bot.running).toBe(false);
  });
});

describe("a cavebot where the tide turns", () => {
  beforeEach(() => void vi.useFakeTimers({ toFake: ["performance", "setTimeout", "Date"] }));
  afterEach(() => void vi.useRealTimers());

  /** A town (0) with a door to a cave at low water (1), the same at high water (2), and a boss (3) that is reached from both. */
  const tidal: Guide = {
    ...guide,
    maps: ["OVERWORLD", "CAVE", "CAVE", "CAVE"].map((kind, slot) => ({ slot, key: `m${slot}`, name: `Map ${slot}`, kind: kind as "CAVE", level: 1 })),
    links: [
      link(0, 20, { slot: 1, x: 1, y: 2 }), link(1, 0, { slot: 0, x: 20, y: 2 }), link(2, 0, { slot: 0, x: 20, y: 2 }),
      link(1, 38, { slot: 3, x: 1, y: 2 }), link(2, 38, { slot: 3, x: 1, y: 2 }), link(3, 0, { slot: 1, x: 36, y: 2 }),
      link(1, 1, { slot: 2, x: 1, y: 2 }, { y: 2, tide: 120 }), link(2, 1, { slot: 1, x: 1, y: 2 }, { y: 2, tide: 120 }),
    ],
    spawns: [spawn(1, 10, "rat"), spawn(1, 30, "rat"), spawn(2, 10, "bat"), spawn(2, 30, "bat"), spawn(3, 20, "king")],
  }; // prettier-ignore
  /** Runs it while the water turns every so many steps, and tells which waypoints it wanted. */
  async function run(cave: string, steps: number, every: number, waypoints: Spot[] = []) {
    const made = player(8, [], tidal);
    const { bot, client, at } = made;
    bot.settings.cave = cave;
    bot.settings.waypoints = waypoints.map((spot) => ({ ...spot, stay: 0 }));
    let high = false;
    const wanted: Spot[] = [];
    const said = new Set<string>();
    await bot.start("route");
    for (let i = 0; i < steps && bot.running; i++) {
      if (i && i % every === 0) high = !high;
      const settle = () => void (at.slot === (high ? 1 : 2) && (at.slot = high ? 2 : 1));
      settle();
      vi.advanceTimersByTime(100);
      bot.tick();
      said.add(bot.doing);
      const { pass } = bot as unknown as { pass: () => boolean };
      const { goal } = bot;
      if (goal && goal.slot === client.atlas.otherSide(at.slot)) wanted.push({ slot: -1, x: 0, y: 0 }); // it would have to wait
      else if (goal && client.atlas.way({ ...at }, goal, 0, pass)) Object.assign(at, { slot: goal.slot, x: goal.x, y: goal.y });
      settle();
      if (goal) wanted.push({ ...goal });
    }
    return { ...made, wanted, said };
  }

  it("is one place with both sides and what is behind them", async () => {
    const { client } = player(5, [], tidal);
    expect(places(client.atlas).map(({ name, floors }) => [name, [...floors].sort()])).toEqual([["Map 1", [1, 2, 3]]]);
    expect(caves(client.atlas).map(({ name, floors, monsters }) => [name, floors, monsters])).toEqual([["Map 1", [1, 2], ["rat", "bat"]]]);
  });
  it("goes on with the waypoints of the side that is open, and gets everywhere", async () => {
    const { bot, wanted } = await run("all m1", 400, 7);
    expect(bot.running).toBe(true);
    expect(wanted.some(({ slot }) => slot === -1)).toBe(false);
    for (const { slot, x } of tidal.spawns) expect(wanted.some((spot) => spot.slot === slot && Math.abs(spot.x - x) <= 3), `${slot},${x}`).toBe(true);
  });
  it("finds the cave by itself, and hunts there without waypoints too", async () => {
    const { bot, wanted } = await run("auto", 200, 9);
    expect(bot.running).toBe(true);
    expect(new Set(wanted.map(({ slot }) => slot))).toEqual(new Set([1, 2]));
  });
  it("does not go out and in again to get to the other side", () => {
    const { atlas } = player(5, [], tidal).client;
    expect(atlas.way({ slot: 2, x: 2, y: 2 }, { slot: 1, x: 2, y: 2 })?.link?.tide).toBe(120);
    expect(atlas.way({ slot: 2, x: 37, y: 2 }, { slot: 2, x: 3, y: 2 })?.link).toBeNull();
    expect(atlas.way({ slot: 0, x: 19, y: 2 }, { slot: 2, x: 10, y: 10 })?.link?.to.slot).toBe(1);
    expect(atlas.way({ slot: 3, x: 1, y: 2 }, { slot: 2, x: 10, y: 10 })?.link?.to.slot).toBe(1);
  });
  it("waits if all of its own waypoints are under water", async () => {
    const { bot, said } = await run("own", 60, 20, [{ slot: 1, x: 10, y: 10 }, { slot: 1, x: 30, y: 10 }]); // prettier-ignore
    expect(bot.running).toBe(true);
    expect(said).toContain("Waiting for the tide");
  });
});

describe("quests with bosses that are away", () => {
  beforeEach(() => void vi.useFakeTimers({ toFake: ["performance", "setTimeout", "Date"] }));
  afterEach(() => void vi.useRealTimers());
  const goal = (target: string) => [[{ kind: "KILL", target, npc: "", amount: 3 }]];
  const quest = (key: string, target: string) => ({ key, name: key, level: 1, giver: "ann", receiver: "ann", requires: "", repeat: "NEVER", stages: goal(target) }) as never;
  const chief = { slot: 0, x: 35, y: 10, monster: "chief", radius: 1, amount: 1, seconds: 900 };
  const known: Guide = {
    ...guide,
    quests: [quest("chief", "chief"), quest("rats", "rat"), quest("king", "king")],
    spawns: [...guide.spawns, chief],
    monsters: { ...guide.monsters, chief: { name: "chief", level: 20, xp: 9, boss: true, loot: [] } },
  };
  const active = { name: "", state: "ACTIVE", repeat: "NEVER", text: "", stage: 0, goals: [["", 0, 3]], again: 0 };
  const start = async (...keys: string[]) => {
    const it = player(60, [], known);
    it.client.quests = new Map(keys.map((key) => [key, active]));
    Object.assign(it.bot.settings, { bosses: true });
    await it.bot.start("quests");
    return it;
  };
  const rows = (...away: [name: string, map: string, x: number, minutes: number, dungeon: number][]) => ({
    ordeals: [],
    bosses: away.map(([name, map, x, minutes, dungeon]) => [name, 20, map, x, 10, Date.now() / 1000 + minutes * 60, 0, dungeon]),
  });

  it("goes to another quest, and back when the boss is there again", async () => {
    const { bot, client, at, walk, tell } = await start("chief", "rats");
    client.quests = new Map([["chief", active]]);
    walk(2);
    expect(bot.doing).toBe("Hunting chief: 3 to go");
    client.quests = new Map([["chief", active], ["rats", active]]);
    client.board = rows(["chief", "Map 0", 35, 2, 0]);
    tell("board");
    walk(60);
    expect(at.slot).toBe(1);
    expect(bot.doing).toBe("Hunting rat: 3 to go");
    client.quests = new Map([["chief", active]]); // the rats are done
    tell("quests");
    walk(20);
    expect(bot.doing).toMatch(/^Hunting until chief is back, in 1 min/);
    const did = new Set<string>();
    walk(1300, () => void did.add(bot.doing));
    expect(did).toContain("Hunting chief: 3 to go");
    expect(bot.doing).toMatch(/^Hunting until chief is back, in 9 min/); // it was not to be found
    client.board = rows();
    tell("board"); // now it has appeared
    walk(2);
    expect(bot.doing).toBe("Hunting chief: 3 to go");
    expect([bot.running, at.slot]).toEqual([true, 0]);
  });
  it("does what was chosen, bosses too, and stops when it is done", async () => {
    const { bot, client, walk, tell } = await start("chief", "rats");
    client.quests = new Map([["chief", active], ["rats", active]]);
    bot.change({ bosses: false, quests: ["chief"] });
    walk(2);
    expect(bot.doing).toBe("Hunting chief: 3 to go");
    bot.change({ quests: ["rats"] });
    walk(5);
    expect(bot.doing).toBe("Hunting rat: 3 to go");
    client.quests = new Map([["chief", active], ["rats", { ...active, state: "DONE", repeat: "DAILY", again: Date.now() / 1000 + 9999 }]]);
    tell("quests");
    walk(5);
    expect(bot.running).toBe(false);
  });
  it("leaves out a dungeon that it has cleared", async () => {
    const { bot, client, at, walk, tell } = await start("king", "rats");
    client.quests = new Map([["king", active]]);
    tell("quests");
    expect(walk(3)).toContain(3);
    Object.assign(at, { slot: 0, x: 5, y: 5 });
    client.quests = new Map([["king", active], ["rats", active]]);
    client.board = rows(["king", "Map 3", 20, 600, 1]);
    tell("board");
    expect(walk(80)).not.toContain(3);
    expect(bot.doing).toBe("Hunting rat: 3 to go");
    client.board = rows(["king", "Map 3", 20, 600, 0]); // somebody else has killed theirs
    client.quests = new Map([["king", active]]);
    tell("board");
    expect(walk(80)).toContain(3);
  });
  it("believes a door that does not open", async () => {
    const { bot, client, walk, say, tell } = await start("king");
    walk(10);
    const door = guide.links.find(({ to }) => to.slot === 3)!;
    Object.assign(bot, { entering: door });
    client.here = () => ({ slot: 2, x: 38, y: 0 });
    say("The way is sealed.");
    client.quests = new Map([["king", active], ["rats", active]]);
    tell("quests");
    bot.tick();
    expect((bot as unknown as { task: { monsters: string[] } }).task.monsters).toEqual(["rat"]);
    expect(bot.running).toBe(true);
  });
  it("beats those first that keep the door to the last boss closed", async () => {
    const { bot, client, walk, tell } = await start("king");
    client.quests = new Map([["king", active]]);
    const ordeal = (beaten: boolean) => ({ ...rows(), ordeals: [{ final: "king", bosses: [["chief", beaten]] }] });
    client.board = ordeal(false);
    tell("board");
    walk(2);
    expect(bot.doing).toBe("Opening the way to king: 1 to beat");
    client.board = { ...rows(["chief", "Map 0", 35, 5, 0]), ordeals: ordeal(false).ordeals };
    client.quests = new Map([["king", active], ["rats", active]]);
    tell("board");
    walk(20);
    expect(bot.doing).toBe("Hunting rat: 3 to go"); // the one before the door is away too
    client.quests = new Map([["king", active]]);
    client.board = ordeal(true);
    tell("board");
    walk(2);
    expect(bot.doing).toBe("Hunting king: 3 to go");
  });
  /** A bag of 20 with that many gems, which it keeps, and claws to sell. */
  const laden = async (gems: number, claws: number, more = {}) => {
    const people = [{ key: "ann", name: "Ann", slot: 0, x: 6, y: 6, buys: true, bank: false, sells: [["potion", 10]] }] as Guide["people"];
    const it = player(60, [], { ...known, people });
    const owned = new Map<number, Record<string, unknown>>();
    let next = 0;
    const add = (key: string, quantity = 1) => void owned.set(++next, { id: next, key, quantity, place: 0, slot: next, test: false, tier: 0, enchants: [], craft: null });
    for (let i = 0; i < gems; i++) add("ruby");
    for (let i = 0; i < claws; i++) add("claw");
    const kinds = { ruby: { kind: "GOODS", value: 200, gem: {} }, claw: { kind: "GOODS", value: 5 }, potion: { kind: "POTION", value: 5, use: { effect: "HEAL", power: 50, cooldown_ms: 1000 } } };
    const visits: string[] = [];
    Object.assign(it.client, {
      gold: 100_000, owned, quests: new Map([["rats", active], ...["chief", "king"].map((key) => [key, { ...active, state: "DONE" }] as const)]), others: new Map([[50, { info: { id: 50, name: "Ann", npc: true, x: 6, y: 6 } }]]),
      kinds: new Map(Object.entries(kinds).map(([key, kind]) => [key, { key, name: key, level_required: 1, vocations: [], ...kind }])),
      at: (place: number) => new Map([...owned.values()].filter((item) => item.place === place).map((item) => [item.slot, item])),
      slots: () => Array(20).fill(0), count: (key: string) => [...owned.values()].filter((item) => item.key === key).reduce((sum, item) => sum + (item.quantity as number), 0),
      sellMany: (_: unknown, ids: number[]) => (visits.push("sell"), ids.forEach((id) => owned.delete(id))), sell: () => undefined, buy: (_: unknown, key: string, amount: number) => (visits.push("buy"), add(key, amount)),
      ...more,
    }); // prettier-ignore
    Object.assign(it.bot.settings, { bosses: true, trips: true, packs: false, stock: 0, everything: false });
    return { ...it, add, visits };
  };
  it("does not go to town again and again to sell one thing", async () => {
    const { bot, client, add, visits, walk } = await laden(19, 1);
    await bot.start("quests");
    walk(300, () => client.count("claw") || add("claw"));
    expect(visits).toEqual([]);
    expect(bot.doing).toBe("Hunting rat: 3 to go. Your backpacks are full");
    expect(client.count("ruby")).toBe(19); // it keeps them
  });
  it("sells everything while it does quests, but for what they want and what the server keeps", async () => {
    const wants = { ...(quest("rats", "rat") as object), stages: [[{ kind: "KILL", target: "rat", npc: "", amount: 3 }, { kind: "DELIVER", target: "claw", npc: "ann", amount: 1 }]] } as never;
    const quests = known.quests;
    known.quests = [wants];
    const { bot, client, at, add, visits, walk } = await laden(14, 1);
    known.quests = quests;
    const better = [...(client.owned as Map<number, unknown>).keys()][0];
    const told: unknown[] = [];
    Object.assign(client, {
      sellMany: (_: unknown, ids: number[], all: boolean) => (visits.push(`sell ${all}`), ids.forEach((id) => id !== better && (client.owned as Map<number, unknown>).delete(id))),
      makeTrips: (on: boolean, keeps: unknown) => told.push([on, keeps]),
    });
    Object.assign(bot.settings, { everything: true, town: true });
    await bot.start("quests");
    walk(5);
    for (let i = 0; i < 5; i++) add("ruby");
    walk(150);
    expect([client.count("ruby"), client.count("claw"), at.slot]).toEqual([1, 1, 1]);
    expect(visits.length).toBeLessThanOrEqual(3); // it does not go on asking
    expect(new Set(visits)).toEqual(new Set(["sell true"]));
    bot.change({ town: false });
    walk(3);
    expect(told.at(-1)).toEqual([false, [["claw", 1], ["key", 1_000_000]]]); // sold on the spot, by the server
  });
  it("goes to town when that makes room", async () => {
    const { bot, client, at, visits, walk } = await laden(10, 10);
    await bot.start("quests");
    walk(100);
    expect(visits).toEqual(["sell"]);
    expect([client.count("claw"), client.count("ruby"), at.slot]).toEqual([0, 10, 1]);
  });
  it("does not go for potions again at once if it gets none, but does if they are used up", async () => {
    const none = await laden(19, 0, { buy: () => undefined });
    none.bot.settings.stock = 30;
    await none.bot.start("quests");
    let trips = 0;
    let before = 0;
    none.walk(1500, () => {
      if (none.at.slot === 0 && before !== 0) trips++;
      before = none.at.slot;
    });
    expect(trips).toBeLessThanOrEqual(1);
    const some = await laden(5, 0);
    some.bot.settings.stock = 30;
    await some.bot.start("quests");
    some.walk(300, () => {
      if (some.at.slot === 1) for (const [id, item] of some.client.owned as Map<number, { key: string }>) if (item.key === "potion") some.client.owned.delete(id);
    });
    expect(some.visits.filter((what) => what === "buy").length).toBeGreaterThan(1);
  });
  it("does not walk around an empty lair for ever", async () => {
    const { bot, at, walk } = await start("king", "rats");
    Object.assign(at, { slot: 3, x: 10, y: 10 });
    const slots = walk(200);
    expect(bot.running).toBe(true);
    expect(slots.at(-1)).toBe(1);
    expect(bot.doing).toBe("Hunting rat: 3 to go");
  });
});

describe("the Endless Stair", () => {
  /** A town (0) and a stair (1) with two rooms that take turns. */
  const world: Guide = {
    ...guide, maps: [guide.maps[0], { ...guide.maps[1], kind: "DUNGEON" }], spawns: [], stair: { slot: 1, rooms: [[8, 10, 3], [28, 10, 3]] },
    links: [
      link(0, 20, { slot: 1, x: 8, y: 14 }, { level: 8 }),
      link(1, 8, { slot: 1, x: 28, y: 14 }), link(1, 28, { slot: 1, x: 8, y: 14 }),
      { ...link(1, 5, { slot: 0, x: 20, y: 2 }), y: 15 }, { ...link(1, 25, { slot: 0, x: 20, y: 2 }), y: 15 },
    ],
  }; // prettier-ignore
  beforeEach(() => void vi.useFakeTimers({ toFake: ["performance", "setTimeout", "Date"] }));
  afterEach(() => void vi.useRealTimers());

  /** Plays the server: rooms with one monster each, which dies after a few looks at it, up to a room in which nothing does. */
  function climb(level: number, hardest: number, settings = {}) {
    const game = player(level, [], world);
    const { bot, client, at, say, tell } = game;
    Object.assign(bot.settings, settings);
    let [room, seen] = [0, 0];
    const rooms: number[] = [];
    const enter = () => {
      room++;
      seen = 0;
      rooms.push(room);
      const middle = room % 2 ? 8 : 28;
      Object.assign(at, { slot: 1, x: middle, y: 14 });
      client.others.set(1, monster("Rat", middle, { id: 1 }));
      say(`Room ${room}: 1 monsters of level ${6 + 2 * room}.`);
    };
    const leave = () => {
      room = 0;
      client.others.clear();
      Object.assign(at, { slot: 0, x: 20, y: 2 });
    };
    const play = (steps: number) => {
      for (let i = 0; i < steps && bot.running; i++) {
        vi.advanceTimersByTime(200);
        bot.tick();
        const { errand } = bot as unknown as { errand: { spot: Spot; why: string } | null };
        if (!bot.running || !errand) continue;
        if (client.others.size) {
          if (/^Leaving/.test(errand.why)) leave();
          else if (++seen > 3 && room < hardest) (client.others.clear(), say(`Room ${room} is clear! The way on is open.`));
          else if (seen > 9) (leave(), tell("died"));
        } else if (at.slot === 0 && errand.spot.slot === 1) enter();
        else if (at.slot === 1 && errand.spot.slot === 0) leave();
        else if (at.slot === 1 && errand.spot.y === 0) enter();
      }
    };
    return { ...game, rooms, play };
  }

  it("walks there, clears room after room, and begins again after a fall", async () => {
    const { bot, rooms, play } = climb(8, 4);
    await bot.start("stair");
    play(200);
    expect(rooms.slice(0, 9)).toEqual([1, 2, 3, 4, 1, 2, 3, 4, 1]);
    expect(bot.running).toBe(true); // although it does not go on after dying elsewhere
    expect([bot.topRoom, bot.deaths]).toEqual([3, 0]);
    expect(bot.falls).toBeGreaterThan(2);
  });
  it("leaves after the room you chose", async () => {
    const { bot, rooms, play } = climb(8, 99, { lastRoom: 2 });
    await bot.start("stair");
    play(80);
    expect(rooms.slice(0, 5)).toEqual([1, 2, 1, 2, 1]);
    expect(bot.falls).toBe(0);
  });
  it("stops when even the first room is too hard, and says what level it takes", async () => {
    const hard = climb(8, 1);
    await hard.bot.start("stair");
    hard.play(300);
    expect(hard.bot.doing).toBe("Stopped: you fell 3 times without clearing a room of the Endless Stair.");
    const low = climb(5, 9);
    await low.bot.start("stair");
    low.play(5);
    expect(low.bot.doing).toBe("You need level 8 for the Endless Stair.");
  });
  it("leaves a room in which nothing dies", async () => {
    const { bot, client, at, say, play } = climb(8, 0);
    await bot.start("stair");
    play(1);
    client.others.set(1, { ...monster("Rock", 8, { id: 1 }) });
    say("Room 7: 1 monsters of level 20.");
    for (let i = 0; i < 33; i++) (vi.advanceTimersByTime(10_000), bot.tick());
    expect(at.slot).toBe(1);
    expect(bot.doing).toBe("Leaving the Endless Stair, to begin again");
    expect(bot.goal).toEqual({ slot: 0, x: 20, y: 2 });
  });
});
