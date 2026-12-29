import type { ReactNode } from "react";
import type { ItemEntry, Studio } from "../net/api";
import { ItemIcon } from "../ui/items";

export const KINDS = { EQUIPMENT: "Equipment", POTION: "Potion", RUNE: "Rune", GOODS: "Goods" };

interface Props<T extends { item: string }> {
  studio: Studio;
  rows: T[];
  onChange: (rows: T[]) => void;
  /** A new row for an item that was just picked. */
  create: (item: ItemEntry) => T;
  /** The fields next to the item. */
  children: (row: T, item: ItemEntry | undefined, change: (part: Partial<T>) => void) => ReactNode;
  max: number;
  empty: string;
  /** Leave out items that are already in the list. */
  once?: boolean;
}

/** A list of items with something to fill in for each: loot, what a shop sells, what a class starts with. */
export function ItemList<T extends { item: string }>({ studio, rows, onChange, create, children, max, empty, once }: Props<T>) {
  const items = new Map(studio.items.map(({ value }) => [value.key, value]));
  const free = [...items.values()].filter((item) => !once || !rows.some((row) => row.item === item.key));
  return (
    <div className="item-list">
      {!rows.length && <p className="muted">{empty}</p>}
      {rows.map((row, i) => {
        const item = items.get(row.item);
        return (
          <div className="row" key={`${row.item}/${i}`} role="group" aria-label={item?.name ?? row.item}>
            {item && <ItemIcon sprite={item.sprite} />}
            <strong>{item?.name ?? row.item}</strong>
            {children(row, item, (part) => onChange(rows.map((r, j) => (j === i ? { ...r, ...part } : r))))}
            <button className="quiet" onClick={() => onChange(rows.filter((_, j) => j !== i))}>
              Remove
            </button>
          </div>
        );
      })}
      {rows.length < max && free.length > 0 && (
        <select aria-label="Add an item" value="" onChange={(event) => onChange([...rows, create(items.get(event.target.value)!)])}>
          <option value="">Add an item…</option>
          {Object.entries(KINDS).map(([kind, label]) => (
            <optgroup key={kind} label={label}>
              {free
                .filter((item) => item.kind === kind)
                .sort((a, b) => a.name.localeCompare(b.name))
                .map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.name}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
      )}
    </div>
  );
}
