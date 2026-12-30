// @vitest-environment happy-dom
import { act, createElement } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it } from "vitest";
import { GameClient, type Owned } from "../src/game/GameClient";
import type { ItemKind } from "../src/net/api";
import * as p from "../src/net/protocol";
import { ItemSlot, seenItem } from "../src/ui/items";
import { inWords } from "../src/ui/words";

(globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;

const kind = (key: string, extra: object) => [key, { key, name: key, kind: "GOODS", exercise: "", vocations: [], level_required: 1, use: null, slot: "", ...extra }] as unknown as [string, ItemKind];
const kinds = new Map([
  kind("Health Potion", { kind: "POTION", use: { effect: "HEAL", power: 50 } }),
  kind("Blast Rune", { kind: "RUNE", use: { effect: "DAMAGE", target: "SPOT", power: 9 } }),
  kind("Ring Rune", { kind: "RUNE", use: { effect: "DAMAGE", target: "AROUND", power: 9 } }),
  kind("Exercise Axe", { exercise: "AXE" }),
  kind("Axe", { kind: "WEAPON", slot: "MAIN_HAND", attack: 20 }),
]);
const owned = (key: string, quantity = 1) => ({ id: 5, key, quantity, place: p.BAG, slot: 0, tier: 0, enchants: [], craft: null }) as unknown as Owned;

let game: GameClient;
let sent: unknown[][];
beforeEach(() => {
  game = new GameClient();
  sent = [];
  Object.assign(game, { kinds, send: (...args: unknown[]) => sent.push(args), predictor: { x: 10, y: 10 }, art: { tileset: { items: {} } } });
});

describe("use with", () => {
  it("takes what needs a target in hand, and a left click uses it there, once", () => {
    for (const key of ["Health Potion", "Blast Rune", "Exercise Axe"]) {
      game.useWith(owned(key));
      expect(game.aiming?.name).toBe(key);
      game.castAt(12, 10);
      game.castAt(12, 10);
      expect(sent.splice(0)).toEqual([[p.C_USE, key, [12, 10]]]);
    }
  });

  it("gives you the potion yourself, wherever the server thinks you are", () => {
    game.useWith(owned("Health Potion"));
    game.castAt(10, 10);
    expect(sent).toEqual([[p.C_USE, "Health Potion", null]]);
  });

  it("lets go of it with another right click, and uses the rest at once", () => {
    game.useWith(owned("Blast Rune"));
    game.useWith(owned("Blast Rune"));
    expect(game.aiming).toBeNull();
    game.useWith(owned("Ring Rune"));
    expect(sent.map(([, key]) => key)).toEqual(["Ring Rune"]);
    game.useWith(owned("Axe"));
    expect(sent[1]).toContain(5); // it is put on
  });
});

describe("looking", () => {
  it("says what your things are good for", () => {
    expect(seenItem(game, owned("Axe"))).toMatch(/^You see an Axe\. Weapon\. Attack 20\. .+range 1\.$/);
    expect(seenItem(game, owned("Health Potion", 5000))).toBe("You see 5,000x Health Potion. Restores about 50 health.");
  });

  it("finds words for the world", () => {
    expect(["Oak", "Cactus", "Stairs down", "Heap of bones", "Bed, sideways", "White flowers", "Tall grass", "Iron bars"].map(inWords)).toEqual([
      "an oak", "a cactus", "stairs down", "a heap of bones", "a bed", "white flowers", "tall grass", "iron bars",
    ]); // prettier-ignore
  });

  it("happens with both buttons on a slot, and letting go of them is no click", () => {
    const [seen, done]: [string[], string[]] = [[], []];
    game.on("seen", (text) => seen.push(text));
    const box = document.body.appendChild(document.createElement("div"));
    act(() => createRoot(box).render(createElement(ItemSlot, { client: game, item: owned("Axe"), label: "Slot", onUse: () => done.push("use"), onSelect: () => done.push("select"), onRightClick: () => done.push("right") })));
    const slot = box.querySelector("button")!;
    const fire = (type: string, buttons: number, button = 0) => act(() => void slot.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, buttons, button })));
    fire("mousedown", 1);
    fire("mousedown", 3, 2);
    fire("contextmenu", 1, 2);
    fire("click", 0);
    expect([seen.length, done]).toEqual([1, []]);
    fire("mousedown", 2, 2);
    fire("contextmenu", 0, 2);
    fire("mousedown", 1);
    fire("click", 0);
    expect([seen.length, done]).toEqual([1, ["right", "select"]]);
  });
});
