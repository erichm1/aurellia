import { describe, expect, it } from "vitest";
import monsterFile from "../../content/monsters.json";
import tides from "../../content/tides.json";
import tileset from "../../content/tileset.json";
import world from "../../content/world.json";
import { apart, Atlas, findPath } from "../src/game/atlas";
import { bestCave, caves, circuit, dares, places, route, safeFrom, suits, widen } from "../src/game/caves";
import { CollisionMap } from "../src/game/movement";
import { blockedTiles, type Tileset, type WorldMap } from "../src/game/worldmap";
import type { Guide, GuideLink, Spot } from "../src/net/api";

/** The world as it is delivered, the way the server describes it. */
const mapFiles = import.meta.glob<WorldMap>("../../content/maps/*.json", { eager: true, import: "default" });
const files: Record<string, WorldMap> = Object.fromEntries(world.maps.map(({ key, file }) => [key, mapFiles[`../../content/${file}`]]));
const slots = new Map(world.maps.map(({ key }, slot) => [key, slot]));
const each = <T>(what: string, make: (row: any, slot: number) => T): T[] => world.maps.flatMap((map: any, slot) => (map[what] ?? []).map((row: any) => make(row, slot)));
/** The tide carries you from one map to the other. */
const turning: GuideLink[] = tides.flatMap(({ low, high, seconds }) => {
  const door = world.maps.filter(({ key }) => key !== low && key !== high).flatMap(({ links }: any) => links ?? []).find((link: any) => link.to_map === low);
  return [[low, high], [high, low]].map(([from, to]) => ({ slot: slots.get(from)!, x: door.to_x, y: door.to_y, to: { slot: slots.get(to)!, x: door.to_x, y: door.to_y }, use: false, level: 1, item: "", quest: "", tide: seconds }));
}); // prettier-ignore
const guide: Guide = {
  bots: true, people: [], chests: [], places: [], quests: [],
  maps: world.maps.map(({ key, name, kind }, slot) => ({ slot, key, name, kind: kind as "CAVE", level: 1 })),
  links: each("links", (l, slot) => ({ slot, x: l.x, y: l.y, to: { slot: slots.get(l.to_map)!, x: l.to_x, y: l.to_y }, use: ["LADDER", "ROPE"].includes(l.kind), level: l.level ?? 1, item: l.item ?? "", quest: "" })).concat(turning as any),
  towns: each("towns", ({ name, x, y }, slot) => ({ slot, x, y, name })),
  spawns: each("spawns", (s, slot) => ({ slot, x: s.x, y: s.y, monster: s.monster, radius: s.radius, amount: s.amount, seconds: s.respawn_seconds })),
  monsters: Object.fromEntries((monsterFile as any[]).map((m) => [m.key, { name: m.name, level: m.level, xp: m.xp_reward, boss: !!m.is_boss, loot: [] }])),
}; // prettier-ignore
const atlas = new Atlas(guide, new Map(world.maps.map(({ key }, slot) => [slot, new CollisionMap(files[key].width, files[key].height, blockedTiles(files[key], tileset as unknown as Tileset))])));
const town = guide.towns[0];
const pass = ({ item }: GuideLink) => !item;
const best = (level: number) => bestCave(atlas, town, level, pass)!;

/** Every tile that somebody passes who walks from waypoint to waypoint, as the bot does. */
function walk(round: Spot[]): [number, number][] {
  const map = atlas.maps.get(round[0].slot)!;
  return round.flatMap((stop, i) => {
    const next = round[(i + 1) % round.length];
    let at: [number, number] = [stop.x, stop.y];
    const path = findPath(map, at, [next.x, next.y], 0, (x, y) => !atlas.isDoor(stop.slot, x, y));
    expect(path, `from waypoint ${i + 1}`).not.toBeNull();
    return path!.map((direction) => (at = map.step(...at, direction)!));
  });
}

