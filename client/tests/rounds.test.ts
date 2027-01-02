import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import monsterFile from "../../content/monsters.json";
import tileset from "../../content/tileset.json";
import world from "../../content/world.json";
import { apart, Atlas } from "../src/game/atlas";
import { Bot } from "../src/game/bot";
import type { GameClient } from "../src/game/GameClient";
import { CollisionMap } from "../src/game/movement";
import { blockedTiles, inSight, type Tileset, type WorldMap } from "../src/game/worldmap";
import type { Guide, Spot } from "../src/net/api";

// The cavebot walks its rounds on the real maps, step by step, among monsters that stand where they live.
const tiles = tileset as unknown as Tileset;
const mapFiles = import.meta.glob<WorldMap>("../../content/maps/*.json", { eager: true, import: "default" });
const files = world.maps.map(({ file }) => mapFiles[`../../content/${file}`]);
const slotOf = (key: string) => world.maps.findIndex((map) => map.key === key);
const guide: Guide = {
  bots: true, people: [], chests: [], places: [], quests: [], links: [],
  maps: world.maps.map(({ key, name }, slot) => ({ slot, key, name, kind: "CAVE", level: 1 })), // nothing stays dead
  towns: [],
  spawns: world.maps.flatMap(({ spawns }: any, slot) => (spawns ?? []).map((s: any) => ({ slot, x: s.x, y: s.y, monster: s.monster, radius: s.radius, amount: s.amount, seconds: s.respawn_seconds }))),
  monsters: Object.fromEntries((monsterFile as any[]).map((m) => [m.key, { name: m.name, level: m.level, xp: m.xp_reward, boss: !!m.is_boss, loot: [] }])),
}; // prettier-ignore
const atlas = new Atlas(guide, new Map(files.map((map, slot) => [slot, new CollisionMap(map.width, map.height, blockedTiles(map, tiles))])));
const [WIDE, HIGH] = [13, 8]; // how far the screen shows others
const TICK = 100;

