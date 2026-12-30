// How much more experience you earn right now than a monster is worth, and where that comes from.

import type { Party, Sheet } from "../net/protocol";

export interface XpBonus {
  /** Percent more than usual, all together. */
  percent: number;
  /** What it is made of, as somebody would write it. They multiply each other. */
  parts: [name: string, value: string][];
}

const number = (value: number) => value.toLocaleString("en", { maximumFractionDigits: 2 });
export const percentText = (percent: number): string => `${percent > 0 ? "+" : ""}${number(percent)}%`;

function left(seconds: number): string {
  const minutes = Math.ceil(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** `now` is in seconds since 1970. Marks from the bestiary are not in it, because they are for one kind of monster only. */
export function xpBonus({ rates, boosts, vip }: Pick<Sheet, "rates" | "boosts"> & Partial<Pick<Sheet, "vip">>, party: Pick<Party, "shared" | "problem" | "bonus"> | null, now: number): XpBonus {
  const [bought, until] = boosts.XP ?? [0, 0];
  const boost = until > now ? bought : 0;
  const group = party?.shared && !party.problem ? party.bonus : 0;
  const [level, honored] = vip ?? [0, 0];
  const server = Math.round((rates[0] / (1 + boost / 100) / (1 + honored / 100)) * 1000) / 1000; // the server has already put these into the rate
  const parts: XpBonus["parts"] = [["Server rate", `${number(server)}×`]];
  if (boost) parts.push([`Store boost, ${left(until - now)}`, percentText(boost)]);
  if (honored) parts.push([`VIP ${level}`, percentText(honored)]);
  if (group) parts.push(["Shared in group", percentText(group)]);
  return { percent: Math.round((rates[0] * (1 + group / 100) - 1) * 1000) / 10, parts };
}
