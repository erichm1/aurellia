export const capital = (word: string) => (word.charAt(0) + word.slice(1).toLowerCase()).replaceAll("_", " ");
/** What boosts from the store add to, by rate. */
export const BOOSTS: Record<string, string> = { XP: "experience", SKILL: "practice for weapon skills", MAGIC: "practice for magic", LOOT: "loot" };
export const amount = (value: number) => value.toLocaleString("en");

/** The most valuable first: 100 of one are one of the next. The server says it in the same words (game/words.py). */
const COINS = [["purple", 1_000_000], ["crystal", 10_000], ["platinum", 100], ["gold", 1]] as const;
export type Coin = (typeof COINS)[number][0];

/** Gold, exchanged for as few coins as possible. Nothing is one kind as well: no gold. */
export function coinsOf(gold: number): [coin: Coin, many: number][] {
  const found: [Coin, number][] = [];
  let left = Math.max(0, Math.floor(gold) || 0);
  for (const [coin, worth] of COINS) {
    if (left >= worth) found.push([coin, Math.floor(left / worth)]);
    left %= worth;
  }
  return found.length ? found : [["gold", 0]];
}
export const coinWords = (gold: number) => coinsOf(gold).map(([coin, many]) => `${amount(many)} ${coin}`).join(", ");

/** What something in the world is called within a sentence: "an oak", "stairs down", "a heap of bones". */
export function inWords(label: string): string {
  const name = label.replace(", sideways", "").toLowerCase();
  const [head] = name.split(/ of | down| up|,/);
  if (/[^su]s$|grass$/.test(head)) return name;
  return `${/^[aeiou]/.test(name) ? "an" : "a"} ${name}`;
}
