// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { GameClient } from "../src/game/GameClient";
import { comboLabel, comboOf, comboProblem, filledBar, freeButton, listenForHotkeys, newSpells, swapped, waitText, withButton } from "../src/input/hotkeys";
import { MovementKeys } from "../src/input/keyboard";
import type { Hotkey, Spell } from "../src/net/api";

const bind = (key: string, extra = {}): Hotkey => ({ ctrl: false, shift: false, key, place: null, first: false, steps: [], ...extra });
const bound = [bind("F5"), bind("1"), bind("W", { shift: true }), bind("Q", { ctrl: true, shift: true })];
const walking = new MovementKeys();
let used: string[];
let stops: (() => void)[];
beforeEach(() => {
  document.body.innerHTML = "<input id='chat'>";
  used = [];
  stops = [walking.attach(), listenForHotkeys(() => bound, (hotkey) => used.push(comboLabel(hotkey)))];
});
afterEach(() => stops.forEach((stop) => stop()));

const press = (code: string, extra = {}, target: EventTarget = document.body) => {
  const event = new KeyboardEvent("keydown", { code, bubbles: true, cancelable: true, ...extra });
  target.dispatchEvent(event);
  return event;
};

it("fires for exact combinations only", () => {
  press("Digit1");
  press("Digit1", { ctrlKey: true });
  press("KeyQ", { ctrlKey: true, shiftKey: true });
  press("KeyQ");
  expect(used).toEqual(["1", "Ctrl+Shift+Q"]);
});

it("stops the browser from acting on assigned keys, and only those", () => {
  expect(press("F5").defaultPrevented).toBe(true);
  expect(press("F6").defaultPrevented).toBe(false);
});

it("does not walk when Shift+W is a hotkey", () => {
  press("KeyW", { shiftKey: true });
  expect(used).toEqual(["Shift+W"]);
  expect(walking.take()).toBeNull();
  press("KeyW");
  expect(walking.take()).toBe(0);
});

it("stays quiet while typing", () => {
  press("Digit1", {}, document.getElementById("chat")!);
  expect(used).toEqual([]);
});

it("limits how fast a held key repeats", () => {
  press("Digit1");
  for (let i = 0; i < 20; i++) press("Digit1", { repeat: true });
  expect(used).toEqual(["1"]);
});

it("knows which keys cannot be assigned", () => {
  const event = (code: string, extra = {}) =>
    ({ code, ctrlKey: false, shiftKey: false, altKey: false, metaKey: false, ...extra }) as KeyboardEvent;
  expect(comboOf(event("Enter"))).toBeNull();
  expect(comboOf(event("F13"))).toBeNull();
  expect(comboOf(event("KeyA", { altKey: true }))).toBeNull();
  expect(comboProblem(comboOf(event("KeyA"))!)).toContain("walking");
  expect(comboProblem(comboOf(event("KeyT", { ctrlKey: true }))!)).toContain("Browsers");
  expect(comboProblem(comboOf(event("KeyA", { shiftKey: true }))!)).toBeNull();
});

const where = (hotkeys: Hotkey[]) => hotkeys.map(({ key, place }) => [key, place]);

it("moves buttons on the action bar", () => {
  const bar = [bind("1", { place: 0 }), bind("2", { place: 1 }), bind("Q")];
  expect(where(swapped(bar, 0, 1))).toEqual([["1", 1], ["2", 0], ["Q", null]]);
  expect(where(swapped(bar, 0, 7))).toEqual([["1", 7], ["2", 1], ["Q", null]]);
  expect(freeButton(bar)).toBe(2);
  expect(freeButton(Array.from({ length: 36 }, (_, place) => ({ place })))).toBeNull();
});

it("gives a key to one button only", () => {
  const bar = [bind("1", { place: 0 }), bind("2", { place: 1 }), bind("Q")];
  expect(where(withButton(bar, 1, bind("1")))).toEqual([["", 0], ["Q", null], ["1", 1]]);
  expect(where(withButton(bar, 5, bind("Q")))).toEqual([["1", 0], ["2", 1], ["Q", 5]]);
  expect(where(withButton(bar, 5, bind("")))).toEqual([["1", 0], ["2", 1], ["Q", null], ["", 5]]);
  expect(where(withButton(bar, 0, null))).toEqual([["2", 1], ["Q", null]]);
});

