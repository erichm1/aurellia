// Spends points in the passive tree by itself: again and again the way on which each point is worth the most.

import { getTree } from "../net/api";
import { ATTRIBUTE_CAP, ATTRIBUTES, SLOTS, WORN } from "../net/protocol";
import type { GameClient } from "./GameClient";
import { type Family, family, type Learned, Web } from "./passives";

/** What should come first. The rest follows, as long as there are points. */
export const STYLES = { balanced: "A bit of everything", attack: "Damage first", survive: "Survival first", magic: "Mana and spells first" };
export type Style = keyof typeof STYLES;
const FOCUS: Record<Style, Record<Family, number>> = {
  balanced: { attack: 1.4, defence: 1, life: 1.2, mind: 0.8, body: 0.8 },
  attack: { attack: 4, defence: 0.6, life: 0.8, mind: 0.6, body: 0.8 },
  survive: { attack: 0.7, defence: 3, life: 3, mind: 0.6, body: 0.6 },
  magic: { attack: 1, defence: 0.6, life: 0.8, mind: 4, body: 0.6 },
};
/** What a small node gives of each: that much is worth one point. What is missing here is worth nothing by itself. */
const SMALL: Record<string, number> = {
  POWER: 5, HEALTH: 5, MANA: 8, ARMOR: 9, GUARD: 2, HEALING: 6, REGEN: 16, CRIT: 1.5, DODGE: 1.5, DEADLY: 1.5, SWIFT: 3, SPEED: 1.5, CLARITY: 1.5, COOLDOWN: 1.5,
  LIFE_LEECH: 1, MANA_LEECH: 1, DAMAGE: 3, RESIST: 3, SKILL: 2, ATTRIBUTE: 8, RAGE: 6, EXECUTE: 6, OPENING: 6, LEGION: 5, SERVANTS: 0.5,
}; // prettier-ignore

/** What helps somebody: their class and weapon decide. */
export interface Taste {
  style: Style;
  /** In SKILLS, and the damage it does. */
  skill: string;
  element: string;
  shield: boolean;
  /** Only for necromancers. */
  servants?: boolean;
  /** What each attribute is worth, in the order of ATTRIBUTES, and how much more of it counts. */
  attributes: number[];
  room: number[];
}

export function tasteOf(client: Pick<GameClient, "at" | "kinds" | "sheet" | "line">, style: Style): Taste {
  const worn = (slot: string) => client.kinds.get(client.at(WORN).get(SLOTS.indexOf(slot))?.key ?? "");
  const weapon = worn("MAIN_HAND");
  const skill = weapon?.weapon_skill || "MELEE";
  const main = skill === "MAGIC" ? "Intelligence" : skill === "DISTANCE" ? "Dexterity" : "Strength";
  const worth: Record<string, number> = { [main]: 1.2, Vitality: 0.9, Defense: 0.7, Luck: 0.5 };
  const { sheet } = client;
  return {
    style, skill, element: weapon?.element || "PHYSICAL", shield: !!worn("OFF_HAND")?.armor, servants: client.line.includes("necromancer"),
    attributes: ATTRIBUTES.map((name, i) => (worth[name] ?? 0.15) * (sheet?.scaling[i] ?? 1)),
    room: ATTRIBUTES.map((_, i) => Math.max(0, ATTRIBUTE_CAP - (sheet ? sheet.attributes[i] + sheet.bonuses[i] : 0))),
  }; // prettier-ignore
}

const familyOf = (effect: string): Family => family({ effects: [{ effect, target: "", value: 0 }] } as unknown as Parameters<typeof family>[0]);

/**
 * What to learn next with so many points, in an order the server takes. Bonuses at their cap count for nothing.
 * Keystones are only among them if what they take away is more than covered; the others are for you to choose.
 */
