// The staff part of the API. The server checks every permission again.
import type { Enchanted } from "../ui/tiers";
import { request } from "../net/api";
import type { World } from "../game/pvp";
import type { Deaths, Kills } from "../net/api";
import type { RaidNews } from "../net/protocol";
import type { Content } from "./wiki/book";

/** Everything the wiki is written from. */
export const getWiki = () => request<Content>("GET", "staff/wiki");

export interface Matrix {
  permissions: Record<string, string>;
  roles: Record<string, { name: string; rank: number; permissions: string[] }>;
  rank: number;
  /** Your own account. */
  account: number;
  classes: Record<string, string>;
  attributes: string[];
  skills: string[];
}

export interface OnlinePlayer {
  id: number;
  account: number;
  name: string;
  level: number;
  class: string;
  map: string;
  x: number;
  y: number;
  title: string;
  modes: string[];
  jailed: boolean;
  muted: boolean;
  connected: boolean;
  /** Whether the computer plays it. */
  cpu: boolean;
}

/** One moment: seconds since 1970, players, ticks per second, percent of one processor core. */
export type Moment = [at: number, players: number, tps: number, cpu: number];

export interface Live {
  running: true;
  now: number;
  started_at: number;
  restart_at: number | null;
  stats: { tps: number; cpu: number; memory_mb: number; tick_ms: [usual: number, slow: number, worst: number] } | Record<string, never>;
  history: Moment[];
  maps: { key: string; name: string }[];
  /** The copies that are open right now. */
  dungeons: { name: string; players: number; seconds: number }[];
  bosses: { name: string; map: string; x: number; y: number; health?: number; fighters?: number; seconds: number; spot?: string }[];
  raids: RaidNews[];
  monsters: number;
  piles: number;
  players: OnlinePlayer[];
}
export type Status = Live | { running: false; last_seen: string | null };

export interface Brief {
  id: number;
  name: string;
  level: number;
  class: string;
  online: boolean;
  deleted: boolean;
}

export interface AccountRow {
  id: number;
  username: string;
  last_login: string | null;
  roles: string[];
  punished: string[];
  characters: Brief[];
}

export type PunishmentKind = "BAN" | "MUTE" | "JAIL";
export interface Punishment {
  id: number;
  kind: PunishmentKind;
  reason: string;
  created_at: string;
  expires_at: string | null;
  by: string | null;
  lifted_at: string | null;
  lifted_by: string | null;
  active: boolean;
}

export interface Account {
  id: number;
  username: string;
  created_at: string;
  last_login: string | null;
  verified: boolean;
  roles: string[];
  rank: number;
  characters: Brief[];
  punishments: Punishment[];
  /** Only with the permission to see private details. */
  email?: string;
  logins?: { at: string; ip: string | null; succeeded: boolean }[];
  same_address?: { id: number; username: string }[];
}

export interface OwnedItem {
  id: number;
  name: string;
  sprite: string;
  quantity: number;
  place: number;
  test: boolean;
  tier: number;
  enchants: Enchanted[];
  plus: number;
  rarity: number;
  stage: number;
  affixes: [key: string, value: number][];
  gems: string[];
  /** The item level of something rare. */
  level: number;
  most_plus: number;
  sockets: number;
  most_stage: number;
  /** What it could have: see the Studio. */
  tier_class: number;
  enchant_slots: number;
  worn_on: string;
}

export interface CharacterDetail extends Brief {
  account: number;
  username: string;
  xp: number;
  points: number;
  hp: number;
  mp: number;
  gold: number;
  bank: number;
  /** Of the whole account. */
  crowns: number;
  vip_points: number;
  vip: number;
  achievements: { character: number; account: number };
  deaths: Deaths;
  kills: Kills;
  ascension: number;
  /** From the passive tree: how many nodes, and the names of notables and keystones. */
  passives: { learned: number; notable: string[]; gems: string[] };
  pets: { key: string; stage: number; level: number; active: boolean }[];
  map: string;
  x: number;
  y: number;
  created_at: string;
  last_seen_at: string | null;
  /** The last two weeks, newest first: day, experience earned, level-ups. */
  days: [day: string, xp: number, levels: number][];
  attributes: Record<string, number>;
  skills: Record<string, number>;
  items: OwnedItem[];
  quests: { name: string; state: string; stage: number; times: number; again: string | null }[];
  /** Dungeons they cannot enter yet. */
  lockouts: { name: string; until: string }[];
}