describe("the cave for a level", () => {
  it("is out in the open for beginners, and then goes deeper and deeper", () => {
    expect(best(1).cave.monsters).toEqual(["Meadow Larva"]);
    expect(best(8).cave.underground).toBe(false);
    expect(best(9).cave.name).toBe("The Tanglewood");
    expect(best(10).cave).toMatchObject({ name: "Old Mine", monsters: ["Mine Bat", "Cave Beetle"] });
    expect(best(15).cave).toMatchObject({ name: "Old Mine, lower floor", monsters: ["Tunnel Lizard"] });
    expect(best(21).cave).toMatchObject({ name: "Old Mine, lower floor", monsters: ["Cave Troll"] });
    expect(best(30).cave.name).toBe("The Troll Warrens");
    expect(best(120).cave.name).toBe("World's End");
    expect(best(145).cave.name).toBe("World's End: The Buried Host");
    expect(best(300).cave.name).toBe("World's End: The Last Dark");
  }, 30_000);
  it("fits every level, as long as there is one", () => {
    const all = caves(atlas);
    const hardest = Math.max(...all.map(({ to }) => to));
    // What fits only changes where the range of a cave begins or has ended.
    const levels = new Set(all.flatMap(({ from, to }) => [from, to, Math.min(to + 1, hardest)]));
    for (const level of levels) expect(suits(best(level).cave, level), `level ${level}`).toBe(true);
  }, 120_000);
  it("is never a dungeon and has no boss", () => {
    const all = caves(atlas);
    expect(all.some(({ name }) => name === "The Sunken Crypt")).toBe(false);
    expect(all.flatMap(({ spawns }) => spawns).some(({ monster }) => guide.monsters[monster].boss)).toBe(false);
    expect(new Set(all.map(({ key }) => key)).size).toBe(all.length);
  }, 30_000);
  it("can be another one if that is too dangerous", () => {
    const { cave } = best(15);
    expect(bestCave(atlas, town, 15, pass, ({ key }) => key === cave.key)!.cave.key).not.toBe(cave.key);
  });
  it("is none without a way there and back", () => {
    const deep = caves(atlas).find(({ monsters }) => monsters[0] === "Cave Troll")!;
    expect(route(atlas, town, deep, 30, (link) => pass(link) && link.to.slot !== deep.slot)).toEqual([]);
    expect(route(atlas, town, deep, 30, (link) => pass(link) && link.slot !== deep.slot)).toEqual([]);
  });
});

describe("whole places", () => {
  const all = places(atlas);
  const everywhere = () => true;

  it("have every respawn of the world exactly once, with all bosses and dungeons", () => {
    const placed = all.flatMap(({ spawns }) => spawns);
    expect(placed.length).toBe(guide.spawns.length);
    expect(new Set(placed).size).toBe(guide.spawns.length);
    expect(new Set(all.map(({ key }) => key)).size).toBe(all.length);
  });
  it("begin at the floor that you come to first", () => {
    const names = (name: string) => all.find((place) => place.name === name)!.floors.map((slot) => guide.maps[slot].name);
    expect(names("Old Mine")).toEqual(["Old Mine", "Old Mine, lower floor"]);
    expect(names("The Soulfields").length).toBe(7);
    expect(names("The Soulfields").at(-1)).toBe("The Undivided Hall");
    expect(names("The Sunken Crypt")).toEqual(["The Sunken Crypt"]);
  });
  it("end where the stairs take a level: what is below is a place of its own", () => {
    const deep = all.filter(({ name }) => name.startsWith("World's End"));
    expect(deep.map(({ floors }) => floors.length)).toEqual([1, 1, 1, 1, 1, 1]);
    expect(deep.every(({ from }, i) => !i || from > deep[i - 1].from)).toBe(true);
  });
  it.each(all.map((place) => [place.name, place] as const))("are walked on all floors, past everything: %s", (_, place) => {
    const round = route(atlas, town, place, 1, everywhere);
    expect(new Set(round.map(({ slot }) => slot))).toEqual(new Set(place.floors));
    // One floor after the other, and never back to one that is done.
    expect(round.filter(({ slot }, i) => i && round[i - 1].slot !== slot).length).toBe(place.floors.length - 1);
    for (const spawn of place.spawns) {
      const near = round.some((stop) => stop.slot === spawn.slot && apart(stop.x, stop.y, spawn.x, spawn.y) <= 5);
      expect(near, `${spawn.monster} at ${spawn.slot},${spawn.x},${spawn.y}`).toBe(true);
    }
    round.forEach((stop, i) => expect(atlas.way(stop, round[(i + 1) % round.length], 0, everywhere)?.steps ?? Infinity).toBeLessThan(400));
  });
  it("leave out the floors that are closed", () => {
    const vaults = all.find(({ name }) => name === "The Seven Vaults")!;
    const round = route(atlas, town, vaults, 1, ({ to }) => guide.maps[to.slot].kind !== ("DUNGEON" as never));
    expect(new Set(round.map(({ slot }) => slot))).toEqual(new Set([vaults.slot]));
  });
  it("lend a cave their other floors, with what somebody can take on", () => {
    const { cave } = best(21);
    const wide = widen(atlas, cave, 21);
    expect(wide).toMatchObject({ key: cave.key, name: cave.name });
    expect(new Set(route(atlas, town, wide, 21, pass).map(({ slot }) => guide.maps[slot].name))).toEqual(new Set(["Old Mine", "Old Mine, lower floor"]));
    expect(wide.spawns.some(({ monster }) => monster === "ulgrath")).toBe(false);
    expect(widen(atlas, cave, 80).spawns.some(({ monster }) => monster === "ulgrath")).toBe(true);
    const weak = widen(atlas, best(10).cave, 10);
    expect(weak.spawns.every((spawn) => best(10).cave.spawns.includes(spawn) || dares(atlas, 10)(spawn))).toBe(true);
    expect(weak.spawns.some(({ monster }) => monster === "cave_troll")).toBe(false);
  });
});

