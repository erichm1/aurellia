// The rules of the passive tree that the client needs to plan ahead. The server decides; see server/game/tree.py.

import type { Bonus, TreeNode, TreeRules } from "../net/api";
import { ATTRIBUTES } from "../net/protocol";

export type Learned = ReadonlyMap<number, number | null>;

/** The tree with its lines the way they are needed here. */
export class Web {
  readonly nodes: Map<number, TreeNode>;
  readonly near: Map<number, number[]>;

  constructor(readonly rules: TreeRules) {
    this.nodes = new Map(rules.nodes.map((node) => [node.id, node]));
    this.near = new Map(rules.nodes.map(({ id }) => [id, []]));
    for (const [a, b] of rules.links) {
      this.near.get(a)?.push(b);
      this.near.get(b)?.push(a);
    }
  }

  /** Where somebody begins, by their class and those before it. */
  start(line: string[]): number | null {
    return this.rules.nodes.find((node) => node.kind === "START" && line.includes(node.class!))?.id ?? null;
  }

  /** The shortest way from what they have to a node, without what they have. Null if there is none. */
  path(start: number, taken: { has(id: number): boolean; keys(): Iterable<number> }, goal: number): number[] | null {
    if (taken.has(goal) || goal === start) return [];
    const before = new Map<number, number | null>([start, ...taken.keys()].map((id) => [id, null]));
    const queue = [...before.keys()];
    for (let i = 0; i < queue.length; i++) {
      for (const next of this.near.get(queue[i]) ?? []) {
        if (before.has(next) || this.nodes.get(next)?.kind === "START") continue;
        before.set(next, queue[i]);
        if (next === goal) {
          const way: number[] = [];
          for (let at: number | null = goal; at !== null && !(taken.has(at) || at === start); at = before.get(at) ?? null) way.unshift(at);
          return way;
        }
        queue.push(next);
      }
    }
    return null;
  }

  /** Those of `wanted` that hang together with the start through what they have, each after one that it is next to. */
  ordered(start: number, taken: { has(id: number): boolean; keys(): Iterable<number> }, wanted: { has(id: number): boolean }): number[] {
    const seen = new Set([start, ...taken.keys()]);
    const queue = [...seen];
    const found: number[] = [];
    for (let i = 0; i < queue.length; i++) {
      for (const next of this.near.get(queue[i]) ?? []) {
        if (seen.has(next) || !wanted.has(next)) continue;
        seen.add(next);
        queue.push(next);
        found.push(next);
      }
    }
    return found;
  }

  /** Whether nothing else would lose its connection. */
  loose(start: number, taken: Learned, id: number): boolean {
    const rest = new Set([...taken.keys()].filter((other) => other !== id));
    return this.ordered(start, new Set<number>(), rest).length === rest.size;
  }

  /** What one node does. */
  effects(node: TreeNode, choice: number | null | undefined, gem?: Bonus): Bonus[] {
    if (node.kind === "ATTRIBUTE") return choice == null ? [] : [{ effect: "ATTRIBUTE", target: ATTRIBUTES[choice].toUpperCase(), value: this.rules.attribute }];
    if (node.kind === "SOCKET") return gem ? [{ ...gem, value: (gem.value * this.rules.socket) / 100 }] : [];
    return node.effects as Bonus[];
  }

  /** What everything together does, by "EFFECT target". */
  totals(taken: Learned, gems: (id: number) => Bonus | undefined, caps: Record<string, number>): Map<string, Bonus> {
    const all = new Map<string, Bonus>();
    for (const [id, choice] of taken) {
      const node = this.nodes.get(id);
      for (const { effect, target, value } of node ? this.effects(node, choice, gems(id)) : []) {
        const key = `${effect} ${target}`;
        all.set(key, { effect, target, value: (all.get(key)?.value ?? 0) + value });
      }
    }
    for (const [key, bonus] of all) all.set(key, { ...bonus, value: Math.min(bonus.value, caps[bonus.effect] ?? Infinity) });
    return all;
  }
}

export type Family = "attack" | "defence" | "life" | "mind" | "body";
const FAMILIES: Record<Family, string[]> = {
  attack: ["POWER", "DAMAGE", "CRIT", "DEADLY", "SWIFT", "RAGE", "EXECUTE", "OPENING", "LEGION", "SERVANTS"],
  defence: ["ARMOR", "GUARD", "DODGE", "RESIST"],
  life: ["HEALTH", "REGEN", "HEALING", "LIFE_LEECH"],
  mind: ["MANA", "MANA_LEECH", "CLARITY", "COOLDOWN", "SHIELD", "BLOOD"],
  body: ["SKILL", "ATTRIBUTE", "SPEED"],
};
/** Which group a node belongs to, by the first thing it does. */
export const family = (node: TreeNode): Family => (Object.keys(FAMILIES) as Family[]).find((key) => FAMILIES[key].includes(node.effects[0]?.effect)) ?? "body";
