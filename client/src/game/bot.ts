// The bots: walking to a place, a cavebot with waypoints, one that finds its own
// hunting grounds, and one that does quests. They see what the player sees and
// send what a player would send, so the server treats them like anybody else.

import type { GuideLink, GuidePerson, GuideSpawn, ItemKind, Spell, Spot } from "../net/api";
import * as p from "../net/protocol";
import { duration } from "./analysis";
import { apart, type Atlas, findPath, type Open } from "./atlas";
import { approach, weaponRange } from "./chase";
import type { Entity, GameClient, Owned } from "./GameClient";
import { bestCave, type Cave, caves, outline, places, route, safeFrom, widen } from "./caves";
import { chestKey, type Ground, grounds, nextTask, patrol, TALK, type Task } from "./plans";
import { plainName, risk, threat } from "./strains";
import { itemLevel } from "../ui/tiers";

export type Mode = "off" | "walk" | "route" | "hunt" | "quests" | "stair";

export interface Waypoint extends Spot {
  /** Seconds to stand there and fight before going on. */
  stay: number;
}

export interface Settings {
  /** Heal below this percentage of health, refill below this one of mana, and go home below this one of health. 0 is never. */
  heal: number;
  mana: number;
  retreat: number;
  /** Keys of spells it leaves alone. */
  skip: string[];
  /** Key of the haste spell that it keeps going, or "" for none. */
  haste: string;
  /** Spells that hit an area are for this many monsters or more. */
  crowd: number;
  /** Whether it steps out of what is about to be hit and waits in front of it. Otherwise it goes on as if nothing was there. */
  dodge: boolean;
  /** Names of monsters it does not attack. */
  avoid: string[];
  loot: boolean;
  /** Whether it walks to town to sell what it found, and to buy potions and ammunition. */
  trips: boolean;
  /** Whether everything goes that is not locked, not better than what it wears, and not for a quest. Otherwise the rules below count. */
  everything: boolean;
  /** Whether it walks to town with full backpacks. Otherwise everything is sold where it stands, for a bit less. */
  town: boolean;
  /** Whether it keeps what craftsmen can use, and what was in the backpack before. Otherwise all plain loot is sold. */
  materials: boolean;
  /** Equipment that it found is sold up to this rarity. */
  rarity: number;
  /** Whether it buys backpacks with what is left, up to as many as somebody can own, when there was no room any more. */
  packs: boolean;
  /** How many potions of a kind to have after a trip. */
  stock: number;
  /** Whether it goes on after dying. */
  goOn: boolean;
  /** Whether to try bosses and dungeons for quests. */
  bosses: boolean;
  /** Keys of the quests it does. None: every quest it is ready for. */
  quests: string[];
  /** The room of the Endless Stair after which it leaves and begins again. 0: it goes on until it falls. */
  lastRoom: number;
  /** Where the cavebot goes: AUTO for one that suits the level, OWN for the waypoints below, or the key of a cave. */
  cave: string;
  /** Whether it walks the other floors of its cave as well, and fights everything there that it can take on. */
  floors: boolean;
  waypoints: Waypoint[];
}

export const AUTO = "auto";
export const OWN = "own";

export const DEFAULTS: Settings = {
  heal: 65, mana: 30, retreat: 25, skip: [], haste: "", crowd: 2, dodge: false, avoid: [], loot: true, trips: true, everything: true, town: false, materials: false, rarity: 2, packs: true, stock: 20, goOn: false, bosses: false, quests: [], lastRoom: 0, cave: AUTO, floors: true, waypoints: [],
}; // prettier-ignore

const SIGHT = 8;
/** More of something than anybody has. */
const MANY = 1_000_000;
/** As many kinds of things the server lets it keep. */
const MOST_KEPT = 60;
/** How far away a necromancer reaches a corpse, as their spells say. */
const CORPSE_REACH = 7;
/** In a cave that it is to empty it goes for everything it sees. */
const FAR_SIGHT = 12;
/** What the server says when a dungeon does not let you in, and how long to believe it. */
const CLOSED = /^You have cleared|^You cannot go there|^The way is sealed|is full\.|^You need|is for level|^At most/;
const CLOSED_MS = 30 * 60_000;
const PATH_MS = 400;
/** Whoever it cannot get to see for this long it leaves alone. */
const UNSEEN_MS = 15_000;
/** Without getting anywhere for this long, something is wrong. */
const STUCK_MS = 7000;
/** How many steps ahead to look for safe ground. */
const DODGE = 6;
const HANDS_OFF_MS = 2500;
const HIDE_MS = 45_000;
const LOOT_MS = 12_000;
/** How long to leave alone what did not work. */
const FORGET_MS = 20_000;
const MOST_ANSWERS = 12;
/** How much ammunition to buy. Whoever has gold for many full stacks buys a full one. */
const AMMO_STOCK = 200;
const RICH = 10;
/** What craftsmen use and is worth at least this much is rare. It is never sold. */
export const TREASURE = 300;
/** What has more slots than this is a backpack and not a bag. */
const BAG_ROOM = 8;
/** For so long after leaving a dungeon you can go back in without another key. The server allows a little more. */
const COME_BACK_MS = 270_000;
/** While it does quests with bosses: how often to ask which are there. */
const ASK_MS = 15_000;
/** What takes this long to come back, or never does in a dungeon, is not worth waiting for: it does something else and looks again later. */
const RARE_SECONDS = 300;
const LOOK_AGAIN_SECONDS = 600;
/** With less than this part of its room to sell it does not go to town: it would have to go again at once. */
const WORTH_A_TRIP = 0.1;
const MOST_DEATHS = 3;
/** Whoever kills nothing for this long in a room of the Endless Stair will not clear it. */
const HOPELESS_MS = 5 * 60_000;
/** Where to look for whoever is left in a room, from its middle. */
const CORNERS = [[0, 0], [7, 7], [7, -7], [-7, -7], [-7, 7]]; // prettier-ignore
/** How often to look for a better place to hunt. */
const CHOOSE_MS = 5 * 60_000;

const sameTiles = (a: Spot[], b: Spot[]) => a.length === b.length && a.every(({ x, y }) => b.some((other) => other.x === x && other.y === y));

interface Errand {
  spot: Spot;
  reach: number;
  /** Somebody to fight: it is close enough where it can hit them. */
  foe?: Entity;
  /** What for, for the player to read. */
  why: string;
  /** Called again and again once it is there. */
  arrived?: () => void;
  /** Called when there is no way. */
  failed?: () => void;
}

/** Whether it only differs from a plain one by its rarity and bonuses: nobody has put work into it. */
const asFound = ({ test, tier, enchants, craft }: Owned) => !test && !tier && !enchants.length && !!craft && !craft[0] && !craft[2] && !craft[4].length;
const improvedOrTest = (item: Owned) => item.test || !!item.tier || !!item.enchants.length || !!item.craft;

export class Bot {
  mode: Mode = "off";
  /** What it is doing, in words. */
  doing = "";
  settings: Settings = structuredClone(DEFAULTS);
  /** Set while a cavebot route is being recorded. */
  recording = false;
  started = 0;
  private readonly before = { xp: 0, gold: 0 };
  kills = 0;
  deaths = 0;

  private errand: Errand | null = null;
  private foe: Entity | null = null;
  private index = 0;
  private arrivedAt = 0;
  private round: Spot[] = [];
  ground: Ground | null = null;
  /** The cave that the cavebot has chosen, or was told to go to, and the waypoints there. */
  cave: Cave | null = null;
  private planned: Waypoint[] = [];
  /** What that round is for, and on which edition of the world. */
  private plannedOutline = "";
  private plannedAtlas: Atlas | null = null;
  private plannedFor = "";
  /** The names of what it hunts in its cave. */
  private prey = new Set<string>();
  private preyAt: readonly GuideSpawn[] = [];
  /** Dungeons that did not let it in or that it has emptied, by map, and until when. */
  private readonly barred = new Map<number, { until: number; why: string }>();
  /** The dungeon it is about to enter. */
  private entering: GuideLink | null = null;
  /** Whether there was anything to fight since it began to walk this floor of a dungeon. */
  private busy = false;
  /** Set after being somewhere else, so that it goes on at the closest waypoint. */
  private strayed = true;
  /** Where it was in its round on each side of a place with a tide, by map, and on which it was last. */
  private readonly sides = new Map<number, number>();
  private side = -1;
  /** Whether it has begun its round in the cave. Then it goes on where it was, or it would never get to the far end. */
  private begun = false;
  /** Waypoints it could not get to, one after the other. */
  private missed = 0;
  private chosenAt = 0;
  /** Lower after dying, so that it picks something easier. */
  private courage = 0;
  private home = false;
  /** Too dangerous to stay near, and where that was. */
  private feared: { spot: Spot; until: number } | null = null;
  private fearedName = "";
  private fleeing = false;
  /** Stays in town this long, so that it does not run into the same thing again. */
  private hideUntil = 0;
  private trip = false;
  /** Whom the player told it to fight, by clicking on them. */
  private chosen: Entity | null = null;
  private path: number[] = [];
  private pathFrom = "";
  private pathTo = "";
  private pathAt = 0;
  private moved = { at: 0, x: 0, y: 0 };
  private handsOff = 0;
  private fought = 0;
  private readonly loot = new Map<string, { x: number; y: number; at: number; tries: number }>();
  /** Things to leave alone until some time. */
  private readonly ignored = new Map<string | number, number>();
  private readonly skip = new Set<string>();
  /** What it wanted to sell, by id, and how often. What is still there then is better than what you wear: the server keeps that. */
  private readonly offered = new Map<number, number>();
  private readonly owned = new Map<string, number>();
  /** Every single thing it had when it started. */
  private had: ReadonlySet<number> = new Set();
  /** What it does not sell, and how many of it. */
  private precious = new Map<string, number>();
  /** What the server knows about trips to town, and what it should not sell. */
  private told = "";
  /** Set on a trip because there was no room any more. */
  private cramped = false;
  /** When it was in a dungeon last, by map. */
  private readonly insideAt = new Map<number, number>();
  private attempt: { id: number | string; at: number } | null = null;
  private acted = new Map<string, number>();
  private answers = 0;
  private talkingFor = "";
  private task: Task | null = null;
  /** While it does quests: maps that do not let it in, and until when, in seconds since 1970. */
  private readonly closed = new Map<number, number>();
  /** What was not at home, and when to look again. */
  private readonly missing = new Map<GuideSpawn, number>();
  /** When bosses are back, by name and place, as far as the server has said. */
  private readonly away = new Map<string, number>();
  /** Waypoints since it last fought what the quest wants. */
  private fruitless = 0;
  private lastHint = "";
  private readonly listeners = new Set<() => void>();
  private readonly stops: (() => void)[];

