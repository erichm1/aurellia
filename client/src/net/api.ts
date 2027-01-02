import type { Drawing } from "../game/art";
import type { Look, WorldMap } from "../game/worldmap";

export interface Vocation {
  id: number;
  key: string;
  name: string;
  description: string;
  hp_per_level: number;
  mp_per_level: number;
  look: Look;
  /** Its key and those of the classes it was promoted from. */
  line: string[];
}

export interface Character {
  id: number;
  name: string;
  level: number;
  vocation: Vocation;
  /** Chosen by the player, or null to dress like the class. */
  outfit: Look | null;
  /** What others see on them, unless they hide it. */
  worn: Look["worn"];
  online: boolean;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
    readonly fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

// The access token lives in memory only. The long-lived refresh token is an
// httpOnly cookie that scripts cannot read.
let accessToken: string | null = null;
let refreshing: Promise<Session | null> | null = null;

/** Every message inside a nested error reply. */
const messages = (value: unknown): string[] =>
  typeof value === "string" ? [value] : value && typeof value === "object" ? Object.values(value).flatMap(messages) : [];

function toError(status: number, body: Record<string, unknown> | unknown[]): ApiError {
  // 503 with a reason comes from the staff API while the game itself is down.
  if (status >= 500 && !(status === 503 && "detail" in body)) return new ApiError("The server is not responding. Try again in a moment.", status);
  if (Array.isArray(body)) return new ApiError([...new Set(messages(body))].join(" "), status);
  const { detail, code, ...rest } = body;
  const fields = Object.fromEntries(
    Object.entries(rest).map(([key, value]) => [key, Array.isArray(value) ? value.join(" ") : String(value)]),
  );
  const message = [detail].flat().join(" ") || Object.values(fields).join(" ") || "Something went wrong.";
  return new ApiError(message, status, code as string | undefined, fields);
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  try {
    return await fetch(`/api/${path}`, {
      method,
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Cannot reach the server. Check your connection.", 0);
  }
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response = await send(method, path, body);
  if (response.status === 401 && accessToken && (await restoreSession())) {
    response = await send(method, path, body);
  }
  const data = response.status === 204 ? undefined : await response.json().catch(() => ({}));
  if (!response.ok) throw toError(response.status, data ?? {});
  return data as T;
}

export interface Session {
  username: string;
  /** What your staff roles allow, empty for players. The server checks this again on every request. */
  permissions: string[];
}

/** Trades the refresh cookie for a new access token. Resolves to null if logged out. */
export function restoreSession(): Promise<Session | null> {
  refreshing ??= (async () => {
    accessToken = null;
    const response = await send("POST", "auth/refresh");
    if (!response.ok) {
      if (response.status !== 401) throw toError(response.status, {});
      return null;
    }
    const session = await response.json();
    accessToken = session.access;
    return { username: session.username, permissions: session.permissions };
  })().finally(() => (refreshing = null));
  return refreshing;
}

export async function login(login: string, password: string): Promise<Session> {
  accessToken = null;
  const session = await request<Session & { access: string }>("POST", "auth/login", { login, password });
  accessToken = session.access;
  return { username: session.username, permissions: session.permissions };
}

export async function logout(): Promise<void> {
  await request("POST", "auth/logout");
  accessToken = null;
}

type Detail = { detail: string };
export const register = (username: string, email: string, password: string) =>
  request<Detail>("POST", "auth/register", { username, email, password });
export const verifyEmail = (token: string) => request<Detail>("POST", "auth/verify-email", { token });
export const resendVerification = (login: string) => request<Detail>("POST", "auth/resend-verification", { login });
export const forgotPassword = (login: string) => request<Detail>("POST", "auth/forgot-password", { login });
export const resetPassword = (token: string, password: string) => request<Detail>("POST", "auth/reset-password", { token, password });

export const report = (character: number, name: string, body: string) => request<Detail>("POST", "reports", { character, name, body });

export const listVocations = () => request<Vocation[]>("GET", "vocations");
export const listCharacters = () => request<Character[]>("GET", "characters");
export const createCharacter = (name: string, vocation: number, outfit: Look | null) =>
  request<Character>("POST", "characters", { name, vocation, outfit });
export const changeOutfit = (id: number, outfit: Look | null) =>
  request<Character>("PUT", `characters/${id}/outfit`, { outfit });
export const deleteCharacter = (id: number) => request<void>("DELETE", `characters/${id}`);
export const getTicket = (character: number) => request<{ ticket: string }>("POST", "game/ticket", { character });

export interface Spell {
  id: number;
  key: string;
  name: string;
  description: string;
  icon: number;
  level_required: number;
  magic_required: number;
  mana_cost: number;
  cooldown_ms: number;
  /** How long it lasts, for haste and the like. */
  duration_ms: number;
  group: string;
  range_tiles: number;
  effect: string;
  target: string;
  /** The radius, or how far it reaches. */
  size: number;
  /** The attribute that has to be mastered, for ultimate spells. */
  mastery: string;
  /** Saying this to those nearby casts it. */
  words: string;
}

/** One kind of item. `use` is what a potion or rune does. */
export interface ItemKind {
  key: string;
  name: string;
  description: string;
  sprite: string;
  kind: "EQUIPMENT" | "POTION" | "RUNE" | "GOODS";
  slot: string;
  two_handed: boolean;
  level_required: number;
  vocations: string[];
  max_stack: number;
  value: number;
  armor: number;
  attack: number;
  attack_range: number;
  weapon_skill: string;
  element: Element;
  ammo: "" | "ARROW" | "BOLT";
  bonuses: Record<string, number>;
  resist: Partial<Record<Element, number>>;
  room: number;
  /** 1 to 4: how high its tier can get. 0 has none. */
  tier_class: number;
  enchant_slots: number;
  /** How far it can be refined, how many gems it holds, and how often it can evolve. */
  most_plus: number;
  sockets: number;
  most_stage: number;
  gem: Gem | null;
  use: ItemUse | null;
  /** The skill it teaches on an exercise dummy. Its charges are how many you have. */
  exercise: string;
}

/** Something an item or pet does. */
export interface Bonus {
  effect: Effect;
  target: string;
  value: number;
}

/** Better grades of the same family are made by combining. */
export interface Gem {
  family: string;
  grade: number;
  weapon: Bonus;
  armor: Bonus;
}

export interface ItemUse {
  effect: "HEAL" | "MANA" | "DAMAGE";
  target?: "SINGLE" | "SPOT" | "AROUND" | "FRIEND" | "CONE" | "SELF";
  element?: Element;
  power: number;
  range_tiles?: number;
  size?: number;
  cooldown_ms?: number;
  magic_required?: number;
}

export const listItems = () => request<ItemKind[]>("GET", "items");

export interface ForgeRules {
  /** The item every step uses up, and the one that improves the odds. */
  dust: string;
  core: string;
  /** Percent. */
  chance: number;
  core_chance: number;
  core_saves: number;
  /** The highest tier and what multiplies the gold, for each of the four classes of items. */
  most: number[];
  cost: number[];
  tiers: { gold: number; dust: number; power: number; effect_bp: number }[];
}

/** RIDE is only for animals that carry you. */
export type Effect = "LIFE_LEECH" | "MANA_LEECH" | "CRIT" | "SPEED" | "DAMAGE" | "RESIST" | "SKILL" | "ATTRIBUTE" | "HEALTH" | "MANA" | "GUARD" | "RIDE";

export interface EnchantEntry {
  key: string;
  name: string;
  sprite: string;
  slots: string[];
  effect: Effect;
  target?: string;
  /** Of fighting. */
  hours: number;
  levels: { value: number; gold: number; items: Goods[] }[];
}

export interface RefiningRules {
  /** The item that keeps equipment from harm. */
  ward: string;
  /** One for every step from +1. The four chances are in hundredths of a percent and add up to 100%. Gold is times the item's level. */
  levels: { gold: number; items: Goods[]; success_bp: number; fail_bp: number; downgrade_bp: number; break_bp: number; power: number }[];
}

export interface RarityRules {
  /** From common to mythic. */
  ranks: {
    affixes: number;
    weight: number;
    power: number;
    /** How much essence melting gives. */
    essence: number;
    /** What reforging costs (gold times the item's level), and the chance in percent that it becomes rarer. */
    gold: number;
    items: Goods[];
    rise: number;
    /** How many item levels it is worth, and the least level of the monsters that leave it. */
    levels: number;
    from_level: number;
  }[];
  affixes: AffixEntry[];
  boss_rolls: number;
  scrap: string;
  scrap_levels: number;
  essence: string;
  /** More item levels for what bosses leave. */
  boss_levels: number;
  /** Percent stronger for each item level above the usual one. */
  level_power: number;
  /** How far below the item level somebody can already wear it. */
  ahead: number;
}

/** A bonus that rare items can have. */
export interface AffixEntry {
  key: string;
  name: string;
  effect: Effect;
  target: string;
  slots: string[];
  /** The lowest rarity it appears on. */
  rank: number;
  low: number;
  high: number;
  /** Percent more for every item level. */
  growth: number;
  weight: number;
}

export interface GemRules {
  /** How many make one of the next grade. */
  combine: number;
  grades: { gold: number; chance: number; shatter: number; safe_gold: number }[];
}

export interface Recipe {
  key: string;
  item: string;
  quantity: number;
  level: number;
  gold: number;
  items: Goods[];
  chance: number;
}

export interface EvolutionStep {
  gold: number;
  items: Goods[];
  power: number;
}

export interface Ascension {
  level: number;
  back_to: number;
  gold: number;
  items: Goods[];
  points: number;
  powers: { effect: string; percent: number }[];
}

export interface EvolutionRules {
  stages: (EvolutionStep & { plus: number })[];
  pets: EvolutionStep[];
  ascensions: Ascension[];
}

export interface PetEntry {
  key: string;
  name: string;
  look: Look;
  /** What wins it over. */
  item: string;
  mount: boolean;
  most_level: number;
  /** At its highest level. */
  bonuses: Bonus[];
}

export interface Workshop {
  forge: ForgeRules;
  enchants: EnchantEntry[];
  refining: RefiningRules;
  rarities: RarityRules;
  gems: GemRules;
  recipes: Recipe[];
  evolution: EvolutionRules;
  pets: PetEntry[];
}

/** Something in the store. It costs crowns, and is a boost, items or both. */
export interface Product {
  key: string;
  name: string;
  sprite: string;
  category: string;
  description: string;
  price: number;
  items?: Goods[];
  boost?: { rate: "XP" | "SKILL" | "MAGIC" | "LOOT"; percent: number; minutes: number } | null;
}

/** An ultimate spell. Its power counts for a hundred of the caster's strength, or for one hit of their weapon. */
export interface Ultimate {
  key: string;
  name: string;
  description: string;
  words?: string;
  icon: number;
  mana_cost: number;
  cooldown_ms: number;
  power: number;
  effect: string;
  target: string;
  element: Element;
  range_tiles?: number;
  size?: number;
  scaling?: string;
}

export interface WheelSlice {
  attribute: string;
  spell: Ultimate;
}

export interface Wheel {
  /** Points that fill a slice. */
  full: number;
  /** Points that every level brings, until all slices are full. */
  per_level: number;
  bonuses: Record<string, { effect: string; percent: number }>;
  /** Four slices for every class that characters start with. */
  classes: Record<string, WheelSlice[]>;
}

export type NodeKind = "START" | "ATTRIBUTE" | "SMALL" | "NOTABLE" | "KEYSTONE" | "SOCKET";

/** Something to learn in the passive tree. */
export interface TreeNode {
  id: number;
  kind: NodeKind;
  name: string;
  x: number;
  y: number;
  effects: { effect: string; target: string; value: number }[];
  /** Who begins here, for a START. */
  class?: string;
}

export interface TreeRules {
  nodes: TreeNode[];
  links: [number, number][];
  /** Points for each level, and the most from levels. 0: until the whole tree is learned. */
  per_level: number;
  most: number;
  per_ascension: number;
  /** What an ATTRIBUTE node adds. */
  attribute: number;
  /** How much of its usual effect a gem has in a SOCKET, in percent. */
  socket: number;
  /** Gold for each level to forget one, from level `free_until` on. */
  refund: number;
  free_until: number;
}

/** `caps` says how much of an effect the whole tree can give. */
export const getTree = () => request<TreeRules & { caps: Record<string, number> }>("GET", "tree");
export const getStore = () => request<Product[]>("GET", "store");
/** What a character has done against one kind of boss. The best share is in percent. */
export interface BossRecord {
  name: string;
  times: number;
  best: number;
  last: string;
}
/** One time somebody died. `level` is the one before it. */
export interface Death {
  killer: string;
  map: string;
  level: number;
  levels_lost: number;
  xp_lost: number;
  died_at: string;
}
export interface Deaths {
  count: number;
  /** The latest first. */
  latest: Death[];
}
/** A player that somebody has killed, at which level, and what it was worth. */
export interface Kill {
  victim: string;
  level: number;
  map: string;
  /** In a world with skulls, without having been attacked. */
  unjust: boolean;
  xp: number;
  killed_at: string;
}
export interface Kills {
  count: number;
  latest: Kill[];
}
export const getDeaths = (id: number) => request<Deaths & { kills: Kills }>("GET", `characters/${id}/deaths`);
export const getBossRecord = (id: number) => request<BossRecord[]>("GET", `characters/${id}/bosses`);
export interface Achievement {
  key: string;
  name: string;
  description: string;
  /** Once for the whole account. Otherwise every character can earn it. */
  account: boolean;
  /** VIP points it brings. */
  points: number;
  amount: number;
  measure: string;
}
export interface VipLevel {
  points: number;
  /** Percent more experience, faster skills, more loot, and less lost by dying. */
  xp: number;
  skill: number;
  loot: number;
  death: number;
}
export const getAchievements = () => request<{ achievements: Achievement[]; vip: VipLevel[] }>("GET", "achievements");
/** Something the staff have planned, for example a double experience weekend. */
export interface CalendarEvent {
  name: string;
  starts_at: string;
  ends_at: string;
  effects: { kind: string; multiplier: number }[];
}
export const getCalendar = () => request<CalendarEvent[]>("GET", "calendar");
export const getWheel = () => request<Wheel>("GET", "wheel");
export const getWorkshop = () => request<Workshop>("GET", "workshop");

/** A tile of a map. `slot` says which map, and x and y are counted from its own corner. */
export interface Spot {
  slot: number;
  x: number;
  y: number;
}

export interface GuideLink extends Spot {
  to: Spot;
  /** Has to be used from the tile next to it. All others take you when you step on them. */
  use: boolean;
  level: number;
  /** What you need to carry, or "". */
  item: string;
  /** Which quest you need to have done, or "". */
  quest: string;
  /** Not a way that is walked: the tide carries you from one map to the other every so many seconds. The spot is one that both have. */
  tide?: number;
}

export interface GuidePerson extends Spot {
  key: string;
  name: string;
  buys: boolean;
  bank: boolean;
  sells: [key: string, price: number][];
}

export interface GuideSpawn extends Spot {
  monster: string;
  radius: number;
  amount: number;
  seconds: number;
}

export interface GuideMonster {
  name: string;
  level: number;
  xp: number;
  boss: boolean;
  loot: string[];
}

export interface GuideGoal {
  kind: "KILL" | "DELIVER" | "EXPLORE" | "TALK";
  /** A monster, an item or a place. */
  target: string;
  npc: string;
  amount: number;
}

export interface GuideQuest {
  key: string;
  name: string;
  level: number;
  requires: string;
  repeat: "NEVER" | "DAILY" | "WEEKLY" | "ALWAYS";
  giver: string;
  receiver: string;
  stages: GuideGoal[][];
}

/** Where everything in the world is. */
export interface Guide {
  /** Whether this server wants the client to offer its bots. */
  bots: boolean;
  maps: { slot: number; key: string; name: string; kind: "OVERWORLD" | "CAVE" | "DUNGEON"; level: number }[];
  links: GuideLink[];
  people: GuidePerson[];
  towns: (Spot & { name: string })[];
  chests: (Spot & { items: string[]; level: number; quest: string })[];
  spawns: GuideSpawn[];
  /** The Endless Stair: its map, and the middle of each of its rooms with how far they reach. */
  stair?: { slot: number; rooms: [x: number, y: number, radius: number][] } | null;
  places: { slot: number; key: string; x1: number; y1: number; x2: number; y2: number }[];
  monsters: Record<string, GuideMonster>;
  quests: GuideQuest[];
}

/** How many people play right now, or null while the game does not run. */
export const getOnline = () => request<{ players: number | null }>("GET", "online");

export const getGuide = () => request<Guide>("GET", "guide");

export type Aim = "CURRENT_TARGET" | "SELF" | "CROSSHAIR";

/** Either a spell or an item. */
export type Step = { spell?: string; item?: string; aim: Aim };

/** A button of the action bar, the key it is on, or both. */
export interface Hotkey {
  ctrl: boolean;
  shift: boolean;
  /** "" is a button without a key. */
  key: string;
  /** Which button of the action bar, from 0. Null is a key without a button. */
  place: number | null;
  /** Of several steps, only the first that is ready is done. Otherwise each that is. */
  first: boolean;
  /** One spell or item, or several, in order. */
  steps: Step[];
}

export interface HotkeySetup {
  spells: Spell[];
  hotkeys: Hotkey[];
  /** Keys of the spells that have had their chance to go onto the action bar. */
  learned: string[];
}

export const getHotkeys = (character: number) => request<HotkeySetup>("GET", `characters/${character}/hotkeys`);
export const saveHotkeys = (character: number, hotkeys: Hotkey[]) =>
  request<HotkeySetup>("PUT", `characters/${character}/hotkeys`, hotkeys);
/** Puts spells onto free buttons, unless they have been on one before. */
export const learnSpells = (character: number, keys: string[]) => request<HotkeySetup>("POST", `characters/${character}/hotkeys`, keys);

// ------------------------------------------------------------------- studio

export type Element = "PHYSICAL" | "FIRE" | "ICE" | "NATURE" | "ARCANE" | "HOLY";

/** Optional fields have a default on the server. */
export interface Ability {
  key: string;
  kind: "MELEE" | "RANGED" | "AOE" | "HEAL";
  element: Element;
  power_min: number;
  power_max: number;
  cooldown_ms: number;
  range_tiles?: number;
  radius?: number;
  telegraph_ms?: number;
  chance_bp?: number;
  /** RING leaves the middle free, and EACH marks a circle under everybody near. */
  shape?: "CIRCLE" | "NOVA" | "CONE" | "LINE" | "RING" | "CROSS" | "EACH";
  /** How long the ground goes on hurting afterwards. */
  linger_ms?: number;
  from_phase?: number;
}

export interface Phase {
  /** Percent of health left when it starts. */
  below: number;
  power: number;
  speed: number;
  say: string;
  summon: string;
  amount: number;
  /** Nothing hurts the boss while the helpers of this phase live, for a minute at most. */
  guard?: boolean;
}

export interface MonsterEntry {
  key: string;
  name: string;
  look: Look;
  level: number;
  hp_max: number;
  xp_reward: number;
  step_ms: number;
  armor?: number;
  resist?: Partial<Record<Element, number>>;
  aggro_range?: number;
  leash_range?: number;
  preferred_range?: number;
  flee_hp_bp?: number;
  retarget_ms?: number;
  retarget_rule?: string;
  is_boss?: boolean;
  /** To train on: it cannot be destroyed and pays nothing. */
  is_dummy?: boolean;
  /** Such a dummy, but only for exercise weapons. */
  is_exercise?: boolean;
  /** Hits far harder after fighting this long. 0 for never. */
  enrage_seconds?: number;
  phases?: Phase[];
  abilities: Ability[];
  gold_min?: number;
  gold_max?: number;
  loot?: Loot[];
}

export interface Loot {
  item: string;
  /** In millionths, before the loot rate. */
  chance_ppm: number;
  quantity_min?: number;
  quantity_max?: number;
  /** Only for those who reach this rank against a boss, counted from 1. 0 for everybody rewarded. */
  rank?: number;
}

/** As stored in items.json: everything that has its default value may be missing. */
export type ItemEntry = Pick<ItemKind, "key" | "name" | "sprite" | "kind"> & Partial<ItemKind>;

export interface NpcEntry {
  key: string;
  name: string;
  look: Look;
  x: number;
  y: number;
  direction: number;
  greeting: string;
  bank: boolean;
  buys: boolean;
  sells: { item: string; price: number }[];
  /** Things to talk about, each leading to more. */
  topics?: Topic[];
  /** Promotes players to a higher class. */
  trainer?: boolean;
  /** Raises the tier of equipment. */
  smith?: boolean;
  enchanter?: boolean;
}

export interface Topic {
  ask: string;
  say: string;
  topics?: Topic[];
}

export interface ClassEntry {
  key: string;
  name: string;
  description: string;
  look: Look;
  tier: number;
  hp_per_level: number;
  mp_per_level: number;
  hp_regen_per_10s: number;
  mp_regen_per_10s: number;
  death_loss_bp: number;
  skill_factors: Record<string, number>;
  /** Only for the first tier, where characters begin. */
  starting_items?: Goods[];
  base_attributes?: Record<string, number>;
  /** Only for the tiers above it. */
  promotes_from?: string;
  required_level?: number;
  promotion_gold?: number;
  promotion_quest?: string;
  /** What each attribute is worth, in percent. */
  scaling?: Record<string, number>;
}

export interface Goods {
  item: string;
  quantity: number;
}

export interface Goal {
  kind: "KILL" | "DELIVER" | "EXPLORE" | "TALK";
  /** A monster, an item or a place. */
  target?: string;
  /** Who to bring something to, or to talk to. */
  npc?: string;
  amount?: number;
  /** What the quest log says. Empty: something fitting. */
  text?: string;
  /** What the person answers. */
  say?: string;
}

export interface QuestEntry {
  key: string;
  name: string;
  level?: number;
  requires?: string;
  repeat?: "NEVER" | "DAILY" | "WEEKLY" | "ALWAYS";
  giver: string;
  receiver?: string;
  offer: string;
  done: string;
  stages: { journal: string; objectives: Goal[] }[];
  xp?: number;
  gold?: number;
  items?: Goods[];
}

/** What other editors need to know about a map. */
export interface MapSummary {
  key: string;
  name: string;
  kind: MapDocument["kind"];
  people: Record<string, string>;
  places: string[];
}

/** An entry with the version it was loaded at, so nobody overwrites somebody else's work. */
export interface Versioned<T> {
  value: T;
  version: string | null;
}

/** How many kills each step in the bestiary takes for creatures from some level on, and what it earns. */
export interface Ladder {
  name: string;
  from_level: number;
  kills: number[];
  points: number[];
}

export interface MarkEntry {
  key: string;
  name: string;
  effect: "DAMAGE" | "GUARD" | "LOOT" | "XP";
  percent: number;
  price: number;
}

export interface BestiaryRules {
  creatures: Ladder[];
  bosses: Ladder[];
  marks: MarkEntry[];
  move_gold: number;
  loot: number;
  loot_per: number;
  loot_most: number;
  second: number;
}

export interface EchoGroupEntry {
  name: string;
  weight: number;
  /** The key of the stronger kind they all are, or "". */
  strain: string;
  waves: { after: number; amount: number }[];
}

export interface EchoEntry {
  chance_bp: number;
  from_level: number;
  seconds: number;
  minutes: number;
  radius: number;
  counts: number;
  reward: number;
  groups: EchoGroupEntry[];
  /** Damage, health and the like are in percent. */
  warden: Omit<StrainEntry, "key" | "chance_bp" | "from_level" | "minutes" | "announce"> & { chance: number; chance_known: number; stronger: number; reach: number; points: number };
}

/** A stronger kind that any ordinary monster can appear as. Damage, health and the like are in percent. */
export interface StrainEntry {
  key: string;
  name: string;
  chance_bp: number;
  /** Only monsters of this level or more. */
  from_level: number;
  damage: number;
  health: number;
  xp: number;
  gold: number;
  loot: number;
  /** How many times the rarity of what it drops is rolled; the best counts. */
  rolls: number;
  scale: number;
  aura: string;
  /** Leaves after this long if nobody fights it. 0 for never. */
  minutes: number;
  /** Whether everybody on the map hears of it. */
  announce: boolean;
  /** More for what it leaves. */
  item_levels: number;
}

/** What a share of the work against a boss earns. Everything is in percent. */
export interface RewardRank {
  name: string;
  share: number;
  loot: number;
  gold: number;
  /** Further rolls for the rarity of equipment; the best counts. */
  rolls: number;
}

export interface Wave {
  /** Seconds after the raid began. */
  after: number;
  monster: string;
  map: string;
  x: number;
  y: number;
  radius: number;
  amount: number;
}

export interface RaidEntry {
  key: string;
  name: string;
  warning: string;
  text: string;
  /** 0 is Monday. Empty: every day. */
  days: number[];
  /** Such as "20:30", in the time of the server. */
  times: string[];
  /** Minutes before the start. */
  warn: number[];
  minutes: number;
  waves: Wave[];
}

export interface BossRules {
  /** What a point of healing and of damage taken counts, in percent of a point of damage. */
  healing: number;
  taken: number;
  ranks: RewardRank[];
  raids: RaidEntry[];
}

export interface Studio {
  /** Sprites drawn in the studio. */
  drawn: Versioned<Drawing>[];
  monsters: Versioned<MonsterEntry>[];
  classes: Versioned<ClassEntry>[];
  items: Versioned<ItemEntry>[];
  quests: Versioned<QuestEntry>[];
  forge: Versioned<ForgeRules>;
  enchants: Versioned<EnchantEntry>[];
  refining: Versioned<RefiningRules>;
  rarities: Versioned<RarityRules>;
  gems: Versioned<GemRules>;
  evolution: Versioned<EvolutionRules>;
  recipes: Versioned<Recipe>[];
  pets: Versioned<PetEntry>[];
  store: Versioned<Product>[];
  wheel: Versioned<Wheel>;
  tree: Versioned<TreeRules>;
  strains: Versioned<{ strains: StrainEntry[] }>;
  raids: Versioned<BossRules>;
  bestiary: Versioned<BestiaryRules>;
  echoes: Versioned<EchoEntry>;
  maps: MapSummary[];
  themes: Record<string, string>;
  roles: Record<string, string>;
}

export interface Spawn {
  monster: string;
  x: number;
  y: number;
  radius: number;
  amount: number;
  respawn_seconds: number;
}

export interface Zone {
  key: string;
  kind: "SAFE" | "JAIL" | "QUEST";
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

/** A way to somewhere else. Ladders and ropes are used, everything else works when you step on it. */
export interface Way {
  kind: "STAIRS" | "HOLE" | "PORTAL" | "DOOR" | "LADDER" | "ROPE";
  x: number;
  y: number;
  to_map: string;
  to_x: number;
  to_y: number;
  item?: string;
  consumes?: boolean;
  level?: number;
  quest?: string;
}

export interface Chest {
  key: string;
  x: number;
  y: number;
  gold?: number;
  items?: Goods[];
  level?: number;
  quest?: string;
  /** Until the same player can open it again. 0 is never. */
  hours?: number;
}

/** Rock with ore in it. Whoever digs empties it for everybody. */
export interface Vein {
  x: number;
  y: number;
  item: string;
  least?: number;
  most?: number;
  minutes?: number;
  level?: number;
}

export interface DungeonRules {
  level: number;
  max_players: number;
  minutes: number;
  lockout_minutes: number;
}

export interface MapDocument {
  name: string;
  kind: "OVERWORLD" | "CAVE" | "DUNGEON";
  /** Every group gets its own copy of a map with these. */
  dungeon: DungeonRules | null;
  map: WorldMap;
  towns: { name: string; x: number; y: number }[];
  zones: Zone[];
  spawns: Spawn[];
  npcs: NpcEntry[];
  links: Way[];
  chests: Chest[];
  veins: Vein[];
}

export interface Estimate {
  kill_seconds: number;
  damage_per_second: number;
  survive_seconds: number;
}

export interface Draft {
  seed: number;
  value: MonsterEntry;
  estimate: Estimate;
}

export interface Wishes {
  level: number;
  boss: boolean;
  seed?: number;
  theme?: string;
  role?: string;
}

export const getStudio = () => request<Studio>("GET", "studio");
export const saveMonster = ({ value, version }: Versioned<MonsterEntry>) =>
  request<Versioned<MonsterEntry>>("PUT", `studio/monsters/${value.key}`, { value, version });
export const deleteMonster = (key: string) => request<void>("DELETE", `studio/monsters/${key}`);
export const saveItem = ({ value, version }: Versioned<ItemEntry>) =>
  request<Versioned<ItemEntry>>("PUT", `studio/items/${value.key}`, { value, version });
export const deleteItem = (key: string) => request<void>("DELETE", `studio/items/${key}`);
export const saveDrawing = ({ value, version }: Versioned<Drawing>) => request<Versioned<Drawing>>("PUT", `studio/drawn/${value.key}`, { value, version });
export const deleteDrawing = (key: string) => request<void>("DELETE", `studio/drawn/${key}`);
export const saveForge = (rules: Versioned<ForgeRules>) => request<Versioned<ForgeRules>>("PUT", "studio/forge", rules);
export const saveEnchant = ({ value, version }: Versioned<EnchantEntry>) =>
  request<Versioned<EnchantEntry>>("PUT", `studio/enchants/${value.key}`, { value, version });
export const deleteEnchant = (key: string) => request<void>("DELETE", `studio/enchants/${key}`);
export const saveProduct = ({ value, version }: Versioned<Product>) =>
  request<Versioned<Product>>("PUT", `studio/store/${value.key}`, { value, version });
export const deleteProduct = (key: string) => request<void>("DELETE", `studio/store/${key}`);
export const saveWheel = (wheel: Versioned<Wheel>) => request<Versioned<Wheel>>("PUT", "studio/wheel", wheel);

export type RulesKey = "refining" | "rarities" | "gems" | "evolution" | "tree" | "strains" | "raids" | "bestiary" | "echoes";
export const saveRules = <K extends RulesKey>(key: K, rules: Studio[K]) => request<Studio[K]>("PUT", `studio/${key}`, rules);
export const saveRecipe = ({ value, version }: Versioned<Recipe>) => request<Versioned<Recipe>>("PUT", `studio/recipes/${value.key}`, { value, version });
export const deleteRecipe = (key: string) => request<void>("DELETE", `studio/recipes/${key}`);
export const savePet = ({ value, version }: Versioned<PetEntry>) => request<Versioned<PetEntry>>("PUT", `studio/pets/${value.key}`, { value, version });
export const deletePet = (key: string) => request<void>("DELETE", `studio/pets/${key}`);

export const saveClass = ({ value, version }: Versioned<ClassEntry>) =>
  request<Versioned<ClassEntry>>("PUT", `studio/classes/${value.key}`, { value, version });
export const saveQuest = ({ value, version }: Versioned<QuestEntry>) =>
  request<Versioned<QuestEntry>>("PUT", `studio/quests/${value.key}`, { value, version });
export const deleteQuest = (key: string) => request<void>("DELETE", `studio/quests/${key}`);
export const getMap = (key: string) => request<Versioned<MapDocument>>("GET", `studio/maps/${key}`);
export const saveMap = (key: string, document: Versioned<MapDocument>) => request<Versioned<MapDocument>>("PUT", `studio/maps/${key}`, document);
export const deleteMap = (key: string) => request<void>("DELETE", `studio/maps/${key}`);
export const generateMonsters = (wishes: Wishes) => request<Draft[]>("POST", "studio/generate", wishes);
export const estimateMonster = (value: MonsterEntry) => request<Estimate>("POST", "studio/estimate", { value });
