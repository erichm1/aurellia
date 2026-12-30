// What a smith and an enchanter do for you: fusing, moving tiers and putting on enchantments.
import { useEffect, useState } from "react";
import type { GameClient, Owned } from "../game/GameClient";
import type { Goods, ItemKind } from "../net/api";
import { BAG, type Npc, WORN } from "../net/protocol";
import { Coins, itemName, KeyIcon, ThingIcon, ThingName, thingName, TipIcon } from "./items";
import { enchantEffect, improved, mostTiers, serves, STRENGTHS, tierEffect, tierPrice, timeLeft, titled } from "./tiers";
import { useClientEvents } from "./useClient";

/** What something costs. Red is what you do not have. */
export function Price({ client, gold, items }: { client: GameClient; gold: number; items: Goods[] }) {
  return (
    <ul className="price" aria-label="Price">
      <li className={gold > client.gold ? "bad" : ""}>
        <Coins gold={gold} />
      </li>
      {items.map(({ item, quantity }) => (
        <li key={item} className={client.spare(item) < quantity ? "bad" : ""}>
          <TipIcon client={client} itemKey={item} /> {itemName(client, item)} {client.spare(item)}/{quantity}
        </li>
      ))}
    </ul>
  );
}

export const affordable = (client: GameClient, gold: number, items: Goods[]) => gold <= client.gold && items.every(({ item, quantity }) => client.spare(item) >= quantity);

/** The answer to the last attempt. */
export function Result({ client }: { client: GameClient }) {
  const [result, setResult] = useState<{ worked: boolean; text: string; key: number } | null>(null);
  useEffect(() => client.on("forged", (news) => setResult((old) => ({ ...news, key: (old?.key ?? 0) + 1 }))), [client]);
  return (
    <p key={result?.key} className={`outcome ${result ? (result.worked ? "good" : "bad") : ""}`} role="status">
      {result?.text}
    </p>
  );
}

export const byName = (client: GameClient) => (a: Owned, b: Owned) => itemName(client, a.key).localeCompare(itemName(client, b.key)) || b.tier - a.tier || a.slot - b.slot;

export function Smith({ client, npc }: { client: GameClient; npc: Npc }) {
  useClientEvents(client, "items", "autosell");
  const [task, setTask] = useState<"fuse" | "transfer">("fuse");
  if (!client.workshop) return <p>Loading…</p>;
  return (
    <div className="workshop">
      <div className="tabs">
        <button aria-pressed={task === "fuse"} onClick={() => setTask("fuse")}>
          Fuse two
        </button>
        <button aria-pressed={task === "transfer"} onClick={() => setTask("transfer")}>
          Move a tier
        </button>
      </div>
      {task === "fuse" ? <Fuse client={client} npc={npc} /> : <Transfer client={client} npc={npc} />}
      <Result client={client} />
    </div>
  );
}

