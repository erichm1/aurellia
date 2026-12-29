// What the hunt analyser works out from the sums the server sends: so much an hour, how it went lately, and who owes whom.
import type { GroupHunt, Hunt, HuntSums } from "../net/protocol";

/** The places of the sums in what the server sends. */
export const [XP, LOOT, SUPPLIES, DAMAGE, HEALING, TAKEN] = [0, 1, 2, 3, 4, 5];
export const MINUTES = 30; // in the picture
const MINUTE_MS = 60_000;
/** "Lately" is this long. */
export const LATELY_MS = 5 * MINUTE_MS;

/** The first minute counts as a whole one, or a single kill would look like millions. */
export const perHour = (total: number, seconds: number) => (total ? Math.round((total * 3600) / Math.max(60, seconds)) : 0);
export const balance = (sums: HuntSums) => sums[LOOT] - sums[SUPPLIES];

export class Analysis {
  mine: Hunt | null = null;
  group: GroupHunt | null = null;
  private at = 0;
  private history: { at: number; sums: HuntSums }[] = [];

  learn(mine: Hunt, group: GroupHunt | null, now: number): void {
    const last = this.history.at(-1);
    if (last && mine.sums.some((sum, i) => sum < last.sums[i])) this.history = []; // it began again
    if (!this.history.length) this.history.push({ at: now - mine.seconds * 1000, sums: [0, 0, 0, 0, 0, 0] });
    this.history.push({ at: now, sums: mine.sums });
    const old = now - (MINUTES + 1) * MINUTE_MS;
    while (this.history.length > 2 && this.history[1].at < old) this.history.shift();
    [this.mine, this.group, this.at] = [mine, group, now];
  }

  /** Seconds since it began, also between two messages. */
  elapsed(hunt: { seconds: number } | null, now: number): number {
    return hunt?.seconds ? hunt.seconds + Math.max(0, now - this.at) / 1000 : 0;
  }

  /** What a sum was at some moment. */
  private sumAt(what: number, when: number): number {
    let sum = 0;
    for (const { at, sums } of this.history) {
      if (at > when) break;
      sum = sums[what];
    }
    return sum;
  }

  /** So much an hour over the last minutes. */
  lately(what: number, now: number): number {
    if (!this.mine) return 0;
    return perHour(this.sumAt(what, now) - this.sumAt(what, now - LATELY_MS), Math.min(LATELY_MS / 1000, this.elapsed(this.mine, now)));
  }

  /** So much an hour in each of the last minutes, the latest one last. Only as many as the hunt is old. */
  minutes(what: number, now: number): number[] {
    const many = Math.min(MINUTES, Math.ceil(this.elapsed(this.mine, now) / 60));
    return Array.from({ length: many }, (_, i) => {
      const end = now - (many - 1 - i) * MINUTE_MS;
      return (this.sumAt(what, end) - this.sumAt(what, end - MINUTE_MS)) * 60;
    });
  }
}

export interface Split {
  total: number;
  /** What is left for each one. */
  each: number;
  payments: { from: string; to: string; gold: number }[];
}

/** Who has to give whom how much gold until everybody has gained, or lost, the same. */
export function splitLoot(members: GroupHunt["members"]): Split {
  const total = members.reduce((sum, [, , , sums]) => sum + balance(sums), 0);
  const each = members.length ? Math.floor(total / members.length) : 0;
  const over = members.map(([, name, , sums]) => ({ name, gold: balance(sums) - each }));
  const givers = over.filter(({ gold }) => gold > 0).sort((a, b) => b.gold - a.gold);
  const takers = over.filter(({ gold }) => gold < 0).sort((a, b) => a.gold - b.gold);
  const payments: Split["payments"] = [];
  for (const taker of takers) {
    for (const giver of givers) {
      const gold = Math.min(giver.gold, -taker.gold);
      if (gold <= 0) continue;
      payments.push({ from: giver.name, to: taker.name, gold });
      giver.gold -= gold;
      taker.gold += gold;
    }
  }
  return { total, each, payments };
}

/** The same as text, to paste into the chat of the group. */
export function splitText(members: GroupHunt["members"], seconds: number): string {
  const { total, each, payments } = splitLoot(members);
  const say = (gold: number) => gold.toLocaleString("en");
  return [
    `Group hunt, ${duration(seconds)}. Balance ${say(total)} gold, ${say(each)} each.`,
    ...members.map(([, name, , sums]) => `${name}: loot ${say(sums[LOOT])}, supplies ${say(sums[SUPPLIES])}, balance ${say(balance(sums))}, damage ${say(sums[DAMAGE])}, healing ${say(sums[HEALING])}`),
    ...payments.map(({ from, to, gold }) => `${from} gives ${to} ${say(gold)} gold.`),
  ].join("\n");
}

export function duration(seconds: number): string {
  const [h, m, s] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, Math.floor(seconds) % 60];
  return h ? `${h} h ${m} min` : m ? `${m} min ${s} s` : `${s} s`;
}
