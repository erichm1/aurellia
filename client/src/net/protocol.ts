// Mirrors server/game/protocol.py. A server test fails if the numbers differ.
import { decode as unpack, encode as pack } from "@msgpack/msgpack";
import type { Arranged } from "../game/packs";
import type { PvpState, Skull } from "../game/pvp";
import type { Look } from "../game/worldmap";
import type { Craft, Enchanted } from "../ui/tiers";

export const PROTOCOL_VERSION = 16;

export const C_HELLO = 1;
export const C_MOVE = 2;
export const C_CHAT = 3;
export const C_PING = 4;
export const C_TARGET = 5;
export const C_CAST = 6;
export const C_TURN = 7;
export const C_SPEND = 8;
export const C_ITEM = 9;
export const C_USE = 10;
export const C_DROP = 11;
export const C_LOOK = 12;
export const C_TAKE = 13;
export const C_GATHER = 14;
export const C_TALK = 15;
export const C_BUY = 16;
export const C_SELL = 17;
export const C_BANK = 18;
export const C_TRADE = 19;
export const C_OFFER = 20;
export const C_ACCEPT = 21;
export const C_ANSWER = 22;
export const C_ABANDON = 23;
export const C_TOUCH = 24;
export const C_PARTY = 25;
export const C_FUSE = 26;
export const C_TRANSFER = 27;
export const C_ENCHANT = 28;
export const C_MARKET = 29;
export const C_MARKET_OFFER = 30;
export const C_MARKET_TAKE = 31;
export const C_MARKET_CANCEL = 32;
export const C_MARKET_COLLECT = 33;
export const C_STORE = 34;
export const C_WHISPER = 35;
export const C_PARTY_LEAD = 36;
export const C_GUILD = 37;
export const C_WORKSHOP = 38;
export const C_PET = 39;
export const C_TREE = 40;
export const C_BOSSES = 41;
export const C_AUTOSELL = 42;
export const C_BOOK = 43;
export const C_HUNT = 44;
export const C_HONORS = 51;
export const C_SEE = 52;
export const C_SECURE = 53;
export const C_PACKS = 45;
export const C_OUTFIT = 46;
export const C_WHEEL = 47;
export const C_SELL_MANY = 48;
export const C_TRIPS = 50;
export const C_LOCK = 49;

export const S_WELCOME = 101;
export const S_STATE = 102;
export const S_CHAT = 103;
export const S_PONG = 104;
export const S_NOTICE = 106;
export const S_HINT = 107;
export const S_MAP = 108;
export const S_ITEMS = 109;
export const S_NPC = 110;
export const S_TRADE = 111;
export const S_ANNOUNCE = 112;
export const S_CLASS = 113;
export const S_MARKET = 114;
export const S_BOSSES = 115;
export const S_AUTOSELL = 116;
export const S_BOOK = 117;
export const S_TRACK = 118;
export const S_HUNT = 119;
export const S_HONORS = 121;
export const S_PACKS = 120;

export const E_HIT = 1;
export const E_HEAL = 2;
export const E_PROJECTILE = 3;
export const E_AREA = 4;
export const E_WARNING = 5;
export const E_TEXT = 6;
export const E_DEATH = 7;
export const E_COOLDOWN = 8;
export const E_XP = 9;
export const E_DIED = 10;
export const E_HINT = 11;
export const E_NOTE = 12;
export const E_ASKED = 13;
export const E_INVITED = 14;
export const E_FORGED = 15;
export const E_CAST = 16;
export const E_FIGHT = 17;
export const E_FIELD = 18;
export const E_RESULT = 19;
export const E_LEECH = 20;
export const E_CORPSE = 21;
export const E_SPARK = 22;
export const E_SEEN = 23;

export const CHAT_LOCAL = 0;
export const CHAT_WORLD = 1;
export const CHAT_HELP = 2;
export const CHAT_TRADE = 3;
export const CHAT_PARTY = 4;
export const CHAT_GUILD = 5;
export const CHAT_PRIVATE = 6;
export const MAX_CHAT_LENGTH = 255;
export const CLOSE_RESTARTING = 4005;
export const CLOSE_REMOVED = 4006;

