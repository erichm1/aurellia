import { describe, expect, it } from "vitest";
import content from "../../content/tree.json";
import { fillTree, type Style, STYLES, type Taste } from "../src/game/autotree";
import { type Learned, Web } from "../src/game/passives";
import type { TreeRules } from "../src/net/api";

const caps = {
  POWER: 200, HEALTH: 150, MANA: 200, ARMOR: 150, GUARD: 35, HEALING: 150, REGEN: 300, CRIT: 40, DODGE: 25, DEADLY: 30, SWIFT: 60, SPEED: 30, CLARITY: 40, COOLDOWN: 30,
  LIFE_LEECH: 15, MANA_LEECH: 15, DAMAGE: 100, RESIST: 60, SKILL: 60, ATTRIBUTE: 1000, RAGE: 100, EXECUTE: 100, OPENING: 100, SHIELD: 60, BLOOD: 100,
}; // prettier-ignore
const web = new Web(content as unknown as TreeRules);
const start = web.start(["vanguard"])!;
const taste = (style: Style, more: Partial<Taste> = {}): Taste => ({
  style, skill: "SWORD", element: "PHYSICAL", shield: true, attributes: [1.2, 0.15, 0.15, 0.9, 0.7, 0.5], room: [3000, 3000, 3000, 3000, 3000, 3000], ...more,
}); // prettier-ignore
const fill = (points: number, style: Style = "balanced", taken: Learned = new Map(), more = {}) => fillTree(web, start, taken, points, taste(style, more), caps);
const totals = (nodes: Iterable<[number, number | null]>) => web.totals(new Map(nodes), () => undefined, caps);
const value = (nodes: Iterable<[number, number | null]>, key: string) => totals(nodes).get(key)?.value ?? 0;

describe("filling the tree by itself", () => {
  it("spends every point, each on something next to what was there before", () => {
    for (const style of Object.keys(STYLES) as Style[]) {
      const found = fill(300, style);
      expect(found.length).toBe(300);
      const have = new Set([start]);
      for (const [id, choice] of found) {
        const node = web.nodes.get(id)!;
        expect(have.has(id)).toBe(false);
        expect(web.near.get(id)!.some((other) => have.has(other))).toBe(true);
        expect(choice === null).toBe(node.kind !== "ATTRIBUTE");
        expect(node.kind).not.toBe("START");
        have.add(id);
      }
    }
  });
  it("goes on from what somebody has", () => {
    const first = fill(100);
    const more = fill(50, "balanced", new Map(first));
    expect(more.length).toBe(50);
    expect(more.some(([id]) => first.some(([other]) => other === id))).toBe(false);
  });
  it("puts first what was asked for", () => {
    const [attack, survive, magic] = (["attack", "survive", "magic"] as const).map((style) => fill(200, style));
    expect(value(attack, "POWER ")).toBeGreaterThan(value(survive, "POWER "));
    expect(value(survive, "HEALTH ")).toBeGreaterThan(value(attack, "HEALTH "));
    expect(value(magic, "MANA ")).toBeGreaterThan(value(attack, "MANA "));
  });
  it("does not go on with an attribute that is at its cap", () => {
    const counts = new Map<number, number>();
    for (const [, choice] of fill(1200)) if (choice !== null) counts.set(choice, (counts.get(choice) ?? 0) + 1);
    expect(counts.get(0)).toBeLessThanOrEqual(125); // times 8 are the 1,000 that the tree may add
    expect(value(fill(1200), "ATTRIBUTE STRENGTH")).toBeGreaterThan(990);
    expect(counts.get(3)).toBeGreaterThan(20);
    const full = fill(400, "balanced", new Map(), { room: [0, 3000, 3000, 3000, 3000, 3000] });
    expect(full.some(([, choice]) => choice === 0)).toBe(false);
  });
  it("never takes a keystone that costs something, and says so by leaving points", () => {
    const all = fill(3000);
    const keystones = web.rules.nodes.filter(({ kind }) => kind === "KEYSTONE").map(({ id }) => id);
    expect(all.length).toBeGreaterThan(web.rules.nodes.length - 5 - keystones.length - 1);
    expect(all.length).toBeLessThan(web.rules.nodes.length - 5);
    const before = all.filter(([id]) => !keystones.includes(id));
    for (const [key, { value: most }] of totals(before)) expect(value(all, key)).toBeGreaterThanOrEqual(most);
    expect(value(all, "BLOOD ")).toBe(0);
  });
  it("is quick enough for a whole tree", () => {
    const from = performance.now();
    fill(2000);
    expect(performance.now() - from).toBeLessThan(4000);
  });
});