export function fillTree(web: Web, start: number, taken: Learned, points: number, taste: Taste, caps: Record<string, number>): [id: number, attribute: number | null][] {
  const { nodes, attribute } = web.rules;
  const index = new Map(nodes.map(({ id }, i) => [id, i]));
  const near = nodes.map(({ id }) => (web.near.get(id) ?? []).map((other) => index.get(other)!));
  const mine = nodes.map(({ id }) => id === start || taken.has(id));
  const focus = FOCUS[taste.style];
  const weights = new Map<string, number>();
  const weight = (effect: string, target: string): number => {
    const key = `${effect} ${target}`;
    let found = weights.get(key);
    if (found === undefined) {
      const fits =
        effect === "ATTRIBUTE" ? taste.attributes[ATTRIBUTES.findIndex((name) => name.toUpperCase() === target)]
        : effect === "DAMAGE" ? (target === taste.element ? 1 : taste.skill === "MAGIC" ? 0.5 : 0.25)
        : effect === "SKILL" ? (target === taste.skill ? 1.5 : target === "SHIELDING" && taste.shield ? 0.8 : target === "MAGIC" ? 0.4 : 0.05)
        : effect === "LEGION" || effect === "SERVANTS" ? Number(!!taste.servants)
        : 1; // prettier-ignore
      const group = effect === "SKILL" && target === taste.skill ? "attack" : familyOf(effect);
      weights.set(key, (found = SMALL[effect] ? (fits * focus[group]) / SMALL[effect] : 0));
    }
    return found;
  };
  // What everything gives so far, without the caps: more than that makes up for what a keystone takes away.
  const sums = new Map<string, number>();
  const add = (effect: string, target: string, value: number) => sums.set(`${effect} ${target}`, (sums.get(`${effect} ${target}`) ?? 0) + value);
  const upper = ATTRIBUTES.map((name) => name.toUpperCase());
  const already = new Map<string, number>();
  for (const [id, choice] of taken) {
    const node = web.nodes.get(id);
    for (const { effect, target, value } of node ? web.effects(node, choice) : []) add(effect, target, value);
  }
  for (const key of upper) already.set(key, Math.min(sums.get(`ATTRIBUTE ${key}`) ?? 0, caps.ATTRIBUTE ?? Infinity));
  /** How much of it more counts, once this is added. */
  const gain = (effect: string, target: string, value: number): number => {
    const now = sums.get(`${effect} ${target}`) ?? 0;
    let cap = caps[effect] ?? Infinity;
    if (effect === "ATTRIBUTE") cap = Math.min(cap, already.get(target)! + taste.room[upper.indexOf(target)]);
    return Math.min(cap, now + value) - Math.min(cap, now);
  };
  const best = (): number => {
    let [choice, most] = [0, -1];
    upper.forEach((key, i) => {
      const worth = gain("ATTRIBUTE", key, attribute) * weight("ATTRIBUTE", key);
      if (worth > most) [choice, most] = [i, worth];
    });
    return choice;
  };

  const found: [number, number | null][] = [];
  const parent = new Int32Array(nodes.length);
  const steps = new Int32Array(nodes.length);
  const sum = new Float64Array(nodes.length);
  let left = points;
  while (left > 0) {
    const choice = best();
    const step = gain("ATTRIBUTE", upper[choice], attribute) * weight("ATTRIBUTE", upper[choice]);
    /** Null for what is not to be learned without being asked. */
    const worth = (i: number): number | null => {
      const { kind, effects } = nodes[i];
      if (kind === "START") return null;
      if (kind === "ATTRIBUTE") return step;
      if (kind === "SOCKET") return 0.2; // for a gem later
      let all = 0;
      for (const { effect, target, value } of effects) {
        const more = gain(effect, target, value);
        if (kind === "KEYSTONE" && (more < 0 || !SMALL[effect])) return null;
        all += more * weight(effect, target);
      }
      return all;
    };
    const queue: number[] = [];
    parent.fill(-2);
    mine.forEach((has, i) => has && (queue.push(i), (parent[i] = -1), (steps[i] = 0), (sum[i] = 0)));
    let [goal, ratio] = [-1, -Infinity];
    for (let at = 0; at < queue.length; at++) {
      const here = queue[at];
      if (steps[here] >= left) continue;
      for (const next of near[here]) {
        if (parent[next] !== -2) continue;
        const value = worth(next);
        if (value === null) continue;
        [parent[next], steps[next], sum[next]] = [here, steps[here] + 1, sum[here] + value];
        queue.push(next);
        const each = sum[next] / steps[next];
        if (each > ratio + 1e-9) [goal, ratio] = [next, each];
      }
    }
    if (goal < 0) break; // nothing is left but what you have to choose yourself
    const way: number[] = [];
    for (let i = goal; !mine[i]; i = parent[i]) way.unshift(i);
    for (const i of way) {
      const node = nodes[i];
      const picked = node.kind === "ATTRIBUTE" ? best() : null;
      for (const { effect, target, value } of web.effects(node, picked)) add(effect, target, value);
      mine[i] = true;
      found.push([node.id, picked]);
      left--;
    }
  }
  return found;
}

const PLACE = "tree:auto";
const AGAIN_MS = 3000;
/** Set while somebody plays: looks for points to spend. */
let nudge: (() => void) | null = null;

/** The style in which new points are spent by themselves, or null. */
export function loadAutoTree(): Style | null {
  try {
    const found = localStorage.getItem(PLACE);
    return found && found in STYLES ? (found as Style) : null;
  } catch {
    return null;
  }
}

export function storeAutoTree(style: Style | null): void {
  try {
    if (style) localStorage.setItem(PLACE, style);
    else localStorage.removeItem(PLACE);
  } catch {
    // Then it is forgotten next time.
  }
  nudge?.();
}

/** Spends new points as soon as there are any, if you want that. Returns how to stop it. */
export function watchTree(client: GameClient): () => void {
  let rules: Awaited<ReturnType<typeof getTree>> | null = null;
  let [busy, stopped, tried] = [false, false, ""];
  let timer: ReturnType<typeof setTimeout> | undefined;
  const look = () => {
    timer ??= setTimeout(() => ((timer = undefined), void spend()), AGAIN_MS); // levels often come in a row
  };
  const spend = async () => {
    const style = loadAutoTree();
    const { sheet } = client;
    if (!style || !sheet || busy || stopped) return;
    const left = sheet.passives - client.passives.size;
    const state = `${style} ${left} ${client.passives.size}`;
    if (left <= 0 || state === tried) return;
    busy = true;
    try {
      rules ??= await getTree();
      const web = new Web(rules);
      const start = web.start(client.line);
      if (stopped || start === null) return;
      tried = state;
      const nodes = fillTree(web, start, client.passives, sheet.passives - client.passives.size, tasteOf(client, style), rules.caps);
      if (nodes.length) client.learn(nodes);
    } catch {
      // Without the tree there is nothing to learn; the next level tries again.
    } finally {
      busy = false;
    }
  };
  const stops = [client.on("sheet", look), client.on("tree", look)];
  nudge = look;
  look();
  return () => {
    stopped = true;
    if (nudge === look) nudge = null;
    clearTimeout(timer);
    stops.forEach((stop) => stop());
  };
}
