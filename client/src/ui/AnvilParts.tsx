// What a smith does besides tiers, and what an enchanter does with gems.
import { useState } from "react";
import type { GameClient, Owned } from "../game/GameClient";
import type { Goods, ItemKind } from "../net/api";
import { BAG, type Npc, WORN } from "../net/protocol";
import { amount, coinWords, facts, itemName, ThingIcon, ThingName, thingName, TipIcon } from "./items";
import { type Craft, enchantEffect, gemEffect, improved, itemLevel, melted, PLAIN, RARITIES, refineOdds, serves, STAGES, titled, WEARABLE } from "./tiers";
import { useClientEvents } from "./useClient";
import { affordable, byName, Price, Result } from "./WorkshopParts";

const TASKS = { refine: "Refine", evolve: "Evolve", reforge: "Reforge", melt: "Melt" };
type Task = keyof typeof TASKS;
interface Props {
  client: GameClient;
  npc: Npc;
}
interface DealProps extends Props {
  item: Owned;
  kind: ItemKind;
}

const EMPTY: Record<Task, string> = {
  refine: "Bring me equipment that can be refined. Every step makes it stronger, but the higher it is, the more can go wrong.",
  evolve: "Bring me equipment that can evolve. Once it is refined far enough, it can begin again as something better.",
  reforge: "Bring me something you wear, and I can give it other bonuses.",
  melt: "Bring me equipment you do not need. I turn it into scrap, and rare things also leave some essence.",
};

export function Anvil({ client, npc }: Props) {
  useClientEvents(client, "items", "sheet", "autosell");
  const [task, setTask] = useState<Task>("refine");
  const [chosen, setChosen] = useState(0);
  const { workshop } = client;
  if (!workshop) return <p>Loading…</p>;
  const { refining, evolution, rarities } = workshop;
  const fits = (item: Owned, kind: ItemKind): boolean => {
    const [plus, rarity, stage] = item.craft ?? PLAIN;
    if (task === "refine") return plus < Math.min(kind.most_plus, refining.levels.length);
    if (task === "evolve") return stage < Math.min(kind.most_stage, evolution.stages.length);
    if (!WEARABLE.includes(kind.slot)) return false;
    return task === "melt" ? !item.test && !client.isLocked(item) : rarities.ranks[rarity].affixes > 0 || rarities.ranks[rarity].rise > 0;
  };
  const things = [...client.at(BAG).values()].filter((item) => {
    const kind = client.kinds.get(item.key);
    return kind && fits(item, kind);
  });
  things.sort(byName(client));
  const item = things.find(({ id }) => id === chosen);
  const kind = item && client.kinds.get(item.key);
  const Deal = { refine: Refine, evolve: Evolve, reforge: Reforge, melt: Melt }[task];
  return (
    <div className="workshop">
      <div className="tabs four">
        {(Object.keys(TASKS) as Task[]).map((key) => (
          <button key={key} aria-pressed={task === key} onClick={() => setTask(key)}>
            {TASKS[key]}
          </button>
        ))}
      </div>
      {things.length ? <Picks client={client} things={things} chosen={chosen} onChoose={setChosen} /> : <p>{EMPTY[task]}</p>}
      {things.length > 0 && !item && <p className="muted">Choose something. What you wear has to come off first.</p>}
      {item && kind && <Deal key={`${task}${item.id}`} client={client} npc={npc} item={item} kind={kind} />}
      <Result client={client} />
    </div>
  );
}

