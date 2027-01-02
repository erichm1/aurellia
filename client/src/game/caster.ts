// What the cavebot and the helper have in common: using spells and potions, and knowing whether that worked.

import type { ItemKind, Spell } from "../net/api";
import * as p from "../net/protocol";
import { apart } from "./atlas";
import type { Entity, GameClient } from "./GameClient";

/** From so far away corpses can be used. */
const CORPSE_REACH = 7;
/** The server has this long to answer. */
const ANSWER_MS = 700;
/** Something that was refused is left alone this long. */
const REFUSED_MS = 5000;

export const percent = (now: number, most: number) => (100 * now) / Math.max(1, most);

export abstract class Caster {
  /** Things to leave alone until some time. */
  protected readonly ignored = new Map<string | number, number>();
  protected attempt: { id: number | string; at: number } | null = null;
  protected hastening: Spell | null = null;
  protected fastUntil = 0;

  constructor(protected readonly client: GameClient) {}

  /** Every spell you can cast with such an effect, the strongest first. */
  protected known(effect: string): Spell[] {
    const level = this.client.sheet?.level ?? 1;
    const magic = this.client.sheet?.skills[p.SKILLS.indexOf("Magic")][0] ?? 0;
    return [...this.client.spells.values()]
      .filter((s) => s.effect === effect && s.level_required <= level && s.magic_required <= magic && this.client.mastered(s))
      .sort((a, b) => b.level_required - a.level_required);
  }

  /** Whether there is the mana for it, it has cooled down and was not refused a moment ago. */
  protected can = (spell: Spell, spare = 0): boolean => spell.mana_cost + spare <= this.client.vitals[2] && !this.client.cooldown(spell) && !this.ignored.has(spell.id);

  /** Uses a spell or potion. Returns whether it was worth a try. */
  protected use(step: { spell: string } | { item: string }, id: number | string, group: string, aim: "SELF" | "CURRENT_TARGET"): boolean {
    return this.attempting(id, group, () => this.client.useHotkey({ first: false, steps: [{ ...step, aim }] }));
  }

  protected attempting(id: number | string, group: string, act: () => void): boolean {
    if (this.attempt || this.ignored.has(id) || this.client.cooldown({ id, group })) return false;
    this.attempt = { id, at: performance.now() };
    act();
    return true;
  }

  /** Whether the last spell or potion worked. If it was refused, only the server knows why, so it is left alone for a while. */
  protected settle(now: number): void {
    for (const [key, until] of this.ignored) if (until < now) this.ignored.delete(key);
    if (!this.attempt) return;
    if (this.client.cooldown({ id: this.attempt.id, group: "" })) {
      if (this.attempt.id === this.hastening?.id) this.fastUntil = this.attempt.at + this.hastening.duration_ms;
      this.attempt = null;
    } else if (now - this.attempt.at > ANSWER_MS) {
      this.ignored.set(this.attempt.id, now + REFUSED_MS);
      this.attempt = null;
    }
  }

  /** The potions you have and can drink, the weakest first. */
  protected potions(effect: "HEAL" | "MANA"): ItemKind[] {
    const { client } = this;
    const known = [...client.kinds.values()].filter((kind) => kind.kind === "POTION" && kind.use?.effect === effect && this.mayUse(kind) && client.count(kind.key) > 0);
    return known.sort((a, b) => a.use!.power - b.use!.power);
  }

  /** The potion that wastes the least. */
  protected potion(effect: "HEAL" | "MANA", missing: number): ItemKind | null {
    const known = this.potions(effect);
    return known.findLast((kind) => kind.use!.power <= missing) ?? known[0] ?? null;
  }

  protected drink = (potion: ItemKind | null | undefined): boolean => !!potion && this.use({ item: potion.key }, `item:${potion.key}`, "POTION", "SELF");

  protected mayUse = (kind: ItemKind) =>
    kind.level_required <= (this.client.sheet?.level ?? 1) && (!kind.vocations.length || kind.vocations.some((key) => this.client.line.includes(key)));

  /** Corpses that a spell of yours reaches. */
  protected corpses(): { x: number; y: number }[] {
    const { client } = this;
    const { x, y } = client.position();
    const now = performance.now();
    return [...client.corpses.values()].filter((it) => it.until > now && apart(x, y, it.x, it.y) <= CORPSE_REACH && client.sees(it.x, it.y));
  }

  /** Whether there is a corpse and room for another servant. */
  protected canWake(): boolean {
    const most = this.client.sheet?.servants;
    return !!most && this.client.servants().length < most && this.corpses().length > 0;
  }

  /** Whether one of the corpses would hurt somebody. Those that are still needed as servants stay. */
  protected bursts(spell: Spell): boolean {
    const { client } = this;
    if (client.servants().length < (client.sheet?.servants ?? 0)) return false;
    const monsters = [...client.others.values()].filter(({ info }) => info.monster && !info.dummy);
    return this.corpses().some((it) => monsters.some(({ info }) => apart(info.x, info.y, it.x, it.y) < spell.size));
  }

  /** Casts a haste spell again whenever it has run out. */
  protected keepFast(spell: Spell | undefined, now: number, spare: number): void {
    if (!spell || now < this.fastUntil || spell.mana_cost + spare > this.client.vitals[2]) return;
    if (this.use({ spell: spell.key }, spell.id, spell.group, "SELF")) this.hastening = spell;
  }

  /** Whether an attack spell reaches somebody, and if it hits an area, at least so many at once. */
  protected reachesWith(spell: Spell, foe: Entity, crowd: number): boolean {
    const { client } = this;
    const { x, y } = client.position();
    const far = apart(x, y, foe.info.x, foe.info.y);
    const around = (cx: number, cy: number, radius: number) =>
      [...client.others.values()].filter((entity) => (entity.info.monster || entity === foe) && apart(entity.info.x, entity.info.y, cx, cy) <= radius).length;
    if (spell.target === "AROUND") return far <= 1 && around(x, y, 1) >= crowd;
    if (spell.target === "CONE") return far <= 2 && around(foe.info.x, foe.info.y, 1) >= crowd;
    return far <= spell.range_tiles && (spell.target !== "SPOT" || around(foe.info.x, foe.info.y, 1) >= crowd) && client.sees(foe.info.x, foe.info.y);
  }
}

/** Whether a spell hits everybody in an area. */
export const isArea = ({ target }: Pick<Spell, "target">): boolean => target === "AROUND" || target === "SPOT" || target === "CONE";
