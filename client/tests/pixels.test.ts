import { describe, expect, it } from "vitest";
import { type Drawing, placed } from "../src/game/art";
import type { Tileset } from "../src/game/worldmap";
import { blank, cut, dab, edges, fill, frameArea, line, measure, mirrorSide, missing, pack, palette, paste, place, type Sheet, shade, swap, unpack } from "../src/studio/pixels";

const RED = pack("#ff0000");
const spots = (sheet: Sheet, frame = 0) => {
  const area = frameArea(sheet, frame);
  return [...cut(sheet, area)].flatMap((cell, i) => (cell ? [[i % area.width, Math.floor(i / area.width)]] : []));
};

describe("the pixel editor", () => {
  it("keeps colours as they are", () => {
    for (const hex of ["#000000", "#ffffff", "#12ab9f"]) expect(unpack(pack(hex))).toBe(hex);
    expect([...new Uint8Array(new Uint32Array([pack("#010203")]).buffer)]).toEqual([1, 2, 3, 255]); // as a canvas has them
    expect([shade("#808080", 0.5), shade("#808080", 1.5), shade("#ffffff", 1.2)]).toEqual(["#404040", "#c0c0c0", "#ffffff"]);
  });

  it("draws only inside of one picture", () => {
    const sheet = blank(false);
    line(sheet, frameArea(sheet, 1), [60, 5], [70, 5], 1, RED);
    expect(spots(sheet, 1)).toEqual([[60, 5], [61, 5], [62, 5], [63, 5]]);
    expect([spots(sheet, 0), spots(sheet, 2)]).toEqual([[], []]);
    dab(sheet, frameArea(sheet, 3), [0, 0], 3, RED);
    expect(spots(sheet, 3)).toHaveLength(4);
  });

  it("draws both halves at once, around whatever the middle is", () => {
    const sheet = blank(true);
    dab(sheet, frameArea(sheet, 0), [10, 3], 1, RED, 16);
    expect(spots(sheet)).toEqual([[10, 3], [21, 3]]);
    dab(sheet, frameArea(sheet, 0), [2, 5], 1, RED, 28);
    expect(spots(sheet)).toHaveLength(3); // the other side would be outside
  });

  it("fills what hangs together, and nothing across a line", () => {
    const sheet = blank(true);
    const area = frameArea(sheet, 0);
    line(sheet, area, [0, 10], [31, 10], 1, RED);
    fill(sheet, area, [4, 4], pack("#00ff00"));
    expect(spots(sheet)).toHaveLength(11 * 32);
    fill(sheet, area, [4, 4], pack("#00ff00")); // the same again does nothing
    swap(sheet, RED, 0);
    expect(spots(sheet)).toHaveLength(10 * 32);
    expect(palette(sheet)).toEqual(["#00ff00"]);
  });

  it("moves and mirrors", () => {
    const sheet = blank(true);
    const area = frameArea(sheet, 0);
    dab(sheet, area, [1, 1], 1, RED);
    paste(sheet, area, cut(sheet, area), { dx: 3, dy: 2 });
    expect(spots(sheet)).toEqual([[4, 3]]);
    paste(sheet, area, cut(sheet, area), { flip: true });
    expect(spots(sheet)).toEqual([[27, 3]]);
    paste(sheet, area, cut(sheet, area), { dx: 9 });
    expect(edges(sheet, area)).toBeNull();
  });

  it("makes the left side out of the right one, on the same spot and with the other foot", () => {
    const sheet = blank(false);
    for (const n of [3, 4, 5]) line(sheet, frameArea(sheet, n), [40, 20], [49, 20], 1, RED);
    dab(sheet, frameArea(sheet, 3), [49, 10], 1, RED); // the nose
    dab(sheet, frameArea(sheet, 4), [52, 60], 1, RED); // one foot goes further than the body
    mirrorSide(sheet, 1, 3);
    expect(edges(sheet, frameArea(sheet, 9))).toEqual({ left: 40, right: 50, top: 10, bottom: 21 });
    expect(spots(sheet, 9)).toContainEqual([40, 10]);
    expect(spots(sheet, 11)).toContainEqual([37, 60]);
    expect(spots(sheet, 10)).toHaveLength(10);
  });

  it("says what is missing", () => {
    const sheet = blank(false);
    expect(missing(sheet).stop).toEqual(["Nothing is drawn yet."]);
    for (let n = 0; n < 12; n++) dab(sheet, frameArea(sheet, n), [40 + (n % 3), 30], 1, RED);
    expect(missing(sheet)).toEqual({ stop: [], hints: [] });
    paste(sheet, frameArea(sheet, 7), cut(sheet, frameArea(sheet, 6)));
    expect(missing(sheet).hints[0]).toContain("towards you");
    paste(sheet, frameArea(sheet, 4), new Uint32Array(64 * 64));
    expect(missing(sheet).stop).toEqual(["Still empty: Right, left foot."]);
    expect(measure(sheet)).toEqual({ height: 34, center: 40 });
  });

  it("takes pictures of the right size", () => {
    const [sheet, one] = [blank(false), { width: 64, height: 64, cells: new Uint32Array(64 * 64).fill(RED) }];
    expect(place(sheet, 2, one)).toBe("");
    expect([spots(sheet, 2).length, spots(sheet, 1).length]).toEqual([4096, 0]);
    const rows = { width: 192, height: 256, cells: new Uint32Array(192 * 256) };
    rows.cells[(64 * 2 + 7) * 192 + 64 + 9] = RED; // the third row is the third direction, and there the first step
    expect(place(sheet, 0, rows)).toBe("");
    expect([spots(sheet, 7), spots(sheet, 2)]).toEqual([[[9, 7]], []]);
    expect(place(sheet, 0, blank(true))).toContain("32 by 32");
    expect(place(blank(true), 0, one)).toContain("An item has 32 by 32");
  });
});

describe("sprites of our own", () => {
  it("come after those of the game, and never move them", () => {
    const tileset = { looks: { soldier: { row: 0, mask: 0 }, rat: { row: 1 } }, items: { dagger: { frame: 0 }, coins: { frame: 1 } } } as unknown as Tileset;
    const drawn: Drawing[] = [
      { key: "own_owl", name: "Owl", kind: "creature", picture: "", height: 30, center: 44, flies: true },
      { key: "own_blade", name: "Blade", kind: "item", picture: "", group: "Swords" },
      { key: "own_robe", name: "Robe", kind: "outfit", picture: "", mask: "x", height: 35, center: 46 },
    ];
    const { looks, items } = placed(tileset, drawn);
    expect(looks).toEqual({
      ...tileset.looks,
      own_owl: { label: "Owl", group: "creature", row: 2, height: 30, center: 44, flies: true },
      own_robe: { label: "Robe", group: "outfit", row: 3, height: 35, center: 46, mask: 1 },
    });
    expect(items.own_blade).toEqual({ label: "Blade", group: "Swords", frame: 2 });
  });
});
