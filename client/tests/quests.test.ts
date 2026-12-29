import { expect, it } from "vitest";
import type { Quest } from "../src/net/protocol";
import { untilAgain, waiting } from "../src/ui/QuestWindow";

const quest = (part: Partial<Quest>): Quest => ({ name: "Q", state: "ACTIVE", stage: 0, repeat: "DAILY", text: "", goals: [], again: 0, ...part });

it("lists only the goals that are left", () => {
  expect(waiting(quest({ goals: [["a", 2, 2], ["b", 0, 1]] }))).toEqual([["b", 0, 1]]);
});

it("says how long until a quest can be done again", () => {
  const now = 1_000_000_000;
  const after = (seconds: number) => untilAgain(quest({ again: now / 1000 + seconds }), now);
  expect([after(-5), after(0), after(61), after(3600 * 5), after(86400 * 6)]).toEqual([null, null, "2 min", "5 hours", "6 days"]);
});
