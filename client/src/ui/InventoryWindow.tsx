import { useEffect, useState } from "react";
import type { GameClient, Owned } from "../game/GameClient";
import { BAG, DEPOT, PACKS, SLOTS, WORN } from "../net/protocol";
import { AutoSellPart } from "./AutoSell";
import { Coins, SLOT_NAMES, ThingName } from "./items";
import type { LayoutControl } from "./layout";
import { OwnSlot, packLabel, PackList, packOf, type Selection } from "./PackPanels";
import { useClientEvents } from "./useClient";

// As they are arranged around the body, three in a row.
const BODY = ["NECK", "HEAD", "BACKPACK", "MAIN_HAND", "CHEST", "OFF_HAND", "RING", "LEGS", "AMMO", "chase", "FEET", "secure"];

/** Adds something from the backpack to your side of the trade. */
export function offerItem(client: GameClient, item: Owned, quantity: number): void {
  const { mine } = client.trade!;
  const others = mine.items.filter(([id]) => id !== item.id).map(([id, , count]): [number, number] => [id, count]);
  client.offer(mine.gold, [...others, [item.id, quantity]]);
}

interface PanelProps {
  client: GameClient;
  layout: LayoutControl;
  selection: Selection;
}

/** What you wear, below your health. */
export function InventoryPanel({ client, layout, selection }: PanelProps) {
  const bag = client.at(BAG);
  const worn = client.at(WORN);
  const chosen = client.owned.get(selection.id ?? 0);
  const known = new Set(client.slots());
  const lost = [...bag.keys()].filter((number) => !known.has(number)).sort((a, b) => a - b);
  const shared = { client, layout, selection };
  const open = layout.open.includes("backpacks");
  return (
    <>
      <div className="paper-doll">
        {BODY.map((name) => {
          if (name === "secure") return <SecureButton key={name} client={client} />;
          if (name === "chase") return <ChaseButton key={name} client={client} />;
          const index = SLOTS.indexOf(name);
          return <OwnSlot key={index} {...shared} place={WORN} index={index} label={SLOT_NAMES[name]} item={worn.get(index)} empty={name === "AMMO" ? "Ammo" : name === "BACKPACK" ? "Pack" : SLOT_NAMES[name]} />;
        })}
      </div>
      <p className="purse">
        <Coins gold={client.gold} />
      </p>
      {chosen?.place === WORN && !client.isPack(chosen) && <Chosen key={chosen.id} client={client} item={chosen} />}
      <button className="wide" onClick={() => layout.toggle("backpacks")} aria-pressed={open} title="All of them, to arrange, name, sort and sell from">
        Backpacks
      </button>
      {lost.length > 0 && (
        <section className="pack" aria-label="Without a place">
          <p className="bad">These have no slot any more. Make room for them:</p>
          <div className="item-grid">
            {lost.map((i) => (
              <OwnSlot key={i} {...shared} place={BAG} index={i} label="Without a place" item={bag.get(i)} />
            ))}
          </div>
        </section>
      )}
    </>
  );
}

/** Stand still or walk after what you attack, as next to the boots in Tibia. */
function ChaseButton({ client }: { client: GameClient }) {
  useClientEvents(client, "chase");
  const { chase } = client;
  return (
    <button className="chase" aria-pressed={chase} aria-label="Chase" title={`${chase ? "You chase what you attack, until your weapon reaches it" : "You stand still while you attack"} (Q changes it)`} onClick={() => client.setChase(!chase)}>
      <svg viewBox="0 0 16 16" aria-hidden="true">
        {chase ? <path d="M9.5 3.2 6 5.5 4 8M9.5 3.2 8 8l3 2.5-.5 4M8 8l-1.5 3.5H2.5M8.8 5l2 2.2H13.5" /> : <path d="M8 4v6M8 5 5.5 9M8 5l2.5 4M8 10l-1.8 5M8 10l1.8 5" />}
        <circle cx={chase ? 11 : 8} cy={chase ? 1.9 : 2} r="1.6" />
      </svg>
      {chase ? "Chase" : "Stand"}
    </button>
  );
}

/** Whether you only hit players who have attacked you, as next to the boots in Tibia. Worlds without such fights do not have it. */
function SecureButton({ client }: { client: GameClient }) {
  useClientEvents(client, "pvp");
  const { world, secure } = client.pvp;
  if (world === "OFF") return <span />;
  return (
    <button className={`chase ${secure ? "" : "unsafe"}`} aria-pressed={secure} aria-label="Secure mode" title={secure ? "Secure mode is on: you only hit players who have attacked you" : "Secure mode is off: you hit every player you attack, and those your spells reach"} onClick={() => client.setSecure(!secure)}>
      <svg viewBox="0 0 16 16" aria-hidden="true">
        {secure ? <path d="M8 1.5 13.5 3.5V8c0 3.5-2.5 5.6-5.5 6.5C5 13.6 2.5 11.5 2.5 8V3.5ZM5.5 8l2 2 3.2-4" /> : <path d="M2 2l9 9M14 2 5 11M9.5 12.5l3-3M3.5 9.5l3 3M11.5 11.5 14 14M4.5 11.5 2 14" />}
      </svg>
      {secure ? "Secure" : "Attack"}
    </button>
  );
}

