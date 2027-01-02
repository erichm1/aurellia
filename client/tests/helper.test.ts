import { beforeEach, describe, expect, it, vi } from "vitest";
import type { GameClient } from "../src/game/GameClient";
import { Helper } from "../src/game/helper";

const spell = (id: number, key: string, effect: string, target = "SELF", more = {}) => [key, { id, key, name: key, effect, target, mana_cost: 10, level_required: id, magic_required: 0, duration_ms: 10_000, group: effect, range_tiles: 5, size: 3, ...more }] as const;
const drink = (key: string, effect: string, power: number) => [key, { key, name: key, kind: "POTION", level_required: 1, vocations: [], use: { effect, power } }] as const;

function play(more: object = {}) {
  const done: string[] = [];
  const heard: Record<string, (value: unknown) => void> = {};
  const others = new Map<number, unknown>();
  const client = {
    vitals: [100, 100, 100, 100, 200, false], sheet: { level: 50, skills: Array.from({ length: 12 }, () => [99]) }, travelling: false, target: null as unknown, chase: false,
    spells: new Map<string, unknown>([spell(1, "mend", "HEAL"), spell(5, "cure", "HEAL"), spell(3, "bolt", "DAMAGE", "SINGLE"), spell(4, "storm", "DAMAGE", "AROUND"), spell(2, "dash", "HASTE"), spell(6, "bless", "HEAL", "FRIEND")]),
    kinds: new Map<string, unknown>([drink("small", "HEAL", 30), drink("big", "HEAL", 90), drink("blue", "MANA", 50)]),
    line: [], others, corpses: new Map(), party: null as unknown, pvp: { foes: new Set<number>() }, fair: () => true, atlas: { guide: { bots: true } },
    count: () => 5, mastered: () => true, cooldown: () => null as unknown, servants: () => [], at: () => new Map(), position: () => ({ x: 5, y: 5 }), sees: () => true,
    loadAtlas: async () => undefined, on: (event: string, act: (value: unknown) => void) => ((heard[event] = act), () => undefined),
    setTarget: (entity: unknown) => void (client.target = entity), castOn: ({ key }: { key: string }, x: number, y: number) => done.push(`${key}@${x},${y}`),
    useHotkey: ({ steps: [step] }: { steps: { spell?: string; item?: string }[] }) => done.push(step.spell ?? step.item!),
    ...more,
  }; // prettier-ignore
  let busy = false;
  const helper = new Helper(client as unknown as GameClient, () => busy);
  helper.change({ on: true });
  const see = (id: number, x: number, extra = {}) => {
    const entity = { info: { id, name: `m${id}`, monster: id < 0, level: 10, hp: 1000, x, y: 5, ...extra } };
    others.set(id, entity);
    return entity;
  };
  /** A second later the last answer has come. */
  const tick = () => {
    vi.advanceTimersByTime(1000);
    (helper as unknown as { attempt: unknown }).attempt = null;
    done.length = 0;
    helper.tick();
    return [...done];
  };
  return { helper, client, see, tick, heard, others, work: (on: boolean) => (busy = on) };
}

