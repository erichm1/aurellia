import { describe, expect, it } from "vitest";
import type { Owned } from "../src/game/GameClient";
import { type Arranged, arranged, beside, step } from "../src/game/packs";

const pack = (number: number, id = number * 10) => ({ number, item: number || id ? ({ id } as Owned) : undefined, room: 20 });
const mine = [pack(0, 99), pack(1), pack(2), pack(3), pack(4)];
const order = (list: Arranged[]) => arranged(mine, list).map(({ number, depth }) => `${number}${"'".repeat(depth)}`);

describe("the order of backpacks", () => {
  it("is that of their slots until somebody changes it", () => expect(order([])).toEqual(["0", "1", "2", "3", "4"]));
  it("follows the list, with those inside right after what they are in", () => {
    const list: Arranged[] = [[99, 0, "", ""], [30, 0, "Loot", ""], [10, 30, "", "GEMS"], [40, 10, "", ""], [20, 0, "", ""]]; // prettier-ignore
    expect(order(list)).toEqual(["0", "3", "1'", "4''", "2"]);
    expect(arranged(mine, list)[1].name).toBe("Loot");
    expect(arranged(mine, list)[2]).toMatchObject({ holds: "GEMS", inside: { number: 3 } });
  });
  it("puts new ones last, and never loses one, even if the list makes no sense", () => {
    expect(order([[40, 0, "", ""]])).toEqual(["0", "4", "1", "2", "3"]);
    expect(order([[10, 20, "", ""], [20, 10, "", ""], [30, 777, "", ""]]).map((name) => name[0]).sort()).toEqual(["0", "1", "2", "3", "4"]); // prettier-ignore
  });
  it("can have no backpack that is worn", () => expect(arranged([pack(0, 0), pack(1)], []).map(({ number }) => number)).toEqual([0, 1]));
});

describe("moving one a step", () => {
  const packs = arranged(mine, [[99, 0, "", ""], [10, 0, "", ""], [20, 10, "", ""], [30, 10, "", ""], [40, 0, "", ""]]); // prettier-ignore
  const at = (number: number) => packs.find((one) => one.number === number)!;
  it("stays among those beside it", () => {
    expect(beside(packs, at(2)).map(({ number }) => number)).toEqual([2, 3]);
    expect(beside(packs, at(1)).map(({ number }) => number)).toEqual([1, 4]);
  });
  it("names the one it has to go in front of", () => {
    expect(step(packs, at(3), -1)).toBe(20);
    expect(step(packs, at(2), 1)).toBe(0);
    expect(step(packs, at(4), -1)).toBe(10);
  });
  it("ends at the ends", () => {
    expect([step(packs, at(2), -1), step(packs, at(3), 1), step(packs, at(1), -1), step(packs, at(0), 1)]).toEqual([null, null, null, null]);
  });
});
