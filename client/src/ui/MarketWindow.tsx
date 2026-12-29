// The market: what others offer and want, and your own offers. It opens from a depot chest.
import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { DEPOT, type Market, type MarketRow } from "../net/protocol";
import { Coins, itemName, KeyIcon, ThingIcon } from "./items";
import { mostTiers, timeLeft, titled } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount, coinWords } from "./words";

const MOST_SHOWN = 40;
const MOST_QUANTITY = 10_000;
const MOST_PRICE = 1e9;

/** How many of something you could sell here: not what you wear, what is enchanted or what is for testing. */
function sellable(client: GameClient, key: string, tier: number): number {
  let total = 0;
  const depot = [...client.owned.values()].filter((item) => item.place === DEPOT);
  for (const item of [...client.loose(), ...depot]) {
    if (item.key === key && item.tier === tier && !item.test && !item.enchants.length && !item.craft && !client.isLocked(item)) total += item.quantity;
  }
  return total;
}

/** What an offer costs to make: a part of its value, but never more than a certain sum. */
export const marketFee = (value: number, [percent, most]: Market["fee"]) => Math.min(most, Math.ceil((value * percent) / 100));

/** What the list shows for a search: everything on offer first, then everything else that exists. */
export function goodsFor(search: string, goods: Market["goods"], names: Map<string, string>): Market["goods"] {
  const word = search.trim().toLowerCase();
  const named = (key: string) => names.get(key) ?? key;
  const wanted = (key: string) => named(key).toLowerCase().includes(word);
  const offered = goods.filter(([key]) => wanted(key));
  const known = new Set(offered.filter(([, tier]) => !tier).map(([key]) => key));
  const rest = word ? [...names.keys()].filter((key) => wanted(key) && !known.has(key)).map((key): Market["goods"][number] => [key, 0, 0, 0, 0, 0]) : [];
  const byName = (a: Market["goods"][number], b: Market["goods"][number]) => named(a[0]).localeCompare(named(b[0])) || a[1] - b[1];
  return [...offered.sort(byName), ...rest.sort(byName)];
}

const TABS = { browse: "Buy and sell", mine: "My offers" };

export function MarketWindow({ client, market }: { client: GameClient; market: Market }) {
  useClientEvents(client, "items", "autosell");
  const [tab, setTab] = useState<keyof typeof TABS>(market.parcels.length ? "mine" : "browse");
  return (
    <Window title="Market" onClose={() => client.closeMarket()}>
      <p className="purse">
        <Coins gold={client.gold + client.bank} /> with the bank
      </p>
      <div className="tabs">
        {(Object.keys(TABS) as (keyof typeof TABS)[]).map((key) => (
          <button key={key} aria-pressed={key === tab} onClick={() => setTab(key)}>
            {TABS[key]}
            {key === "mine" && market.parcels.length > 0 && <span className="unread" aria-label="something to collect" />}
          </button>
        ))}
      </div>
      {tab === "mine" ? <Mine client={client} market={market} /> : market.thing[0] ? <Counter key={market.thing.join()} client={client} market={market} /> : <Browse client={client} market={market} />}
    </Window>
  );
}

