import { Analysis } from "./analysis";
import { type Aim, getGuide, getTicket, getWheel, getWorkshop, type GuideLink, type Hotkey, type ItemKind, listItems, type Spell, type Spot, type Step, type Wheel, type Workshop } from "../net/api";
import { type Arranged, arranged, type Pack, type Purpose } from "./packs";
import { canComeBack } from "./reconnect";
import * as p from "../net/protocol";
import type { Craft, Enchanted } from "../ui/tiers";
import { inWords } from "../ui/words";
import { type Art, loadArt, refreshArt } from "./art";
import { Atlas } from "./atlas";
import { CollisionMap, Glide, NOWHERE, Predictor, stepDuration } from "./movement";
import { type BattleOptions, inOrder, loadBattle, storeBattle } from "./battle";
import { loadChase, storeChase } from "./chase";
import { loadSecure, mayAttack, PEACE, type Pvp, pvpFrom, storeSecure } from "./pvp";
import type { Look } from "./worldmap";
import { blockedTiles, groundAt, inSight, objectAt, type WorldMap } from "./worldmap";

/** How a fight against a boss goes. Times are those of `performance.now()`. */
export interface Fight {
  phase: number;
  /** Its helpers protect it. */
  guarded: boolean;
  /** When it becomes enraged: 0 if it is, null if it never does. */
  rage: number | null;
  cast?: { name: string; from: number; until: number };
}

export interface Entity {
  info: p.EntityInfo;
  glide: Glide;
}

export interface ChatLine {
  key: number;
  /** "notice" is for everybody, "note" is about something you did. */
  channel: number | "notice" | "note";
  id?: number;
  name?: string;
  /** The staff role of whoever says it, such as "GM". */
  title?: string;
  /** For whom, if it is private. */
  to?: string;
  text: string;
}

/** A stack you own, in one slot of one place. */
export interface Owned {
  id: number;
  key: string;
  quantity: number;
  place: number;
  slot: number;
  /** Handed out by staff to try things: it cannot be sold, traded or left for others. */
  test: boolean;
  tier: number;
  enchants: Enchanted[];
  /** Refining, rarity and the like. Null for something plain. */
  craft: Craft;
}

const SOLD_AT_ONCE = 150;

/** What you sell without lifting a finger. */
export interface Honors {
  points: number;
  vip: number;
  mine: Record<string, number>;
  account: Record<string, number>;
  progress: Record<string, number>;
}

export interface AutoSell {
  /** 0 is off, 1 at merchants, 2 at once when you find it. */
  mode: number;
  /** All common equipment, on the list or not. */
  common: boolean;
  keys: ReadonlySet<string>;
  /** Of a merchant's price for what is sold at once. */
  percent: number;
  /** Whether better things go on by themselves. */
  wear: boolean;
  /** Whether everything that is not locked goes when there is no room left. */
  full: boolean;
  /** Whether what you wear can be seen on your character. */
  show: boolean;
  /** Ids of what you have locked: it is not sold, dropped or traded. */
  locked: ReadonlySet<number>;
}

export interface Pile {
  x: number;
  y: number;
  things: [id: number, key: string, quantity: number, tier: number, craft: Craft][];
}

/** A spell, or the use of an item. */
export interface Action {
  id: number | string;
  name: string;
  group: string;
  target: string;
  item?: string;
}

/** What using a potion, a rune or an exercise weapon is like, or null for anything else. */
export const itemAction = (kind: ItemKind | undefined): Action | null =>
  kind?.use
    ? {
        id: `item:${kind.key}`,
        name: kind.name,
        group: kind.kind === "POTION" ? "POTION" : "ATTACK",
        target: kind.use.target ?? "SELF",
        item: kind.key,
      }
    : kind?.exercise
      ? { id: `item:${kind.key}`, name: kind.name, group: "EXERCISE", target: "SELF", item: kind.key }
      : null;

/** Whether it can be used on somebody or something you choose. The others work at once. */
const canBeAimed = (kind: ItemKind | undefined): boolean => !!kind && (!!kind.exercise || (!!kind.use && (kind.kind === "POTION" || !["AROUND", "SELF"].includes(kind.use.target ?? "SELF"))));

interface Events {
  chat: ChatLine;
  ping: number;
  /** `again`: trying once more may help, because it was not the server's decision to keep you out. */
  closed: { reason: string; removed: boolean; again: boolean };
  announce: string;
  /** Your staff powers changed. */
  staff: void;
  hint: string;
  /** What you have looked at, in words. */
  seen: string;
  vitals: p.Vitals;
  look: void;
  sheet: p.Sheet;
  target: Entity | null;
  cooldown: void;
  aiming: Action | null;
  died: { killer: string; xpLost: number; level: number };
  /** Things to draw: hits, projectiles, warnings. */
  effect: p.GameEvent;
  /** The map was edited while we were playing. */
  map: void;
  atlas: void;
  ways: void;
  /** Somebody came into or left view. */
  others: void;
  /** Chasing was turned on or off. */
  chase: void;
  /** Something about fights between players changed. */
  pvp: void;
  /** Your items, your gold, or what an item is. */
  items: void;
  pile: void;
  npc: void;
  trade: void;
  depot: void;
  autosell: void;
  honors: void;
  bestiary: void;
  tracker: void;
  /** New sums for the analyser. */
  hunt: void;
  /** Somebody wants to trade with you, or have you in their group. */
  asked: { id: number; name: string; group: boolean };
  /** You are on another map now. */
  place: void;
  quests: void;
  party: void;
  guild: void;
  market: void;
  pets: void;
  /** What you know in the passive tree. */
  tree: void;
  /** You chose somebody to attack yourself, or nobody any more. */
  picked: Entity | null;
  /** What a boss is up to. */
  fight: void;
  board: void;
  result: p.FightResult;
  /** How it went at the smith or enchanter. */
  forged: { worked: boolean; text: string };
  /** You were promoted: spells and class have to be loaded again. */
  promoted: void;
}

/** Longest leftover time carried into the next step, so a stalled tab cannot bank steps. */
const MAX_CARRY_MS = 50;
/** The steps of others start on a tick of the server, so they come up to this much late. */
const LATE_STEP_MS = 60;

const RETRY_MS = 1500;
/** Marked ground counts as dangerous for a moment longer, because the news travels. */
const MARK_SPARE_MS = 150;
const TALK_RANGE = 3;