it("tries the actions of a button in order", () => {
  const game = new GameClient();
  const spell = (key: string, id: number, mana_cost = 10) => [key, { id, key, mana_cost, level_required: 1, group: key, target: "SELF", mastery: "" }] as const;
  Object.assign(game, { spells: new Map([spell("strike", 1), spell("smash", 2), spell("storm", 3, 500)]), vitals: [100, 100, 50, 50, 0, false] });
  const cast: unknown[] = [];
  Object.assign(game, { send: (_: number, id: unknown) => cast.push(id) });
  const waiting = new Set<number>();
  Object.assign(game, { cooldown: ({ id }: { id: number }) => (waiting.has(id) ? { until: 1, total: 1 } : null) });
  const steps = ["storm", "strike", "smash"].map((name) => ({ spell: name, aim: "SELF" as const }));
  game.useHotkey({ first: true, steps }); // not enough mana for number 0
  waiting.add(1);
  game.useHotkey({ first: true, steps }); // and number 1 is not ready any more
  expect(cast).toEqual([1, 2]);
  waiting.add(2);
  game.useHotkey({ first: true, steps }); // nothing is, so the server gets to say why not
  expect(cast).toEqual([1, 2, 3]);
  waiting.clear();
  game.useHotkey({ first: false, steps });
  expect(cast.slice(3)).toEqual([3, 1, 2]);
});

describe("new spells", () => {
  const spell = (key: string, level_required: number, mastery = "") => ({ key, level_required, mastery }) as Spell;
  const spells = [spell("jab", 1), spell("heal", 3), spell("fury", 30), spell("wheel", 1, "LUCK")];

  it("are those the level allows and that were never on the bar", () => {
    const not = ({ mastery }: Spell) => !mastery;
    expect(newSpells({ spells, hotkeys: [], learned: [] }, 3, not)).toEqual(["jab", "heal"]);
    expect(newSpells({ spells, hotkeys: [], learned: ["jab", "heal"] }, 29, not)).toEqual([]);
    expect(newSpells({ spells, hotkeys: [], learned: ["jab", "heal"] }, 30, not)).toEqual(["fury"]);
  });

  it("include the ultimates of the wheel once they are mastered", () => {
    expect(newSpells({ spells, hotkeys: [], learned: ["jab"] }, 1, () => true)).toEqual(["wheel"]);
  });
});

it("fills a fresh bar with every spell once, then the items that were on it", () => {
  const spell = (key: string, level_required: number, mastery = "") => ({ key, level_required, mastery }) as Spell;
  const potion = { item: "potion", aim: "SELF" } as const;
  const on = (place: number | null, key: string, ...steps: Hotkey["steps"]) => bind(key, { place, steps });
  const cut = { spell: "cut", aim: "CURRENT_TARGET" } as const;
  const many = Array.from({ length: 40 }, (_, i) => spell(`s${i}`, 1));
  const setup = { spells: [spell("cut", 1), spell("heal", 5), spell("storm", 90), spell("end", 1, "STRENGTH")], hotkeys: [on(3, "Q", cut, potion), on(0, "1", cut), on(null, "F2", potion)], learned: [] };
  const bar = filledBar(setup, 10, ({ mastery }) => !mastery);
  expect(bar.map(({ key, place, steps }) => [key, place, steps.map((step) => step.spell ?? step.item)])).toEqual([["1", 0, ["cut"]], ["2", 1, ["heal"]], ["3", 2, ["potion"]]]);
  expect(bar[2].steps[0].aim).toBe("SELF");
  const full = filledBar({ ...setup, spells: many }, 10, () => true);
  expect(full.length).toBe(36);
  const keys = full.filter(({ key }) => key).map(comboLabel);
  expect(keys.length).toBe(30);
  expect(new Set(keys).size).toBe(30);
  expect(full.every((hotkey) => !hotkey.key || !comboProblem(hotkey))).toBe(true);
});

it("counts a wait down to nothing, and says when the text changes", () => {
  expect([300_000, 60_000, 5200, 3000, 2950, 100, 1, 0, -5].map((ms) => waitText(ms).text)).toEqual(["5m", "60", "6", "3.0", "3.0", "0.1", "0.1", "", ""]);
  const seen = [];
  for (let ms = 4500; ms > 0; ms -= waitText(ms).next) seen.push(waitText(ms).text);
  expect(seen.slice(0, 4)).toEqual(["5", "4", "3.0", "2.9"]);
  expect(seen.length).toBe(32);
  expect(new Set(seen).size).toBe(32);
});