describe("the waypoints of a cave", () => {
  it.each(caves(atlas).map((cave) => [`${cave.name}, ${cave.monsters.join(", ")}`, cave] as const))("make a round: %s", (_, cave) => {
    const round = route(atlas, town, cave, cave.from, pass);
    expect(round.length).toBeGreaterThan(0);
    expect(cave.floors.length).toBe(atlas.otherSide(cave.slot) === null ? 1 : 2); // low and high water, each with a round of its own
    for (const floor of cave.floors) {
      const map = atlas.maps.get(floor)!;
      const part = round.filter(({ slot }) => slot === floor);
      expect(part.every(({ slot, x, y }) => map.walkable(x, y) && !atlas.isDoor(slot, x, y))).toBe(true);
      const safe = safeFrom(atlas, floor, cave.from);
      const tiles = walk(part);
      expect(tiles.filter(([x, y]) => !safe(x, y))).toEqual([]);
      expect(tiles.length).toBeGreaterThan(4);
      // It gets to every place that is not next to something far too strong.
      for (const spawn of cave.spawns) if (spawn.slot === floor && safe(spawn.x, spawn.y)) expect(tiles.some(([x, y]) => apart(x, y, spawn.x, spawn.y) <= 6), `${spawn.x},${spawn.y}`).toBe(true);
      // From one waypoint to the next it is never far, and straight ahead, so there is no other way to take.
      part.forEach((stop, i) => {
        const next = part[(i + 1) % part.length];
        const steps = walk([stop, next]).length / 2;
        expect(steps).toBeLessThanOrEqual(16);
        expect(steps - apart(stop.x, stop.y, next.x, next.y)).toBeLessThanOrEqual(1); // around the corner of a pillar
      });
    }
    expect(round.every(({ slot }) => cave.floors.includes(slot))).toBe(true);
  });

  it("go out of a dead end the way they went in, over the same waypoints", () => {
    const place = places(atlas).find(({ name }) => name === "The Catacombs of Rathmoor")!;
    const round = route(atlas, town, place, 1, () => true);
    expect(round.length).toBeLessThan(120);
    // The cell on the left of the entrance, and the room of the sisters, whose door is at the back.
    for (const [x, y] of [[52, 95], [20, 40]]) {
      const at = round.findIndex((stop) => stop.x === x && stop.y === y);
      expect(at, `${x},${y}`).toBeGreaterThan(-1);
      expect(round.at(at - 1)).toEqual(round[(at + 1) % round.length]);
    }
  });

  it("take the shortest round, along the corridors and not as the crow flies", () => {
    // Two corridors side by side that meet only at the left end.
    const rows = ["....................", ".###################", "...................."];
    const map = new CollisionMap(20, 3, rows.flatMap((row) => [...row].map((c) => c === "#")));
    const small = new Atlas({ ...guide, links: [], spawns: [], towns: [] }, new Map([[0, map]]));
    const stops = [18, 2, 10].flatMap((x) => [0, 2].map((y) => ({ slot: 0, x, y })));
    const round = circuit(small, { slot: 0, x: 0, y: 1 }, stops, () => true);
    const steps = round.reduce((sum, stop, i) => sum + findPath(map, [stop.x, stop.y], [round[(i + 1) % round.length].x, round[(i + 1) % round.length].y])!.length, 0);
    expect(stops.every(({ x, y }) => round.some((stop) => stop.x === x && stop.y === y))).toBe(true);
    expect(steps).toBe(2 * findPath(map, [18, 0], [18, 2])!.length); // there and back once
    expect(round[0].x).toBe(2);
  });
});