describe("the helper", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["performance", "setTimeout"] });
    vi.advanceTimersByTime(60_000);
    const stored = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (key: string) => stored.get(key) ?? null, setItem: (key: string, value: string) => void stored.set(key, value) });
  });

  it("heals by the percentages you set, and does nothing above them", () => {
    const { client, tick, helper } = play();
    expect(tick()).toEqual([]);
    client.vitals = [70, 100, 100, 100, 200, false];
    expect(tick()).toEqual(["cure"]); // the strongest
    helper.change({ heal: { on: true, key: "mend", below: 75 } });
    expect(tick()).toEqual(["mend"]);
    client.vitals = [40, 100, 100, 100, 200, false];
    expect(tick()).toEqual(["small"]); // the potion that wastes the least
    helper.change({ rescue: { on: true, key: "cure", below: 45 } });
    expect(tick()).toEqual(["cure"]);
    client.vitals = [100, 100, 30, 100, 200, false];
    expect(tick()).toEqual(["blue"]);
    helper.change({ healing: false });
    expect(tick()).toEqual([]);
  });

  it("waits while it is off or the cavebot works", () => {
    const { client, tick, helper, work } = play();
    client.vitals = [10, 100, 100, 100, 200, false];
    work(true);
    expect(tick()).toEqual([]);
    expect(helper.waiting).toBe(true);
    work(false);
    expect(tick().length).toBe(1);
    helper.change({ on: false });
    expect(tick()).toEqual([]);
  });

  it("chooses whom to attack, but keeps what you have chosen", () => {
    const { client, tick, see, helper, heard } = play();
    const far = see(-1, 9);
    const near = see(-2, 7, { level: 5 });
    tick();
    expect(client.target).toBe(near);
    helper.change({ targeting: false });
    expect(client.target).toBe(null); // what it has chosen goes with it
    helper.change({ targeting: true, order: "strong" });
    tick();
    expect(client.target).toBe(far);
    client.target = near;
    heard.picked(near);
    tick();
    expect(client.target).toBe(near);
    client.target = null;
    heard.picked(null);
    tick();
    expect(client.target).toBe(null); // you have just let go
    for (let i = 0; i < 4; i++) tick();
    expect(client.target).toBe(far);
  });

  it("goes for what the weapon reaches, and otherwise finishes what it has begun", () => {
    const { client, tick, see } = play();
    const first = see(-1, 8);
    tick();
    const second = see(-2, 7);
    tick();
    expect(client.target).toBe(first);
    second.info.x = 6;
    tick();
    expect(client.target).toBe(second);
  });

  it("leaves alone what it should", () => {
    const { helper, see, client } = play();
    see(-1, 6, { dummy: true });
    see(-2, 6, { name: "Rat" });
    see(-3, 6, { boss: true });
    see(-4, 13);
    see(-5, 8, { hp: 500 });
    see(7, 9);
    helper.change({ avoid: ["Rat"], bosses: false });
    expect(helper.choices()).toEqual([]); // the last one somebody else is fighting
    client.pvp.foes.add(7);
    expect(helper.choices().map(({ info }) => info.id)).toEqual([7]); // has attacked you
    helper.change({ rivals: false });
    expect(helper.choices()).toEqual([]);
  });

  it("casts your spells in your order, and keeps mana back", () => {
    const { client, tick, see, helper } = play();
    see(-1, 6);
    expect(tick()).toEqual(["bolt"]); // one is not enough for a storm
    see(-2, 4);
    expect(tick()).toEqual(["storm"]);
    const order = helper.shots().map(({ shot }) => shot);
    helper.change({ shots: [order[1], order[0]] });
    expect(tick()).toEqual(["bolt"]);
    helper.change({ shots: [{ ...order[1], on: false }, { ...order[0], many: 3 }] });
    expect(tick()).toEqual([]);
    helper.change({ shots: [], spare: 50 });
    client.vitals = [100, 100, 55, 100, 200, false];
    expect(tick()).toEqual([]);
    client.vitals = [100, 100, 65, 100, 200, true];
    expect(tick()).toEqual([]); // in a safe zone
  });

  it("keeps haste going and heals the group", () => {
    const { client, tick, see, helper } = play();
    helper.change({ haste: "dash" });
    expect(tick()).toEqual(["dash"]);
    helper.change({ haste: "", friend: { on: true, key: "", below: 60 } });
    see(8, 7, { hp: 300 });
    expect(tick()).toEqual([]);
    client.party = { members: [[1, "You", 50, 1000], [8, "Ann", 50, 300]] };
    expect(tick()).toEqual(["bless@7,5"]);
  });

  it("remembers what you set, for each character", () => {
    const { helper, client } = play();
    helper.load(4);
    helper.change({ on: true, order: "weak" });
    const again = new Helper(client as unknown as GameClient, () => false);
    again.load(4);
    expect([again.settings.on, again.settings.order]).toEqual([true, "weak"]);
    again.load(5);
    expect([again.settings.on, again.settings.order]).toEqual([false, "near"]);
  });
});