export interface EntityInfo {
  id: number;
  name: string;
  look: Look;
  monster: boolean;
  boss: boolean;
  /** For elite and infernal monsters: which kind, and how many times harder they hit. */
  strain?: [name: string, times: number];
  /** Something to train on: it cannot be destroyed. */
  dummy?: boolean;
  /** Such a dummy, but only for exercise weapons. */
  exercise?: boolean;
  /** For bosses: percent of health at which each phase begins. */
  phases?: number[];
  /** Somebody in town to talk to. */
  npc?: boolean;
  /** What a monster left behind. Whoever steps on it wakes it. */
  echo?: boolean;
  /** What a necromancer has woken, and whose it is. It fights for that player and is in nobody's way. */
  servant?: number;
  /** Their staff role, such as "GM". */
  title?: string;
  /** The tag of their guild. */
  guild?: string;
  /** How often they have started again from a lower level. */
  ascension?: number;
  /** For players who have attacked or killed others without a reason. */
  skull?: Skull;
  /** What walks beside them, and what they ride. */
  pet?: Look;
  mount?: Look;
  level: number;
  x: number;
  y: number;
  dir: number;
  /** Health in thousandths. Exact numbers are only sent for yourself. */
  hp: number;
}

/** Maps lie side by side on one plane, SPAN tiles apart, and copies of a dungeon below the original. Places are on the plane. */
export const SPAN = 1024;

export interface MapInfo {
  /** Its place on the plane, counted from the left. */
  slot: number;
  name: string;
  kind: "OVERWORLD" | "CAVE" | "DUNGEON";
  file: string;
  checksum: string;
}

export interface Welcome {
  you: EntityInfo;
  maps: MapInfo[];
}

export type Tile = [x: number, y: number];

/** The look is "ARROW", "BOLT", "BONE", or nothing for what looks like its element. */
export type ProjectileEvent = [typeof E_PROJECTILE, x1: number, y1: number, x2: number, y2: number, element: string, look?: string];
export type GameEvent =
  | [typeof E_HIT, x: number, y: number, amount: number, element: string, critical: boolean]
  | [typeof E_HEAL, x: number, y: number, amount: number]
  | ProjectileEvent
  | [typeof E_AREA, element: string, tiles: Tile[]]
  | [typeof E_WARNING, tiles: Tile[], ms: number]
  | [typeof E_TEXT, x: number, y: number, text: string]
  | [typeof E_DEATH, x: number, y: number]
  | [typeof E_COOLDOWN, spell: number | string, ms: number, group: string, groupMs: number]
  | [typeof E_XP, amount: number]
  | [typeof E_DIED, killer: string, xpLost: number, level: number]
  | [typeof E_HINT, text: string]
  | [typeof E_NOTE, text: string]
  | [typeof E_SEEN, text: string]
  | [typeof E_ASKED, id: number, name: string]
  | [typeof E_INVITED, id: number, name: string]
  | [typeof E_FORGED, worked: boolean, text: string]
  | [typeof E_CAST, id: number, name: string, ms: number]
  | [typeof E_FIGHT, id: number, phase: number, guarded: boolean, enraged: number | null]
  | [typeof E_FIELD, element: string, tiles: Tile[], ms: number]
  | [typeof E_RESULT, result: FightResult]
  | [typeof E_LEECH, health: number, mana: number]
  | [typeof E_CORPSE, x: number, y: number, ms: number]
  | [typeof E_SPARK, x: number, y: number];

/** What everybody did against a boss, the best first. If you are not among them, your own row comes last. */
export interface FightResult {
  boss: string;
  level: number;
  seconds: number;
  fighters: number;
  /** The share is in thousandths. */
  rows: [place: number, name: string, damage: number, healing: number, taken: number, share: number, rank: string][];
  /** Your own. The rank is "" if you did too little to be rewarded. */
  place: number;
  rank: string;
  loot: string[];
  where: [map: string, x: number, y: number];
}

