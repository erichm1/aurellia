import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { getStore, type Product } from "../net/api";
import { itemName, KeyIcon, TipIcon } from "./items";
import { timeLeft } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount, BOOSTS } from "./words";

export function StoreWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "items", "sheet");
  const [products, setProducts] = useState<Product[] | null>(null);
  const [error, setError] = useState("");
  const [chosen, setChosen] = useState<string | null>(null);
  const [sure, setSure] = useState<string | null>(null);
  const load = () => getStore().then(setProducts, (reason: Error) => setError(reason.message));
  useEffect(() => {
    void load();
    return client.on("hint", load); // a refusal may mean that prices have changed
  }, [client]);
  const categories = [...new Set(products?.map((product) => product.category))];
  const category = chosen && categories.includes(chosen) ? chosen : categories[0];
  const now = Date.now() / 1000;
  const running = Object.entries(client.sheet?.boosts ?? {}).filter(([, [, until]]) => until > now);
  return (
    <Window title="Store" onClose={onClose}>
      <p className="purse">
        <strong>{amount(client.crowns)}</strong> crowns <small>for all your characters</small>
      </p>
      {running.map(([rate, [percent, until]]) => (
        <p key={rate} className="bonus">
          {percent}% more {BOOSTS[rate]} for {timeLeft(until - now)}
        </p>
      ))}
      {error && <p className="notice bad">{error}</p>}
      {!products && !error && <p>Loading…</p>}
      {products?.length === 0 && <p className="muted">There is nothing for sale right now.</p>}
      {categories.length > 1 && (
        <div className="tabs many">
          {categories.map((name) => (
            <button key={name} aria-pressed={name === category} onClick={() => setChosen(name)}>
              {name}
            </button>
          ))}
        </div>
      )}
      <ul className="products">
        {products
          ?.filter((product) => product.category === category)
          .map((product) => (
            <li key={product.key}>
              <KeyIcon client={client} sprite={product.sprite} />
              <div>
                <strong>{product.name}</strong>
                <small>{product.description}</small>
                {!!product.items?.length && (
                  <span className="contents">
                    {product.items.map(({ item, quantity }) => (
                      <span key={item}>
                        <TipIcon client={client} itemKey={item} /> {quantity > 1 && `${amount(quantity)}× `}
                        {itemName(client, item)}
                      </span>
                    ))}
                  </span>
                )}
              </div>
              {sure === product.key ? (
                <button
                  className="primary"
                  autoFocus
                  onBlur={() => setSure(null)}
                  onMouseLeave={() => setSure(null)}
                  onClick={() => {
                    client.buyProduct(product.key, product.price);
                    setSure(null);
                  }}
                >
                  Buy it?
                </button>
              ) : (
                <button disabled={client.crowns < product.price} title={client.crowns < product.price ? "You do not have enough crowns" : undefined} onClick={() => setSure(product.key)}>
                  {amount(product.price)} crowns
                </button>
              )}
            </li>
          ))}
      </ul>
    </Window>
  );
}