function Browse({ client, market }: { client: GameClient; market: Market }) {
  const [search, setSearch] = useState("");
  const names = new Map([...client.kinds.values()].map(({ key, name }) => [key, name]));
  const found = goodsFor(search, market.goods, names);
  // What you could sell is easy to find without typing.
  const own = search ? [] : [...new Set(client.loose().filter((item) => !item.test && !item.enchants.length && !item.craft && !client.isLocked(item)).map((item) => `${item.key}/${item.tier}`))];
  return (
    <>
      <input type="search" aria-label="Search the market" placeholder="Search for any item" value={search} onChange={(event) => setSearch(event.target.value)} />
      {!found.length && <p className="muted">{search ? "There is no such item." : "Nobody offers anything yet. Search for an item to make the first offer."}</p>}
      <ul className="rows picks market">
        {found.slice(0, MOST_SHOWN).map(([key, tier, price, offered, pays, wanted]) => (
          <li key={`${key}/${tier}`}>
            <button onClick={() => client.openMarket(key, tier)}>
              <KeyIcon client={client} itemKey={key} />
              <span>
                {titled(itemName(client, key), tier)}
                <small>
                  {offered > 0 && `${amount(offered)} from ${coinWords(price)}`}
                  {offered > 0 && wanted > 0 && ", "}
                  {wanted > 0 && `${amount(wanted)} wanted for up to ${amount(pays)}`}
                  {!offered && !wanted && "No offers"}
                </small>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {found.length > MOST_SHOWN && <p className="muted">And {found.length - MOST_SHOWN} more. Search to find them.</p>}
      {own.length > 0 && (
        <>
          <h3>In your backpack</h3>
          <div className="own">
            {own.map((id) => {
              const [key, tier] = id.split("/");
              return (
                <button key={id} aria-label={titled(itemName(client, key), Number(tier))} onClick={() => client.openMarket(key, Number(tier))}>
                  <ThingIcon client={client} thing={{ key, tier: Number(tier) }} />
                </button>
              );
            })}
          </div>
        </>
      )}
    </>
  );
}

/** One item: what others offer and want, and making an offer yourself. */
function Counter({ client, market }: { client: GameClient; market: Market }) {
  const [key, tier] = market.thing;
  const kind = client.kinds.get(key);
  const have = sellable(client, key, tier);
  const funds = client.gold + client.bank;
  const [quantity, setQuantity] = useState(1);
  const [price, setPrice] = useState(market.sells[0]?.[1] ?? market.buys[0]?.[1] ?? market.sold?.[2] ?? kind?.value ?? 1);
  const most = client.workshop ? mostTiers(kind, client.workshop.forge) : 0;
  const value = quantity * price;
  const valid = Number.isInteger(quantity) && quantity >= 1 && quantity <= MOST_QUANTITY && Number.isInteger(price) && price >= 1 && price <= MOST_PRICE;
  const fee = marketFee(value, market.fee);

  const list = (rows: MarketRow[], verb: "Buy" | "Sell", empty: string) =>
    rows.length ? (
      <ul className="rows">
        {rows.map(([id, each, left, mine]) => {
          const count = Math.min(quantity || 1, left);
          const possible = verb === "Buy" ? each * count <= funds : have >= count;
          return (
            <li key={id} className={mine ? "muted" : ""}>
              <span className="number">{amount(left)}×</span>
              <span>
                <small>for</small> <Coins gold={each} /> <small>each</small>
              </span>
              {mine ? (
                <small>Yours</small>
              ) : (
                <button disabled={!possible} title={possible ? undefined : verb === "Buy" ? "Not enough gold" : "You do not have that many"} onClick={() => client.marketTake(id, count)}>
                  {verb} {amount(count)} for {amount(each * count)}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    ) : (
      <p className="muted">{empty}</p>
    );

  return (
    <>
      <div className="line">
        <button onClick={() => client.openMarket()}>Back</button>
        <ThingIcon client={client} thing={{ key, tier }} />
        <strong>{titled(itemName(client, key), tier)}</strong>
        {most > 0 && (
          <select aria-label="Tier" value={tier} onChange={(event) => client.openMarket(key, Number(event.target.value))}>
            {Array.from({ length: most + 1 }, (_, i) => (
              <option key={i} value={i}>
                {i ? `Tier ${i}` : "No tier"}
              </option>
            ))}
          </select>
        )}
      </div>
      <p>
        <small>
          You have {amount(have)}.{" "}
          {market.sold ? `Last sold for ${amount(market.sold[2])}, on average for ${amount(Math.round(market.sold[1] / market.sold[0]))}.` : "None were sold lately."}
        </small>
      </p>
      <label className="amount">
        How many
        <input type="number" min={1} max={MOST_QUANTITY} value={quantity || ""} onChange={(event) => setQuantity(Math.floor(Number(event.target.value)))} />
      </label>
      <h3>For sale</h3>
      {list(market.sells, "Buy", "Nobody sells this right now.")}
      <h3>Wanted</h3>
      {list(market.buys, "Sell", "Nobody asks for this right now.")}
      <div className="deal">
        <strong>Make your own offer</strong>
        <label className="amount">
          Gold for each
          <input type="number" min={1} max={MOST_PRICE} value={price || ""} onChange={(event) => setPrice(Math.floor(Number(event.target.value)))} />
        </label>
        <div className="buttons">
          <button disabled={!valid || have < quantity || funds < fee} onClick={() => client.marketOffer(false, key, tier, quantity, price)}>
            Sell {amount(quantity || 0)} for {amount(value || 0)}
          </button>
          <button disabled={!valid || value + fee > funds} onClick={() => client.marketOffer(true, key, tier, quantity, price)}>
            Ask for {amount(quantity || 0)} and pay {amount(value || 0)}
          </button>
        </div>
        <small>
          If somebody already offers that or better, you deal at once. The rest waits here for two weeks and costs a fee of {market.fee[0]}% ({coinWords(fee || 0)}), which you do not get back.
        </small>
      </div>
    </>
  );
}

function Mine({ client, market }: { client: GameClient; market: Market }) {
  const [now, setNow] = useState(Date.now() / 1000);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now() / 1000), 30_000);
    return () => clearInterval(timer);
  }, []);
  return (
    <>
      {market.parcels.length > 0 && (
        <section>
          <h3>Waiting for you</h3>
          <ul className="rows">
            {market.parcels.map(([key, tier, quantity]) => (
              <li key={`${key}/${tier}`}>
                <ThingIcon client={client} thing={{ key: key || "gold", tier }} />
                <span>
                  {key ? titled(itemName(client, key), tier) : <Coins gold={quantity} />} {key && <small>×{amount(quantity)}</small>}
                </span>
              </li>
            ))}
          </ul>
          <div className="actions">
            <button className="primary" onClick={() => client.marketCollect()}>
              Collect
            </button>
          </div>
        </section>
      )}
      <h3>
        Offers{" "}
        <small>
          {market.mine.length} of {market.most}
        </small>
      </h3>
      {!market.mine.length && <p className="muted">You have no offers. What you offer stays here while you are away.</p>}
      <ul className="rows offers">
        {market.mine.map(([id, buying, key, tier, quantity, price, until]) => (
          <li key={id}>
            <ThingIcon client={client} thing={{ key, tier }} />
            <span>
              {buying ? "Buying" : "Selling"} {amount(quantity)}× {titled(itemName(client, key), tier)}
              <small>
                {coinWords(price)} each, {until - now > 172_800 ? `${Math.round((until - now) / 86_400)} days` : timeLeft(Math.max(0, until - now))} left
              </small>
            </span>
            <button onClick={() => client.marketCancel(id)}>Take back</button>
          </li>
        ))}
      </ul>
    </>
  );
}