/** What the window about bosses shows. Times are in seconds since 1970. */
/** What you know about one creature. Fields that are missing are still to be learned. */
export interface BestiaryRow {
  key: string;
  boss: boolean;
  /** How hard it is, in a word. */
  group: string;
  level: number;
  kills: number;
  /** How many of the three steps you have reached. */
  step: number;
  /** Kills each step takes, and points it earns. */
  needs: number[];
  points: number[];
  name?: string;
  look?: Look;
  /** Maps and raids where it is found. */
  homes?: string[];
  /** The key of the mark on it. */
  mark?: string;
  /** Whether you have beaten a warden of its kind. */
  warden?: boolean;
  hp?: number;
  xp?: number;
  armor?: number;
  step_ms?: number;
  resist?: Record<string, number>;
  gold?: [least: number, most: number];
  /** How often: a word, or percent once you know everything. */
  loot?: [key: string, chance: string | number][];
}

/** `on` is the creature it works on, "" for none, and null as long as you do not have it. */
export type Mark = [key: string, name: string, effect: string, percent: number, price: number, on: string | null];

export interface Bestiary {
  rows: BestiaryRow[];
  points: number;
  earned: number;
  boss_points: number;
  marks: Mark[];
  favorites: string[];
  /** How many favorites you can have, and percent more that they leave. */
  slots: number;
  loot: number;
  rules: [moveGold: number, loot: number, lootPer: number, lootMost: number, second: number, warden: number];
  tracked: string[];
}

export type Followed = [key: string, name: string, kills: number, step: number, needs: number[], boss: boolean];
/** The echo raid around you. `until` is by the clock on the wall. */
export type EchoNews = [name: string, left: number, until: number, warden: boolean];

export interface Board {
  /** `until`: when it is back, or for a dungeon (level > 0) when you can go in again. 0 is now. Health is in thousandths, 0 for unknown. */
  bosses: [name: string, level: number, map: string, x: number, y: number, until: number, health: number, dungeon: number][];
  raids: RaidNews[];
  ordeals: OrdealNews[];
  /** Room after room of monsters: levels of the first and more in each one after it, percent more experience for each, and your best room. */
  endurance: { map: string; level: number; step: number; bonus: number; best: number } | null;
  kills: [name: string, map: string, at: number, best: string[], fighters: number, seconds: number][];
  ranks: [name: string, share: number, loot: number, gold: number][];
  /** What a point of healing and of damage taken counts, in percent of a point of damage. */
  counts: [healing: number, taken: number];
}

/** A quest line of several bosses, and how far you are. */
export interface OrdealNews {
  key: string;
  name: string;
  text: string;
  level: number;
  final: string;
  bosses: [name: string, beaten: boolean][];
  taints: [name: string, text: string, onYou: boolean][];
  /** Percent better loot for each taint on you. */
  loot: number;
  wins: number;
  /** When what you have done is forgotten, 0 for never. */
  until: number;
}

export interface RaidNews {
  key: string;
  name: string;
  place: string;
  spot: [slot: number, x: number, y: number];
  level: number;
  bosses: string[];
  /** When it begins next, 0 if nobody knows. */
  at: number;
  minutes: number;
  /** When it ends, 0 if it is not going on. */
  until: number;
  /** Monsters still to beat. */
  left: number;
}

export type Vitals = [hp: number, maxHp: number, mp: number, maxMp: number, stepMs: number, safe: boolean];

export interface Sheet {
  level: number;
  /** The name of your class. */
  class: string;
  xp: number;
  xp_from: number;
  xp_to: number;
  points: number;
  /** Points for the passive tree, spent or not. */
  passives: number;
  /** Points in the slices of the wheel of destiny, in the order of ATTRIBUTES, and those still to spend. */
  wheel: number[];
  wheel_points: number;
  /** In the order of ATTRIBUTES. */
  attributes: number[];
  /** What equipment adds to them. */
  bonuses: number[];
  armor: number;
  /** Percent, by element. */
  resist: Record<string, number>;
  /** What each attribute is worth to your class; 1 is normal. */
  scaling: number[];
  /** Level and percent to the next, in the order of SKILLS. */
  skills: [level: number, percent: number][];
  rates: [xp: number, skill: number, magic: number, loot: number];
  /** What enchantments add, in the order of SKILLS. */
  skill_bonuses: number[];
  /** Percent, by effect: what tiers and enchantments do. */
  powers: Record<string, number>;
  /** Percent of your damage once more, by element. */
  added: Record<string, number>;
  /** What you bought in the store, by rate: percent more, and until when in seconds since 1970. */
  boosts: Record<string, [percent: number, until: number]>;
  ascension: number;
  /** The VIP level of your account, and percent more experience for it. */
  vip: [level: number, xp: number];
  /** How many servants a necromancer can have. 0 for everybody else. */
  servants?: number;
  /** The exercise weapon you train with, or nothing. */
  exercise?: string;
}

