import { describe, expect, it } from "vitest";
import content from "../../content/tree.json";
import { family, Web } from "../src/game/passives";
import { plainName, threat } from "../src/game/strains";
import type { TreeNode, TreeRules } from "../src/net/api";
import { short, treeLines } from "../src/ui/Bonuses";
import { bonusText } from "../src/ui/tiers";

const node = (id: number, kind: TreeNode["kind"], effects: [string, string, number][] = [], more = {}): TreeNode => ({
  id, kind, name: `n${id}`, x: id, y: 0, effects: effects.map(([effect, target, value]) => ({ effect, target, value })), ...more,
}); // prettier-ignore
// The same web as in server/tests/test_passives.py.
const rules: TreeRules = {
  nodes: [
    node(1, "START", [], { class: "vanguard" }), node(2, "START", [], { class: "arcanist" }), node(3, "ATTRIBUTE"), node(4, "SMALL", [["POWER", "", 10]]), node(5, "SOCKET"),
    node(6, "NOTABLE", [["HEALTH", "", 50], ["SKILL", "SWORD", 5]]), node(7, "KEYSTONE", [["POWER", "", 80], ["HEALTH", "", -90]]), node(8, "ATTRIBUTE"),
  ],
  links: [[1, 3], [3, 4], [4, 5], [5, 6], [6, 7], [7, 2], [4, 8], [8, 6]],
  per_level: 1, most: 10, per_ascension: 5, attribute: 8, socket: 300, refund: 2, free_until: 20,
}; // prettier-ignore
const web = new Web(rules);

describe("the passive tree", () => {
  it("begins where your class does, also after a promotion", () => {
    expect(web.start(["warlord", "vanguard"])).toBe(1);
    expect(web.start(["monk"])).toBeNull();
  });
  it("is summed up in one line for each effect, attacks first", () => {
    const gem = (id: number) => (id === 5 ? { effect: "HEALTH" as const, target: "", value: 2 } : undefined);
    const lines = treeLines(web, { POWER: 85 }, new Map([[3, 0], [4, null], [5, null], [6, null], [8, 0]]), gem); // prettier-ignore
    expect(lines.map(({ name, value }) => `${name} ${value}`)).toEqual(["Damage +10%", "Health +56%", "Strength +16", "Sword +5"]);
    expect(lines[0].text).toBe(bonusText("POWER", "", 10));
    expect(treeLines(web, { POWER: 85 }, new Map([[4, null], [7, null]]), gem).map(({ value }) => value)).toEqual(["+85%", "−90%"]); // prettier-ignore
    expect(treeLines(web, {}, new Map(), gem)).toEqual([]);
    expect([short("GUARD", "", 4).value, short("DAMAGE", "FIRE", 7).name, short("RESIST", "ICE", 7).name]).toEqual(["−4%", "Fire damage", "Ice resistance"]);
  });
  it("finds the shortest way from what you have", () => {
    expect(web.path(1, new Map(), 4)).toEqual([3, 4]);
    expect(web.path(1, new Map([[3, 0], [4, null], [8, 0]]), 7)).toEqual([6, 7]); // prettier-ignore
    expect(web.path(1, new Map([[3, 0]]), 3)).toEqual([]);
    expect(web.path(1, new Map(), 2)).toBeNull();
    expect(web.path(1, new Map(), 99)).toBeNull();
  });
  it("puts what is planned in an order the server takes", () => {
    expect(web.ordered(1, new Map(), new Set([6, 5, 4, 3]))).toEqual([3, 4, 5, 6]);
    expect(web.ordered(1, new Map([[3, 0]]), new Set([4, 7]))).toEqual([4]);
  });
  it("knows what can be forgotten", () => {
    const all = new Map<number, number | null>([[3, 0], [4, null], [5, null], [6, null]]); // prettier-ignore
    expect([3, 4, 5, 6].map((id) => web.loose(1, all, id))).toEqual([false, false, false, true]);
    expect(web.loose(1, new Map([...all, [8, 1]]), 5)).toBe(true);
  });
  it("adds everything up, as far as the caps allow", () => {
    const totals = web.totals(new Map([[3, 1], [4, null], [5, null], [6, null], [7, null]]), (id) => (id === 5 ? { effect: "RESIST", target: "FIRE", value: 4 } : undefined), { POWER: 60 }); // prettier-ignore
    expect([...totals.values()]).toEqual([
      { effect: "ATTRIBUTE", target: "DEXTERITY", value: 8 },
      { effect: "POWER", target: "", value: 60 },
      { effect: "RESIST", target: "FIRE", value: 12 },
      { effect: "HEALTH", target: "", value: -40 },
      { effect: "SKILL", target: "SWORD", value: 5 },
    ]);
  });
  it("says what drawbacks are", () => {
    expect(bonusText("HEALTH", "", -40)).toBe("40% less health");
    expect(bonusText("GUARD", "", -15)).toBe("15% more damage taken");
    expect(bonusText("RESIST", "FIRE", -10)).toBe("10% more fire damage");
    expect(bonusText("DAMAGE", "ICE", 18)).toBe("18% more damage, as ice");
  });
  it("has words for everything in the real tree, and all of it can be reached", () => {
    const real = content as unknown as TreeRules;
    const whole = new Web(real);
    for (const { effects } of real.nodes) {
      for (const { effect, target, value } of effects) expect(bonusText(effect, target, value)).toMatch(target ? /[a-z]{3}/ : /% |instead|servant/);
    }
    for (const which of real.nodes) if (which.kind !== "START") expect(whole.path(whole.start(["warden"])!, new Map(), which.id), which.name).not.toBeNull();
    expect(new Set(real.nodes.filter(({ effects }) => effects.length).map(family)).size).toBe(5);
  }, 30_000);
});

describe("elite and infernal monsters", () => {
  const goblin = { name: "Goblin", level: 5, look: { sprite: "goblin" } };
  it("counts them as what they are", () => {
    expect(plainName({ ...goblin, name: "Elite Goblin", strain: ["Elite", 3] })).toBe("Goblin");
    expect(plainName({ ...goblin, name: "Elite Goblin" })).toBe("Elite Goblin");
  });
  it("knows how dangerous they are", () => {
    expect([threat(goblin), threat({ ...goblin, strain: ["Elite", 3] }), threat({ ...goblin, strain: ["Infernal", 10] })]).toEqual([5, 18, 32]);
  });
});
