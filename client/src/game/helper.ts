// The helper: heals you, chooses whom you attack and casts your spells while you walk yourself. The cavebot does all of that
// on its own, by its own rules, so the helper waits while that runs.

import type { ItemKind, Spell } from "../net/api";
import { apart } from "./atlas";
import { Caster, isArea, percent } from "./caster";
import { weaponRange } from "./chase";
import type { Entity, GameClient } from "./GameClient";
import { plainName } from "./strains";

/** Does something below a percentage. With key "" the best there is, otherwise always the same. */
export interface Below {
  on: boolean;
  key: string;
  below: number;
}

/** One of your attack spells. */
export interface Shot {
  key: string;
  on: boolean;
  /** For those that hit an area: at least so many monsters at once. */
  many: number;
}

export interface HelperSettings {
  on: boolean;
  /** The three parts, each with a switch of its own. */
  healing: boolean;
  targeting: boolean;
  shooting: boolean;
  /** A healing spell, a stronger one for emergencies, a health potion and a mana potion. */
  heal: Below;
  rescue: Below;
  potion: Below;
  mana: Below;
  /** Healing members of your group. */
  friend: Below;
  /** Key of the haste spell that it keeps going, or "" for none. */
  haste: string;
  /** Whom it attacks first. */
  order: "near" | "weak" | "strong";
  /** How many tiles away. */
  reach: number;
  /** Names of monsters it leaves alone. */
  avoid: string[];
  bosses: boolean;
  /** Whether it attacks players who have attacked you. */
  rivals: boolean;
  /** What you have set about your attack spells, the first first. Spells that are not in it come after them. */
  shots: Shot[];
  /** Attack spells are only cast above this percentage of mana. */
  spare: number;
  /** For necromancers: whether it wakes corpses. */
  wake: boolean;
}

export const DEFAULTS: HelperSettings = {
  on: false, healing: true, targeting: true, shooting: true,
  heal: { on: true, key: "", below: 75 }, rescue: { on: false, key: "", below: 35 }, potion: { on: true, key: "", below: 50 }, mana: { on: true, key: "", below: 40 }, friend: { on: false, key: "", below: 60 },
  haste: "", order: "near", reach: 7, avoid: [], bosses: true, rivals: true, shots: [], spare: 25, wake: true,
}; // prettier-ignore

export const ORDERS: Record<HelperSettings["order"], string> = { near: "The nearest", weak: "The weakest", strong: "The strongest" };
/** So long after you have let go of a target, nobody else is chosen. */
const LEAVE_MS = 4000;
const AGAIN_MS = 250;
/** How many an area spell should hit, until you say otherwise. */
const MANY = 2;

export class Helper extends Caster {
  settings: HelperSettings = structuredClone(DEFAULTS);
  private place = "";
  /** Whom it has chosen itself. Anybody else was your choice, and stays. */
  private mine: Entity | null = null;
  private quietUntil = 0;
  private targetedAt = 0;
  private readonly listeners = new Set<() => void>();
  private readonly stops: (() => void)[];

  /** `busy` says whether the cavebot is at work. */
  constructor(
    client: GameClient,
    private readonly busy: () => boolean,
  ) {
    super(client);
    this.stops = [
      client.on("picked", (entity) => {
        this.mine = null;
        this.quietUntil = entity ? 0 : performance.now() + LEAVE_MS;
      }),
      client.on("died", () => (this.fastUntil = 0)),
    ];
  }

  destroy(): void {
    for (const stop of this.stops) stop();
  }

