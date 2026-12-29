// Windows that open because of something in the world: loot, a depot chest, somebody in town, another player.
import { useEffect, useState } from "react";
import type { GameClient, Owned, Pile } from "../game/GameClient";
import { type Choice, chosenToSell, readChoice } from "./AutoSell";
import { BAG, DEPOT, DEPOT_ROOM, type Npc, type Offer, type Trade } from "../net/protocol";
import { offerItem } from "./InventoryWindow";
import { amount, Coins, coinWords, draggedItem, isItemDrag, itemName, ItemSlot, precious, ThingIcon, ThingName, TipIcon, unusable } from "./items";
import { RARITIES } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { Anvil, Gems, Making } from "./AnvilParts";
import { Enchanter, Smith } from "./WorkshopParts";

export function PileWindow({ client, pile }: { client: GameClient; pile: Pile }) {
  return (
    <Window title="On the ground" onClose={() => client.closePile()} className="small">
      <ul className="rows">
        {pile.things.map(([id, key, quantity, tier, craft]) => (
          <li key={id}>
            <ThingIcon client={client} thing={{ key, tier, craft }} />
            <span>
              <ThingName client={client} thing={{ key, tier, craft }} />
              {quantity > 1 && <small> ×{amount(quantity)}</small>}
            </span>
            <button onClick={() => client.take(pile, id)}>Take</button>
          </li>
        ))}
      </ul>
      <div className="actions">
        <button className="primary" onClick={() => client.take(pile)}>
          Take all
        </button>
      </div>
      <p>
        <small>Press F to pick up everything next to you.</small>
      </p>
    </Window>
  );
}

export function DepotWindow({ client }: { client: GameClient }) {
  useClientEvents(client, "items", "sheet", "autosell");
  const stored = client.at(DEPOT);
  return (
    <Window title="Depot" onClose={() => client.closeDepot()}>
      <p>
        <small>
          Safe from everything, and the same in every chest. {stored.size} of {DEPOT_ROOM} slots used. Double-click to move things.
        </small>
      </p>
      <button onClick={() => client.openMarket()}>Market</button>
      <div className="item-grid wide">
        {Array.from({ length: DEPOT_ROOM }, (_, i) => {
          const item = stored.get(i);
          return (
            <ItemSlot
              key={i}
              client={client}
              item={item}
              label={`Depot slot ${i + 1}`}
              onUse={() => client.moveItem(item!.id, BAG)}
              onDropItem={(id) => client.moveItem(id, DEPOT, i)}
            />
          );
        })}
      </div>
    </Window>
  );
}

// --------------------------------------------------------------- townspeople

const TALK = "Talk";
const SIGNS = { "!": "New quest", "?": "Something to do", "": "" };

export function NpcWindow({ client, npc }: { client: GameClient; npc: Npc }) {
  useClientEvents(client, "items", "sheet", "autosell");
  const tabs = Object.entries({
    Buy: npc.sells.length > 0 && Buy,
    Sell: npc.buys && Sell,
    Improve: npc.smith && Anvil,
    Make: npc.smith && Making,
    Tiers: npc.smith && Smith,
    Enchant: npc.enchanter && Enchanter,
    Gems: npc.enchanter && Gems,
  }).filter((entry): entry is [string, typeof Buy] => !!entry[1]);
  const { text, choices, reward } = npc;
  // Business waits while you talk about something else.
  const business = text === npc.greeting && (tabs.length > 0 || npc.bank);
  const [chosen, setChosen] = useState(choices.some(([, , sign]) => sign) || !tabs.length ? TALK : tabs[0][0]);
  const Part = business && tabs.find(([name]) => name === chosen)?.[1];
  const names = [...(choices.length > 0 ? [TALK] : []), ...tabs.map(([name]) => name)];
  return (
    <Window title={npc.name} onClose={() => client.closeNpc()}>
      <p className="greeting" role="status">
        {text}
      </p>
      {reward && (
        <div className="reward">
          <strong>Reward</strong>
          {reward.xp > 0 && <span>{amount(reward.xp)} experience</span>}
          {reward.gold > 0 && <Coins gold={reward.gold} />}
          {reward.items.map(([key, quantity]) => (
            <span key={key}>
              <TipIcon client={client} itemKey={key} /> {quantity > 1 && `${quantity}× `}
              {itemName(client, key)}
            </span>
          ))}
        </div>
      )}
      {business && names.length > 1 && (
        <div className="tabs many">
          {names.map((name) => (
            <button key={name} aria-pressed={chosen === name} onClick={() => setChosen(name)}>
              {name}
            </button>
          ))}
        </div>
      )}
      {choices.length > 0 && !Part && (
        <ul className="answers">
          {choices.map(([id, label, sign]) => (
            <li key={id}>
              <button onClick={() => client.answer(npc, id)}>
                {sign && (
                  <span className="sign" title={SIGNS[sign]} aria-label={SIGNS[sign]}>
                    {sign}
                  </span>
                )}
                {label}
              </button>
            </li>
          ))}
        </ul>
      )}
      {business && (Part || npc.bank) && (
        <>
          <p className="purse">
            You carry <Coins gold={client.gold} />
          </p>
          {npc.bank && <Bank client={client} npc={npc} />}
          {Part && <Part client={client} npc={npc} />}
        </>
      )}
    </Window>
  );
}