export function round(key: string, range: number, minutes: number, seed = 1) {
  const slot = slotOf(key);
  const map = files[slot];
  const ground = atlas.maps.get(slot)!;
  let dice = seed;
  const roll = (most: number) => (dice = (dice * 48271) % 2147483647) % most;
  const at: Spot = { slot, x: 0, y: 0 };
  const free = [...Array(map.width * map.height).keys()].map((i) => [i % map.width, Math.floor(i / map.width)]).filter(([x, y]) => ground.walkable(x, y));
  const door: any = (world.maps as any[]).flatMap(({ links }) => links ?? []).find((link) => link.to_map === key);
  [at.x, at.y] = door ? [door.to_x, door.to_y] : free[0];
  let id = 0;
  const alive = new Map<number, any>();
  const others = new Map<number, any>();
  const taken = (x: number, y: number) => [...alive.values()].some(({ info }) => info.x === x && info.y === y);
  const put = (spawn: Guide["spawns"][number]) => {
    const spots = free.filter(([x, y]) => apart(x, y, spawn.x, spawn.y) <= spawn.radius && !taken(x, y) && (x !== at.x || y !== at.y));
    if (!spots.length) return;
    const [x, y] = spots[roll(spots.length)];
    const { name, level } = guide.monsters[spawn.monster];
    alive.set(--id, { info: { id, name, x, y, level, hp: 1000, monster: true }, spawn });
  };
  for (const spawn of guide.spawns) if (spawn.slot === slot) for (let i = 0; i < spawn.amount; i++) put(spawn);
  const position = () => ({ x: at.x, y: at.y });
  const client = {
    atlas, travelling: false, sheet: { level: 9999, xp: 0, skills: Array.from({ length: 7 }, () => [10, 0]) }, vitals: [100, 100, 100, 100, 200, false],
    pvp: { secure: true, foes: new Set<number>() }, fair: () => false,
    gold: 0, bank: 0, owned: new Map(), others, fights: new Map(), piles: new Map(), spells: new Map(), quests: new Map(), workshop: null, target: null as any,
    kinds: new Map([["bow", { attack_range: range }]]), at: () => new Map(Array.from({ length: 12 }, (_, i) => [i, { key: "bow" }])),
    on: () => () => undefined, loadAtlas: async () => atlas, slots: () => Array(10).fill(0), count: () => 0, spare: () => 0,
    cooldown: () => null, mastered: () => true, setTarget: (foe: any) => (client.target = foe), isMarked: () => false, isLocked: () => false, makeTrips: () => undefined, autosell: { full: true, percent: 80 },
    sees: (x: number, y: number, from = position()) => inSight(map, tiles, from.x, from.y, x, y),
    ground, here: () => ({ ...at }), position, spotOf: (x: number, y: number) => ({ slot, x, y }), onPlane: ({ x, y }: Spot) => [x, y],
  }; // prettier-ignore
  const bot = new Bot(client as unknown as GameClient);
  Object.assign(bot.settings, { trips: false, floors: false, cave: `all ${key}` });
  const visited = new Set<number>();
  const report = { stops: 0, visited: 0, kills: 0, longest: 0, where: "" };
  return {
    async run() {
      await bot.start("route");
      let hits = 0, news = 0, stop = -1; // prettier-ignore
      const total = (minutes * 60_000) / TICK;
      for (let i = 0; i < total && bot.running; i++) {
        vi.advanceTimersByTime(TICK);
        others.clear();
        for (const [who, one] of alive) if (Math.abs(one.info.x - at.x) <= WIDE && Math.abs(one.info.y - at.y) <= HIGH) others.set(who, one);
        if (client.target && !others.has(client.target.info.id)) client.target = null;
        bot.tick();
        if (i % 2 === 0) {
          const direction = bot.steer(null);
          const next = direction === null ? null : ground.step(at.x, at.y, direction);
          if (next && !taken(...next)) [at.x, at.y] = next;
        }
        const foe = client.target;
        if (foe && apart(at.x, at.y, foe.info.x, foe.info.y) <= range && client.sees(foe.info.x, foe.info.y) && ++hits >= 6) {
          hits = 0;
          report.kills++;
          news = i;
          alive.delete(foe.info.id);
          others.delete(foe.info.id);
          client.target = null;
          setTimeout(() => put(foe.spawn), foe.spawn.seconds * 1000);
        }
        // Those that nobody fights walk about where they live.
        if (i % 20 === 0) for (const one of alive.values()) {
          const next = roll(3) ? null : ground.step(one.info.x, one.info.y, roll(8));
          if (next && !taken(...next) && apart(...next, one.spawn.x, one.spawn.y) <= one.spawn.radius && (next[0] !== at.x || next[1] !== at.y)) [one.info.x, one.info.y] = next;
        } // prettier-ignore
        if (bot.stopNumber !== stop) [stop, news] = [bot.stopNumber, i];
        visited.add(stop);
        if (i - news > report.longest) Object.assign(report, { longest: i - news, where: `${at.x},${at.y} ${bot.doing}` });
      }
      return Object.assign(report, { stops: bot.route.length, visited: visited.size, longest: (report.longest * TICK) / 1000 });
    },
  };
}

describe("a cavebot on its rounds", () => {
  beforeEach(() => void vi.useFakeTimers({ toFake: ["performance", "setTimeout", "Date"] }));
  afterEach(() => void vi.useRealTimers());
  it.each([["rathmoor", 9], ["rathmoor", 1], ["tidewrack_high", 5]] as [string, number][])("%s, with a range of %i", async (key, range) => {
    const report = await round(key, range, 14).run();
    expect(report.visited).toBe(report.stops);
    expect(report.longest).toBeLessThan(30);
  }, 120_000); // prettier-ignore
});
