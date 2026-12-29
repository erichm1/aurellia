// How backpacks and bags are arranged: in which order, and which of them lie inside another. See server/game/arrange.py.
import type { Owned } from "./GameClient";

/** What one of them can be for. Empty: anything. */
export type Purpose = "" | "GEAR" | "SUPPLIES" | "GEMS" | "OTHER";

/** One line of the arrangement, as the server sends it. */
export type Arranged = [id: number, inside: number, name: string, holds: Purpose];

/** A backpack or bag. Number 0 is the one you wear, or your pockets if you wear none. */
export interface Pack {
  number: number;
  item: Owned | undefined;
  room: number;
  /** What you call it. Empty if it only has its usual name. */
  name: string;
  holds: Purpose;
  /** The one it lies in. */
  inside: Pack | null;
  /** How many it lies in. */
  depth: number;
}

/** Puts them in order: the one you wear first, and after each one those inside it. Any that are not in the list come last. */
export function arranged(mine: Pick<Pack, "number" | "item" | "room">[], list: Arranged[]): Pack[] {
  const rows = new Map(list.map((row, i) => [row[0], { row, i }]));
  const all = mine.map((pack): Pack => {
    const [, , name = "", holds = ""] = rows.get(pack.item?.id ?? 0)?.row ?? [];
    return { ...pack, name, holds, inside: null, depth: 0 };
  });
  const place = (pack: Pack) => (pack.number ? (rows.get(pack.item!.id)?.i ?? list.length + pack.number) : -1);
  all.sort((a, b) => place(a) - place(b));
  const byId = new Map(all.map((pack) => [pack.item?.id, pack]));
  const outer = (pack: Pack) => (pack.number && byId.get(rows.get(pack.item!.id)?.row[1] || -1)) || null;
  const found: Pack[] = [];
  const add = (around: Pack | null, depth: number) => {
    for (const pack of all) {
      if (outer(pack) !== around || found.includes(pack)) continue;
      found.push(Object.assign(pack, { inside: around, depth }));
      add(pack, depth + 1);
    }
  };
  add(null, 0);
  return [...found, ...all.filter((pack) => !found.includes(pack))];
}

/** Those that lie next to each other with it, itself included. */
export const beside = (packs: Pack[], pack: Pack): Pack[] => packs.filter((other) => other.inside === pack.inside && other.number > 0);

/** In front of which one it has to go to move a step up or down among those beside it. 0 is the end, null: it cannot. */
export function step(packs: Pack[], pack: Pack, by: 1 | -1): number | null {
  const row = beside(packs, pack);
  const at = row.indexOf(pack);
  if (at < 0 || !row[at + by]) return null;
  return row[by < 0 ? at - 1 : at + 2]?.item?.id ?? 0;
}