export const ATTRIBUTES = ["Strength", "Dexterity", "Intelligence", "Vitality", "Defense", "Luck"];
/** Of points in all attributes together, and of what a single one counts for. */
export const ATTRIBUTE_CAP = 3000;
/** Only monks fight with their fists: for everybody else the first one is not shown. */
export const SKILLS = ["Fist", "Sword", "Axe", "Club", "Distance", "Shielding", "Magic"];

// Where an item can be.
export const BAG = 0;
export const WORN = 1;
export const DEPOT = 2;
/** The backpacks and bags you carry besides the one you wear. */
export const PACKS = 3;
/** In the order of the server's slot numbers. */
export const SLOTS = ["HEAD", "NECK", "BACKPACK", "MAIN_HAND", "CHEST", "OFF_HAND", "RING", "LEGS", "AMMO", "FEET"];
/** Slots without a backpack. */
export const POCKETS = 8;
/** The most slots a backpack can have, and how far apart the numbers of their slots are. */
export const PACK_ROOM = 20;
/** Backpacks you can own, and as many bags. */
export const MOST_PACKS = 20;
export const DEPOT_ROOM = 120;

/** "?" there is something to do now, "!" something new. */
export type Sign = "" | "!" | "?";

/** Somebody you talk to: what they say, what you can answer, and what they offer. */
export interface Npc {
  id: number;
  name: string;
  greeting: string;
  text: string;
  choices: [id: string, label: string, sign: Sign][];
  /** What a quest pays. */
  reward: { xp: number; gold: number; items: [key: string, quantity: number][] } | null;
  bank: boolean;
  buys: boolean;
  smith: boolean;
  enchanter: boolean;
  sells: [key: string, price: number][];
}

export interface Offer {
  gold: number;
  items: [id: number, key: string, quantity: number, tier: number, enchants: Enchanted[], craft: Craft][];
  accepted: boolean;
}

export interface Trade {
  with: string;
  version: number;
  mine: Offer;
  theirs: Offer;
}

/** A quest as your log shows it. */
export interface Quest {
  name: string;
  state: "ACTIVE" | "READY" | "DONE";
  repeat: "NEVER" | "DAILY" | "WEEKLY" | "ALWAYS";
  text: string;
  /** Which step of it you are at, from 0. */
  stage: number;
  goals: [text: string, done: number, needed: number][];
  /** When it can be done again, in seconds since 1970. */
  again: number;
}

export type Member = [id: number, name: string, level: number, hp: number];

export interface Party {
  /** The leader first. */
  members: Member[];
  /** Whether the leader wants experience to be shared, and why it is not, or "". */
  shared: boolean;
  problem: string;
  /** Percent more experience while it is shared, for how many different classes you are. */
  bonus: number;
}

export const [MEMBER, OFFICER, LEADER] = [0, 1, 2];

export interface GuildNews {
  guild: {
    id: number;
    name: string;
    tag: string;
    notice: string;
    /** Your own. */
    rank: number;
    members: [id: number, name: string, level: number, rank: number, online: boolean][];
  } | null;
  invitations: [guild: number, name: string, tag: string, by: string][];
}

export type MarketRow = [id: number, price: number, quantity: number, mine: boolean];

/** What the market window shows. */
export interface Market {
  /** Everything that is offered or wanted: the best price and how many there are. */
  goods: [key: string, tier: number, price: number, offered: number, pays: number, wanted: number][];
  thing: [key: string, tier: number];
  sells: MarketRow[];
  buys: MarketRow[];
  /** Of late: how many, for how much altogether, and the last price. */
  sold: [count: number, total: number, last: number] | null;
  mine: [id: number, buying: boolean, key: string, tier: number, quantity: number, price: number, until: number][];
  /** What waits for you. Gold has no key. */
  parcels: [key: string, tier: number, quantity: number][];
  fee: [percent: number, most: number];
  most: number;
}

/** A pet you own, with its bonuses as they are now. */
export type OwnPet = [key: string, stage: number, level: number, percent: number, active: boolean, bonuses: [effect: string, target: string, value: number][]];