function Fuse({ client, npc }: { client: GameClient; npc: Npc }) {
  const forge = client.workshop!.forge;
  const [chosen, setChosen] = useState<string | null>(null);
  const [luck, setLuck] = useState(false);
  const [safety, setSafety] = useState(false);
  // Two of the same kind and tier make a pair. Items for testing only go with each other.
  const groups = new Map<string, Owned[]>();
  for (const item of [...client.at(BAG).values()].sort(byName(client))) {
    if (item.tier >= mostTiers(client.kinds.get(item.key), forge)) continue;
    const id = `${item.key}/${item.tier}/${item.test}`;
    groups.set(id, [...(groups.get(id) ?? []), item]);
  }
  const pairs = [...groups].filter(([, items]) => items.length > 1);
  const pair = groups.get(chosen ?? "");
  if (!pairs.length) return <p>Carry two of the same weapon, shield or piece of armor, of the same tier, and I can fuse them into a better one.</p>;
  const ready = pair && pair.length > 1 ? pair : null;
  // The best one is the one to keep, and the plainest one is given up.
  const sorted = ready ? [...ready].sort(byWorth) : [];
  const [keep, lose] = [sorted[0], sorted[sorted.length - 1]];
  const kind = keep && client.kinds.get(keep.key);
  const price = kind && tierPrice(kind, keep.tier + 1, Number(luck) + Number(safety), forge);
  return (
    <>
      <ul className="rows picks" aria-label="Pairs">
        {pairs.map(([id, items]) => (
          <li key={id}>
            <button aria-pressed={id === chosen} onClick={() => setChosen(id)}>
              <ThingIcon client={client} thing={items[0]} />
              <span>
                <ThingName client={client} thing={items[0]} /> {items[0].test && <small>test</small>}
              </span>
              <small>{items.length} to choose from</small>
            </button>
          </li>
        ))}
      </ul>
      {kind && price && (
        <section className="deal" aria-label="Fusion">
          <h3>{titled(kind.name, keep.tier + 1, keep.craft)}</h3>
          <Better client={client} kind={kind} from={keep.tier} to={keep.tier + 1} craft={keep.craft} />
          {(lose.craft || lose.enchants.length > 0) && (
            <p className="bad">
              The one you give up is not plain either: {thingName(client, lose)}
              {lose.enchants.length > 0 && ", enchanted"}. {lose.craft?.[4].length ? "Take its gems out first." : "All of that would be gone."}
            </p>
          )}
          <label className="check">
            <input type="checkbox" checked={luck} onChange={(e) => setLuck(e.target.checked)} />
            Use a {itemName(client, forge.core)} for better odds (+{forge.core_chance}%)
          </label>
          <label className="check">
            <input type="checkbox" checked={safety} onChange={(e) => setSafety(e.target.checked)} />
            Use a {itemName(client, forge.core)} for a {forge.core_saves}% chance to lose nothing
          </label>
          <Price client={client} gold={price.gold} items={price.items} />
          <p>
            Works <strong>{Math.min(100, forge.chance + (luck ? forge.core_chance : 0))}%</strong> of the time. If it fails,{" "}
            {keep.tier ? "one of the two loses a tier." : "one of the two breaks."} The price is paid either way.
          </p>
          <button className="primary" disabled={!!lose.craft?.[4].length || !affordable(client, price.gold, price.items)} onClick={() => client.fuse(npc, keep.id, lose.id, luck, safety)}>
            Fuse
          </button>
        </section>
      )}
    </>
  );
}

/** What was done to it by other means counts most, because that cannot be had back. */
const byWorth = (a: Owned, b: Owned) => {
  const worth = ({ craft, enchants }: Owned) => (craft ? craft[2] * 1000 + craft[1] * 40 + craft[0] * 10 + craft[4].length * 5 : 0) + enchants.length;
  return worth(b) - worth(a);
};

function Better({ client, kind, from, to, craft }: { client: GameClient; kind: ItemKind; from: number; to: number; craft: Owned["craft"] }) {
  const forge = client.workshop!.forge;
  const [old, next] = [improved(kind, client.workshop, from, craft), improved(kind, client.workshop, to, craft)];
  return (
    <ul className="better">
      {!!kind.attack && (
        <li>
          Attack {old.attack} → <strong>{next.attack}</strong>
        </li>
      )}
      {!!kind.armor && (
        <li>
          Armor {old.armor} → <strong>{next.armor}</strong>
        </li>
      )}
      {tierEffect(kind, to, forge) && <li>{tierEffect(kind, to, forge)}</li>}
    </ul>
  );
}

function Transfer({ client, npc }: { client: GameClient; npc: Npc }) {
  const forge = client.workshop!.forge;
  const [from, setFrom] = useState(0);
  const [to, setTo] = useState(0);
  const bag = [...client.at(BAG).values()].sort(byName(client));
  const sources = bag.filter((item) => item.tier >= 2 && !client.isLocked(item));
  const source = sources.find((item) => item.id === from) ?? sources[0];
  if (!source) return <p>Bring me something of tier 2 or higher. I can move its tier to another item of the same class. It arrives one lower, and the old item is gone.</p>;
  const tierClass = client.kinds.get(source.key)?.tier_class;
  const targets = bag.filter((item) => {
    const kind = client.kinds.get(item.key);
    return !item.tier && item.test === source.test && kind?.tier_class === tierClass && mostTiers(kind, forge) >= source.tier - 1;
  });
  const target = targets.find((item) => item.id === to) ?? targets[0];
  const kind = target && client.kinds.get(target.key);
  const price = kind && tierPrice(kind, source.tier - 1, 1, forge);
  const option = (item: Owned) => (
    <option key={item.id} value={item.id}>
      {thingName(client, item)}
      {item.enchants.length > 0 && ", enchanted"}
    </option>
  );
  return (
    <section className="deal" aria-label="Moving a tier">
      <label>
        From
        <select value={source.id} onChange={(e) => setFrom(Number(e.target.value))}>
          {sources.map(option)}
        </select>
      </label>
      {target && kind && price ? (
        <>
          <label>
            To
            <select value={target.id} onChange={(e) => setTo(Number(e.target.value))}>
              {targets.map(option)}
            </select>
          </label>
          <h3>{titled(kind.name, source.tier - 1, target.craft)}</h3>
          <Better client={client} kind={kind} from={0} to={source.tier - 1} craft={target.craft} />
          <Price client={client} gold={price.gold} items={price.items} />
          <p>This always works. {thingName(client, source)} is gone afterwards, with everything else that was done to it.</p>
          {!!source.craft?.[4].length && <p className="bad">Take its gems out first. The enchanter can help.</p>}
          <button className="primary" disabled={!!source.craft?.[4].length || !affordable(client, price.gold, price.items)} onClick={() => client.transferTier(npc, source.id, target.id)}>
            Move the tier
          </button>
        </>
      ) : (
        <p>You carry nothing without a tier that is of the same class (class {tierClass}).</p>
      )}
    </section>
  );
}

