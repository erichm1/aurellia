import { expect, it } from "vitest";
import { itemAction } from "../src/game/GameClient";
import type { ItemKind } from "../src/net/api";
import { longFor } from "../src/ui/ExerciseBar";
import { facts } from "../src/ui/items";

const wand = { key: "exercise_wand", name: "Exercise Wand", kind: "GOODS", exercise: "MAGIC", vocations: [], use: null } as unknown as ItemKind;

it("says how long the charges of an exercise weapon last", () => {
  expect([5000, 25_000, 30, 1].map(longFor)).toEqual(["2 h 47 min", "13 h 54 min", "1 min", "1 min"]);
});

it("lets you put an exercise weapon on the action bar, and tells what it teaches", () => {
  expect(itemAction(wand)).toMatchObject({ item: "exercise_wand", target: "SELF" });
  expect(itemAction({ ...wand, exercise: "" })).toBeNull();
  expect(facts(wand).join()).toContain("Trains Magic");
  expect(facts({ ...wand, exercise: "SHIELDING" }).join()).toContain("Trains Shielding");
});