function Picks({ client, things, chosen, onChoose, note }: { client: GameClient; things: Owned[]; chosen: number; onChoose: (id: number) => void; note?: (item: Owned) => string }) {
  return (
    <ul className="rows picks" aria-label="Your equipment">
      {things.map((thing) => (
        <li key={thing.id}>
          <button aria-pressed={thing.id === chosen} onClick={() => onChoose(thing.id)}>
            <ThingIcon client={client} thing={thing} />
            <span>
              <ThingName client={client} thing={thing} /> {thing.place === WORN && <small>worn</small>} {thing.test && <small>test</small>}
            </span>
            {note && <small>{note(thing)}</small>}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** What changes about an item, from now to then. */
function Change({ client, item, kind, craft }: { client: GameClient; item: Owned; kind: ItemKind; craft: Craft }) {
  const [old, next] = [item.craft, craft].map((made) => improved(kind, client.workshop, item.tier, made));
  const before = new Set(facts(old));
  const changed = facts(next).filter((line) => !before.has(line));
  const gone = facts(old).filter((line) => !facts(next).includes(line));
  return (
    <ul className="better">
      {changed.map((line, i) => (
        <li key={line}>
          {gone[i]} → <strong>{line.replace(/^\D+/, "")}</strong>
        </li>
      ))}
    </ul>
  );
}

const changed = (craft: Craft, part: { plus?: number; stage?: number }): Craft => {
  const [plus, rarity, stage, ...rest] = craft ?? PLAIN;
  return [part.plus ?? plus, rarity, part.stage ?? stage, ...rest];
};

function Refine({ client, npc, item, kind }: DealProps) {
  const [ward, setWard] = useState(false);
  const { refining } = client.workshop!;
  const plus = item.craft?.[0] ?? 0;
  const step = refining.levels[plus];
  const risky = step.downgrade_bp + step.break_bp > 0;
  const warded = ward && risky;
  const gold = step.gold * kind.level_required;
  const items = summed([...step.items, ...(warded ? [{ item: refining.ward, quantity: 1 }] : [])]);
  const next = changed(item.craft, { plus: plus + 1 });
  return (
    <section className="deal" aria-label="Refining">
      <h3>{titled(kind.name, item.tier, next)}</h3>
      <Change client={client} item={item} kind={kind} craft={next} />
      <ul className="odds" aria-label="What can happen">
        {refineOdds(step, warded).map(([text, percent, good]) => (
          <li key={text} className={good === null ? "" : good ? "good" : "bad"}>
            {text} <strong>{percent}%</strong>
          </li>
        ))}
      </ul>
      {risky && (
        <label className="check">
          <input type="checkbox" checked={ward} onChange={(e) => setWard(e.target.checked)} />
          Use a {itemName(client, refining.ward)}, so that nothing bad can happen to it
        </label>
      )}
      <Price client={client} gold={gold} items={items} />
      <p className="muted">The price is paid either way.</p>
      <button className="primary" disabled={!affordable(client, gold, items)} onClick={() => client.craft(npc, "refine", item.id, Number(warded))}>
        Refine to +{plus + 1}
      </button>
    </section>
  );
}

/** The same material asked for twice is shown once. */
export function summed(goods: Goods[]): Goods[] {
  const total = new Map<string, number>();
  for (const { item, quantity } of goods) total.set(item, (total.get(item) ?? 0) + quantity);
  return [...total].map(([item, quantity]) => ({ item, quantity }));
}

function Evolve({ client, npc, item, kind }: DealProps) {
  const [plus, , stage] = item.craft ?? PLAIN;
  const step = client.workshop!.evolution.stages[stage];
  const next = changed(item.craft, { plus: 0, stage: stage + 1 });
  return (
    <section className="deal" aria-label="Evolving">
      <h3>{titled(kind.name, item.tier, next)}</h3>
      <p>
        It has to be refined to +{step.plus} first{plus >= step.plus ? ", and it is." : `. Now it is at +${plus}.`} Then it begins again at +0, stronger for good. Its bonuses, gems and tier stay.
      </p>
      <Change client={client} item={item} kind={kind} craft={next} />
      <Price client={client} gold={step.gold} items={step.items} />
      <button className="primary" disabled={plus < step.plus || !affordable(client, step.gold, step.items)} onClick={() => client.craft(npc, "evolve", item.id)}>
        Evolve to {STAGES[stage + 1]}
      </button>
    </section>
  );
}

function Reforge({ client, npc, item, kind }: DealProps) {
  const { ranks, affixes } = client.workshop!.rarities;
  const [, rarity, , bonuses] = item.craft ?? PLAIN;
  const rank = ranks[rarity];
  const gold = rank.gold * itemLevel(kind, item.craft);
  return (
    <section className="deal" aria-label="Reforging">
      <h3>
        <ThingName client={client} thing={item} />
      </h3>
      <ul className="better">
        {bonuses.map(([key, value]) => {
          const affix = affixes.find((a) => a.key === key);
          return affix && <li key={key}>{enchantEffect(affix, value)}</li>;
        })}
      </ul>
      <p>
        {bonuses.length ? "All its bonuses are replaced by new ones, better or worse." : "It has no bonuses yet."}
        {rank.rise > 0 && (
          <>
            {" "}
            It becomes {RARITIES[rarity + 1]} <strong>{rank.rise}%</strong> of the time
            {ranks[rarity + 1].levels > rank.levels && `, and gains ${ranks[rarity + 1].levels - rank.levels} item levels`}.
          </>
        )}
      </p>
      <Price client={client} gold={gold} items={rank.items} />
      <button className="primary" disabled={!affordable(client, gold, rank.items)} onClick={() => client.craft(npc, "reforge", item.id)}>
        Reforge
      </button>
    </section>
  );
}

function Melt({ client, npc, item, kind }: DealProps) {
  const [sure, setSure] = useState(false);
  const valuable = !!item.craft || !!item.tier || item.enchants.length > 0;
  return (
    <section className="deal" aria-label="Melting">
      <p>
        <ThingName client={client} thing={item} /> becomes:
      </p>
      <ul className="price">
        {melted(kind, item.craft?.[1] ?? 0, client.workshop!.rarities).map((part) => (
          <li key={part.item}>
            <TipIcon client={client} itemKey={part.item} /> {part.quantity}× {itemName(client, part.item)}
          </li>
        ))}
      </ul>
      {!!item.craft?.[4].length && <p className="bad">Take its gems out first. The enchanter can help.</p>}
      <button
        className="primary"
        disabled={!!item.craft?.[4].length}
        onBlur={() => setSure(false)}
        onClick={() => (valuable && !sure ? setSure(true) : client.craft(npc, "melt", item.id))}
      >
        {sure ? "Really melt it?" : "Melt"}
      </button>
    </section>
  );
}

// ------------------------------------------------------------------ recipes

export function Making({ client, npc }: Props) {
  useClientEvents(client, "items", "sheet");
  const [times, setTimes] = useState<Record<string, number>>({});
  if (!client.workshop) return <p>Loading…</p>;
  const level = client.sheet?.level ?? 1;
  const recipes = [...client.workshop.recipes].sort((a, b) => Number(a.level > level) - Number(b.level > level) || a.level - b.level);
  return (
    <div className="workshop">
      <ul className="rows offers making">
        {recipes.map((recipe) => {
          const many = Math.max(1, Math.min(times[recipe.key] || 1, 100));
          const items = recipe.items.map(({ item, quantity }) => ({ item, quantity: quantity * many }));
          const name = itemName(client, recipe.item);
          return (
            <li key={recipe.key}>
              <TipIcon client={client} itemKey={recipe.item} />
              <span>
                <strong>
                  {recipe.quantity * many > 1 && `${amount(recipe.quantity * many)}× `}
                  {name}
                </strong>
                {recipe.level > level && <small className="bad">Needs level {recipe.level}</small>}
                {recipe.chance < 100 && <small>Works {recipe.chance}% of the time</small>}
                <Price client={client} gold={recipe.gold * many} items={items} />
              </span>
              <input
                type="number"
                min={1}
                max={100}
                aria-label={`How often: ${name}`}
                value={times[recipe.key] ?? 1}
                onChange={(e) => setTimes({ ...times, [recipe.key]: e.target.valueAsNumber || 0 })}
              />
              <button disabled={recipe.level > level || !affordable(client, recipe.gold * many, items)} onClick={() => client.craft(npc, "make", recipe.key, many)}>
                Make
              </button>
            </li>
          );
        })}
      </ul>
      <Result client={client} />
    </div>
  );
}

// --------------------------------------------------------------------- gems

/** The gems you carry that are not for testing, the best grade first within each family. */
function carried(client: GameClient): ItemKind[] {
  const keys = new Set([...client.at(BAG).values()].map((item) => item.key));
  const kinds = [...keys].map((key) => client.kinds.get(key)).filter((kind): kind is ItemKind => !!kind?.gem && client.spare(kind.key) > 0);
  return kinds.sort((a, b) => a.gem!.family.localeCompare(b.gem!.family) || b.gem!.grade - a.gem!.grade);
}

export function Gems({ client, npc }: Props) {
  useClientEvents(client, "items");
  const [task, setTask] = useState<"sockets" | "combine">("sockets");
  if (!client.workshop) return <p>Loading…</p>;
  return (
    <div className="workshop">
      <div className="tabs">
        <button aria-pressed={task === "sockets"} onClick={() => setTask("sockets")}>
          Sockets
        </button>
        <button aria-pressed={task === "combine"} onClick={() => setTask("combine")}>
          Combine
        </button>
      </div>
      {task === "sockets" ? <Sockets client={client} npc={npc} /> : <Combine client={client} npc={npc} />}
      <Result client={client} />
    </div>
  );
}

function Sockets({ client, npc }: Props) {
  const [chosen, setChosen] = useState(0);
  const { grades } = client.workshop!.gems;
  const inside = (item: Owned) => item.craft?.[4] ?? [];
  const things = [...client.owned.values()].filter((item) => (item.place === BAG || item.place === WORN) && (client.kinds.get(item.key)?.sockets || inside(item).length));
  things.sort((a, b) => b.place - a.place || byName(client)(a, b));
  if (!things.length) return <p>Bring me equipment with sockets, and I set gems into it.</p>;
  const item = things.find(({ id }) => id === chosen);
  const kind = item && client.kinds.get(item.key);
  const gems = carried(client);
  return (
    <>
      <Picks client={client} things={things} chosen={chosen} onChoose={setChosen} note={(thing) => `${inside(thing).length}/${client.kinds.get(thing.key)?.sockets ?? 0}`} />
      {!item && <p className="muted">Choose something to see its sockets.</p>}
      {item && kind && (
        <section className="deal" aria-label="Sockets">
          <h3>{thingName(client, item)}</h3>
          {inside(item).map((key, i) => {
            const gem = client.kinds.get(key);
            const grade = gem?.gem && grades[gem.gem.grade - 1];
            const does = gem?.gem && gemEffect(gem, kind.slot);
            return (
              <div key={i} className="socket">
                <TipIcon client={client} itemKey={key} />
                <span>
                  {itemName(client, key)}
                  {does && <small>{enchantEffect(does, does.value)}</small>}
                </span>
                <button disabled={!grade || client.gold < grade.safe_gold} onClick={() => client.craft(npc, "take", item.id, i + 10)}>
                  Take out for {coinWords(grade?.safe_gold ?? 0)}
                </button>
                <button onClick={() => client.craft(npc, "take", item.id, i)}>Pry out: {grade?.shatter ?? 100}% shatter</button>
              </div>
            );
          })}
          {inside(item).length < kind.sockets && (
            <>
              <p>
                {kind.sockets - inside(item).length === 1 ? "One socket is free." : `${kind.sockets - inside(item).length} sockets are free.`} {!gems.length && "You carry no gems."}
              </p>
              <ul className="rows offers">
                {gems.map((gem) => {
                  const does = gemEffect(gem, kind.slot);
                  return (
                    <li key={gem.key}>
                      <TipIcon client={client} itemKey={gem.key} />
                      <span>
                        {gem.name} <small>{enchantEffect(does, does.value)}</small>
                      </span>
                      <small>×{client.spare(gem.key)}</small>
                      <button disabled={!serves(kind, does)} title={serves(kind, does) ? undefined : "Of no use to anybody who can use this"} onClick={() => client.craft(npc, "set", item.id, gem.key)}>
                        Set
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </section>
      )}
    </>
  );
}

function Combine({ client, npc }: Props) {
  const { combine, grades } = client.workshop!.gems;
  const better = (gem: ItemKind) => [...client.kinds.values()].find((kind) => kind.gem?.family === gem.gem!.family && kind.gem.grade === gem.gem!.grade + 1);
  const rows = carried(client).flatMap((gem) => {
    const next = better(gem);
    return next ? [{ gem, next }] : [];
  });
  if (!rows.length) return <p>Bring me {combine} of the same gem, and I make a better one of them.</p>;
  return (
    <ul className="rows offers">
      {rows.map(({ gem, next }) => {
        const { gold, chance } = grades[gem.gem!.grade - 1];
        const most = Math.min(100, Math.floor(client.spare(gem.key) / combine), gold ? Math.floor(client.gold / gold) : 100);
        return (
          <li key={gem.key}>
            <TipIcon client={client} itemKey={next.key} />
            <span>
              <strong>{next.name}</strong>
              {chance < 100 && <small>Works {chance}% of the time</small>}
              <Price client={client} gold={gold} items={[{ item: gem.key, quantity: combine }]} />
            </span>
            <button disabled={most < 1} onClick={() => client.craft(npc, "combine", gem.key, 1)}>
              Combine
            </button>
            {most > 1 && <button onClick={() => client.craft(npc, "combine", gem.key, most)}>All ({most}×)</button>}
          </li>
        );
      })}
    </ul>
  );
}