export type RateKind = "XP" | "SKILL" | "MAGIC" | "LOOT";
export interface Bracket {
  level_min: number;
  level_max: number | null;
  multiplier: number;
}
export interface RateEvent {
  id: number;
  name: string;
  kind: RateKind | "RESPAWN";
  multiplier: number;
  starts_at: string;
  ends_at: string;
}
export interface Rates {
  stages: Record<RateKind, Bracket[]>;
  events: RateEvent[];
}

interface Somebody {
  id: number;
  name: string;
  account: number;
}
export interface Report {
  id: number;
  body: string;
  status: "OPEN" | "ESCALATED" | "CLOSED";
  answer: string;
  created_at: string;
  reporter: Somebody;
  target: Somebody;
  handled_by: string | null;
}

export interface ChatRow {
  id: number;
  at: string;
  character: number;
  name: string;
  channel: number;
  /** For whom, if it was private. */
  to: string;
  text: string;
}
export interface StaffRow {
  id: number;
  actor_id: number | null;
  actor_name: string;
  action: string;
  target_type: string;
  target_id: number | null;
  target_name: string;
  detail: Record<string, unknown>;
  reason: string;
  created_at: string;
  ip?: string | null;
}
export interface ItemRow {
  id: number;
  at: string;
  kind: string;
  item: number;
  name: string;
  quantity: number;
  operation: string;
  detail: Record<string, unknown>;
  from: number | null;
  from_name: string | null;
  to: number | null;
  to_name: string | null;
}
export interface GoldRow {
  id: number;
  at: string;
  character: number;
  name: string | null;
  purse: "GOLD" | "BANK";
  delta: number;
  balance: number;
  reason: string;
  operation: string;
}
/** What is left of the older entries: the total of one day. */
export interface ItemDay {
  id: number;
  day: string;
  kind: string;
  name: string;
  quantity: number;
  character: number;
  character_name: string | null;
}
export interface GoldDay {
  id: number;
  day: string;
  character: number;
  character_name: string | null;
  reason: string;
  gained: number;
  paid: number;
}

export interface MarketOffer {
  id: number;
  character: number;
  name: string;
  buying: boolean;
  item: string;
  sprite: string;
  tier: number;
  quantity: number;
  price: number;
  expires_at: string;
}
export interface GuildRow {
  id: number;
  name: string;
  tag: string;
  notice: string;
  members: number;
  created_at: string;
  leader: string;
  character: number | null;
}

export interface Economy {
  gold: number;
  bank: number;
  /** Carried and in the bank. The other two are of people only. */
  cpu_gold: number;
  items: number;
  flows: Record<string, [earned: number, spent: number]>;
  earners: { character: number; name: string | null; gained: number; times: number }[];
  richest: { character: number; name: string; total: number; cpu: boolean }[];
  problems: { character: number; name: string; what: string; extra: number }[];
}

const get = <T>(path: string) => request<T>("GET", `staff/${path}`);
const post = <T = void>(path: string, body: unknown = {}) => request<T>("POST", `staff/${path}`, body);
const query = (parts: Record<string, string | number | undefined>) =>
  new URLSearchParams(Object.entries(parts).flatMap(([key, value]) => (value === undefined || value === "" ? [] : [[key, String(value)]]))).toString();

export const getMatrix = () => get<Matrix>("matrix");
export const getStatus = () => get<Status>("status");
export const announce = (text: string) => post("announce", { text });
export const saveEveryone = () => post<{ result: number }>("server/save");
export const restart = (seconds: number, reason: string) => post("server/restart", { seconds, reason });
export const cancelRestart = () => post("server/cancel-restart");

export interface Upkeep {
  plan: { restarts: boolean; restart_days: number[]; restart_times: string[]; restart_message: string; backup_hours: number; cpu_players: boolean; auto_sell_percent: number; monster_density: number; pvp: World; pvp_level: number };
  /** What time it is for the server, such as "14:05". */
  clock: string;
  next_restart: number | null;
  backups: { name: string; made_at: string; reason: string; size: number }[];
  backup_problem: string;
}
export const getUpkeep = () => get<Upkeep>("upkeep");
export const setUpkeep = (plan: Upkeep["plan"]) => request<Upkeep>("PUT", "staff/upkeep", plan);
export const backUp = () => post("backups");