  constructor(private readonly client: GameClient) {
    this.stops = [
      client.on("effect", (event) => this.saw(event)),
      client.on("picked", (entity) => (this.chosen = entity)),
      client.on("hint", (text) => this.heard(text)),
      client.on("died", () => this.died()),
      client.on("place", () => (this.path = [])),
      client.on("closed", () => this.stop("The connection was lost.")),
      client.on("quests", () => (this.task = null)),
      client.on("board", () => this.learnBosses()),
    ];
  }

  destroy(): void {
    this.mode = "off";
    for (const stop of this.stops) stop();
  }

  onChange(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private changed(): void {
    for (const listener of this.listeners) listener();
  }

  get running(): boolean {
    return this.mode !== "off";
  }

  /** Where it is heading, for the map. */
  get goal(): Spot | null {
    return this.foe ? null : (this.errand?.spot ?? null);
  }

  /** The waypoint it is on the way to, counted from 0. */
  get stopNumber(): number {
    return this.index % Math.max(1, this.route.length);
  }

  /** The waypoints of the cavebot: those of its cave, or your own. */
  get route(): Waypoint[] {
    return this.settings.cave === OWN ? this.settings.waypoints : this.planned;
  }

  // Settings belong to the character, on this computer.

  load(characterId: number): void {
    this.place = `bot:${characterId}`;
    try {
      const saved = JSON.parse(localStorage.getItem(this.place) ?? "{}");
      this.settings = { ...structuredClone(DEFAULTS), ...(saved.waypoints?.length && { cave: OWN }), ...saved };
    } catch {
      this.settings = structuredClone(DEFAULTS);
    }
  }
  private place = "";

  change(changes: Partial<Settings>): void {
    this.settings = { ...this.settings, ...changes };
    if (changes.quests) this.task = null;
    try {
      if (this.place) localStorage.setItem(this.place, JSON.stringify(this.settings));
    } catch {
      // Then they are gone next time, but they work now.
    }
    this.changed();
  }

  addWaypoint({ slot, x, y }: Spot): void {
    if (this.mode === "route" && this.settings.cave !== OWN) return; // it is following others right now
    this.change({ cave: OWN, waypoints: [...this.settings.waypoints, { slot, x, y, stay: 0 }] });
  }

  record(on: boolean): void {
    this.recording = on;
    this.changed();
  }

  /** What it has earned since it started. */
  get earned(): { xp: number; gold: number; minutes: number } {
    const { client, before } = this;
    return { xp: (client.sheet?.xp ?? 0) - before.xp, gold: client.gold + client.bank - before.gold, minutes: (Date.now() - this.started) / 60_000 };
  }

  // --------------------------------------------------------- on and off

  async start(mode: Exclude<Mode, "off" | "walk">): Promise<void> {
    if (mode === "route" && this.settings.cave === OWN && !this.settings.waypoints.length) return this.say("Add a waypoint first.");
    this.reset(mode, "Looking around");
    this.before.xp = this.client.sheet?.xp ?? 0;
    this.before.gold = this.client.gold + this.client.bank;
    this.started = Date.now();
    this.kills = this.deaths = this.courage = 0;
    this.owned.clear();
    this.had = new Set(this.client.owned.keys());
    this.skip.clear();
    this.offered.clear();
    this.taken.clear();
    this.finished.clear();
    this.falls = this.topRoom = this.fruitlessRuns = 0;
    this.newRun();
    if (mode === "stair") this.client.askBosses(); // it knows the best room so far
    for (const { key } of this.client.owned.values()) this.owned.set(key, this.plain(key));
    await this.prepare();
  }

  /** Walks to a place, whichever map it is on. Any movement key ends it. */
  async walkTo(spot: Spot, reach = 0): Promise<void> {
    this.reset("walk", "Walking");
    this.errand = { spot, reach, why: "Walking", arrived: () => this.stop(""), failed: () => this.stop("There is no way there.") };
    await this.prepare();
  }

  /**
   * Walks to where you click in the world, and then does something there if that is wanted. A bot that
   * is running goes on with its own business afterwards.
   */
  lead(spot: Spot, reach = 0, then: () => void = () => undefined): void {
    const over = (why = "") => this.unlead(why);
    const errand: Errand = { spot, reach, why: "Walking", arrived: () => (over(), then()), failed: () => over("There is no way there.") };
    if (!this.running || this.mode === "walk") {
      this.reset("walk", "Walking");
      if (!this.client.atlas) void this.prepare();
    } else {
      this.led = true;
      this.foe = null;
      this.path = [];
      this.moved = { at: performance.now(), x: -1, y: -1 };
      this.say("Walking to where you clicked");
    }
    this.errand = errand;
  }

  /** Ends a walk to where you have clicked, also halfway. */
  unlead(why = ""): void {
    if (this.led) {
      this.led = false;
      this.errand = null;
      this.path = [];
      this.handsOff = performance.now() + HANDS_OFF_MS;
    } else if (this.mode === "walk") this.stop(why);
  }

  /** You have sent a running bot somewhere. */
  private led = false;

  private reset(mode: Mode, doing: string): void {
    this.mode = mode;
    this.led = false;
    this.doing = doing;
    this.errand = this.foe = this.ground = this.task = null;
    this.round = [];
    this.path = [];
    this.home = this.trip = this.fleeing = false;
    this.strayed = true;
    this.begun = false;
    this.index = this.missed = this.hideUntil = 0;
    this.plannedFor = "";
    this.entering = null;
    this.busy = false;
    this.barred.clear();
    this.closed.clear();
    this.missing.clear();
    this.away.clear();
    this.fruitless = 0;
    this.insideAt.clear();
    this.cramped = false;
    this.handsOff = this.answers = 0;
    this.loot.clear();
    this.ignored.clear();
    this.unseen.clear();
    this.moved = { at: performance.now(), x: -1, y: -1 };
    this.changed();
  }

  /** The guide is fetched anew every time, because staff may have changed the world. */
  private async prepare(): Promise<void> {
    const mode = this.mode;
    try {
      await this.client.loadAtlas();
    } catch {
      if (this.mode === mode) this.stop("The map of the world could not be loaded.");
      return;
    }
    if (mode !== "walk" && !this.client.atlas?.guide.bots) return this.stop("This server does not allow bots.");
    this.precious = this.wantedByPeople();
  }

  stop(why = "Stopped."): void {
    if (!this.running) return;
    const fighting = this.mode !== "walk";
    this.mode = "off";
    this.led = false;
    this.errand = this.foe = null;
    if (fighting) this.client.setTarget(null);
    this.doing = why;
    this.changed();
  }

  private say(text: string): void {
    if (text === this.doing) return;
    this.doing = text;
    this.changed();
  }

  /** What the player presses comes first. */
  steer(pressed: number | null): number | null {
    if (pressed !== null) {
      if (this.mode === "walk") this.stop("");
      this.led = false;
      this.handsOff = performance.now() + HANDS_OFF_MS;
      return pressed;
    }
    return this.running && (this.led || performance.now() >= this.handsOff) ? this.step() : null;
  }

  // ----------------------------------------------------------- thinking

  /** Called several times a second. */
  tick(): void {
    if (this.recording) this.watch();
    const { client } = this;
    this.tellTrips();
    if (!this.running || !client.atlas || client.travelling) return;
    if (this.mode === "walk") return;
    if (!client.sheet) return;
    const now = performance.now();
    for (const [key, until] of this.ignored) if (until < now) this.ignored.delete(key);
    for (const [id, since] of this.unseen) if (now - since > 2 * UNSEEN_MS) this.unseen.delete(id);
    const { slot } = client.here();
    if (client.atlas.guide.maps.find((map) => map.slot === slot)?.kind === "DUNGEON") this.insideAt.set(slot, now);
    this.settle(now);
    this.heal();
    this.wake();
    if (this.led || now < this.handsOff || !this.armed()) return;
    this.hasten(now);
    if (this.mode === "stair") this.lookUp(now);
    if (this.mode === "route") this.chooseCave(now); // first of all, because it decides what is worth a fight on the way
    const away = this.goHome() ?? this.walkOut();
    this.errand = away ?? this.fight(now) ?? this.collect(now) ?? this.shop() ?? this.next(now);
    if (away || this.trip) this.strayed = true;
    if (this.errand) {
      this.say(this.stuffed ? `${this.errand.why}. Your backpacks are full` : this.errand.why);
      if (this.there(this.errand)) {
        this.moved.at = now;
        this.errand.arrived?.();
      }
    }
  }

  private percent = (now: number, most: number) => (100 * now) / Math.max(1, most);

  private there({ spot, reach }: Errand): boolean {
    const here = this.client.here();
    return here.slot === spot.slot && apart(here.x, here.y, spot.x, spot.y) <= reach;
  }

  /** At most once in a while, so that the server has time to answer. */
  private seldom(what: string, ms: number, act: () => void): void {
    const now = performance.now();
    if (now - (this.acted.get(what) ?? -Infinity) < ms) return;
    this.acted.set(what, now);
    act();
  }

  private pass = (link: GuideLink): boolean => {
    const { client } = this;
    if (this.mode === "quests" && this.closed.has(link.to.slot) && client.here().slot !== link.to.slot) return false;
    const left = performance.now() - (this.insideAt.get(link.to.slot) ?? -Infinity);
    if (left < COME_BACK_MS && this.visiting.includes(link.to.slot)) return !this.barred.has(link.to.slot);
    if (link.level > (client.sheet?.level ?? 1)) return false;
    if (link.quest && client.quests.get(link.quest)?.state !== "DONE") return false;
    if (link.item && !client.spare(link.item)) return false;
    const into = client.atlas!.guide.maps.find(({ slot }) => slot === link.to.slot);
    if (this.inStair && link.to.slot === client.here().slot) return !this.trip && !this.leaving; // the way out is not through the next room
    if (this.mode === "stair" && into?.slot === client.atlas!.guide.stair?.slot) return true;
    if (into?.kind !== "DUNGEON" || client.here().slot === into.slot || this.mode === "walk") return true;
    if (this.mode === "quests") return this.brave;
    return this.visiting.includes(into.slot) && !this.barred.has(into.slot);
  };

  /** The floors of the place that it is told to empty: it may enter dungeons there. */
  private visiting: number[] = [];

  /** A dungeon that does not open is left out of the round. */
  private heard(text: string): void {
    this.lastHint = text;
    if (this.mode === "stair") this.heardInStair(text);
    const door = this.entering;
    if (!door || (this.mode !== "route" && this.mode !== "quests") || !CLOSED.test(text)) return;
    const here = this.client.here();
    if (here.slot === door.slot && apart(here.x, here.y, door.x, door.y) <= 1) this.bar(door.to.slot, text);
  }

  private bar(slot: number, why: string): void {
    this.barred.set(slot, { until: performance.now() + CLOSED_MS, why });
    this.entering = null;
    this.plannedFor = "";
    this.path = [];
    if (this.mode === "quests") this.another();
  }

  /** Something is not to be had now: it decides again what to do. */
  private another(): void {
    this.closed.clear();
    const [now, clock] = [Date.now() / 1000, performance.now()];
    for (const [slot, { until }] of this.barred) {
      if (until > clock) this.closed.set(slot, now + (until - clock) / 1000);
      else this.barred.delete(slot);
    }
    // What the server says about a dungeon is exact.
    const { atlas, board } = this.client;
    for (const [, , map, , , until, , dungeon] of board?.bosses ?? []) {
      const slot = dungeon && until > now ? atlas?.guide.maps.find(({ name }) => name === map)?.slot : undefined;
      if (slot !== undefined) this.closed.set(slot, until);
    }
    this.task = null;
  }

  private learnBosses(): void {
    const before = new Set(this.away.keys());
    this.away.clear();
    const dungeons = this.client.atlas?.guide.maps.filter(({ kind }) => kind === "DUNGEON").map(({ name }) => name) ?? [];
    for (const [name, , map, x, y, until, , dungeon] of this.client.board?.bosses ?? []) {
      // In a dungeon only your own lock counts: everybody else has another copy of it.
      if (until && (dungeon || !dungeons.includes(map))) this.away.set(`${name} ${map} ${x},${y}`, until);
    }
    // It has appeared, perhaps because nobody stood in its place any more.
    for (const spawn of this.missing.keys()) if (before.has(this.lair(spawn)) && !this.away.has(this.lair(spawn))) this.missing.delete(spawn);
    if (this.mode === "quests") this.another();
  }

  /** When what lives somewhere is there again, in seconds since 1970. */
  private back = (spawn: GuideSpawn): number => Math.max(this.away.get(this.lair(spawn)) ?? 0, this.missing.get(spawn) ?? 0);

  /** The bosses that keep the door to the last one of a great quest closed. */
  private first = (monster: string): string[] => {
    const { monsters } = this.client.atlas!.guide;
    const ordeal = this.client.board?.ordeals.find(({ final }) => final === monsters[monster]?.name);
    const left = new Set(ordeal?.bosses.filter(([, beaten]) => !beaten).map(([name]) => name));
    return left.size ? Object.keys(monsters).filter((key) => monsters[key].boss && left.has(monsters[key].name)) : [];
  };

  private lair({ slot, x, y, monster }: GuideSpawn): string {
    const { maps, monsters } = this.client.atlas!.guide;
    return `${monsters[monster].name} ${maps.find((map) => map.slot === slot)?.name} ${x},${y}`;
  }

  /** What keeps it from a place, for the player to read. */
  obstacle(cave: Cave): string {
    const { client } = this;
    const { atlas } = client;
    if (!atlas) return "";
    const closed = cave.floors.map((slot) => this.barred.get(slot)?.why).find(Boolean);
    if (closed) return closed;
    let here = client.here();
    for (let i = 0; i < 8 && here.slot !== cave.slot; i++) {
      const link = atlas.way(here, cave.spawns.find(({ slot }) => slot === cave.slot)!, 2)?.link;
      if (!link) break;
      if (link.level > (client.sheet?.level ?? 1)) return `You need level ${link.level} to go there.`;
      if (link.quest && client.quests.get(link.quest)?.state !== "DONE") return `First do the quest ${atlas.guide.quests.find(({ key }) => key === link.quest)?.name ?? link.quest}.`;
      if (link.item && !client.spare(link.item)) return `You need this to go there: ${client.kinds.get(link.item)?.name ?? link.item}.`;
      here = link.to;
    }
    return "There is no way there for you.";
  }

  /** The floors of its cave that it cannot get to now. */
  get closedFloors(): { slot: number; why: string }[] {
    const { cave, client } = this;
    if (!cave?.whole || !client.atlas) return [];
    const { links, quests } = client.atlas.guide;
    return cave.floors
      .filter((slot) => !this.planned.some((stop) => stop.slot === slot))
      .map((slot) => {
        const quest = links.find((link) => link.to.slot === slot && link.quest && client.quests.get(link.quest)?.state !== "DONE")?.quest;
        return { slot, why: this.barred.get(slot)?.why ?? (quest ? `First do the quest ${quests.find(({ key }) => key === quest)?.name ?? quest}.` : "") };
      });
  }

  // ------------------------------------------------------------- health

  private spells(effect: string): Spell[] {
    const level = this.client.sheet?.level ?? 1;
    const magic = this.client.sheet?.skills[p.SKILLS.indexOf("Magic")][0] ?? 0;
    return [...this.client.spells.values()]
      .filter((s) => s.effect === effect && s.level_required <= level && s.magic_required <= magic && this.client.mastered(s) && !this.settings.skip.includes(s.key))
      .sort((a, b) => b.level_required - a.level_required);
  }

  /** Uses a spell or potion. Returns whether it was worth a try. */
  private use(step: { spell: string } | { item: string }, id: number | string, group: string, aim: "SELF" | "CURRENT_TARGET"): boolean {
    if (this.attempt || this.ignored.has(id) || this.client.cooldown({ id, group })) return false;
    this.attempt = { id, at: performance.now() };
    this.client.useHotkey({ first: false, steps: [{ ...step, aim }] });
    return true;
  }

  /** Whether the last spell or potion worked. If it was refused, only the server knows why, so it is left alone for a while. */
  private settle(now: number): void {
    if (!this.attempt) return;
    if (this.client.cooldown({ id: this.attempt.id, group: "" })) {
      if (this.attempt.id === this.hastening?.id) this.fastUntil = this.attempt.at + this.hastening.duration_ms;
      this.attempt = null;
    }
    else if (now - this.attempt.at > 700) {
      this.ignored.set(this.attempt.id, now + 5000);
      this.attempt = null;
    }
  }

  private potion(effect: "HEAL" | "MANA", missing: number): ItemKind | null {
    const { client } = this;
    const known = [...client.kinds.values()].filter((kind) => kind.kind === "POTION" && kind.use?.effect === effect && this.mayUse(kind) && client.count(kind.key) > 0);
    known.sort((a, b) => a.use!.power - b.use!.power);
    return known.findLast((kind) => kind.use!.power <= missing) ?? known[0] ?? null;
  }

  private mayUse = (kind: ItemKind) =>
    kind.level_required <= (this.client.sheet?.level ?? 1) && (!kind.vocations.length || kind.vocations.some((key) => this.client.line.includes(key)));

  private heal(): void {
    const [hp, maxHp, mp, maxMp] = this.client.vitals;
    const health = this.percent(hp, maxHp);
    if (health < this.settings.heal) {
      const spell = this.spells("HEAL").find((s) => s.mana_cost <= mp && !this.client.cooldown(s) && !this.ignored.has(s.id));
      const potion = this.potion("HEAL", maxHp - hp);
      const drink = () => !!potion && this.use({ item: potion.key }, `item:${potion.key}`, "POTION", "SELF");
      if (health < this.settings.heal * 0.6 && drink()) return;
      if (spell && this.use({ spell: spell.key }, spell.id, spell.group, "SELF")) return;
      if (!spell && drink()) return;
    }
    if (this.percent(mp, maxMp) < this.settings.mana) {
      const potion = this.potion("MANA", maxMp - mp);
      if (potion) this.use({ item: potion.key }, `item:${potion.key}`, "POTION", "SELF");
    }
  }

  /** Corpses that a spell of yours reaches. */
  private corpses(): { x: number; y: number }[] {
    const { client } = this;
    const { x, y } = client.position();
    const now = performance.now();
    return [...client.corpses.values()].filter((it) => it.until > now && apart(x, y, it.x, it.y) <= CORPSE_REACH && client.sees(it.x, it.y));
  }

  /** For necromancers: as long as there is room for another servant, a corpse is woken. */
  private wake(): void {
    const { client } = this;
    const most = client.sheet?.servants;
    if (!most || client.servants().length >= most || !this.corpses().length) return;
    const spell = this.spells("RAISE").find((s) => s.mana_cost + this.reserve() <= client.vitals[2] && !client.cooldown(s) && !this.ignored.has(s.id));
    if (spell) this.use({ spell: spell.key }, spell.id, spell.group, "SELF");
  }

  /** Whether one of the corpses would hurt somebody. Those that are still needed as servants stay. */
  private bursts(spell: Spell): boolean {
    const { client } = this;
    if (client.servants().length < (client.sheet?.servants ?? 0)) return false;
    const monsters = [...client.others.values()].filter(({ info }) => info.monster && !info.dummy);
    return this.corpses().some((it) => monsters.some(({ info }) => apart(info.x, info.y, it.x, it.y) < spell.size));
  }

  /** Casts the chosen haste spell again whenever it has run out, if enough mana for healing is left. */
  private hasten(now: number): void {
    const { client, settings } = this;
    if (!settings.haste || now < this.fastUntil) return;
    const spell = this.spells("HASTE").find(({ key }) => key === settings.haste);
    if (!spell || spell.mana_cost + this.reserve() > client.vitals[2]) return;
    if (this.use({ spell: spell.key }, spell.id, spell.group, "SELF")) this.hastening = spell;
  }
  private hastening: Spell | null = null;
  private fastUntil = 0;

  /** The mana that is kept for healing. */
  private reserve = (): number => Math.min(this.client.vitals[3] * 0.4, this.spells("HEAL").at(-1)?.mana_cost ?? 0);

  private town(): Spot | null {
    const { atlas } = this.client;
    const here = this.client.here();
    const known = (atlas?.guide.towns ?? []).map((town) => ({ town, steps: atlas!.way(here, town, 2, this.pass)?.steps ?? Infinity }));
    return known.filter(({ steps }) => steps < Infinity).sort((a, b) => a.steps - b.steps)[0]?.town ?? null;
  }

  private goHome(): Errand | null {
    if (this.inStair) return null; // to die there costs nothing, and to leave ends the run just the same
    const [hp, maxHp, mp, maxMp, , safe] = this.client.vitals;
    const health = this.percent(hp, maxHp);
    if (!this.home && health < this.settings.retreat && !safe) {
      this.home = true;
      this.foe = null;
      this.client.setTarget(null);
    }
    const danger = !safe && this.danger();
    if (danger) {
      this.fearedName = danger.name;
      this.feared = { spot: danger.spot, until: performance.now() + 10 * 60_000 };
      this.home = this.fleeing = true;
      this.hideUntil = performance.now() + HIDE_MS;
      this.ground = null;
      this.client.setTarget(null);
    }
    if (safe) this.fleeing = false;
    if (!this.home) return null;
    if (!this.fleeing && performance.now() >= this.hideUntil && health >= 90 && this.percent(mp, maxMp) >= Math.min(60, this.settings.mana * 2)) {
      this.home = false;
      this.trip = this.settings.trips; // whatever it ran out of
      return null;
    }
    const spot = this.town();
    const wait = Math.ceil((this.hideUntil - performance.now()) / 1000);
    const why = !safe ? (this.fleeing ? `Running from ${this.fearedName}, far too strong for you` : "Going home to recover")
      : wait > 0 ? `Hiding from ${this.fearedName}, far too strong for you. Hunting elsewhere in ${wait} s` : "Recovering in town"; // prettier-ignore
    return spot && { spot, reach: 2, why };
  }

  /** Something that would kill it, such as an infernal monster, if it is too close. */
  private danger(): { spot: Spot; name: string } | null {
    const { client } = this;
    const { x, y } = client.position();
    const asked = this.brave ? this.wanted() : null;
    const near = [...client.others.values()].find((entity) => {
      const { info } = entity;
      if (entity === this.chosen || apart(info.x, info.y, x, y) > 6) return false;
      if (!info.strain && this.hunts(info)) return false; // it came here for that
      if (info.boss && asked?.has(plainName(info))) return false;
      return !!(info.boss || info.strain) && risk(info) > this.strongest() + 12;
    });
    return near ? { spot: client.spotOf(near.info.x, near.info.y), name: near.info.name } : null;
  }

  // -------------------------------------------------------------- fights

  /** Puts new arrows on. Returns false if there is nothing left to shoot and no way to get more. */
  private armed(): boolean {
    const { client } = this;
    const worn = client.at(p.WORN);
    const weapon = client.kinds.get(worn.get(p.SLOTS.indexOf("MAIN_HAND"))?.key ?? "");
    const ammo = worn.get(p.SLOTS.indexOf("AMMO"));
    if (!weapon?.ammo) this.shoots = ""; // arrows beside a sword are of no use
    else if (ammo) this.shoots = ammo.key;
    if (!weapon?.ammo || ammo) return true;
    const more = [...client.at(p.BAG).values()].find((item) => client.kinds.get(item.key)?.slot === "AMMO" && client.kinds.get(item.key)?.ammo === weapon.ammo);
    if (more) this.seldom("reload", 1000, () => client.moveItem(more.id, p.WORN));
    else if (!this.settings.trips || !this.shoots || this.short({ key: this.shoots, to: this.quiver() }) <= 0) this.stop(`You have no ${weapon.ammo.toLowerCase()}s left.`);
    else this.trip = true;
    return this.running;
  }
  private shoots = "";

  private wanted(): Set<string> | null {
    if (this.mode === "quests" && this.task?.do === "hunt") {
      const { monsters } = this.client.atlas!.guide;
      return new Set(this.task.monsters.map((key) => monsters[key].name));
    }
    return this.mode === "quests" && this.task && this.task.do !== "train" && this.task.do !== "wait" ? new Set() : null;
  }

  private range(): number {
    return weaponRange(this.client);
  }

  /** Whether it is still on the way to its cave, where it only fights what comes close. */
  private passing(): boolean {
    if (this.trip) return true; // straight to town
    if (this.mode !== "route" || !this.cave) return false;
    const here = this.client.here();
    return !this.route.some((stop) => stop.slot === here.slot && apart(stop.x, stop.y, here.x, here.y) <= SIGHT * 2);
  }

  /** Whether it is in its cave for this one, however strong it is. */
  private hunts(info: p.EntityInfo): boolean {
    if (this.inStair) return true; // the way on is closed until all of them are dead
    return this.mode === "route" && !!this.cave?.floors.includes(this.client.here().slot) && (this.cave.whole || this.prey.has(plainName(info)));
  }

  private choose(now: number): Entity | null {
    const { client } = this;
    if (this.chosen && (!this.chosen.info.monster || client.others.get(this.chosen.info.id) !== this.chosen)) this.chosen = null;
    if (this.chosen) return this.chosen;
    const { x, y } = client.position();
    const wanted = this.wanted();
    const strongest = this.strongest() + 6;
    const passing = this.passing();
    const all = this.inStair || (this.mode === "route" && !!this.cave?.whole && this.cave.floors.includes(client.here().slot));
    const safe = all ? () => true : safeFrom(client.atlas!, client.here().slot, this.strongest(), this.preyAt);
    const lured = (x: number, y: number) => {
      const spot = client.spotOf(x, y);
      return !safe(spot.x, spot.y);
    };
    const others = [...client.others.values()];
    const monsters = others.filter((entity) => {
      const { info } = entity;
      if (!info.monster || info.dummy || this.ignored.has(info.id) || (this.settings.avoid.includes(plainName(info)) && !this.inStair)) return false;
      const far = apart(info.x, info.y, x, y);
      const asked = wanted?.has(plainName(info));
      const hunted = this.hunts(info);
      if (info.boss && !(asked && this.brave) && !hunted) return false;
      if (info.strain ? risk(info) > strongest + (all ? 6 : 0) && far > 1 : !hunted && threat(info) > strongest && far > 1) return false;
      if (far > 1 && !asked && lured(info.x, info.y)) return false; // it does not follow anything into the reach of a boss
      if (far > ((passing && entity !== this.foe) || (wanted && !asked) ? 2 : all ? FAR_SIGHT : SIGHT)) return false; // a fight it has begun it finishes
      // Somebody else is already fighting it.
      return !(info.hp < 1000 && far > 1 && others.some((o) => !o.info.monster && !o.info.npc && !o.info.echo && !o.info.servant && apart(o.info.x, o.info.y, info.x, info.y) <= 2));
    });
    // While its helpers protect a boss, nothing hurts it.
    const guarded = (entity: Entity) => !!client.fights.get(entity.info.id)?.guarded && monsters.some((other) => !other.info.boss);
    if (this.foe && monsters.includes(this.foe) && !guarded(this.foe)) return this.foe;
    monsters.sort((a, b) => Number(guarded(a)) - Number(guarded(b)) || apart(a.info.x, a.info.y, x, y) - apart(b.info.x, b.info.y, x, y) || a.info.hp - b.info.hp);
    for (const monster of monsters.slice(0, 4)) {
      if (this.reaches(monster, all ? FAR_SIGHT : SIGHT)) return monster;
      this.ignored.set(monster.info.id, now + 4000);
    }
    return null;
  }

  private hits({ info }: Entity, from = this.client.position()): boolean {
    return apart(from.x, from.y, info.x, info.y) <= this.range() && this.client.sees(info.x, info.y, from);
  }

  /**
   * The way to where it hits somebody. It does not go around half the cave for whoever is behind a wall: a way that
   * leads out of sight of them is no way, because there it would forget them. Its waypoints get there in time.
   */
  private reaches(foe: Entity, sight: number): boolean {
    if (this.hits(foe)) return true;
    const { client } = this;
    const { x, y } = foe.info;
    const way = approach(client, x, y, this.range(), this.free(), this.free(true));
    let at: [number, number] = [client.position().x, client.position().y];
    return !!way?.every((direction) => apart(...(at = client.ground.step(...at, direction)!), x, y) < sight);
  }

  /** Since when it cannot hit somebody it wants to fight. */
  private readonly unseen = new Map<number, number>();

  private fight(now: number): Errand | null {
    const { client } = this;
    if (client.vitals[5]) this.foe = null; // nobody can be attacked from a safe zone
    else this.foe = this.choose(now);
    const { foe } = this;
    if (!foe) return null;
    this.fought = now;
    this.busy = true;
    if (this.wanted()?.has(plainName(foe.info))) this.fruitless = 0;
    if (client.target !== foe) this.seldom("target", 250, () => client.setTarget(foe));
    this.cast(foe);
    const why = `Fighting ${foe.info.name}`;
    const spot = client.spotOf(foe.info.x, foe.info.y);
    if (this.hits(foe)) {
      this.unseen.delete(foe.info.id);
      return { spot, reach: SIGHT * 2, why };
    }
    const leave = () => {
      this.ignored.set(foe.info.id, performance.now() + FORGET_MS);
      this.unseen.delete(foe.info.id);
      this.foe = this.chosen = null;
    };
    if (!this.unseen.has(foe.info.id)) this.unseen.set(foe.info.id, now);
    else if (now - this.unseen.get(foe.info.id)! > UNSEEN_MS) {
      leave();
      return null;
    }
    return { spot, reach: 1, foe, why, failed: leave };
  }

  private cast(foe: Entity): void {
    const { client } = this;
    const { x, y } = client.position();
    const mana = client.vitals[2];
    const far = apart(x, y, foe.info.x, foe.info.y);
    const around = (cx: number, cy: number) => [...client.others.values()].filter(({ info }) => info.monster && apart(info.x, info.y, cx, cy) <= 1).length;
    const reserve = this.reserve();
    const usable = this.spells("DAMAGE").filter((s) => s.mana_cost + reserve <= mana && !client.cooldown(s) && !this.ignored.has(s.id));
    const isArea = (s: Spell) => s.target === "AROUND" || s.target === "SPOT" || s.target === "CONE";
    const spell = usable.find((s) => {
      if (s.target === "AROUND") return far <= 1 && around(x, y) >= this.settings.crowd;
      if (s.target === "CONE") return far <= 2 && around(foe.info.x, foe.info.y) >= this.settings.crowd;
      return far <= s.range_tiles && (!isArea(s) || around(foe.info.x, foe.info.y) >= this.settings.crowd) && client.sees(foe.info.x, foe.info.y);
    });
    const burst = this.spells("BURST").find((s) => s.mana_cost + reserve <= mana && !client.cooldown(s) && !this.ignored.has(s.id) && this.bursts(s));
    if (burst && this.use({ spell: burst.key }, burst.id, burst.group, "SELF")) return;
    if (spell && client.target === foe) this.use({ spell: spell.key }, spell.id, spell.group, "CURRENT_TARGET");
  }

  private saw(event: p.GameEvent): void {
    if (event[0] !== p.E_DEATH || !this.running || this.mode === "walk") return;
    const [, x, y] = event;
    const now = performance.now();
    if (this.foe && this.foe.info.x === x && this.foe.info.y === y) this.kills++;
    if (now - this.fought < 5000 && this.settings.loot) this.loot.set(`${x},${y}`, { x, y, at: now, tries: 0 });
  }

  private collect(now: number): Errand | null {
    const { client } = this;
    const most = this.stuffed ? 0 : 2; // without room only what goes on a stack can be had, so once is enough
    for (const [key, spot] of this.loot) {
      if (now - spot.at > LOOT_MS || spot.tries > most) this.loot.delete(key);
    }
    if (client.vitals[5] || this.cramped) return null;
    const { x, y } = client.position();
    const [next] = [...this.loot.values()].filter((spot) => client.piles.has(`${spot.x},${spot.y}`)).sort((a, b) => apart(a.x, a.y, x, y) - apart(b.x, b.y, x, y));
    if (!next) return null;
    const give = () => (next.tries = 9);
    return {
      spot: client.spotOf(next.x, next.y), reach: 1, why: "Picking up loot", failed: give,
      arrived: () => this.seldom("gather", 500, () => (next.tries++, client.gather())),
    }; // prettier-ignore
  }

  // --------------------------------------------------------------- trips

  /** What it never sells, and how many of it: what an unfinished quest wants, keys, and what craftsmen use if that is rare. */
  private wantedByPeople(): Map<string, number> {
    const { client } = this;
    const found = new Map<string, number>();
    const keep = (key: string, amount: number) => found.set(key, Math.max(amount, found.get(key) ?? 0));
    const walk = (value: unknown): void => {
      if (typeof value === "string") {
        if ((client.kinds.get(value)?.value ?? 0) >= TREASURE && client.kinds.get(value)?.kind === "GOODS") keep(value, Infinity);
        else if (client.kinds.has(value) && this.settings.materials) keep(value, Infinity);
      } else if (value && typeof value === "object") {
        for (const [key, inner] of Object.entries(value)) (walk(key), walk(inner));
      }
    };
    walk(client.workshop);
    for (const key of [client.workshop?.rarities?.scrap, client.workshop?.rarities?.essence]) if (key) keep(key, Infinity); // next to nothing for a merchant
    for (const [key, amount] of this.toDeliver()) keep(key, amount);
    for (const link of client.atlas!.guide.links) if (link.item) keep(link.item, Infinity);
    return found;
  }

  /** What has to be brought to somebody, for quests that are not done for good. */
  private toDeliver(): Map<string, number> {
    const found = new Map<string, number>();
    for (const quest of this.client.atlas!.guide.quests) {
      if (quest.repeat === "NEVER" && this.client.quests.get(quest.key)?.state === "DONE") continue;
      for (const goal of quest.stages.flat()) if (goal.kind === "DELIVER") found.set(goal.target, Math.max(goal.amount, found.get(goal.target) ?? 0));
    }
    return found;
  }

  /** How many of something it has that nobody has improved, in every backpack and worn. */
  private plain(key: string): number {
    const mine = [...this.client.owned.values()].filter((item) => item.key === key && item.place !== p.DEPOT);
    return mine.reduce((sum, item) => sum + (improvedOrTest(item) ? 0 : item.quantity), 0);
  }

  /** Whether it is rare equipment that may go: found on the way, not too rare, and not for later. */
  private spare(item: Owned): boolean {
    const kind = this.client.kinds.get(item.key)!;
    return !!kind.slot && asFound(item) && !this.had.has(item.id) && item.craft![1] <= this.settings.rarity && itemLevel(kind, item.craft) <= (this.client.sheet?.level ?? 1);
  }

  /** Whether everything is sold where it stands as soon as there is no room. */
  private get sellsHere(): boolean {
    const { full, percent } = this.client.autosell;
    return this.sellsAll && full && percent > 0 && !(this.settings.trips && this.settings.town && !this.ignored.has("trips"));
  }

  /** Whether there is no room, and not enough to sell to make some. */
  private get stuffed(): boolean {
    return !this.room && !this.trip && !this.sellsHere;
  }

  private tellTrips(): void {
    const { client } = this;
    const active = this.running && this.mode !== "walk" && !!client.atlas;
    const keeps = active && this.sellsHere ? [...this.needs()].slice(0, MOST_KEPT) : [];
    const hauls = active && !this.sellsHere;
    const told = hauls || keeps.length ? JSON.stringify([hauls, keeps]) : "";
    if (told === this.told) return;
    this.told = told;
    client.makeTrips(hauls, keeps);
  }

  /** How many slots are left. */
  private get room(): number {
    return Math.max(0, this.client.slots().length - this.client.at(p.BAG).size);
  }

  /** What it would buy again at once, the keys to where it goes, and while it does quests what they want. */
  private needs(): Map<string, number> {
    const keep = new Map(this.supplies().map(({ key, to }) => [key, to]));
    if (this.mode === "quests") for (const [key, amount] of this.toDeliver()) keep.set(key, Math.max(amount, keep.get(key) ?? 0));
    for (const link of this.client.atlas!.guide.links) if (link.item) keep.set(link.item, MANY);
    return keep;
  }

  private get sellsAll(): boolean {
    return this.settings.everything;
  }

  /** Everything that is not locked, but for what it needs and exercise weapons. */
  private all(): [item: Owned, quantity: number][] {
    const { client } = this;
    const keep = this.needs();
    return [...client.at(p.BAG).values()].flatMap((item): [Owned, number][] => {
      if (!client.kinds.get(item.key)?.value || client.kinds.get(item.key)?.exercise || item.test || client.isLocked(item)) return [];
      const kept = Math.min(item.quantity, keep.get(item.key) ?? 0);
      keep.set(item.key, (keep.get(item.key) ?? 0) - kept);
      return kept < item.quantity ? [[item, item.quantity - kept]] : [];
    });
  }

  /** All loot that nobody needs, with how many of the stack to sell. Equipment that was there before stays. */
  private goods(): [item: Owned, quantity: number][] {
    if (this.sellsAll) return this.all();
    const { client } = this;
    const left = new Map<string, number>();
    return [...client.at(p.BAG).values()].flatMap((item): [Owned, number][] => {
      const kind = client.kinds.get(item.key);
      if (!kind?.value || kind.gem || kind.exercise || client.isLocked(item) || (kind.kind !== "GOODS" && kind.kind !== "EQUIPMENT")) return [];
      if (kind.slot === "AMMO") return [];
      if (improvedOrTest(item)) return this.spare(item) ? [[item, 1]] : [];
      const before = kind.kind === "EQUIPMENT" || this.settings.materials ? (this.owned.get(item.key) ?? 0) : 0;
      const more = left.get(item.key) ?? this.plain(item.key) - Math.max(before, this.precious.get(item.key) ?? 0);
      const quantity = Math.min(item.quantity, more);
      left.set(item.key, more - Math.max(0, quantity));
      return quantity > 0 ? [[item, quantity]] : [];
    });
  }

  /** What to stock up on: the best potions it may drink that somebody sells, and what its weapon shoots. */
  private supplies(): { key: string; to: number }[] {
    const { client } = this;
    const sold = new Set(client.atlas!.guide.people.flatMap((npc) => npc.sells.map(([key]) => key)));
    const list: { key: string; to: number }[] = [];
    for (const effect of this.settings.stock ? (["HEAL", "MANA"] as const) : []) {
      const kinds = [...client.kinds.values()].filter((kind) => kind.kind === "POTION" && kind.use?.effect === effect && sold.has(kind.key) && this.mayUse(kind) && kind.use.cooldown_ms! < 2000);
      const best = kinds.sort((a, b) => b.use!.power - a.use!.power)[0];
      if (best) list.push({ key: best.key, to: this.settings.stock });
    }
    if (sold.has(this.shoots)) list.push({ key: this.shoots, to: this.quiver() });
    return list;
  }

  /** How much of its ammunition it should have after shopping. */
  private quiver(): number {
    const stack = this.client.kinds.get(this.shoots)?.max_stack ?? AMMO_STOCK;
    return this.client.gold >= RICH * stack * this.price(this.shoots) ? Math.max(stack, AMMO_STOCK) : AMMO_STOCK;
  }

  /** The best backpack for sale, and how many more of them it can own and pay for. */
  private storage(): { key: string; amount: number } | null {
    const { client } = this;
    if (!this.settings.packs || this.ignored.has("packs")) return null;
    const isPack = (key: string) => client.kinds.get(key)?.slot === "BACKPACK" && (client.kinds.get(key)?.room ?? 0) > BAG_ROOM;
    const offers = client.atlas!.guide.people.flatMap((npc) => npc.sells.filter(([key]) => isPack(key)));
    const [best] = offers.sort((a, b) => client.kinds.get(b[0])!.room! - client.kinds.get(a[0])!.room! || a[1] - b[1]);
    if (!best) return null;
    const mine = [...client.owned.values()].filter(({ key }) => isPack(key)).length;
    const amount = Math.min(p.MOST_PACKS - mine, Math.floor(client.gold / best[1]));
    return amount > 0 ? { key: best[0], amount } : null;
  }

  private price(key: string): number {
    const prices = this.client.atlas!.guide.people.flatMap((npc) => npc.sells.filter(([item]) => item === key).map(([, price]) => price));
    return Math.min(...prices);
  }

  /** How many of it to buy now, as far as the gold goes. */
  private short({ key, to }: { key: string; to: number }, price = this.price(key)): number {
    return Math.min(to - this.client.count(key), Math.floor(this.client.gold / price));
  }

  private shop(): Errand | null {
    const { client, settings } = this;
    if (!settings.trips || this.ignored.has("trips")) return null;
    const free = this.room;
    const goods = this.goods().filter(([item]) => (this.offered.get(item.id) ?? 0) < 3);
    if (this.inStair && !this.trip && !this.clear) return null;
    const empty = !this.inStair && !this.ignored.has("supplies") && this.supplies().some((supply) => client.count(supply.key) < supply.to / 10 && this.short(supply) >= supply.to / 2);
    if (!this.trip) {
      this.cramped = free <= 0 && !this.sellsHere && (goods.length >= client.slots().length * WORTH_A_TRIP || !!this.storage());
      this.trip = this.cramped || empty;
      if (!this.trip) return null;
      this.precious = this.wantedByPeople(); // quests and rules may have changed
    }
    const { guide } = client.atlas!;
    const here = client.here();
    const nearest = (people: GuidePerson[]) =>
      people
        .map((spot) => ({ spot, steps: client.atlas!.way(here, spot, TALK, this.pass)?.steps ?? Infinity }))
        .filter(({ steps }) => steps < Infinity)
        .sort((a, b) => a.steps - b.steps)[0]?.spot;
    const done = () => {
      this.trip = false;
      return null;
    };
    const giveUp = () => {
      this.trip = false;
      this.ignored.set("trips", performance.now() + 5 * 60_000);
    };
    /** Trades until there is nothing left to trade, or until it stops working. */
    const visit = (npc: GuidePerson, why: string, act: (id: number) => void): Errand => ({
      spot: npc, reach: TALK, why, failed: giveUp,
      arrived: () => {
        const person = [...client.others.values()].find(({ info }) => info.npc && info.name === npc.name);
        if (person) this.seldom("trade", 350, () => this.tooOften(`${why} ${client.gold}`, giveUp) || act(person.info.id));
      },
    }); // prettier-ignore
    const buyer = goods.length && nearest(guide.people.filter((npc) => npc.buys));
    if (buyer) return visit(buyer, "Selling loot", (id) => {
      const whole = goods.filter(([item, quantity]) => quantity === item.quantity);
      for (const [item] of whole) this.offered.set(item.id, (this.offered.get(item.id) ?? 0) + 1);
      if (whole.length) client.sellMany({ id }, whole.map(([item]) => item.id), this.sellsAll); // prettier-ignore
      else client.sell({ id }, goods[0][0].id, goods[0][1]);
    });
    if (goods.length && this.cramped) return (giveUp(), null); // nobody to sell to from here
    for (const supply of this.supplies()) {
      if (this.short(supply) <= 0 || (free <= 0 && !client.count(supply.key))) continue;
      const seller = nearest(guide.people.filter((npc) => npc.sells.some(([key]) => key === supply.key)));
      const amount = seller ? this.short(supply, seller.sells.find(([key]) => key === supply.key)![1]) : 0;
      if (amount > 0) return visit(seller!, "Buying supplies", (id) => client.buy({ id }, supply.key, Math.min(client.kinds.get(supply.key)?.max_stack ?? 1, amount)));
    }
    const pack = this.cramped && this.storage();
    const seller = pack && nearest(guide.people.filter((npc) => npc.sells.some(([key]) => key === pack.key)));
    if (pack && seller) {
      const why = `Buying backpacks, ${pack.amount} to go`;
      const enough = () => void this.ignored.set("packs", performance.now() + 10 * 60_000); // some may be in the depot
      return { spot: seller, reach: TALK, why, failed: enough, arrived: () => {
        const person = [...client.others.values()].find(({ info }) => info.npc && info.name === seller.name);
        if (person) this.seldom("trade", 350, () => this.tooOften(why, enough) || client.buy({ id: person.info.id }, pack.key, 1));
      } }; // prettier-ignore
    }
    this.cramped = false;
    const later = performance.now() + 5 * 60_000; // what it could not buy now it cannot buy in a moment either
    if (empty) this.ignored.set("supplies", later);
    if (pack && !seller) this.ignored.set("packs", later);
    return done();
  }

  // ------------------------------------------------------ what comes next

  private strongest(): number {
    return (this.client.sheet?.level ?? 1) + this.courage;
  }

  private next(now: number): Errand | null {
    if (this.mode === "route") return this.patrolCave(now);
    if (this.mode === "hunt") return this.hunt(now);
    if (this.mode === "stair") return this.climb();
    return this.quest(now);
  }

  /**
   * Picks the cave and its waypoints, again whenever the level is another one. Without a reason it stays
   * where it is. Returns false if there is none.
   */
  chooseCave(now = performance.now()): boolean {
    const { client, settings } = this;
    const { atlas } = client;
    if (!atlas || settings.cave === OWN) {
      this.cave = null;
      return !!settings.waypoints.length;
    }
    for (const [slot, { until }] of this.barred) if (until < now) this.barred.delete(slot);
    let shape = "";
    const round = (cave: Cave): Spot[] => {
      const left = { ...cave, floors: cave.floors.filter((slot) => !this.barred.has(slot)) };
      shape = outline(atlas, left, level, this.pass);
      // While nothing has changed it keeps its round, or it would begin again and again before it gets to the end.
      if (shape === this.plannedOutline && atlas === this.plannedAtlas && this.begun && this.planned.length) return this.planned;
      return route(atlas, here, left, level, this.pass);
    };
    const purpose = `${settings.cave} ${settings.floors} ${this.strongest()}`;
    if (this.plannedFor === purpose && now - this.chosenAt < CHOOSE_MS) return !!this.planned.length;
    this.plannedFor = purpose;
    this.chosenAt = now;
    const here = client.here();
    const level = this.strongest();
    let plan: { cave: Cave; round: Spot[] } | null = null;
    this.visiting = [];
    if (settings.cave === AUTO) {
      const feared = this.feared && this.feared.until > now ? this.feared.spot : null;
      const near = (cave: Cave) => !!feared && cave.slot === feared.slot && cave.spawns.some((s) => apart(s.x, s.y, feared.x, feared.y) <= s.radius + SIGHT * 2);
      plan = bestCave(atlas, here, level, this.pass, near) ?? bestCave(atlas, here, level, this.pass);
    } else {
      const cave = [...places(atlas), ...caves(atlas)].find(({ key }) => key === settings.cave);
      if (cave?.whole) this.visiting = cave.floors;
      plan = cave ? { cave, round: round(cave) } : null;
    }
    if (plan && settings.floors && !plan.cave.whole) {
      const cave = widen(atlas, plan.cave, level);
      this.visiting = cave.floors.filter((slot) => cave.spawns.some((spawn) => spawn.slot === slot));
      const wide = round(cave);
      if (wide.length) plan = { cave, round: wide };
    }
    [this.plannedOutline, this.plannedAtlas] = [plan?.round.length ? shape : "", atlas];
    const before = this.cave?.key;
    const old = this.route.length ? this.route[this.stopNumber] : null;
    this.cave = plan?.cave ?? null;
    this.preyAt = plan?.cave.spawns ?? [];
    this.prey = new Set(this.preyAt.map(({ monster }) => atlas.guide.monsters[monster].name));
    if (!plan || before !== plan.cave.key || !sameTiles(this.planned, plan.round)) {
      this.planned = (plan?.round ?? []).map((spot) => ({ ...spot, stay: 0 }));
      // If only a floor was added or left out, it goes on where it was.
      const same = before === plan?.cave.key ? this.planned.findIndex((stop) => stop.slot === old?.slot && stop.x === old.x && stop.y === old.y) : -1;
      this.sides.clear();
      if (same < 0) [this.strayed, this.begun] = [true, false];
      else this.index = same;
    }
    this.changed();
    return !!this.planned.length;
  }

  private patrolCave(now: number): Errand | null {
    if (!this.chooseCave(now)) {
      const { cave } = this;
      if (this.settings.cave === AUTO) this.stop("There is no cave for your level that I can get to.");
      else if (this.settings.cave === OWN) this.stop("Add a waypoint first.");
      else this.stop(cave ? this.obstacle(cave) : "That cave is not there any more.");
      return null;
    }
    if (this.missed > this.route.length) {
      const { cave } = this;
      const out = cave?.whole && !cave.floors.includes(this.client.here().slot);
      this.stop(out ? this.obstacle(cave) : "There is no way to the waypoints.");
      return null;
    }
    const errand = this.follow(this.route, now);
    if (!errand || !this.cave) return errand;
    const { slot } = this.client.here();
    const name = this.client.atlas!.guide.maps.find((map) => map.slot === slot)?.name;
    const inside = this.cave.floors.includes(slot);
    return { ...errand, why: inside ? `${name}, waypoint ${this.stopNumber + 1} of ${this.route.length}` : `Walking to ${this.cave.name}` };
  }

  /**
   * What is dead in a dungeon stays dead. So it walks a floor again until there is nobody left, and then
   * that floor is done. Returns whether to go on with the next waypoint.
   */
  private emptied(at: number): boolean {
    const { atlas } = this.client;
    const { slot } = this.planned[at];
    if (atlas!.guide.maps.find((map) => map.slot === slot)?.kind !== "DUNGEON" || this.planned[at + 1]?.slot === slot) return true;
    if (this.busy) {
      this.busy = false;
      this.index = this.planned.findIndex((stop) => stop.slot === slot);
      this.arrivedAt = 0;
      return false;
    }
    const next = this.planned.findIndex((stop, i) => i > at && stop.slot !== slot);
    this.index = Math.max(0, next); // the plan will be another one, but this waypoint is in it as well
    this.arrivedAt = 0;
    this.bar(slot, `${atlas!.guide.maps.find((map) => map.slot === slot)?.name} is empty.`);
    for (const [other, { why }] of this.barred) if (why.startsWith("The way is sealed")) this.barred.delete(other); // perhaps that was the last one
    return false;
  }

  /**
   * The tide closes one of two maps and opens the other. It goes on there where it was before, and passes
   * over the waypoints that are closed. Returns false if all of them are.
   */
  private withTide(stops: Spot[]): boolean {
    const { atlas } = this.client;
    const here = this.client.here();
    const shut = atlas!.otherSide(here.slot);
    if (shut === null) return true;
    if (stops.every((stop) => stop.slot === shut)) return false;
    if (this.side !== here.slot) {
      const at = this.index % stops.length;
      if (stops[at].slot === shut) {
        this.sides.set(shut, at);
        const before = this.sides.get(here.slot) ?? -1;
        const steps = stops.map((stop) => (stop.slot === here.slot ? (atlas!.way(here, stop, 1, this.pass)?.steps ?? Infinity) : Infinity));
        const closest = steps.indexOf(Math.min(...steps));
        if (stops[before]?.slot === here.slot) this.index = before;
        else if (steps[closest] < Infinity) this.index = closest;
        this.arrivedAt = 0;
      }
      this.side = here.slot;
    }
    return true;
  }

  private follow(stops: (Spot & { stay?: number })[], now: number): Errand | null {
    const { slot } = this.client.here();
    if (this.strayed && this.mode === "route" && this.cave && (this.begun || !this.cave.floors.includes(slot))) {
      if (!this.begun) this.index = 0; // so that it finishes each floor before the next
      this.strayed = false;
      this.arrivedAt = 0;
    } else if (this.strayed) {
      const { atlas } = this.client;
      const here = this.client.here();
      const steps = stops.map((stop) => atlas!.way(here, stop, 1, this.pass)?.steps ?? Infinity);
      this.index = steps.indexOf(Math.min(...steps));
      this.strayed = false;
      this.arrivedAt = 0;
    }
    if (!this.withTide(stops)) return { spot: this.client.here(), reach: 0, why: "Waiting for the tide" };
    const feared = this.mode === "route" && this.feared && this.feared.until > now ? this.feared.spot : null;
    const near = (stop: Spot) => !!feared && stop.slot === feared.slot && apart(stop.x, stop.y, feared.x, feared.y) <= SIGHT * 2;
    const shut = this.client.atlas!.otherSide(slot);
    if (!stops.every((stop) => near(stop) || stop.slot === shut)) while (near(stops[this.index % stops.length]) || stops[this.index % stops.length].slot === shut) this.index++;
    const at = this.index % stops.length;
    const stop = stops[at];
    const on = () => {
      this.index = at + 1;
      this.arrivedAt = 0;
      this.fruitless++;
    };
    return {
      spot: stop,
      reach: stop.stay ? 0 : 1,
      why: this.mode === "route" ? `Walking to waypoint ${at + 1}` : "Looking for monsters",
      failed: () => {
        this.missed++;
        on();
      },
      arrived: () => {
        this.missed = 0;
        this.begun = true;
        this.arrivedAt ||= now;
        if (now - this.arrivedAt < (stop.stay ?? 0) * 1000) return;
        if (this.mode !== "route" || !this.cave || this.emptied(at)) on();
      },
    };
  }

  /** Walks its rounds in the best place it knows, and looks for a better one from time to time. */
  private hunt(now: number, only?: string[]): Errand | null {
    const { atlas } = this.client;
    // For a quest it dares a little more, because there is no choice.
    const strongest = this.strongest() + (only ? 1 : 0);
    const purpose = `${only?.join()} ${strongest}`;
    const shut = atlas!.otherSide(this.client.here().slot);
    if (shut !== null && this.ground?.slot === shut) this.ground = null; // the tide has turned
    const there = (spawn: GuideSpawn) => !only || this.back(spawn) <= Date.now() / 1000;
    if (this.ground && !this.ground.spawns.some(there)) this.ground = null; // somebody else was faster
    if (!this.ground || now - this.chosenAt > CHOOSE_MS || this.groundFor !== purpose) {
      const here = this.client.here();
      const known = grounds(atlas!, here, strongest, this.pass, only && new Set(only), there);
      const open = known.filter((ground) => ground.slot !== shut);
      const all = open.length ? open : known;
      const feared = this.feared && this.feared.until > now ? this.feared.spot : null;
      const calm = feared && all.find(({ slot, spawns }) => slot !== feared.slot || spawns.every((s) => apart(s.x, s.y, feared.x, feared.y) > s.radius + SIGHT * 2));
      const best = calm ?? all[0];
      if (only && this.ground?.spawns[0] !== best?.spawns[0]) this.fruitless = 0;
      this.ground = best ?? null;
      this.groundFor = purpose;
      this.chosenAt = now;
      this.round = best ? patrol(atlas!, here, best, this.pass) : [];
      this.strayed = true;
    }
    if (only && this.ground && (!this.round.length || (this.fruitless > this.round.length && this.rare(this.ground)))) {
      for (const spawn of this.ground.spawns) this.missing.set(spawn, Date.now() / 1000 + LOOK_AGAIN_SECONDS);
      this.ground = this.task = null;
      return null;
    }
    if (!this.round.length) {
      if (only) {
        // It cannot be found after all.
        for (const spawn of atlas!.guide.spawns) if (only.includes(spawn.monster) && there(spawn)) this.missing.set(spawn, Date.now() / 1000 + LOOK_AGAIN_SECONDS);
        this.task = null;
        return null;
      }
      this.stop("There is nowhere to hunt that I dare to go.");
      return null;
    }
    const errand = this.follow(this.round, now);
    return errand && { ...errand, why: only ? errand.why : `Hunting ${this.ground!.names.join(", ")}` };
  }
  private groundFor = "";

  /** Whether nothing there comes back soon. */
  private rare({ slot, spawns }: Ground): boolean {
    return this.client.atlas!.guide.maps.find((map) => map.slot === slot)?.kind === "DUNGEON" || spawns.every(({ seconds }) => seconds >= RARE_SECONDS);
  }

  /** Whether it goes for bosses and into dungeons. A quest that was chosen is done with all it takes. */
  private get brave(): boolean {
    return this.settings.bosses || (this.mode === "quests" && this.settings.quests.length > 0);
  }

  /** The chosen quests that are still to do. */
  private get chosenQuests(): Set<string> {
    return new Set(this.settings.quests.filter((key) => !this.finished.has(key)));
  }

  /** Notes which of the chosen quests got done. Once all are, it stops: those that come back every day are not done twice. */
  private finishChosen(): boolean {
    const { client } = this;
    for (const key of this.settings.quests) {
      const mine = client.quests.get(key);
      if (mine && mine.state !== "DONE") this.taken.add(key);
      else if (mine && (this.taken.has(key) || mine.repeat === "NEVER")) this.finished.add(key);
    }
    if (this.chosenQuests.size) return false;
    this.stop(this.settings.quests.length === 1 ? "The quest you chose is done." : "The quests you chose are done.");
    return true;
  }
  /** Chosen quests that it has had since it started, and those that are done. */
  private readonly taken = new Set<string>();
  private readonly finished = new Set<string>();

  private quest(now: number): Errand | null {
    const { client } = this;
    if (this.settings.quests.length && this.finishChosen()) return null;
    if (this.brave) this.seldom("bosses", ASK_MS, () => client.askBosses());
    if (!this.task || now - this.plannedAt > 3000) {
      this.plannedAt = now;
      this.another();
      this.task = nextTask(client.atlas!, {
        spot: client.here(), level: client.sheet!.level, strongest: this.strongest() + 1, quests: client.quests, gold: client.gold, now: Date.now() / 1000,
        bosses: this.brave, only: this.chosenQuests, skip: this.skip, closed: this.closed, back: this.back, first: this.first, spare: (item) => client.spare(item), pass: this.pass, itemName: (key) => client.kinds.get(key)?.name ?? key,
      }); // prettier-ignore
    }
    const { task } = this;
    if (task.do === "stop") {
      this.stop(task.why);
      return null;
    }
    if (task.do === "train") {
      const errand = this.hunt(now);
      return errand && { ...errand, why: `${task.why}, until level ${task.level}` };
    }
    if (task.do === "wait") {
      const errand = this.hunt(now);
      return errand && { ...errand, why: `${task.why}, in ${duration(Math.max(0, task.until - Date.now() / 1000))}` };
    }
    if (task.do === "hunt") {
      const errand = this.hunt(now, task.monsters);
      return errand && { ...errand, why: task.why };
    }
    if (task.do === "visit") return { spot: task.spot, reach: 0, why: task.why, failed: () => (this.task = null) };
    if (task.do === "open") {
      const { spot, why } = task;
      const over = () => {
        this.skip.add(chestKey(spot));
        this.task = null;
      };
      return {
        spot, reach: 1, why, failed: over,
        arrived: () => {
          this.seldom("open", 1500, () => {
            if (this.opened === chestKey(spot)) return over(); // once is enough; what was in it is in the backpack now
            this.opened = chestKey(spot);
            const [x, y] = client.onPlane(spot);
            client.touch(x, y);
            setTimeout(() => (this.task = null), 800);
          });
        },
      }; // prettier-ignore
    }
    const { npc } = task;
    const name = task.do === "talk" ? task.quest.key : `buy ${task.item}`;
    const hopeless = () => {
      this.skip.add(name);
      this.task = null;
    };
    return {
      spot: npc, reach: TALK, why: task.why, failed: hopeless,
      arrived: () => {
        const person = [...client.others.values()].find(({ info }) => info.npc && info.name === npc.name);
        if (person) this.seldom("talk", 600, () => (task.do === "buy" ? this.purchase(task, person.info.id, hopeless) : this.converse(task, person.info.id, hopeless)));
      },
    }; // prettier-ignore
  }
  private plannedAt = 0;
  private opened = "";

  /** Counts how often something was tried, and gives up in the end. */
  private tooOften(what: string, hopeless: () => void): boolean {
    if (this.talkingFor !== what) {
      this.talkingFor = what;
      this.answers = 0;
    }
    if (++this.answers <= MOST_ANSWERS) return false;
    this.answers = 0;
    hopeless();
    if (this.lastHint) this.say(this.lastHint);
    return true;
  }

  private purchase(task: Extract<Task, { do: "buy" }>, id: number, hopeless: () => void): void {
    if (this.tooOften(`buy ${task.item}`, hopeless)) return;
    this.client.buy({ id }, task.item, Math.min(100, task.amount));
    this.task = null;
  }

  private converse({ quest }: Extract<Task, { do: "talk" }>, id: number, hopeless: () => void): void {
    const { client } = this;
    const mine = client.quests.get(quest.key);
    if (this.tooOften(`${quest.key} ${mine?.state} ${mine?.stage}`, hopeless)) return;
    if (client.npc?.id !== id) return client.talk(id);
    const offered = client.npc.choices.map(([choice]) => choice);
    const answer = [`finish:${quest.key}`, `give:${quest.key}`, `accept:${quest.key}`, `quest:${quest.key}`, ""].find((choice) => offered.includes(choice));
    if (answer === undefined) client.talk(id);
    else client.answer(client.npc, answer);
  }

  private died(): void {
    if (!this.running) return;
    this.deaths++;
    this.led = false;
    this.fastUntil = 0;
    this.foe = this.ground = null;
    this.path = [];
    this.home = false;
    this.loot.clear();
    if (this.mode === "stair" && this.inside) return this.fell();
    if (this.mode === "walk" || !this.settings.goOn) return this.stop("Stopped, because you died.");
    if (this.deaths >= MOST_DEATHS) return this.stop(`Stopped after dying ${this.deaths} times.`);
    this.courage -= 2;
    this.home = this.strayed = true; // recover first
  }

  // -------------------------------------------------- the Endless Stair

  /** The room it is in, counted from 1. 0 is none, or not known yet. */
  roomNumber = 0;
  /** The furthest room it has cleared since it started, and how often it fell. */
  topRoom = 0;
  falls = 0;
  /** Falls one after the other without a single room. */
  private fruitlessRuns = 0;
  private inside = false;
  /** Whether the way on is open, as far as it knows. */
  private clear = true;
  private leaving = false;
  /** Where it looks for whoever is left. */
  private corner = 0;
  /** When it last got further, by killing something or by going on. */
  private furtherAt = 0;
  private killsThen = 0;

  private newRun(): void {
    this.inside = this.leaving = false;
    this.clear = true;
    this.roomNumber = this.corner = 0;
    this.furtherAt = performance.now();
  }

  /** Whether it is on the Endless Stair to climb it. */
  private get inStair(): boolean {
    return this.mode === "stair" && this.client.here().slot === this.client.atlas?.guide.stair?.slot;
  }

  private heardInStair(text: string): void {
    const here = this.client.here();
    const door = this.entering;
    if (door && door.slot !== door.to.slot && door.to.slot === this.client.atlas?.guide.stair?.slot && here.slot === door.slot && CLOSED.test(text) && apart(here.x, here.y, door.x, door.y) <= 1) return this.stop(text);
    const [, room, what] = /^Room (\d+)(:| is clear)/.exec(text) ?? [];
    if (what) {
      this.roomNumber = Number(room);
      this.clear = what !== ":";
      this.corner = 0;
      this.furtherAt = performance.now();
      if (this.clear) {
        this.topRoom = Math.max(this.topRoom, this.roomNumber);
        this.fruitlessRuns = 0;
      }
      this.changed();
    } else if (text.startsWith("The way opens when")) this.clear = false;
  }

  /** Notes where it is, and leaves a room that it cannot clear. */
  private lookUp(now: number): void {
    if (!this.inStair) {
      if (this.inside) this.newRun();
      return;
    }
    if (!this.inside || this.kills !== this.killsThen) this.furtherAt = now;
    this.inside = true;
    this.missed = 0;
    this.killsThen = this.kills;
    const { lastRoom } = this.settings;
    if (now - this.furtherAt > HOPELESS_MS || (lastRoom && this.clear && this.roomNumber >= lastRoom)) this.leaving = true;
  }

  private walkOut(): Errand | null {
    const { stair, links } = this.client.atlas!.guide;
    if (!this.inStair || !this.leaving) return null;
    const out = links.find((link) => link.slot === stair!.slot && link.to.slot !== stair!.slot);
    this.foe = null;
    return out ? { spot: out.to, reach: 1, why: "Leaving the Endless Stair, to begin again" } : null;
  }

  private fell(): void {
    this.falls++;
    this.deaths--; // these cost nothing
    this.fruitlessRuns++;
    this.newRun();
    if (this.fruitlessRuns >= MOST_DEATHS) return this.stop(`Stopped: you fell ${MOST_DEATHS} times without clearing a room of the Endless Stair.`);
    this.home = true; // recover first, and go shopping
    this.changed();
  }

  /** Room after room, and from the first one again after it fell. It is called when there is nobody to fight in sight. */
  private climb(): Errand | null {
    const { client } = this;
    const { stair, links } = client.atlas!.guide;
    if (!stair) {
      this.stop("There is no Endless Stair in this world.");
      return null;
    }
    const spot = (x: number, y: number): Spot => ({ slot: stair.slot, x, y });
    if (!this.inStair) {
      const level = Math.min(...links.filter((link) => link.to.slot === stair.slot && link.slot !== stair.slot).map((link) => link.level));
      if (level > client.sheet!.level) {
        this.stop(`You need level ${level} for the Endless Stair.`);
        return null;
      }
      const failed = () => {
        if (++this.missed > MOST_DEATHS) this.stop("There is no way to the Endless Stair from here.");
      };
      return { spot: spot(stair.rooms[0][0], stair.rooms[0][1]), reach: 1, why: "Walking to the Endless Stair", failed };
    }
    const here = client.here();
    const far = ([x, y]: number[]) => apart(here.x, here.y, x, y);
    const [x, y] = stair.rooms.toSorted((a, b) => far(a) - far(b))[0];
    const gate = links.filter((link) => link.slot === stair.slot && link.to.slot === stair.slot).sort((a, b) => far([a.x, a.y]) - far([b.x, b.y]))[0];
    const room = this.roomNumber ? `Room ${this.roomNumber}` : "The Endless Stair";
    const elsewhere = () => void (this.corner = (this.corner + 1) % CORNERS.length);
    if (this.clear && gate) {
      // It stands in the gate already, and that takes nobody along who does not step onto it.
      if (far([gate.x, gate.y]) === 0) return { spot: spot(x, y), reach: 1, why: room };
      return { spot: gate, reach: 0, why: `${room} is clear, going on` };
    }
    const [dx, dy] = CORNERS[this.corner];
    return { spot: spot(x + dx, y + dy), reach: 2, why: `${room}: looking for the rest`, arrived: elsewhere, failed: elsewhere };
  }

  // ------------------------------------------------------------- walking

  /** Echoes do not stand in the way, but only you should wake one. */
  private occupied = (x: number, y: number): boolean => {
    for (const { info } of this.client.others.values()) if ((info.monster || info.npc || (info.echo && this.mode !== "walk")) && info.x === x && info.y === y) return true;
    return false;
  };

  /** The way to a tile on the plane, on the map you are on. */
  private find(x: number, y: number, reach: number, through = false): number[] | null {
    const here = this.client.position();
    const open = this.free(through);
    return findPath(this.client.ground, [here.x, here.y], [x, y], reach, (tx, ty) => (reach === 0 && tx === x && ty === y) || open(tx, ty));
  }

  /** Whether it can go somewhere on its way: not through doors, and not through others unless `through`. */
  private free(through = false): Open {
    const { client } = this;
    return (x, y) => {
      const spot = client.spotOf(x, y);
      return !client.atlas!.isDoor(spot.slot, spot.x, spot.y) && (through || !this.occupied(x, y));
    };
  }

  /** The next step towards the errand, or null to stand still. */
  private step(): number | null {
    const { client, errand } = this;
    if (!client.atlas || client.travelling) return null;
    const now = performance.now();
    const careful = this.settings.dodge && this.mode !== "walk";
    const out = careful ? this.dodge() : null;
    if (out !== null) {
      this.path = [];
      return out;
    }
    if (!errand) return null;
    if (this.there(errand)) {
      if (this.mode === "walk" || this.led) errand.arrived?.();
      return null;
    }
    const here = client.position();
    if (here.x !== this.moved.x || here.y !== this.moved.y) this.moved = { at: now, ...here };
    else if (now - this.moved.at > STUCK_MS) {
      this.moved.at = now;
      this.path = [];
      errand.failed?.();
      return null;
    }
    const from = `${here.x},${here.y}`;
    const to = `${errand.spot.slot},${errand.spot.x},${errand.spot.y},${errand.reach}`;
    if (!this.path.length || this.pathFrom !== from || this.pathTo !== to || this.blocked(here)) {
      if (now - this.pathAt < PATH_MS && this.pathTo === to && this.pathFrom === from) return null;
      this.pathAt = now;
      this.pathTo = to;
      this.pathFrom = from;
      this.path = this.leg(errand) ?? [];
    }
    const ahead = this.path.length ? client.ground.step(here.x, here.y, this.path[0]) : null;
    if (ahead && careful && client.isMarked(...ahead)) {
      this.moved.at = now; // waiting is not being stuck
      return null;
    }
    const direction = this.path.shift() ?? null;
    if (direction !== null) {
      const next = client.ground.step(here.x, here.y, direction);
      if (next) this.pathFrom = `${next[0]},${next[1]}`;
      // The last step onto a portal: whoever is somewhere else after that does not want to come back.
      const { slot, x, y } = errand.spot;
      if (next && (this.mode === "walk" || this.led) && client.atlas.isDoor(slot, x, y) && client.here().slot === slot && String(next) === String(client.onPlane(errand.spot))) errand.arrived?.();
    }
    return direction;
  }

  /** The first step to the closest ground that is not about to hurt, if this is. */
  private dodge(): number | null {
    const { client } = this;
    const { x, y } = client.position();
    if (!client.isMarked(x, y)) return null;
    const seen = new Set([`${x},${y}`]);
    let edge: [x: number, y: number, first: number | null][] = [[x, y, null]];
    for (let far = 0; far < DODGE && edge.length; far++) {
      const next: typeof edge = [];
      for (const [fromX, fromY, first] of edge) {
        for (let direction = 0; direction < 8; direction++) {
          const to = client.ground.step(fromX, fromY, direction);
          if (!to || seen.has(`${to}`) || this.occupied(...to)) continue;
          seen.add(`${to}`);
          if (!client.isMarked(...to)) return first ?? direction;
          next.push([...to, first ?? direction]);
        }
      }
      edge = next;
    }
    return null;
  }

  private blocked({ x, y }: { x: number; y: number }): boolean {
    const next = this.client.ground.step(x, y, this.path[0]);
    return !next || this.occupied(...next);
  }

  /** The path to the errand if it is on this map, or else to the way out. */
  private leg({ spot, reach, foe, failed }: Errand): number[] | null {
    const { client } = this;
    if (foe) {
      this.entering = null;
      const path = approach(client, foe.info.x, foe.info.y, this.range(), this.free(), this.free(true));
      if (!path) failed?.();
      return path;
    }
    const way = client.atlas!.way(client.here(), spot, reach, this.pass);
    if (!way) {
      failed?.();
      return null;
    }
    const { link } = way;
    this.entering = link;
    if (link?.tide) {
      this.moved.at = performance.now(); // waiting is not being stuck
      return null;
    }
    const [x, y] = client.onPlane(link ?? spot);
    const near = link ? (link.use ? 1 : 0) : reach;
    const { x: hx, y: hy } = client.position();
    if (link?.use && apart(hx, hy, x, y) <= 1) {
      this.seldom("climb", 1000, () => client.touch(x, y));
      return null;
    }
    const path = this.find(x, y, near);
    if (path) return path;
    // Monsters are in the way. Go up to them; whoever wants to fight will pick them.
    return this.find(x, y, near, true);
  }

  // ----------------------------------------------------------- recording

  /** Drops a waypoint every few steps while you show it the way. */
  private watch(): void {
    if (this.running || this.client.travelling) return;
    const here = this.client.here();
    const last = this.settings.waypoints.at(-1);
    if (last && last.slot === here.slot && apart(last.x, last.y, here.x, here.y) < 6) return;
    this.addWaypoint(here);
  }
}