/** All your backpacks, and what the game does with your things by itself. */
export function BackpacksPanel({ client, layout, selection }: PanelProps) {
  const worn = [...client.at(WORN).values()];
  const allLocked = worn.length > 0 && worn.every(client.isLocked);
  return (
    <>
      <PackList client={client} layout={layout} selection={selection} />
      <div className="dress-up">
        <label className="check" title="When something better comes into your backpack, or you reach the level for it. Gems and enchantments move over.">
          <input type="checkbox" checked={client.autosell.wear} onChange={(event) => client.setOutfit(event.target.checked ? "on" : "off")} />
          Wear better items by itself
        </label>
        <label className="check" title="Everybody sees what you wear, in its own colours. Without this they see the outfit you chose.">
          <input type="checkbox" checked={client.autosell.show} onChange={(event) => client.setOutfit(event.target.checked ? "show" : "hide")} />
          Show what I wear on my character
        </label>
        <button onClick={() => client.setOutfit("best")} title="Compares everything you carry with what you wear. Gems and enchantments move over.">
          Wear the best now
        </button>
        <button onClick={() => client.lock(worn, !allLocked)} disabled={!worn.length} title="What is locked is not sold, dropped, traded, spent or melted, and stays on when something better turns up">
          {allLocked ? "Unlock what I wear" : "Lock what I wear"}
        </button>
      </div>
      <AutoSellPart client={client} />
    </>
  );
}

/** What you can do with the selected item, for those who prefer buttons to dragging. */
export function Chosen({ client, item }: { client: GameClient; item: Owned }) {
  const [wanted, setWanted] = useState(item.quantity);
  useEffect(() => setWanted((old) => Math.min(old, item.quantity)), [item.quantity]);
  const kind = client.kinds.get(item.key);
  const quantity = Math.max(1, Math.min(wanted || 1, item.quantity));
  const stacked = item.quantity > 1;
  const taken = client.at(BAG);
  const free = client.slots().find((slot) => !taken.has(slot));
  const listed = client.autosell.keys.has(item.key);
  const locked = client.isLocked(item);
  const all = client.packs();
  const mine = packOf(all, item);
  const packs = mine ? all.filter((pack) => pack !== mine) : [];
  return (
    <div className="chosen">
      <strong>
        <ThingName client={client} thing={item} />
      </strong>
      {stacked && (
        <label className="amount">
          How many
          <input type="number" min={1} max={item.quantity} value={wanted || ""} onChange={(e) => setWanted(e.target.valueAsNumber)} />
        </label>
      )}
      <div className="buttons">
        {(kind?.kind !== "GOODS" || kind.exercise || client.winsOver(item.key)) && (
          <button onClick={() => client.useItem(item)}>{item.place === WORN ? "Take off" : kind?.slot ? "Wear" : kind?.exercise ? (client.sheet?.exercise === item.key ? "Stop" : "Exercise") : "Use"}</button>
        )}
        <button aria-pressed={locked} onClick={() => client.lock([item], !locked)} title="What is locked is not sold, dropped, traded, spent or melted, and stays on when something better turns up">
          {locked ? "Unlock" : "Lock"}
        </button>
        {item.place !== WORN && (
          <>
            {client.trade && !locked && <button onClick={() => offerItem(client, item, quantity)}>Offer</button>}
            {client.depot && <button onClick={() => client.moveItem(item.id, DEPOT, -1, quantity)}>Store</button>}
            {stacked && quantity < item.quantity && free !== undefined && (
              <button onClick={() => client.moveItem(item.id, BAG, free, quantity)}>Split</button>
            )}
            {mine?.inside && (
              <button onClick={() => client.moveItem(item.id, PACKS, mine.inside!.number, quantity)} title={`Into ${packLabel(client, mine.inside)}`}>
                Move up
              </button>
            )}
            {!locked && <button onClick={() => client.dropItem(item.id, quantity)}>Drop</button>}
            {!locked && (!!kind?.value || listed) && (
              <button aria-pressed={listed} onClick={() => client.setAutoSell({ key: item.key, on: !listed })} title="Things of this kind are sold by themselves, as set below">
                Auto sell
              </button>
            )}
          </>
        )}
      </div>
      {packs.length > 0 && (
        <label className="amount">
          Move to
          <select value="" onChange={(event) => client.moveItem(item.id, PACKS, Number(event.target.value), quantity)}>
            <option value="" disabled>
              Choose…
            </option>
            {packs.map((pack) => (
              <option key={pack.number} value={pack.number}>
                {"\u2003".repeat(pack.depth)}
                {packLabel(client, pack)}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}