export function Enchanter({ client, npc }: { client: GameClient; npc: Npc }) {
  useClientEvents(client, "items");
  const [chosen, setChosen] = useState(0);
  const [level, setLevel] = useState(1);
  const workshop = client.workshop;
  if (!workshop) return <p>Loading…</p>;
  const things = [...client.owned.values()]
    .filter((item) => (item.place === BAG || item.place === WORN) && (client.kinds.get(item.key)?.enchant_slots || item.enchants.length))
    .sort((a, b) => b.place - a.place || byName(client)(a, b));
  const item = things.find(({ id }) => id === chosen);
  const kind = item && client.kinds.get(item.key);
  return (
    <div className="workshop">
      {!things.length && <p>You carry nothing that could hold an enchantment.</p>}
      <ul className="rows picks" aria-label="Your equipment">
        {things.map((thing) => (
          <li key={thing.id}>
            <button aria-pressed={thing.id === chosen} onClick={() => setChosen(thing.id)}>
              <ThingIcon client={client} thing={thing} />
              <span>
                <ThingName client={client} thing={thing} /> {thing.place === WORN && <small>worn</small>}
              </span>
              <small>
                {thing.enchants.length}/{client.kinds.get(thing.key)?.enchant_slots ?? 0}
              </small>
            </button>
          </li>
        ))}
      </ul>
      {item && kind && (
        <section className="deal" aria-label="Enchantments">
          <h3>{thingName(client, item)}</h3>
          {item.enchants.map(([key, strength, left]) => (
            <p key={key} className="line">
              <span>
                {STRENGTHS[strength - 1]} {workshop.enchants.find((e) => e.key === key)?.name ?? "Faded enchantment"} <small>{timeLeft(left)} of fighting left</small>
              </span>
              <button onClick={() => client.enchant(npc, item.id, key, 0)}>Take off</button>
            </p>
          ))}
          <div className="tabs three" role="group" aria-label="Strength">
            {STRENGTHS.map((name, i) => (
              <button key={name} aria-pressed={level === i + 1} onClick={() => setLevel(i + 1)}>
                {name}
              </button>
            ))}
          </div>
          <ul className="rows offers">
            {workshop.enchants
              .filter((enchant) => enchant.slots.includes(kind.slot) && serves(kind, enchant) && enchant.levels.length >= level)
              .map((enchant) => {
                const step = enchant.levels[level - 1];
                const old = item.enchants.find(([key]) => key === enchant.key);
                const full = !old && item.enchants.length >= kind.enchant_slots;
                return (
                  <li key={enchant.key}>
                    <KeyIcon client={client} sprite={enchant.sprite} />
                    <span>
                      <strong>{enchant.name}</strong>
                      <small>
                        {enchantEffect(enchant, step.value)}. Lasts {enchant.hours} h of fighting.
                      </small>
                      <Price client={client} gold={step.gold} items={step.items} />
                    </span>
                    <button
                      disabled={full || (old && old[1] > level) || !affordable(client, step.gold, step.items)}
                      title={full ? "Take one off first" : undefined}
                      onClick={() => client.enchant(npc, item.id, enchant.key, level)}
                    >
                      {old ? (old[1] === level ? "Renew" : "Improve") : "Enchant"}
                    </button>
                  </li>
                );
              })}
          </ul>
        </section>
      )}
      <Result client={client} />
    </div>
  );
}