function Buy({ client, npc }: { client: GameClient; npc: Npc }) {
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [mine, setMine] = useState(true);
  const offers = npc.sells.filter(([key]) => {
    const kind = client.kinds.get(key);
    return !mine || !kind?.vocations.length || kind.vocations.some((key) => client.line.includes(key));
  });
  return (
    <>
      <label className="check">
        <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />
        Only what my class can use
      </label>
      <ul className="rows">
        {offers.map(([key, price]) => {
          const kind = client.kinds.get(key);
          const stacks = (kind?.max_stack ?? 1) > 1;
          const quantity = Math.max(1, Math.min(quantities[key] || 1, 1000));
          return (
            <li key={key} className={unusable(client, kind) ? "forbidden" : ""}>
              <TipIcon client={client} itemKey={key} />
              <span>
                {itemName(client, key)}
                <small> {coinWords(price * quantity)}</small>
              </span>
              {stacks && (
                <input
                  type="number"
                  min={1}
                  max={1000}
                  aria-label={`How many ${itemName(client, key)}`}
                  value={quantities[key] ?? 1}
                  onChange={(e) => setQuantities({ ...quantities, [key]: e.target.valueAsNumber || 0 })}
                />
              )}
              <button disabled={client.gold < price * quantity} onClick={() => client.buy(npc, key, quantity)}>
                Buy
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}

/** What to sell at once. Remembered in this browser. */
const SORTS: [key: string, label: string][] = [["gear", "Equipment"], ["other", "Materials"], ["gems", "Gems"], ["supplies", "Potions, runes and ammunition"]]; // prettier-ignore
const CHOICE = "sell";

function useChoice(): [Choice, (change: Partial<Choice>) => void] {
  const [choice, setChoice] = useState<Choice>(() => {
    try {
      return readChoice(localStorage.getItem(CHOICE));
    } catch {
      return readChoice(null);
    }
  });
  const change = (part: Partial<Choice>) => {
    const next = { ...choice, ...part };
    setChoice(next);
    try {
      localStorage.setItem(CHOICE, JSON.stringify(next));
    } catch {
      // Then it is forgotten next time.
    }
  };
  return [choice, change];
}

function Sell({ client, npc }: { client: GameClient; npc: Npc }) {
  const [choice, change] = useChoice();
  const [other, setOther] = useState<ReadonlySet<number>>(new Set()); // decided one by one, against the choice
  const [asked, setAsked] = useState<number | null>(null);
  const all = client.loose().filter((item) => client.kinds.get(item.key)?.value && !item.test && !client.isLocked(item)).sort((a, b) => a.place - b.place || a.slot - b.slot);
  if (!all.length) return <p>There is nothing in your backpack that I would buy.</p>;
  const worth = (item: Owned) => client.kinds.get(item.key)!.value * item.quantity;
  const goes = (item: Owned) => chosenToSell(client, item, choice) !== other.has(item.id);
  const going = all.filter(goes);
  const flip = (id: number) => {
    const next = new Set(other);
    if (!next.delete(id)) next.add(id);
    setOther(next);
  };
  const sell = (item: Owned) => {
    if (precious(item) && asked !== item.id) return setAsked(item.id);
    client.sell(npc, item.id, 0);
  };
  return (
    <>
      <fieldset className="sell-all">
        <legend>Sell many at once</legend>
        {SORTS.map(([key, label]) => (
          <label key={key} className="check">
            <input type="checkbox" checked={choice.sorts.includes(key)} onChange={(event) => (setOther(new Set()), change({ sorts: event.target.checked ? [...choice.sorts, key] : choice.sorts.filter((sort) => sort !== key) }))} />
            {label}
          </label>
        ))}
        {choice.sorts.includes("gear") && (
          <label className="amount">
            Equipment up to
            <select value={choice.rarity} onChange={(event) => (setOther(new Set()), change({ rarity: Number(event.target.value) }))}>
              {RARITIES.map((name, i) => (
                <option key={name} value={i}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        )}
        <button className="primary" disabled={!going.length} onClick={() => (client.sellMany(npc, going.map(({ id }) => id)), setOther(new Set()))}>
          {going.length ? `Sell all ${amount(going.length)} for ${coinWords(going.reduce((sum, item) => sum + worth(item), 0))}` : "Nothing is ticked"}
        </button>
        <small className="muted">Whatever is ticked below goes. Improved, enchanted and socketed things, treasures and backpacks are only ticked by you. What a quest asks for stays, and so does the best you carry for each slot if it is better than what you wear: sell that with its own button. What you have locked is not in the list.</small>
      </fieldset>
      <ul className="rows">
        {all.map((item) => (
          <li key={item.id}>
            <input type="checkbox" checked={goes(item)} onChange={() => flip(item.id)} aria-label={`Sell ${itemName(client, item.key)} with the others`} />
            <ThingIcon client={client} thing={item} />
            <span>
              <ThingName client={client} thing={item} />
              {item.quantity > 1 && <small> ×{item.quantity}</small>}
              <small> {coinWords(worth(item))}</small>
            </span>
            {item.quantity > 1 && <button onClick={() => client.sell(npc, item.id, 1)}>Sell 1</button>}
            <button onClick={() => sell(item)} title={precious(item) ? "It is worth more than I pay" : undefined}>
              {asked === item.id ? "Really?" : item.quantity > 1 ? "Sell stack" : "Sell"}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function Bank({ client, npc }: { client: GameClient; npc: Npc }) {
  const [text, setText] = useState("");
  const wanted = Math.floor(Number(text)) || 0;
  const send = (value: number) => {
    client.useBank(npc, value);
    setText("");
  };
  return (
    <div className="bank">
      <p className="purse">
        In the bank <Coins gold={client.bank} />
      </p>
      <label>
        Amount in gold
        <input type="number" min={1} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      {wanted >= 100 && <Coins gold={wanted} />}
      <div className="buttons">
        <button disabled={wanted < 1 || wanted > client.gold} onClick={() => send(wanted)}>
          Deposit
        </button>
        <button disabled={wanted < 1 || wanted > client.bank} onClick={() => send(-wanted)}>
          Withdraw
        </button>
        <button disabled={!client.gold} onClick={() => send(client.gold)}>
          Deposit everything
        </button>
      </div>
    </div>
  );
}

// -------------------------------------------------------------------- trade

const CALM_MS = 1700; // a little more than the server waits after a change

export function TradeWindow({ client, trade }: { client: GameClient; trade: Trade }) {
  useClientEvents(client, "items");
  const [calm, setCalm] = useState(false);
  const [gold, setGold] = useState(String(trade.mine.gold));
  const [over, setOver] = useState(false);
  const { mine, theirs, version } = trade;

  useEffect(() => {
    setCalm(false);
    const timer = setTimeout(() => setCalm(true), CALM_MS);
    return () => clearTimeout(timer);
  }, [version]);
  useEffect(() => setGold(String(mine.gold)), [mine.gold]);

  const offered = () => mine.items.map(([id, , quantity]): [number, number] => [id, quantity]);
  const offerGold = () => {
    const wanted = Math.max(0, Math.min(Math.floor(Number(gold)) || 0, client.gold));
    if (wanted !== mine.gold) client.offer(wanted, offered());
    setGold(String(wanted));
  };

  const list = (offer: Offer, own: boolean) => (
    <ul className="rows">
      {offer.items.map(([id, key, quantity, tier, enchants, craft]) => (
        <li key={id}>
          <ThingIcon client={client} thing={{ key, tier, enchants, craft }} />
          <span>
            <ThingName client={client} thing={{ key, tier, craft }} />
            {quantity > 1 && <small> ×{quantity}</small>}
          </span>
          {own && (
            <button
              aria-label={`Take back ${itemName(client, key)}`}
              onClick={() => client.offer(mine.gold, offered().filter(([other]) => other !== id))}
            >
              ×
            </button>
          )}
        </li>
      ))}
      {!offer.items.length && <li className="muted">No items</li>}
    </ul>
  );

  return (
    <Window title={`Trade with ${trade.with}`} onClose={() => client.askToTrade(0)}>
      <div className="trade">
        <section
          className={`${mine.accepted ? "accepted" : ""} ${over ? "over" : ""}`}
          aria-label="You give"
          onDragOver={(event) => {
            if (!isItemDrag(event)) return;
            event.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(event) => {
            event.preventDefault();
            setOver(false);
            const item = client.owned.get(draggedItem(event) ?? 0);
            if (item && client.loose().includes(item)) offerItem(client, item, 0);
          }}
        >
          <h3>You give</h3>
          <label className="amount">
            Gold
            <input
              type="number"
              min={0}
              max={client.gold}
              value={gold}
              onChange={(e) => setGold(e.target.value)}
              onBlur={offerGold}
              onKeyDown={(e) => e.key === "Enter" && offerGold()}
            />
          </label>
          {Number(gold) >= 100 && <Coins gold={Number(gold)} />}
          {list(mine, true)}
          <small>{mine.accepted ? "You accepted" : "Double-click things in your inventory to add them."}</small>
        </section>
        <section className={theirs.accepted ? "accepted" : ""} aria-label="You get">
          <h3>You get</h3>
          <p className="purse">
            <Coins gold={theirs.gold} />
          </p>
          {list(theirs, false)}
          <small>{theirs.accepted ? `${trade.with} accepted` : `${trade.with} has not accepted yet`}</small>
        </section>
      </div>
      <div className="actions">
        <button onClick={() => client.askToTrade(0)}>Cancel</button>
        <button className="primary" disabled={!calm || mine.accepted} onClick={() => client.acceptTrade(version)}>
          {mine.accepted ? "Waiting…" : calm ? "Accept" : "Look again…"}
        </button>
      </div>
    </Window>
  );
}

/** Somebody would like to trade, or have you in their group. Goes away when the request runs out. */
export function Requests({ client }: { client: GameClient }) {
  const [asked, setAsked] = useState<{ id: number; name: string; group: boolean } | null>(null);
  useEffect(() => client.on("asked", setAsked), [client]);
  useEffect(() => client.on("trade", () => setAsked((old) => (old?.group ? old : null))), [client]);
  useEffect(() => {
    if (!asked) return;
    const timer = setTimeout(() => setAsked(null), 30_000);
    return () => clearTimeout(timer);
  }, [asked]);
  if (!asked) return null;
  return (
    <div className="panel asked" role="alertdialog" aria-label={asked.group ? "Group invitation" : "Trade request"}>
      <span>{asked.group ? `${asked.name} wants you in their group.` : `${asked.name} wants to trade with you.`}</span>
      <button
        className="primary"
        onClick={() => {
          if (asked.group) client.askToGroup(asked.id);
          else client.askToTrade(asked.id);
          setAsked(null);
        }}
      >
        {asked.group ? "Join" : "Trade"}
      </button>
      <button onClick={() => setAsked(null)}>No</button>
    </div>
  );
}
