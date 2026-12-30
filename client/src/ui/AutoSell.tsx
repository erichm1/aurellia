// What you sell without lifting a finger: how, and which things.

import type { GameClient, Owned } from "../game/GameClient";
import { TREASURE } from "../game/bot";
import { itemName, precious, TipIcon } from "./items";

export const MODES = ["Off", "When I talk to a merchant", "At once when I find it"];

/** Whether it goes by itself the next time there is a chance. */
export function sellsItself(client: GameClient, item: Owned): boolean {
  const { mode, common, keys } = client.autosell;
  const kind = client.kinds.get(item.key);
  if (!mode || !kind?.value || item.test || client.isLocked(item) || item.enchants.length || precious(item)) return false;
  return keys.has(item.key) || (common && !item.craft && !!kind.slot && kind.slot !== "AMMO" && kind.slot !== "BACKPACK");
}

/** What goes when you sell many things at once: which sorts, and equipment up to which rarity. */
export interface Choice {
  sorts: string[];
  rarity: number;
}

export function readChoice(text: string | null): Choice {
  try {
    const { sorts, rarity } = JSON.parse(text ?? "");
    if (Array.isArray(sorts) && Number.isInteger(rarity)) return { sorts: sorts.filter((sort) => typeof sort === "string"), rarity };
  } catch {
    // The usual then.
  }
  return { sorts: ["gear", "other"], rarity: 3 };
}

/** Whether somebody who chose that wants to sell it. What it took work to make is left out, and so are treasures. */
export function chosenToSell(client: GameClient, item: Owned, { sorts, rarity }: Choice): boolean {
  const kind = client.kinds.get(item.key);
  if (!kind || kind.exercise || client.isLocked(item) || kind.slot === "BACKPACK" || item.tier || item.enchants.length || item.craft?.[0] || item.craft?.[2] || item.craft?.[4].length) return false;
  if (kind.gem) return sorts.includes("gems");
  if (kind.slot === "AMMO" || kind.kind === "POTION" || kind.kind === "RUNE") return sorts.includes("supplies");
  if (kind.slot) return sorts.includes("gear") && (item.craft?.[1] ?? 0) <= rarity;
  return sorts.includes("other") && kind.value < TREASURE;
}

export function AutoSellPart({ client }: { client: GameClient }) {
  const { mode, common, keys, percent, full } = client.autosell;
  const listed = [...keys].sort((a, b) => itemName(client, a).localeCompare(itemName(client, b)));
  return (
    <details className="autosell">
      <summary>
        Auto sell <small>{mode || (full && percent) ? "on" : "off"}</small>
      </summary>
      <label className="check">
        <input type="checkbox" checked={full && !!percent} disabled={!percent} onChange={(event) => client.setAutoSell({ full: event.target.checked })} />
        Sell everything when my backpacks are full
      </label>
      <p>
        <small>
          At once, wherever you are, for {percent}% of what a merchant gives. Gems, treasures, potions, rare and improved things go too. Only what you have <b>locked</b> and exercise weapons stay. A cavebot can also
          walk to town with it, see its rules.
        </small>
      </p>
      <label className="amount">
        Other than that, sell
        <select value={mode} onChange={(event) => client.setAutoSell({ mode: Number(event.target.value) })}>
          {MODES.map((label, i) => (
            <option key={label} value={i} disabled={i === 2 && !percent}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <p>
        <small>
          {mode === 2 ? `Pays ${percent}% of what a merchant gives, for what monsters leave. Things you already carry go when you talk to a merchant, for the full price.` : "A merchant pays the full price, for everything in your backpacks."} Rare, improved
          enchanted and locked things stay with you, and so does what a quest asks for.
        </small>
      </p>
      <label className="check">
        <input type="checkbox" checked={common} onChange={(event) => client.setAutoSell({ common: event.target.checked })} />
        All common equipment
      </label>
      {listed.length ? (
        <ul className="rows">
          {listed.map((key) => (
            <li key={key}>
              <TipIcon client={client} itemKey={key} />
              <span>{itemName(client, key)}</span>
              <button onClick={() => client.setAutoSell({ key, on: false })} aria-label={`Keep ${itemName(client, key)}`}>
                Keep
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p>
          <small>To add other things, select them above and press Auto sell.</small>
        </p>
      )}
    </details>
  );
}