  onChange(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private changed(): void {
    for (const listener of this.listeners) listener();
  }

  /** Settings belong to the character, on this computer. */
  load(characterId: number): void {
    this.place = `helper:${characterId}`;
    try {
      this.settings = { ...structuredClone(DEFAULTS), ...JSON.parse(localStorage.getItem(this.place) ?? "{}") };
    } catch {
      this.settings = structuredClone(DEFAULTS);
    }
    if (this.settings.on) void this.allowed();
  }

  change(changes: Partial<HelperSettings>): void {
    this.settings = { ...this.settings, ...changes };
    if (changes.haste !== undefined) this.fastUntil = 0;
    if (changes.targeting === false || changes.on === false) this.letGo();
    try {
      if (this.place) localStorage.setItem(this.place, JSON.stringify(this.settings));
    } catch {
      // Then they are gone next time, but they work now.
    }
    if (changes.on) void this.allowed();
    this.changed();
  }

  /** Servers that do not allow bots do not allow this either. */
  private async allowed(): Promise<void> {
    await this.client.loadAtlas().catch(() => undefined);
    if (this.client.atlas && !this.client.atlas.guide.bots) this.change({ on: false });
  }

  /** Whether it waits, because the cavebot heals and fights by its own rules. */
  get waiting(): boolean {
    return this.settings.on && this.busy();
  }

  private letGo(): void {
    if (this.mine && this.client.target === this.mine) this.client.setTarget(null);
    this.mine = null;
  }

  /** Your attack spells in the order in which it tries them, with what you have set about each. */
  shots(): { spell: Spell; shot: Shot }[] {
    const known = this.known("DAMAGE").filter(({ group }) => group !== "POTION");
    const place = ({ key }: Spell) => (this.settings.shots.findIndex((shot) => shot.key === key) + 1 || Infinity);
    const sorted = [...known].sort((a, b) => (place(a) === place(b) ? 0 : place(a) - place(b)));
    return sorted.map((spell) => ({ spell, shot: this.settings.shots.find(({ key }) => key === spell.key) ?? { key: spell.key, on: true, many: isArea(spell) ? MANY : 1 } }));
  }

  /** What there is to choose from, for the window. */
  healers = (): Spell[] => this.known("HEAL").filter(({ target }) => target !== "FRIEND" || !this.known("HEAL").some((other) => other.target !== "FRIEND"));
  friendly = (): Spell[] => this.known("HEAL").filter(({ target }) => target === "FRIEND" || target === "AROUND");
  hastes = (): Spell[] => this.known("HASTE");
  drinks = (effect: "HEAL" | "MANA"): ItemKind[] => [...this.client.kinds.values()].filter((kind) => kind.kind === "POTION" && kind.use?.effect === effect && this.mayUse(kind)).sort((a, b) => b.use!.power - a.use!.power);

  tick(): void {
    const { client, settings } = this;
    if (!settings.on || this.busy() || !client.sheet || client.travelling) return;
    const now = performance.now();
    this.settle(now);
    if (settings.healing && this.heal(now)) return;
    if (settings.targeting) this.aim(now);
    if (settings.shooting) this.shoot();
  }

  // ------------------------------------------------------------- healing

  /** Returns whether it has just done something, which comes before every attack. */
  private heal(now: number): boolean {
    const { client, settings } = this;
    const [hp, maxHp, mp, maxMp] = client.vitals;
    const health = percent(hp, maxHp);
    const spell = ({ on, key, below }: Below) => {
      if (!on || health >= below) return false;
      const found = this.healers().find((s) => (!key || s.key === key) && this.can(s));
      return !!found && this.use({ spell: found.key }, found.id, found.group, "SELF");
    };
    const potion = ({ on, key, below }: Below, effect: "HEAL" | "MANA", share: number, missing: number) =>
      on && share < below && this.drink(key ? this.potions(effect).find((kind) => kind.key === key) : this.potion(effect, missing));
    if (spell(settings.rescue) || potion(settings.potion, "HEAL", health, maxHp - hp) || spell(settings.heal) || potion(settings.mana, "MANA", percent(mp, maxMp), maxMp - mp)) return true;
    if (this.mend()) return true;
    if (!client.vitals[5] && settings.haste) this.keepFast(this.hastes().find(({ key }) => key === settings.haste), now, this.reserve());
    return false;
  }

  /** Heals whoever in your group needs it most. */
  private mend(): boolean {
    const { client } = this;
    const { on, key, below } = this.settings.friend;
    if (!on) return false;
    const { x, y } = client.position();
    const members = new Set(client.party?.members.map(([id]) => id));
    const hurt = [...client.others.values()].filter(({ info }) => members.has(info.id) && info.hp / 10 < below).sort((a, b) => a.info.hp - b.info.hp);
    for (const { info } of hurt) {
      const spell = this.friendly().find(
        (s) => (!key || s.key === key) && this.can(s) && apart(x, y, info.x, info.y) <= (s.target === "AROUND" ? s.size : s.range_tiles) && client.sees(info.x, info.y),
      );
      if (spell) return this.attempting(spell.id, spell.group, () => client.castOn(spell, info.x, info.y));
    }
    return false;
  }

  /** Mana that attacks and haste leave for healing. */
  private reserve(): number {
    const { healing, heal, rescue } = this.settings;
    if (!healing || (!heal.on && !rescue.on)) return 0;
    return Math.min(this.client.vitals[3] * 0.4, this.healers().at(-1)?.mana_cost ?? 0);
  }

  // ------------------------------------------------------------- attacking

  private aim(now: number): void {
    const { client } = this;
    if (client.vitals[5]) return; // nobody can be attacked from a safe zone
    const { target } = client;
    if (target && target !== this.mine) return; // your own choice
    if (now < this.quietUntil || now - this.targetedAt < AGAIN_MS) return;
    const { x, y } = client.position();
    const hits = ({ info }: Entity) => apart(x, y, info.x, info.y) <= weaponRange(client) && client.sees(info.x, info.y);
    const found = this.choices();
    const first = found[0]?.info.monster === false ? found[0] : (found.find(hits) ?? found[0]);
    if (!first || first === target) return;
    if (target && found.includes(target) && first.info.monster && (hits(target) || !hits(first) || client.chase)) return; // it finishes what it has begun
    this.targetedAt = now;
    this.mine = first;
    client.setTarget(first);
  }

  /** Everybody it may attack, the first one first. */
  choices(): Entity[] {
    const { client, settings } = this;
    const { x, y } = client.position();
    const group = new Set(client.party?.members.map(([id]) => id));
    const others = [...client.others.values()];
    const strangers = others.filter(({ info }) => !info.monster && !info.npc && !info.echo && !info.servant && !group.has(info.id));
    const far = ({ info }: Entity) => apart(info.x, info.y, x, y);
    const found = others.filter((entity) => {
      const { info } = entity;
      if (far(entity) > settings.reach || !client.sees(info.x, info.y)) return false;
      if (!info.monster) return settings.rivals && client.pvp.foes.has(info.id) && client.fair(entity);
      if (info.dummy || (info.boss && !settings.bosses) || settings.avoid.includes(plainName(info))) return false;
      // Somebody else is already fighting it.
      return info.hp === 1000 || far(entity) <= 1 || !strangers.some((other) => apart(other.info.x, other.info.y, info.x, info.y) <= 2);
    });
    const value = ({ info }: Entity) => (settings.order === "weak" ? info.hp * info.level : settings.order === "strong" ? -info.level : 0);
    return found.sort((a, b) => Number(a.info.monster) - Number(b.info.monster) || value(a) - value(b) || far(a) - far(b) || Math.abs(a.info.id) - Math.abs(b.info.id));
  }

  private shoot(): void {
    const { client, settings } = this;
    if (client.vitals[5]) return;
    const reserve = Math.max(this.reserve(), (client.vitals[3] * settings.spare) / 100);
    if (settings.wake && this.canWake()) {
      const spell = this.known("RAISE").find((s) => this.can(s, this.reserve()));
      if (spell && this.use({ spell: spell.key }, spell.id, spell.group, "SELF")) return;
    }
    const { target } = client;
    if (!target || target.info.dummy || !(target.info.monster || client.fair(target))) return;
    const burst = this.known("BURST").find((s) => this.can(s, reserve) && this.bursts(s));
    if (burst && this.use({ spell: burst.key }, burst.id, burst.group, "SELF")) return;
    const next = this.shots().find(({ spell, shot }) => shot.on && this.can(spell, reserve) && this.reachesWith(spell, target, isArea(spell) ? shot.many : 1));
    if (next) this.use({ spell: next.spell.key }, next.spell.id, next.spell.group, "CURRENT_TARGET");
  }
}