export const findAccounts = (q: string, only: string) => get<AccountRow[]>(`accounts?${query({ q, only })}`);
export const getAccount = (id: number) => get<Account>(`accounts/${id}`);
export const setRoles = (id: number, roles: string[], reason: string) => request("PUT", `staff/accounts/${id}/roles`, { roles, reason });
export const punish = (id: number, kind: PunishmentKind, minutes: number | null, reason: string) =>
  post(`accounts/${id}/punishments`, { kind, minutes, reason });
export const liftPunishment = (id: number, reason: string) => post(`punishments/${id}/lift`, { reason });

export const getCharacter = (id: number) => get<CharacterDetail>(`characters/${id}`);
export const editCharacter = (id: number, changes: Record<string, unknown>, reason: string) =>
  request<{ changed: Record<string, [unknown, unknown]> }>("PATCH", `staff/characters/${id}`, { changes, reason });
export const actOn = (id: number, action: "kick" | "move" | "rename" | "give" | "take" | "improve" | "crowns" | "vip", data: Record<string, unknown>) =>
  post(`characters/${id}/${action}`, data);

export type RankBy = "xp" | "levels";
/** What was achieved on one day. */
export type DayDone = [xp: number, levels: number, lostXp: number, lostLevels: number];
export interface Ranking {
  /** By the server's clock, "2026-12-28". */
  today: string;
  /** The seven days shown, newest first. All the other lists of days have the same order. */
  days: string[];
  /** How many there are. The list ends after the first hundred. */
  players: number;
  /** Of everybody together. */
  totals: DayDone[];
  rows: (Brief & { xp: number; ascension: number; cpu: boolean; days: DayDone[] })[];
}
/** `sort` is "level", "week" or one of the days. */
export const getRanking = (filter: { sort: string; by: RankBy; until?: string; cpu?: 0 }) => get<Ranking>(`ranking?${query(filter)}`);

export const getRates = () => get<Rates>("rates");
export const setStages = (kind: RateKind, brackets: Bracket[]) => request<Rates>("PUT", "staff/rates", { kind, brackets });
export const addEvent = (event: { name: string; kinds: string[]; multiplier: number; starts_at: string | null; hours: number }) => post("events", event);
export const endEvent = (id: number) => request<void>("DELETE", `staff/events/${id}`);

export const getReports = (closed: boolean, before?: number) =>
  get<{ open: number; reports: Report[] }>(`reports?${query({ closed: closed ? 1 : undefined, before })}`);
export const getReportChat = (id: number) => get<ChatRow[]>(`reports/${id}`);
export const handleReport = (id: number, status: Report["status"], answer: string) => request<void>("PATCH", `staff/reports/${id}`, { status, answer });

export const getLog = <T>(kind: string, filter: Record<string, string | number | undefined>) =>
  get<{ rows: T[]; more: boolean }>(`logs/${kind}?${query(filter)}`);
const PAGE = 50; // as on the server
/** One victory over a boss, with everybody who was part of it. */
export interface Victory {
  id: number;
  name: string;
  level: number;
  /** The raid it was part of, or "". */
  raid: string;
  map: string;
  x: number;
  y: number;
  appeared_at: string | null;
  killed_at: string;
  seconds: number;
  /** Shares are in percent. */
  fighters: { id: number; name: string; damage: number; healing: number; taken: number; share: number; rank: string }[];
}
const VICTORIES = 50;
export const getVictories = async (filter: Record<string, string | number | undefined>) => {
  const rows = await get<Victory[]>(`bosses?${query(filter)}`);
  return { rows, more: rows.length === VICTORIES };
};
export const bringBack = (spot: string) => request<{ result: string }>("POST", "staff/bosses", { spot });
export const runRaid = (key: string, action: "start" | "stop", seconds = 0) => request<{ result: string }>("POST", `staff/raids/${key}`, { action, seconds });
export const getMarket = async (filter: Record<string, string | number | undefined>) => {
  const rows = await get<MarketOffer[]>(`market?${query(filter)}`);
  return { rows, more: rows.length === PAGE };
};
export const endOffer = (id: number, reason: string) => request("DELETE", `staff/market/${id}`, { reason });
export const getGuilds = () => get<GuildRow[]>("guilds");
export const endGuild = (id: number, reason: string) => request("DELETE", `staff/guilds/${id}`, { reason });
export const getEconomy = () => get<Economy>("economy");
