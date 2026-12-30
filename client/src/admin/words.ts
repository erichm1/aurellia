// Turns what the API sends into words.

export const number = (value: number) => value.toLocaleString("en");
export const when = (time: string | number | null) =>
  time === null ? "never" : new Date(typeof time === "number" ? time * 1000 : time).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumSignificantDigits: 3 });
/** "1.24B" */
export const short = (value: number) => compact.format(value);
/** "Mon 28 Dec" for "2026-12-28" */
export const dayName = (day: string) => new Date(`${day}T00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }).replace(",", "");

/** "2 h 5 min", "40 s" */
export function duration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const [days, hours, minutes] = [Math.floor(s / 86400), Math.floor(s / 3600) % 24, Math.floor(s / 60) % 60];
  return [days && `${days} d`, hours && `${hours} h`, !days && minutes && `${minutes} min`].filter(Boolean).join(" ");
}

export const PUNISHMENTS = { BAN: "Banned", MUTE: "Muted", JAIL: "In jail" };
export const RATE_NAMES = { XP: "Experience", SKILL: "Skills", MAGIC: "Magic", LOOT: "Loot" };
/** What an event can make more of. */
export const EVENT_NAMES = { ...RATE_NAMES, RESPAWN: "Rapid respawn" };
export const CHANNELS = ["Nearby", "World", "Help", "Trade", "Group", "Guild", "Private"];
export const PLACES = ["Backpack", "Wearing", "Depot", "Carried"];
export const QUEST_STATES: Record<string, string> = { ACTIVE: "Doing it", READY: "Reward waiting", DONE: "Done" };

export const size = (bytes: number) => (bytes < 2 ** 20 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 2 ** 20).toFixed(1)} MB`);

/** Why gold or an item changed hands. */
export const CAUSES: Record<string, string> = {
  START: "Starting kit",
  LOOT: "Loot",
  PICKUP: "Picked up",
  DROP: "Dropped",
  NPC_BUY: "Bought from a merchant",
  NPC_SELL: "Sold to a merchant",
  BESTIARY: "Marks and favorites",
  TRADE: "Trade",
  CONSUME: "Used up",
  STAFF: "Staff",
  BANK: "Bank",
  QUEST: "Quest",
  CHEST: "Treasure chest",
  PROMOTION: "Promotion",
  FORGE: "Tiers",
  ENCHANT: "Enchantments",
  MARKET: "Market",
  MARKET_FEE: "Market fee",
  MARKETSALE: "Sold on the market",
  STORE: "Store",
  GUILD: "Founded a guild",
};

const isPlain = (value: unknown) => value === null || typeof value !== "object";

function say(value: unknown): string {
  if (value === null || value === undefined || value === "") return "nothing";
  if (value === true) return "yes";
  if (value === false) return "no";
  if (typeof value === "number") return number(value);
  if (Array.isArray(value)) return value.map(say).join(", ") || "nothing";
  if (typeof value === "object") {
    const it = value as Record<string, unknown>;
    if ("multiplier" in it && "level_min" in it) return `level ${it.level_min}${it.level_max === null ? "+" : `–${it.level_max}`} ×${it.multiplier}`;
    if ("item" in it && "quantity" in it) return `${it.quantity}x ${it.item}${it.test ? " (test)" : ""}`;
    return Object.entries(it).map(([key, inner]) => `${key} ${say(inner)}`).join(", ");
  }
  const text = String(value);
  return /^\d{4}-\d\d-\d\dT/.test(text) ? when(text) : text;
}

/** What the audit log stored about an action. A pair is before and after. */
export function describe(detail: Record<string, unknown>): string {
  return Object.entries(detail)
    .map(([key, value]) => {
      const name = key.replaceAll("_", " ");
      if (key === "minutes" && value === null) return "for good";
      const pair = Array.isArray(value) && value.length === 2 && (Array.isArray(value[0]) === Array.isArray(value[1])) && (Array.isArray(value[0]) || (key !== "to" && key !== "at" && value.every(isPlain)));
      return pair ? `${name}: ${say((value as unknown[])[0])} → ${say((value as unknown[])[1])}` : `${name}: ${say(value)}`;
    })
    .join("; ");
}