/** Everything that changed in one tick. Absent keys did not change. */
export interface StateUpdate {
  /** Last processed move: sequence number and where it left you. */
  a?: [seq: number, x: number, y: number];
  /** Things that happened. */
  e?: GameEvent[];
  /** Entities that left view, then those that entered it. */
  g?: number[];
  s?: EntityInfo[];
  /** Steps, turns and health of entities in view. */
  m?: [id: number, x: number, y: number, dir: number, ms: number][];
  d?: [id: number, dir: number][];
  h?: [id: number, hp: number][];
  /** For staff: the powers they have switched on, and what their role allows. */
  f?: [modes: string[], may: string[]];
  /** Your own numbers. */
  v?: Vitals;
  c?: Sheet;
  /** Fights between players. */
  x?: PvpState;
  /** What you look like, when it changed. */
  z?: Look;
  /** Your target, 0 for none. Only sent when the server changed it. */
  t?: number;
  /** Your items that changed; only the id if it is gone. */
  i?: ([id: number, key: string, quantity: number, place: number, slot: number, test: boolean, tier: number, enchants: Enchanted[], craft: Craft] | [id: number])[];
  w?: [gold: number, bank: number, crowns: number];
  /** Quests that changed, by key. Null if you gave it up. */
  q?: [key: string, quest: Quest | null][];
  /** What to show over the heads of townspeople in view. All of them, whenever one changes. */
  n?: [id: number, sign: Sign][];
  /** Your group, or null when you have none. */
  p?: Party | null;
  /** Your guild, and those that want you. */
  u?: GuildNews;
  /** All your pets, whenever one changes. */
  k?: OwnPet[];
  /** What you have learned in the passive tree, and the gems in its sockets. All of it, whenever something changes. */
  y?: { nodes: [id: number, attribute: number | null][]; gems: [id: number, key: string][] };
  /** What a pile on the ground looks like now, null if there is none. */
  l?: [x: number, y: number, icon: string | null][];
  /** The contents of the pile you are looking through. */
  o?: [x: number, y: number, things: [id: number, key: string, quantity: number, tier: number, craft: Craft][]] | null;
}

/** What a hunt brought: loot and supplies in gold. */
export type HuntSums = [xp: number, loot: number, supplies: number, damage: number, healing: number, taken: number];

export interface Hunt {
  /** Since the first thing that happened, 0 if nothing has yet. */
  seconds: number;
  sums: HuntSums;
  kills: [name: string, many: number][];
  /** Item keys, or "gold". */
  found: [key: string, many: number][];
  used: [key: string, many: number][];
  elements: [element: string, damage: number][];
}

export interface GroupHunt {
  seconds: number;
  /** Everybody in the group, and those who have left but took part. */
  members: [id: number, name: string, here: boolean, sums: HuntSums][];
}

export type ServerMessage =
  | [typeof S_WELCOME, Welcome]
  | [typeof S_STATE, StateUpdate]
  | [typeof S_CHAT, channel: number, id: number, name: string, text: string, title: string, to: string]
  | [typeof S_PONG, number]
  | [typeof S_NOTICE, string]
  | [typeof S_HINT, string]
  | [typeof S_MAP, MapInfo[]]
  | [typeof S_ITEMS]
  | [typeof S_NPC, Npc]
  | [typeof S_TRADE, Trade | null]
  | [typeof S_ANNOUNCE, string]
  | [typeof S_CLASS, key: string]
  | [typeof S_MARKET, Market]
  | [typeof S_BOSSES, Board]
  | [typeof S_AUTOSELL, mode: number, common: boolean, keys: string[], percent: number, wear: boolean, locked: number[], full: boolean, show: boolean]
  | [typeof S_PACKS, Arranged[]]
  | [typeof S_BOOK, Bestiary]
  | [typeof S_TRACK, rows: Followed[], echo: EchoNews | null]
  | [typeof S_HONORS, points: number, vip: number, mine: Record<string, number>, account: Record<string, number>, progress: Record<string, number>]
  | [typeof S_HUNT, mine: Hunt, group: GroupHunt | null];

export const encode = (...message: unknown[]) => pack(message);
export const decode = (data: ArrayBuffer) => unpack(new Uint8Array(data)) as ServerMessage;