/** The connection and everything we know about the world around us. No rendering here. */
export class GameClient {
  readonly others = new Map<number, Entity>();
  /** What lies there dead and can be woken, by "x,y". */
  readonly corpses = new Map<string, { x: number; y: number; until: number }>();
  me!: Entity;
  vitals: p.Vitals = [1, 1, 0, 1, 200, true];
  sheet: p.Sheet | null = null;
  target: Entity | null = null;
  /** Whom the mouse points at in the battle list. */
  pointed: Entity | null = null;
  /** What to show in the battle list and to go through with the space bar. */
  battle: BattleOptions = loadBattle();
  /** Whether you walk after what you attack. */
  chase = loadChase();
  /** The rules for fights between players, and where you stand in them. */
  pvp: Pvp = PEACE;
  /** How the fights against bosses in view go, by id. */
  readonly fights = new Map<number, Fight>();
  /** Bosses and raids everywhere, once something has asked. */
  board: p.Board | null = null;
  /** Ground that is about to hurt or does, by "x,y", and until when. */
  readonly marked = new Map<string, number>();
  /** A spell waiting for the player to pick a tile. */
  aiming: Action | null = null;
  /** For staff: the powers that are switched on, and everything their roles allow. */
  modes: string[] = [];
  may: string[] = [];
  kinds = new Map<string, ItemKind>();
  /** What tiers and enchantments cost and do. */
  workshop: Workshop | null = null;
  readonly owned = new Map<number, Owned>();
  gold = 0;
  bank = 0;
  /** What the store takes. They belong to the whole account. */
  crowns = 0;
  /** What lies on the ground in view, by "x,y". */
  readonly piles = new Map<string, { x: number; y: number; icon: string }>();
  pile: Pile | null = null;
  npc: p.Npc | null = null;
  trade: p.Trade | null = null;
  /** The chest you opened. */
  depot: p.Tile | null = null;
  spells = new Map<string, Spell>();
  /** Your class and those before it, by key: what decides which items you can use. */
  line: string[] = [];
  readonly quests = new Map<string, p.Quest>();
  /** What to show over the heads of townspeople. */
  marks = new Map<number, p.Sign>();
  party: p.Party | null = null;
  guild: p.GuildNews = { guild: null, invitations: [] };
  pets: p.OwnPet[] = [];
  /** Learned nodes of the passive tree, with the attribute chosen for those that offer one. */
  passives: ReadonlyMap<number, number | null> = new Map();
  /** Gems in the sockets of the tree, by node. */
  augments: ReadonlyMap<number, string> = new Map();
  /** What you have achieved, by key and since when, and how far you are with the rest. */
  honors: Honors = { points: 0, vip: 0, mine: {}, account: {}, progress: {} };
  autosell: AutoSell = { mode: 0, common: false, keys: new Set(), percent: 0, wear: true, locked: new Set(), full: true, show: true };
  /** How your backpacks are arranged, as the server says. */
  private arrangement: Arranged[] = [];
  /** Everything you know about creatures, once something has asked. */
  bestiary: p.Bestiary | null = null;
  /** The creatures you follow, and the echo raid around you. */
  tracker: { rows: p.Followed[]; echo: p.EchoNews | null } = { rows: [], echo: null };
  /** What the analyser shows. */
  readonly analysis = new Analysis();
  /** Null while it is closed. */
  market: p.Market | null = null;
  /** The map you are on, and where on the plane it begins. Everything else is in places on the plane. */
  map!: WorldMap;
  origin: p.Tile = [0, 0];
  art!: Art;
  /** All maps and what is where, once something has asked for it. */
  atlas: Atlas | null = null;
  /** Ways between maps, with the name of where they lead, for the signs above portals. */
  ways: (GuideLink & { name: string })[] = [];

  /** What it takes to use ultimate spells. */
  private wheel: Wheel | null = null;

  private socket?: WebSocket;
  private predictor!: Predictor;
  private maps: p.MapInfo[] = [];
  /** Maps seen so far, by what identifies them. */
  private loaded = new Map<string, WorldMap>();
  /** Set until the map you are going to is there. */
  private arriving: Promise<void> | null = null;
  private trip = 0;
  private ready = new Map<number | string, { until: number; total: number }>(); // by spell id or group
  private lineKey = 0;
  private pinger?: number;
  private lastFrame = performance.now();
  /** Where you want to face, as soon as your step is done. */
  private facing: number | null = null;
  private closed = false;
  private listeners: { [K in keyof Events]: Set<(value: Events[K]) => void> } = {
    chat: new Set(),
    ping: new Set(),
    closed: new Set(),
    announce: new Set(),
    staff: new Set(),
    hint: new Set(),
    seen: new Set(),
    vitals: new Set(), look: new Set(),
    sheet: new Set(),
    target: new Set(),
    cooldown: new Set(),
    aiming: new Set(),
    died: new Set(),
    effect: new Set(),
    map: new Set(),
    atlas: new Set(),
    ways: new Set(),
    others: new Set(),
    chase: new Set(),
    pvp: new Set(),
    items: new Set(),
    pile: new Set(),
    npc: new Set(),
    trade: new Set(),
    depot: new Set(),
    autosell: new Set(),
    honors: new Set(),
    bestiary: new Set(),
    tracker: new Set(),
    hunt: new Set(),
    asked: new Set(),
    place: new Set(),
    quests: new Set(),
    party: new Set(),
    guild: new Set(),
    market: new Set(),
    pets: new Set(),
    tree: new Set(),
    picked: new Set(),
    fight: new Set(),
    board: new Set(),
    result: new Set(),
    forged: new Set(),
    promoted: new Set(),
  };

  on<K extends keyof Events>(event: K, listener: (value: Events[K]) => void): () => void {
    this.listeners[event].add(listener);
    return () => this.listeners[event].delete(listener);
  }

  private emit<K extends keyof Events>(event: K, value: Events[K]): void {
    for (const listener of this.listeners[event]) listener(value);
  }

