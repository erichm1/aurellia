import { describe, expect, it } from "vitest";
import starter from "../../content/maps/starter.json";
import tilesetFile from "../../content/tileset.json";
import { blockedTiles, compact, findRoofs, groundTiles, objectFrame, resize, roofFrames, sameGround, type Tileset, type WorldMap } from "../src/game/worldmap";
import type { MapDocument } from "../src/net/api";
import { MapSession, between, rectangle, square } from "../src/studio/session";

const tileset = tilesetFile as unknown as Tileset;

/** g = grass, w = water, # = wall, D = door, . = grass without object. */
function build(rows: string[]): WorldMap {
  const wall = Object.keys(tileset.objects).find((key) => tileset.objects[key].set && tileset.objects[key].frames.length === 4)!;
  const { set } = tileset.objects[wall];
  const door = Object.keys(tileset.objects).find((key) => tileset.objects[key].set === set && tileset.objects[key].frames.length === 2)!;
  const cells = [...rows.join("")];
  return {
    width: rows[0].length,
    height: rows.length,
    palette: ["", "grass", "water", wall, door],
    ground: cells.map((c) => (c === "w" ? 2 : 1)),
    objects: cells.map((c) => (c === "#" ? 3 : c === "D" ? 4 : 0)),
  };
}

describe("roofs", () => {
  const [name, kind] = Object.entries(tileset.roofs)[0];
  /** Two houses of 5 by 5 tiles, side by side with a street between them. */
  const map: WorldMap = {
    width: 12, height: 6, palette: ["", "grass", name], ground: Array(72).fill(1), objects: Array(72).fill(0),
    roofs: Array.from({ length: 72 }, (_, i) => (Math.floor(i / 12) < 5 && i % 12 !== 5 && i % 12 < 11 ? 2 : 0)),
  }; // prettier-ignore
  it("are found one by one, so that only yours is lifted", () => {
    const found = findRoofs(map, tileset);
    expect(found.map(({ x1, y1, x2, y2, tiles }) => [x1, y1, x2, y2, tiles.length])).toEqual([[0, 0, 4, 4, 25], [6, 0, 10, 4, 25]]);
    expect(findRoofs({ ...map, roofs: undefined }, tileset)).toEqual([]);
  });
  it("lie one tile further up, with a slope on both sides of the ridge", () => {
    expect([roofFrames(map, tileset, 0, 2), roofFrames(map, tileset, 2, 0), roofFrames(map, tileset, 5, 2)]).toEqual([[], [], []]);
    const [north, south, ridge, northBeside, southBeside] = kind.frames;
    expect([1, 2, 3, 4].map((y) => roofFrames(map, tileset, 2, y)[0])).toEqual([north, northBeside, southBeside, south]);
    expect([north, ridge]).toContain(roofFrames(map, tileset, 2, 1)[0]);
  });
  it("stay when the map is saved or made larger", () => {
    expect(compact(map).roofs).toEqual(map.roofs);
    expect(findRoofs(resize(map, 20, 20, "grass"), tileset)).toHaveLength(2);
  });
});

const document = (map: WorldMap): MapDocument => ({ name: "Test", kind: "CAVE", dungeon: null, map, towns: [], zones: [], spawns: [], npcs: [], links: [], chests: [], veins: [] });

describe("drawing a map", () => {
  it("draws only the ground itself where all neighbours are the same", () => {
    expect(groundTiles(build(["...", "...", "..."]), tileset, 1, 1)).toHaveLength(1);
  });

  it("lets the higher terrain spill over the lower one, but not back", () => {
    const [low, high] = Object.entries(tileset.terrains)
      .filter(([, terrain]) => terrain.edges)
      .sort(([, a], [, b]) => a.order - b.order)
      .flatMap(([key], i, all) => (i === 0 || i === all.length - 1 ? [key] : []));
    const map: WorldMap = { width: 3, height: 3, palette: ["", low, high], ground: [2, 1, 1, 1, 1, 1, 1, 1, 1], objects: Array(9).fill(0) };
    const edges = tileset.terrains[high].edges!;
    expect(groundTiles(map, tileset, 1, 0).slice(1)).toEqual([edges[3]]); // it lies to the west
    expect(groundTiles(map, tileset, 0, 1).slice(1)).toEqual([edges[0]]); // to the north
    expect(groundTiles(map, tileset, 1, 1).slice(1)).toEqual([edges[4]]); // only diagonally: a corner
    expect(groundTiles(map, tileset, 0, 0)).toHaveLength(1);
  });

  it("joins walls, and turns a door the way its wall runs", () => {
    const map = build(["###", "#..", "D.#"]);
    const [vertical, horizontal, pole] = tileset.objects[map.palette[3]].frames;
    expect(objectFrame(map, tileset, 1, 0)).toBe(horizontal);
    expect(objectFrame(map, tileset, 0, 1)).toBe(vertical);
    expect(objectFrame(map, tileset, 2, 2)).toBe(pole);
    expect(objectFrame(map, tileset, 0, 2)).toBe(tileset.objects[map.palette[4]].frames[0]);
    expect(objectFrame(map, tileset, 1, 1)).toBeNull();
  });

  it("knows every name used in the starter map, and blocks water and walls", () => {
    const map: WorldMap = starter;
    for (const name of map.palette.slice(1)) expect(tileset.terrains[name] ?? tileset.objects[name] ?? tileset.roofs[name], name).toBeDefined();
    expect(blockedTiles(build(["w#."]), tileset)).toEqual([true, true, false]);
  });
});

