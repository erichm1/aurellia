import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { getStore, type Product } from "../net/api";
import { longFor } from "./ExerciseBar";
import { itemName, KeyIcon, SKILL_NAMES, TipIcon, unusable } from "./items";
import { timeLeft } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount, BOOSTS } from "./words";

/** One size of an exercise weapon after the other: what it costs, and after a click whether you are sure. */
function Sizes({ client, products, sure, onSure }: { client: GameClient; products: Product[]; sure: string | null; onSure: (key: string | null) => void }) {
  const kind = client.kinds.get(products[0].items![0].item)!;
  const problem = unusable(client, kind);
  return (
    <li className="sizes">
      <div>
        <strong>{SKILL_NAMES[kind.exercise] ?? "Shielding"}</strong>
        <small>{problem ?? "For you"}</small>
      </div>
      {products.map((product) => {
        const { item, quantity } = product.items![0];
        const buy = () => (client.buyProduct(product.key, product.price), onSure(null));
        return (
          <button
            key={product.key}
            className={sure === product.key ? "primary" : ""}
            disabled={!!problem || client.crowns < product.price}
            title={problem ?? (client.crowns < product.price ? "You do not have enough crowns" : `${product.name}: lasts ${longFor(quantity)}`)}
            onBlur={() => sure === product.key && onSure(null)}
            onMouseLeave={() => sure === product.key && onSure(null)}
            onClick={() => (sure === product.key ? buy() : onSure(product.key))}
          >
            <TipIcon client={client} itemKey={item} />
            <span>{amount(quantity)} charges</span>
            <b>{sure === product.key ? "Buy it?" : `${amount(product.price)} crowns`}</b>
          </button>
        );
      })}
    </li>
  );
}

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
  const shown = products?.filter((product) => product.category === category) ?? [];
  // Exercise weapons come in sizes: those for the same skill share a line, and what you can use comes first.
  const skillOf = ({ items }: Product) => (items?.length === 1 && client.kinds.get(items[0].item)?.exercise) || "";
  const skills = [...new Set(shown.map(skillOf).filter(Boolean))].map((skill) => shown.filter((product) => skillOf(product) === skill));
  const useless = ([product]: Product[]) => Number(!!unusable(client, client.kinds.get(product.items![0].item)!));
  skills.sort((a, b) => useless(a) - useless(b));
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
      {skills.length > 0 && <p className="muted">Use one near an exercise dummy, in the court behind the training yard. It goes on by itself, a charge every two seconds, and teaches seven times as much as a hit on a training dummy, or more in high skills.</p>}
      <ul className="products">
        {skills.map((sizes) => (
          <Sizes key={skillOf(sizes[0])} client={client} products={sizes} sure={sure} onSure={setSure} />
        ))}
        {shown
          .filter((product) => !skillOf(product))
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