  /** Resolves once the map is loaded and the world is ready to draw. */
  async connect(characterId: number): Promise<void> {
    const { ticket } = await getTicket(characterId);
    if (this.closed) throw new Error("Cancelled.");
    const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/game`);
    socket.binaryType = "arraybuffer";
    this.socket = socket;

    await new Promise<void>((resolve, reject) => {
      socket.onopen = () => socket.send(p.encode(p.C_HELLO, p.PROTOCOL_VERSION, ticket));
      socket.onclose = (event) => {
        clearInterval(this.pinger);
        const reason = event.reason || "The connection to the server was lost.";
        reject(new Error(reason));
        if (!this.closed) this.emit("closed", { reason, removed: event.code === p.CLOSE_REMOVED, again: canComeBack(event.code) });
      };
      socket.onmessage = (event) => {
        const message = p.decode(event.data);
        if (message[0] === p.S_WELCOME) {
          this.begin(message[1]);
          this.send(p.C_SECURE, loadSecure());
          resolve();
        } else this.receive(message);
      };
    });

    [this.art] = await Promise.all([loadArt(), this.loadKinds()]);
    this.arrive();
    while (this.arriving && !this.closed) await this.arriving; // the server may move us once more meanwhile
    if (this.closed) throw new Error("Cancelled.");
    const ping = () => this.send(p.C_PING, performance.now());
    this.pinger = window.setInterval(ping, 3000);
    ping();
  }

  private async loadKinds(): Promise<void> {
    const [kinds, workshop] = await Promise.all([listItems(), getWorkshop()]);
    this.kinds = new Map(kinds.map((kind) => [kind.key, kind]));
    this.workshop = workshop;
    this.lead();
    this.emit("items", undefined);
  }

  /** Shows what walks beside you and what you ride. Others hear of it from the server, you know it yourself. */
  private lead(): void {
    if (!this.me) return;
    const active = this.workshop?.pets.filter(({ key }) => this.pets.some((pet) => pet[0] === key && pet[4])) ?? [];
    this.me.info.pet = active.find(({ mount }) => !mount)?.look;
    this.me.info.mount = active.find(({ mount }) => mount)?.look;
    this.emit("pets", undefined);
  }

  /** The map you are on, or null if there is none any more. */
  get place(): p.MapInfo | null {
    const slot = Math.floor(this.predictor.x / p.SPAN);
    return this.maps.find((info) => info.slot === slot) ?? null;
  }

  /** Fetches the map around you and puts you on it. Until then nobody walks. */
  private arrive(): void {
    this.predictor.map = NOWHERE;
    const trip = ++this.trip;
    const current = () => trip === this.trip && !this.closed; // or we have moved on already
    this.arriving = this.fetchPlace(current).catch(async (error) => {
      if (!current()) return;
      if (!this.map) throw error; // not even in the game yet
      await new Promise((resolve) => setTimeout(resolve, RETRY_MS));
      if (current()) this.arrive();
    });
  }

  private async fetchPlace(current: () => boolean): Promise<void> {
    this.art = await loadArt();
    const info = this.place;
    if (!info) throw new Error("There is no such map.");
    const map = await this.loadMap(info);
    if (!current()) return;
    const { x, y } = this.predictor;
    this.map = map;
    this.origin = [x - (x % p.SPAN), y - (y % p.SPAN)];
    this.predictor.map = new CollisionMap(map.width, map.height, blockedTiles(map, this.art.tileset), ...this.origin);
    this.arriving = null;
    this.emit("map", undefined);
  }

  private async loadMap({ file, checksum }: p.MapInfo): Promise<WorldMap> {
    const known = this.loaded.get(checksum);
    if (known) return known;
    const response = await fetch(`/${file}?v=${checksum}`);
    if (!response.ok) throw new Error("The map could not be loaded.");
    const map: WorldMap = await response.json();
    this.loaded.set(checksum, map);
    return map;
  }

  /** Loads every map and where everything is, or brings it up to date. */
  async loadAtlas(): Promise<Atlas> {
    const { tileset } = this.art;
    const [guide, wheel, maps] = await Promise.all([
      getGuide(),
      getWheel(),
      Promise.all(
        this.maps.map(async (info): Promise<[number, CollisionMap]> => {
          const map = await this.loadMap(info);
          return [info.slot, new CollisionMap(map.width, map.height, blockedTiles(map, tileset))];
        }),
      ),
    ]);
    this.wheel = wheel;
    this.atlas = new Atlas(guide, new Map(maps));
    this.emit("atlas", undefined);
    return this.atlas;
  }

  /** Finds out where the portals lead. */
  async loadWays(): Promise<void> {
    const { links, maps } = await getGuide();
    this.ways = links.map((link) => ({ ...link, name: maps.find(({ slot }) => slot === link.to.slot)?.name ?? "" }));
    this.emit("ways", undefined);
  }

  /** The picture of any map, not only of the one you are on. */
  mapOf(slot: number): Promise<WorldMap> | null {
    const info = this.maps.find((map) => map.slot === slot);
    return info ? this.loadMap(info) : null;
  }

  // Places on the plane, and tiles of a map. Copies of a dungeon count as the original.

  spotOf = (x: number, y: number): Spot => ({ slot: Math.floor(x / p.SPAN), x: x % p.SPAN, y: y % p.SPAN });

  onPlane = ({ x, y }: Spot): p.Tile => [x + this.origin[0], y + this.origin[1]];

  here = (): Spot => this.spotOf(this.predictor.x, this.predictor.y);

  position = (): { x: number; y: number } => ({ x: this.predictor.x, y: this.predictor.y });

  get ground(): CollisionMap {
    return this.predictor.map;
  }

  /** While the next map is loading. */
  get travelling(): boolean {
    return !!this.arriving;
  }

  /** Whether no wall is between you, or another place, and a tile. */
  sees(x: number, y: number, from = this.position()): boolean {
    const [left, top] = this.origin;
    return inSight(this.map, this.art.tileset, from.x - left, from.y - top, x - left, y - top);
  }

  disconnect(): void {
    this.closed = true;
    clearInterval(this.pinger);
    this.socket?.close();
  }

  chat(channel: number, text: string): void {
    this.send(p.C_CHAT, channel, text.slice(0, p.MAX_CHAT_LENGTH));
  }

  whisper(name: string, text: string): void {
    this.send(p.C_WHISPER, name.trim().slice(0, 50), text.slice(0, p.MAX_CHAT_LENGTH));
  }

  setTarget(entity: Entity | null): void {
    if (entity === this.me) entity = null;
    this.target = entity;
    this.send(p.C_TARGET, entity?.info.id ?? 0);
    this.emit("target", entity);
  }

  /** What the player chose themselves. Choosing the same one again stops the attack. */
  pick(entity: Entity | null): void {
    this.setTarget(entity === this.target ? null : entity);
    this.emit("picked", this.target);
  }

  /** Goes through the battle list from top to bottom: monsters, and players who have attacked you. */
  targetNext(): void {
    const monsters = this.around().filter((entity) => entity.info.monster || (this.pvp.foes.has(entity.info.id) && this.fair(entity)));
    const index = this.target ? monsters.indexOf(this.target) : -1;
    if (monsters.length && monsters[(index + 1) % monsters.length] !== this.target) this.pick(monsters[(index + 1) % monsters.length]);
  }

  /** Everybody in view, as the battle list shows them. */
  around(): Entity[] {
    return inOrder([...this.others.values()], this.position(), this.battle, this.party?.members.map(([id]) => id) ?? []);
  }

  setBattle(change: Partial<BattleOptions>): void {
    this.battle = { ...this.battle, ...change };
    storeBattle(this.battle);
    this.emit("others", undefined);
  }

  /** Whether somebody is a player whom you can attack now. */
  fair = ({ info }: Entity): boolean => mayAttack(this.pvp, this.me.info.level, info, this.party?.members.map(([id]) => id) ?? []);

  /** With it on, you only hit players who have attacked you. */
  setSecure(on: boolean): void {
    storeSecure(on);
    this.pvp = { ...this.pvp, secure: on };
    this.send(p.C_SECURE, on);
    this.emit("pvp", undefined);
    this.explain(on ? "Secure mode is on: you only hit players who have attacked you." : "Secure mode is off: you hit every player you attack, and those your spells reach.");
  }

  setChase(on: boolean): void {
    this.chase = on;
    storeChase(on);
    if (on && !this.atlas) void this.loadAtlas().catch(() => undefined); // it knows where the doors are
    this.emit("chase", undefined);
    this.explain(on ? "You chase what you attack." : "You stand still while you attack.");
  }

  /** Changes how things are sold by themselves, or puts one kind on the list or takes it off. */
  setAutoSell({ mode = this.autosell.mode, common = this.autosell.common, key = "", on = false, full = this.autosell.full }: { mode?: number; common?: boolean; key?: string; on?: boolean; full?: boolean }): void {
    this.send(p.C_AUTOSELL, mode, common, key, on, full);
  }

  isLocked = (item: Pick<Owned, "id">): boolean => this.autosell.locked.has(item.id);

  /** Keeps things from being sold, dropped, traded, spent or replaced by themselves, or lets them go again. */
  lock(items: Pick<Owned, "id">[], on: boolean): void {
    if (items.length) this.send(p.C_LOCK, items.map(({ id }) => id), on);
  }

  /** Asks how far you are with your achievements. */
  askHonors(): void {
    this.send(p.C_HONORS);
  }

  /** Whether better things go on by themselves, "best": now, with everything you carry, and whether others see what you wear. */
  setOutfit(action: "on" | "off" | "best" | "show" | "hide"): void {
    this.send(p.C_OUTFIT, action);
  }

  /** Other clothes and colours, or null for those of your class. */
  putOn(outfit: Look | null): void {
    this.send(p.C_OUTFIT, "wear", outfit);
  }

  /** Tells the player something, the way the server does. */
  explain(text: string): void {
    this.emit("hint", text);
  }

  askBestiary(): void {
    this.send(p.C_BOOK);
  }

  /** Follows a creature, buys a mark or puts it on a creature, or chooses a favorite boss. */
  useBestiary(action: "track" | "buy" | "mark" | "favor", key: string, value = ""): void {
    this.send(p.C_BOOK, action, key, value);
  }

  askBosses(): void {
    this.send(p.C_BOSSES);
  }

  /** Whether standing on a tile is about to hurt, or does. */
  isMarked(x: number, y: number): boolean {
    return (this.marked.get(`${x},${y}`) ?? 0) > performance.now();
  }

  /** Puts points into a slice of the wheel of destiny. They are not the points for attributes. */
  fillSlice(attribute: number, points: number): void {
    this.send(p.C_WHEEL, attribute, points);
  }

  /** Takes all points out of the wheel again. */
  emptyWheel(): void {
    this.send(p.C_WHEEL);
  }

  spendPoints(attribute: number, points: number): void {
    this.send(p.C_SPEND, attribute, points);
  }

  /** Whether a spell or an item would work right now, as far as this side knows. */
  isReady({ spell, item }: Step): boolean {
    const level = this.sheet?.level ?? 1;
    if (spell) {
      const known = this.spells.get(spell);
      return !!known && level >= known.level_required && this.vitals[2] >= known.mana_cost && this.mastered(known) && !this.cooldown(known);
    }
    const kind = this.kinds.get(item!);
    if (!kind || !this.count(kind.key) || level < kind.level_required || (kind.vocations.length && !kind.vocations.some((key) => this.line.includes(key)))) return false;
    const action = itemAction(kind);
    return !action || !this.cooldown(action);
  }

  /** Which step of a button comes next: the first that is ready, or the very first, so that the server says what is missing. */
  nextStep = ({ steps }: Pick<Hotkey, "steps">): number => Math.max(0, steps.findIndex((step) => this.isReady(step)));

  /** Does the first step that is ready, or tries each in order. Steps still on cooldown are skipped. */
  useHotkey(hotkey: Pick<Hotkey, "steps" | "first">): void {
    for (const { spell, item, aim } of hotkey.first ? [hotkey.steps[this.nextStep(hotkey)]] : hotkey.steps) {
      const action = spell ? this.spells.get(spell) : itemAction(this.kinds.get(item!));
      if (action && !this.cooldown(action)) this.perform(action, aim);
      else if (item && !action) this.send(p.C_USE, item, null); // equipment goes on or comes off
    }
  }

  private perform(action: Action, aim: Aim): void {
    const aimable = action.target !== "SELF" && action.target !== "AROUND";
    if (aim === "CROSSHAIR" && aimable) this.setAiming(this.aiming?.id === action.id ? null : action);
    else this.act(action, aim === "SELF" && action.target === "FRIEND" ? [this.predictor.x, this.predictor.y] : null);
  }

  private act(action: Action, spot: p.Tile | null): void {
    if (action.item) this.send(p.C_USE, action.item, spot);
    else this.send(p.C_CAST, action.id, spot);
  }

  /** Casts a spell on a tile, whoever stands there. */
  castOn(spell: Action, x: number, y: number): void {
    this.act(spell, [x, y]);
  }

  setAiming(action: Action | null): void {
    if (action === this.aiming) return;
    this.aiming = action;
    this.emit("aiming", action);
  }

  /** Finishes a crosshair cast. */
  castAt(x: number, y: number): void {
    const { aiming, predictor } = this;
    // You drink it yourself, even if you have taken a step the server does not know of yet.
    const mine = aiming?.group === "POTION" && x === predictor.x && y === predictor.y;
    if (aiming && x >= 0 && y >= 0) this.act(aiming, mine ? null : [x, y]);
    this.setAiming(null);
  }

  /** Right click: you take it in hand, and the next left click uses it on what you point at. Whatever needs no target works at once. */
  useWith(item: Owned): void {
    const kind = this.kinds.get(item.key);
    const action = itemAction(kind);
    if (!action || !canBeAimed(kind)) this.useItem(item);
    else this.setAiming(this.aiming?.id === action.id ? null : action);
  }

  // ---------------------------------------------------------------- looking

  /** Both mouse buttons at once on somebody. The server knows more about them. */
  look({ info }: Entity): void {
    this.send(p.C_SEE, info.id);
  }

  /** And on a tile: what lies there, or else what it is. */
  lookAt(x: number, y: number): void {
    if (this.piles.has(`${x},${y}`)) return this.send(p.C_SEE, x, y);
    const [mapX, mapY] = [x - this.origin[0], y - this.origin[1]];
    const { objects, terrains } = this.art.tileset;
    const thing = objects[objectAt(this.map, mapX, mapY)];
    const ground = terrains[groundAt(this.map, mapX, mapY)];
    if (thing) this.see(`You see ${inWords(thing.label)}.`);
    else if (ground) this.see(`You see ${ground.label.toLowerCase()}.`);
  }

  /** Shows it, and keeps it in the chat to read again. */
  see(text: string): void {
    this.emit("seen", text);
    this.emit("chat", { key: ++this.lineKey, channel: "note", text });
  }

  // ------------------------------------------------------------------ items

  /** Your stacks in one place, by slot. */
  at(place: number): Map<number, Owned> {
    return new Map([...this.owned.values()].filter((item) => item.place === place).map((item) => [item.slot, item]));
  }

  count(key: string): number {
    let total = 0;
    for (const item of this.owned.values()) if (item.key === key && item.place !== p.DEPOT) total += item.quantity;
    return total;
  }

  /** How many you carry that a merchant or craftsman would take: nothing for testing, and nothing improved or locked. */
  spare(key: string): number {
    let total = 0;
    for (const item of this.loose()) if (item.key === key && !item.test && !item.tier && !item.enchants.length && !item.craft && !this.isLocked(item)) total += item.quantity;
    return total;
  }

  /** Whether the slice of the wheel is full that teaches an ultimate spell. */
  mastered({ mastery }: Spell): boolean {
    if (!mastery) return true;
    const points = this.sheet?.wheel[p.ATTRIBUTES.findIndex((name) => name.toUpperCase() === mastery)] ?? 0;
    return !!this.wheel && points >= this.wheel.full;
  }

  /** The backpacks and bags you have with you, as you arranged them, the one you wear first. The slots of each begin at its number times PACK_ROOM. */
  packs(): Pack[] {
    const worn = this.at(p.WORN).get(p.SLOTS.indexOf("BACKPACK"));
    const room = (pack: Owned) => Math.min(this.kinds.get(pack.key)?.room ?? 0, p.PACK_ROOM);
    const carried = [...this.at(p.PACKS)].map(([number, item]) => ({ number, item, room: room(item) }));
    return arranged([{ number: 0, item: worn, room: worn ? room(worn) : p.POCKETS }, ...carried], this.arrangement);
  }

  isPack = (item: Pick<Owned, "key"> | undefined): boolean => !!item && this.kinds.get(item.key)?.slot === "BACKPACK";

  /** Puts something into a backpack. Another backpack goes inside it, and keeps what is in it. */
  putInto(id: number, pack: Pack): void {
    const item = this.owned.get(id);
    if (!this.isPack(item)) this.moveItem(id, p.PACKS, pack.number);
    else if (id !== pack.item?.id) this.placePack(id, pack.item?.id ?? 0);
  }

  /** Puts a backpack inside another, or beside the others if that is 0: in front of the one given, or last. Takes it off or out of the depot for that. */
  placePack(id: number, inside: number, before = 0): void {
    if (this.owned.get(id)?.place !== p.PACKS) this.moveItem(id, p.BAG);
    this.send(p.C_PACKS, "place", id, inside, before);
  }

  namePack(id: number, name: string): void {
    this.send(p.C_PACKS, "name", id, name);
  }

  /** Says what a backpack is for. New things of that sort go there first. */
  dedicatePack(id: number, holds: Purpose): void {
    this.send(p.C_PACKS, "holds", id, holds);
  }

  /** Tidies one backpack. */
  sortPack(number: number): void {
    this.send(p.C_PACKS, "sort", number);
  }

  /** Puts everything into the backpacks that are for it, and tidies them all. */
  organise(): void {
    this.send(p.C_PACKS, "organise");
  }

  /** The numbers of all your inventory slots. */
  slots(): number[] {
    return this.packs().flatMap(({ number, room }) => Array.from({ length: room }, (_, i) => number * p.PACK_ROOM + i));
  }

  /** What you could give away: everything in your backpacks, and those of them that are empty. */
  loose(): Owned[] {
    const inside = [...this.owned.values()].filter((item) => item.place === p.BAG);
    const filled = new Set(inside.map((item) => Math.floor(item.slot / p.PACK_ROOM)));
    return [...inside, ...[...this.at(p.PACKS)].filter(([number]) => !filled.has(number)).map(([, item]) => item)];
  }

  /** Slot -1 lets the server choose, quantity 0 means all of it. */
  moveItem(id: number, place: number, slot = -1, quantity = 0): void {
    this.send(p.C_ITEM, id, place, slot, quantity);
  }

  /** Drink it, aim it, put it on or take it off. */
  useItem(item: Owned): void {
    const action = itemAction(this.kinds.get(item.key));
    if (action) this.perform(action, action.target === "SPOT" ? "CROSSHAIR" : "CURRENT_TARGET");
    else if (this.winsOver(item.key)) this.send(p.C_USE, item.key, null);
    else this.moveItem(item.id, item.place === p.WORN ? p.BAG : p.WORN);
  }

  /** Uses one of a kind, wherever it is. */
  useKind(key: string): void {
    this.send(p.C_USE, key, null);
  }

  /** Whether using it wins over a pet. */
  winsOver = (key: string): boolean => !!this.workshop?.pets.some((pet) => pet.item === key);

  dropItem(id: number, quantity = 0): void {
    this.send(p.C_DROP, id, quantity);
  }

  take(pile: Pile, id = 0): void {
    this.send(p.C_TAKE, pile.x, pile.y, id);
  }

  gather(): void {
    this.send(p.C_GATHER);
  }

  buy(npc: Pick<p.Npc, "id">, key: string, quantity: number): void {
    this.send(p.C_BUY, npc.id, key, quantity);
  }

  /** All of each, in parts that fit into a message. `everything` sells what a quest asks for as well. */
  sellMany(npc: Pick<p.Npc, "id">, ids: number[], everything = false): void {
    for (let i = 0; i < ids.length; i += SOLD_AT_ONCE) this.send(p.C_SELL_MANY, npc.id, ids.slice(i, i + SOLD_AT_ONCE), everything);
  }

  /** Whether a cavebot takes things to town when there is no room. Otherwise they are sold on the spot, but for so many of what it needs. */
  makeTrips(on: boolean, keeps: [key: string, amount: number][]): void {
    this.send(p.C_TRIPS, on, keeps);
  }

  sell(npc: Pick<p.Npc, "id">, id: number, quantity: number): void {
    this.send(p.C_SELL, npc.id, id, quantity);
  }

  /** Starts the sums of the analyser again. That of the group is for its leader. */
  clearHunt(whose: "mine" | "group"): void {
    this.send(p.C_HUNT, whose);
  }

  /** Positive puts gold into the bank. */
  useBank(npc: p.Npc, amount: number): void {
    this.send(p.C_BANK, npc.id, amount);
  }

  fuse(npc: p.Npc, first: number, second: number, luck: boolean, safety: boolean): void {
    this.send(p.C_FUSE, npc.id, first, second, luck, safety);
  }

  transferTier(npc: p.Npc, from: number, to: number): void {
    this.send(p.C_TRANSFER, npc.id, from, to);
  }

  /** Level 0 takes it off. */
  enchant(npc: p.Npc, id: number, key: string, level: number): void {
    this.send(p.C_ENCHANT, npc.id, id, key, level);
  }

  /** See act() in server/game/anvil.py for the actions and what `a` and `b` are. */
  craft(npc: p.Npc, action: string, a: number | string, b: number | string = 0): void {
    this.send(p.C_WORKSHOP, npc.id, action, a, b);
  }

  /** Takes a pet along or sends it away, or lets it evolve. */
  petAct(action: "call" | "evolve", key: string): void {
    this.send(p.C_PET, action, key);
  }

  /** In an order in which each one is next to those before. For one that you have, another attribute. */
  learn(nodes: [id: number, attribute: number | null][]): void {
    // In parts, because one message has room for only so many. They are in order, so each part joins those before.
    for (let i = 0; i < nodes.length; i += 200) this.send(p.C_TREE, "learn", nodes.slice(i, i + 200));
  }

  forget(node: number): void {
    this.send(p.C_TREE, "forget", node);
  }

  forgetAll(): void {
    this.send(p.C_TREE, "reset");
  }

  /** Puts a gem into a socket of the tree, or takes it out with "". */
  augment(node: number, key: string): void {
    this.send(p.C_TREE, "gem", node, key);
  }

  talk(id: number): void {
    this.send(p.C_TALK, id);
  }

  /** Picks one of the answers somebody offers you. */
  answer(npc: p.Npc, choice: string): void {
    this.send(p.C_ANSWER, npc.id, choice);
  }

  abandonQuest(key: string): void {
    this.send(p.C_ABANDON, key);
  }

  /** Invite somebody into your group, or join theirs if they asked. 0 to leave. */
  askToGroup(id: number): void {
    this.send(p.C_PARTY, id);
  }

  /** For the leader of a group. */
  leadGroup(action: "share" | "lead" | "kick", id = 0): void {
    this.send(p.C_PARTY_LEAD, action, id);
  }

  /** See server/game/guild.py for the actions. */
  guildAct(action: string, a: string | number = 0, b: string | number = 0): void {
    this.send(p.C_GUILD, action, a, b);
  }

  /** Opens the market, or looks at one thing in it. */
  openMarket(key = "", tier = 0): void {
    this.send(p.C_MARKET, key, tier);
  }

  marketOffer(buying: boolean, key: string, tier: number, quantity: number, price: number): void {
    this.send(p.C_MARKET_OFFER, buying, key, tier, quantity, price);
  }

  marketTake(id: number, quantity: number): void {
    this.send(p.C_MARKET_TAKE, id, quantity);
  }

  marketCancel(id: number): void {
    this.send(p.C_MARKET_CANCEL, id);
  }

  marketCollect(): void {
    this.send(p.C_MARKET_COLLECT);
  }

  closeMarket(): void {
    if (!this.market) return;
    this.send(p.C_MARKET);
    this.market = null;
    this.emit("market", undefined);
  }

  /** The price is what you were shown, so you never pay more. */
  buyProduct(key: string, price: number): void {
    this.send(p.C_STORE, key, price);
  }

  askToTrade(id: number): void {
    this.send(p.C_TRADE, id);
  }

  offer(gold: number, items: [id: number, quantity: number][]): void {
    this.send(p.C_OFFER, gold, items);
  }

  acceptTrade(version: number): void {
    this.send(p.C_ACCEPT, version);
  }

  closePile(): void {
    this.pile = null;
    this.emit("pile", undefined);
  }

  closeNpc(): void {
    this.npc = null;
    this.emit("npc", undefined);
  }

  closeDepot(): void {
    this.depot = null;
    this.closeMarket();
    this.emit("depot", undefined);
  }

  /** What stands on a tile, if there is something to do with it. */
  private thingAt(x: number, y: number) {
    const kind = this.art.tileset.objects[objectAt(this.map, x - this.origin[0], y - this.origin[1])];
    return kind?.depot || kind?.touch ? kind : null;
  }

  /** The E key: whatever is next to you, or else the closest person to talk to. */
  interact(): void {
    const { x, y } = this.predictor;
    for (const dy of [0, -1, 1]) {
      for (const dx of [0, -1, 1]) if (this.thingAt(x + dx, y + dy)) return this.touch(x + dx, y + dy);
    }
    const people = [...this.others.values()].filter(({ info }) => info.npc && this.away(info.x, info.y) <= TALK_RANGE);
    people.sort((a, b) => this.away(a.info.x, a.info.y) - this.away(b.info.x, b.info.y));
    if (people.length) this.talk(people[0].info.id);
    else this.emit("hint", "There is nothing to use here.");
  }

  /** Whether there is something to use on a tile that you have to stand next to, but do not. */
  outOfReach(x: number, y: number): boolean {
    return (!!this.thingAt(x, y) || this.piles.has(`${x},${y}`)) && this.away(x, y) > 1;
  }

  /** Whether you are close enough to talk to somebody. */
  canTalkTo = ({ info }: Entity): boolean => this.away(info.x, info.y) <= TALK_RANGE;

  /** A click on the ground: look through a pile, open a chest, climb a ladder. */
  touch(x: number, y: number): void {
    const thing = this.thingAt(x, y);
    const isPile = this.piles.has(`${x},${y}`);
    if (!thing && !isPile) return;
    if (this.away(x, y) > 1) this.emit("hint", "Step closer first.");
    else if (isPile) this.send(p.C_LOOK, x, y);
    else if (thing!.touch) this.send(p.C_TOUCH, x, y);
    else {
      this.depot = [x, y];
      this.emit("depot", undefined);
    }
  }

  private away = (x: number, y: number) => Math.max(Math.abs(x - this.predictor.x), Math.abs(y - this.predictor.y));

  /** Closes what you have walked away from. */
  private moved(): void {
    if (this.depot && this.away(...this.depot) > 1) this.closeDepot();
    if (this.npc) {
      const info = this.others.get(this.npc.id)?.info;
      if (!info || this.away(info.x, info.y) > TALK_RANGE) this.closeNpc();
    }
  }

  /** Time left before a spell can be used, counting its group, or null if it is ready. */
  cooldown(spell: Pick<Action, "id" | "group">): { until: number; total: number } | null {
    const now = performance.now();
    const waits = [this.ready.get(spell.id), this.ready.get(spell.group)].filter((w) => w && w.until > now);
    return waits.sort((a, b) => b!.until - a!.until)[0] ?? null;
  }

  /** The boss to show a health bar for: the closest one in view that has been hurt. */
  boss(): Entity | null {
    const { x, y } = this.predictor;
    const away = ({ info }: Entity) => Math.max(Math.abs(info.x - x), Math.abs(info.y - y));
    const bosses = [...this.others.values()].filter((e) => e.info.boss && (e.info.hp < 1000 || e === this.target));
    return bosses.sort((a, b) => away(a) - away(b))[0] ?? null;
  }

  private monsterAt(x: number, y: number): boolean {
    for (const { info } of this.others.values()) if ((info.monster || info.npc) && info.x === x && info.y === y) return true;
    return false;
  }

  /** Moves everything on by the time that has passed since the last call. */
  /** `now` is when the screen shows the picture. The time at which the work for it begins varies, which would make steps uneven. */
  frame(takeDirection: () => number | null, now = performance.now()): void {
    // Phaser smooths its own delta, which would drift from the server's clock.
    this.update(Math.max(0, now - this.lastFrame), takeDirection);
    this.lastFrame = now;
  }

  /** Faces somewhere without walking there. */
  turn(direction: number): void {
    this.facing = direction;
  }

  /** `takeDirection` is only asked when a new step can start. */
  update(dt: number, takeDirection: () => number | null): void {
    for (const other of this.others.values()) other.glide.advance(dt);

    if (this.arriving) return;
    const glide = this.me.glide;
    const wasMoving = glide.moving;
    const left = glide.advance(dt);
    if (glide.moving) return;
    if (this.facing !== null) {
      this.send(p.C_TURN, this.facing); // also if it looks the same here: attacks turn you on the server
      glide.direction = this.facing;
      this.facing = null;
    }
    const wanted = takeDirection();
    if (wanted === null) return;
    const move = this.predictor.move(wanted);
    if (!move) {
      if (glide.direction !== wanted) this.send(p.C_TURN, wanted); // turn towards the obstacle
      glide.direction = wanted;
      return;
    }
    this.send(p.C_MOVE, move.seq, move.direction);
    this.moved();
    const { x, y } = this.predictor;
    glide.push({ x, y, direction: move.direction, ms: stepDuration(move.direction, this.vitals[4]) });
    // Carrying the remainder keeps walking speed the same at any frame rate.
    if (wasMoving) glide.advance(Math.min(left, MAX_CARRY_MS));
  }

  private send(...message: unknown[]): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(p.encode(...message));
  }

  private begin(welcome: p.Welcome): void {
    this.me = this.entity(welcome.you, 0); // your own steps are foretold, never late
    this.maps = welcome.maps;
    this.predictor = new Predictor(NOWHERE, welcome.you.x, welcome.you.y, (x, y) => this.monsterAt(x, y));
  }

  private entity(info: p.EntityInfo, slack = LATE_STEP_MS): Entity {
    return { info, glide: new Glide(info.x, info.y, info.dir, slack) };
  }

  private receive(message: p.ServerMessage): void {
    switch (message[0]) {
      case p.S_STATE:
        this.applyState(message[1]);
        break;
      case p.S_CHAT: {
        const [, channel, id, name, text, title, to] = message;
        this.emit("chat", { key: ++this.lineKey, channel, id, name, title, text, to });
        break;
      }
      case p.S_ANNOUNCE:
        this.emit("chat", { key: ++this.lineKey, channel: "notice", text: message[1] });
        this.emit("announce", message[1]);
        break;
      case p.S_NOTICE:
        this.emit("chat", { key: ++this.lineKey, channel: "notice", text: message[1] });
        break;
      case p.S_HINT:
        this.emit("hint", message[1]);
        break;
      case p.S_MAP:
        this.mapsEdited(message[1]);
        break;
      case p.S_ITEMS:
        void this.loadKinds().catch(() => undefined); // what we know still works
        void refreshArt().then((art) => (this.art = art), () => undefined);
        break;
      case p.S_NPC:
        this.npc = message[1];
        this.emit("npc", undefined);
        break;
      case p.S_TRADE:
        this.trade = message[1];
        this.emit("trade", undefined);
        break;
      case p.S_MARKET:
        if (!this.depot) break; // closed meanwhile
        this.market = message[1];
        this.emit("market", undefined);
        break;
      case p.S_BOOK:
        this.bestiary = message[1];
        this.emit("bestiary", undefined);
        break;
      case p.S_TRACK:
        this.tracker = { rows: message[1], echo: message[2] };
        this.emit("tracker", undefined);
        break;
      case p.S_HONORS: {
        const [, points, vip, mine, account, progress] = message;
        this.honors = { points, vip, mine, account, progress };
        this.emit("honors", undefined);
        break;
      }
      case p.S_HUNT:
        this.analysis.learn(message[1], message[2], Date.now());
        this.emit("hunt", undefined);
        break;
      case p.S_AUTOSELL: {
        const [, mode, common, keys, percent, wear, locked, full, show] = message;
        this.autosell = { mode, common, keys: new Set(keys), percent, wear, locked: new Set(locked), full, show };
        this.emit("autosell", undefined);
        break;
      }
      case p.S_PACKS:
        this.arrangement = message[1];
        this.emit("items", undefined);
        break;
      case p.S_BOSSES:
        this.board = message[1];
        this.emit("board", undefined);
        break;
      case p.S_CLASS:
        this.emit("promoted", undefined);
        break;
      case p.S_PONG:
        this.emit("ping", Math.round(performance.now() - message[1]));
        break;
    }
  }

  private mapsEdited(maps: p.MapInfo[]): void {
    const before = this.place?.checksum;
    this.maps = maps;
    if (this.atlas) void this.loadAtlas().catch(() => undefined);
    void this.loadWays().catch(() => undefined);
    if (this.place?.checksum !== before) this.arrive();
  }

  private applyState({ a, e, g, s, m, d, h, f, v, c, t, i, w, l, o, q, n, p: party, u, k, y: learned, z, x: pvp }: p.StateUpdate): void {
    if (f) {
      [this.modes, this.may] = f;
      this.predictor.free = this.modes.includes("noclip");
      this.emit("staff", undefined);
    }
    if (a) {
      const { x, y } = this.predictor;
      if (this.predictor.acknowledge(...a)) {
        this.me.glide.snap(this.predictor.x, this.predictor.y);
        this.moved();
      }
      const area = (x: number, y: number) => `${Math.floor(x / p.SPAN)}/${Math.floor(y / p.SPAN)}`;
      if (area(x, y) !== area(this.predictor.x, this.predictor.y)) {
        this.arrive();
        this.emit("place", undefined);
      }
    }
    for (const [key, quest] of q ?? []) {
      if (quest) this.quests.set(key, quest);
      else this.quests.delete(key);
    }
    if (q) this.emit("quests", undefined);
    if (n) this.marks = new Map(n);
    if (party !== undefined) {
      this.party = party;
      this.emit("party", undefined);
    }
    if (u) {
      this.guild = u;
      this.me.info.guild = u.guild?.tag;
      this.emit("guild", undefined);
    }
    if (i || w) {
      for (const [id, key, quantity, place, slot, test, tier, enchants, craft] of i ?? []) {
        if (key === undefined) this.owned.delete(id);
        else this.owned.set(id, { id, key, quantity: quantity!, place: place!, slot: slot!, test: test!, tier: tier!, enchants: enchants!, craft: craft ?? null });
      }
      if (w) [this.gold, this.bank, this.crowns] = w;
      this.emit("items", undefined);
    }
    if (k) {
      this.pets = k;
      this.lead();
    }
    if (learned) {
      this.passives = new Map(learned.nodes);
      this.augments = new Map(learned.gems);
      this.emit("tree", undefined);
    }
    for (const [x, y, icon] of l ?? []) {
      if (icon) this.piles.set(`${x},${y}`, { x, y, icon });
      else this.piles.delete(`${x},${y}`);
    }
    if (o !== undefined) {
      this.pile = o && { x: o[0], y: o[1], things: o[2] };
      this.emit("pile", undefined);
    }
    if (pvp) {
      this.pvp = pvpFrom(pvp, performance.now());
      this.me.info.skull = this.pvp.skull;
      this.emit("pvp", undefined);
    }
    if (z) {
      this.me.info.look = z;
      this.emit("look", undefined);
    }
    for (const event of e ?? []) this.applyEvent(event);
    for (const id of g ?? []) {
      if (this.target === this.others.get(id)) this.dropTarget();
      if (this.pointed === this.others.get(id)) this.pointed = null;
      this.others.delete(id);
      this.fights.delete(id);
    }
    for (const info of s ?? []) this.others.set(info.id, this.entity(info));
    for (const [id, x, y, direction, ms] of m ?? []) {
      const other = this.others.get(id);
      if (!other) continue;
      other.info.x = x;
      other.info.y = y;
      other.glide.push({ x, y, direction, ms });
    }
    for (const [id, direction] of d ?? []) {
      const glide = this.others.get(id)?.glide;
      if (glide && !glide.moving) glide.direction = direction;
    }
    for (const [id, hp] of h ?? []) {
      const other = this.others.get(id);
      if (other) other.info.hp = hp;
    }
    if (h && this.target) this.emit("target", this.target);
    if (g || s || h) this.emit("others", undefined);
    if (v) {
      this.vitals = v;
      this.me.info.hp = Math.ceil((v[0] * 1000) / v[1]);
      this.emit("vitals", v);
    }
    if (c) {
      this.sheet = c;
      this.me.info.level = c.level;
      this.me.info.ascension = c.ascension;
      this.emit("sheet", c);
    }
    if (t === 0) this.dropTarget();
  }

  private dropTarget(): void {
    this.target = null;
    this.emit("target", null);
  }

  private applyEvent(event: p.GameEvent): void {
    if (event[0] === p.E_COOLDOWN) {
      const [, spell, ms, group, groupMs] = event;
      const now = performance.now();
      this.ready.set(spell, { until: now + ms, total: ms });
      this.ready.set(group, { until: now + groupMs, total: groupMs });
      this.emit("cooldown", undefined);
    } else if (event[0] === p.E_DIED) {
      const [, killer, xpLost, level] = event;
      this.setAiming(null);
      this.emit("died", { killer, xpLost, level });
    } else if (event[0] === p.E_HINT) this.emit("hint", event[1]);
    else if (event[0] === p.E_SEEN) this.see(event[1]);
    else if (event[0] === p.E_NOTE) this.emit("chat", { key: ++this.lineKey, channel: "note", text: event[1] });
    else if (event[0] === p.E_RESULT) this.emit("result", event[1]);
    else if (event[0] === p.E_FIGHT || event[0] === p.E_CAST) this.follow(event);
    else if (event[0] === p.E_FORGED) this.emit("forged", { worked: event[1], text: event[2] });
    else if (event[0] === p.E_ASKED || event[0] === p.E_INVITED) {
      this.emit("asked", { id: event[1], name: event[2], group: event[0] === p.E_INVITED });
    }
    else {
      if (event[0] === p.E_CORPSE) this.lay(event[1], event[2], event[3]);
      else if (event[0] === p.E_WARNING) this.mark(event[1], event[2] + MARK_SPARE_MS);
      else if (event[0] === p.E_FIELD) this.mark(event[2], event[3] + MARK_SPARE_MS);
      this.emit("effect", event);
    }
  }

  private lay(x: number, y: number, ms: number): void {
    const now = performance.now();
    for (const [key, { until }] of this.corpses) if (until < now) this.corpses.delete(key);
    if (ms) this.corpses.set(`${x},${y}`, { x, y, until: now + ms });
    else this.corpses.delete(`${x},${y}`);
  }

  /** Those you have woken. */
  servants = (): Entity[] => [...this.others.values()].filter(({ info }) => info.servant === this.me.info.id);

  private mark(tiles: p.Tile[], ms: number): void {
    const now = performance.now();
    for (const [key, until] of this.marked) if (until < now) this.marked.delete(key);
    for (const [x, y] of tiles) this.marked.set(`${x},${y}`, Math.max(now + ms, this.marked.get(`${x},${y}`) ?? 0));
  }

  private follow(event: Extract<p.GameEvent, [typeof p.E_FIGHT, ...unknown[]] | [typeof p.E_CAST, ...unknown[]]>): void {
    const now = performance.now();
    const old = this.fights.get(event[1]) ?? { phase: 0, guarded: false, rage: null };
    if (event[0] === p.E_CAST) this.fights.set(event[1], { ...old, cast: { name: event[2], from: now, until: now + event[3] } });
    else this.fights.set(event[1], { ...old, phase: event[2], guarded: event[3], rage: event[4] && now + event[4] * 1000 });
    this.emit("fight", undefined);
  }
}