describe("editing a map", () => {
  it("undoes and redoes a whole stroke at once", () => {
    const session = new MapSession(document(build(["...", "..."])), tileset);
    session.begin();
    session.paint("ground", "water", [[0, 0]]);
    session.paint("ground", "sand", [[1, 0], [9, 9]]);
    session.end();
    const names = () => session.map.ground.map((i) => session.map.palette[i]);
    expect(names().slice(0, 3)).toEqual(["water", "sand", "grass"]);
    expect(session.dirty).toBe(true);
    session.undo();
    expect(names()).toEqual(Array(6).fill("grass"));
    expect([session.dirty, session.canUndo, session.canRedo]).toEqual([false, false, true]);
    session.redo();
    expect(names()[1]).toBe("sand");
  });

  it("forgets a stroke that changed nothing", () => {
    const session = new MapSession(document(build([".."])), tileset);
    session.begin();
    session.paint("ground", "grass", [[0, 0]]);
    session.end();
    expect([session.dirty, session.canUndo]).toEqual([false, false]);
  });

  it("redraws the borders next to a painted tile", () => {
    const session = new MapSession(document(build(["...", "...", "..."])), tileset);
    session.groundAt(1, 1);
    session.begin();
    session.paint("ground", "water", [[0, 1]]);
    session.end();
    for (const [x, y] of [[1, 1], [0, 1], [1, 0]]) expect(session.groundAt(x, y)).toEqual(groundTiles(session.map, tileset, x, y));
  });

  it("fills connected ground only", () => {
    const map = build([".w.", ".w.", ".w."]);
    expect(sameGround(map, 0, 0).sort()).toEqual([0, 3, 6]);
    const session = new MapSession(document(map), tileset);
    session.fill("sand", 2, 1);
    expect(session.map.ground.map((i) => session.map.palette[i]).slice(0, 3)).toEqual(["grass", "water", "sand"]);
  });

  it("drops what no longer fits when a map shrinks", () => {
    const spawn = { monster: "a", radius: 0, amount: 1, respawn_seconds: 1 };
    const session = new MapSession(
      {
        ...document(build(["....", "....", "....", "...."])),
        spawns: [{ ...spawn, x: 0, y: 0 }, { ...spawn, x: 3, y: 0 }],
        zones: [{ key: "z", kind: "SAFE", x1: 0, y1: 0, x2: 3, y2: 3 }],
        npcs: [{ key: "n", name: "N", look: { sprite: "knight" }, x: 3, y: 3, direction: 4, greeting: "", bank: false, buys: false, sells: [] }],
      },
      tileset,
    );
    session.resize(2, 3, "grass");
    expect(session.map.ground).toHaveLength(6);
    expect(session.doc.spawns).toHaveLength(1);
    expect(session.doc.npcs).toHaveLength(0);
    expect(session.doc.zones[0]).toMatchObject({ x2: 1, y2: 2 });
    session.undo();
    expect(session.doc.spawns).toHaveLength(2);
  });

  it("moves and removes a way together with its picture, but no other object", () => {
    const session = new MapSession(document(build(["...", "..#"])), tileset);
    const way = { kind: "STAIRS" as const, x: 0, y: 0, to_map: "test", to_x: 1, to_y: 1 };
    const at = (x: number, y: number) => session.map.palette[session.map.objects[y * 3 + x]];
    const wall = at(2, 1);
    session.place({ links: [way] }, "stairs_down", null, [0, 0]);
    expect(at(0, 0)).toBe("stairs_down");
    session.place({ links: [{ ...way, x: 1 }] }, "", [0, 0], [1, 0]);
    expect([at(0, 0), at(1, 0)]).toEqual(["", "stairs_down"]);
    session.repaint({ links: [{ ...way, x: 1, kind: "HOLE" }] }, "hole", [1, 0]);
    expect(at(1, 0)).toBe("hole");
    session.place({ links: [] }, "", [1, 0], null);
    session.place({ links: [] }, "", [2, 1], null);
    expect([at(1, 0), at(2, 1)]).toEqual(["", wall]);
    session.undo();
    session.undo();
    expect([at(1, 0), session.doc.links[0].kind]).toEqual(["hole", "HOLE"]);
  });

  it("saves without names that are no longer used", () => {
    const map = { ...build(["w."]), palette: ["", "grass", "water", "sand", "mud"] };
    expect(compact(map)).toMatchObject({ palette: ["", "grass", "water"], ground: [2, 1], objects: [0, 0] });
  });

  it("covers brush, rectangle and fast strokes", () => {
    expect(square(5, 5, 3)).toHaveLength(9);
    expect(square(5, 5, 3)[0]).toEqual([4, 4]);
    expect(rectangle([3, 3], [1, 2])).toHaveLength(6);
    expect(between([0, 0], [3, 1])).toEqual([[0, 0], [1, 0], [2, 1], [3, 1]]);
  });
});
