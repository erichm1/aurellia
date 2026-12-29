import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import type { Bestiary, BestiaryRow, Mark } from "../net/protocol";
import { amount, capital, coinWords, TipIcon } from "./items";
import { LookView } from "./LookView";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const ASK_MS = 5000;
export const STEPS = 3;
const TABS = { creatures: "Creatures", bosses: "Bosses", marks: "Marks" };
const SHOW = { all: "All", open: "Not finished", done: "Finished", new: "Never killed" };

export const EFFECTS: Record<string, (percent: number) => string> = {
  DAMAGE: (percent) => `You deal ${percent}% more damage to it`,
  GUARD: (percent) => `It deals ${percent}% less damage to you`,
  LOOT: (percent) => `${percent}% better chance of its loot`,
  XP: (percent) => `${percent}% more experience from it`,
};

/** What a creature nobody has killed yet is called. */
export const nameOf = ({ name, level }: Pick<BestiaryRow, "name" | "level">) => name || `Unknown, level ${level}`;

/** How many kills the next step takes, and how full a bar to it is. */
export function progress(kills: number, needs: readonly number[]): { step: number; goal: number; percent: number } {
  const step = needs.filter((needed) => kills >= needed).length;
  const goal = needs[Math.min(step, needs.length - 1)];
  return { step, goal, percent: Math.min(100, (100 * kills) / goal) };
}

/** The part of the book that fits a search. */
export function matching(rows: BestiaryRow[], search: string, show: keyof typeof SHOW): BestiaryRow[] {
  const word = search.trim().toLowerCase();
  return rows.filter((row) => {
    if (word && !nameOf(row).toLowerCase().includes(word)) return false;
    return show === "all" || (show === "done" ? row.step === STEPS : show === "new" ? !row.kills : row.step < STEPS);
  });
}

/** Three marks, filled for every step that was reached. */
export function Steps({ step }: { step: number }) {
  return (
    <span className="known" role="img" aria-label={`${step} of ${STEPS} steps`}>
      {"★".repeat(step)}
      <span>{"☆".repeat(STEPS - step)}</span>
    </span>
  );
}

export function KillBar({ kills, needs }: { kills: number; needs: readonly number[] }) {
  const { step, goal, percent } = progress(kills, needs);
  return (
    <div className="bar xp">
      <div style={{ width: `${percent}%` }} />
      <span>{step === needs.length ? `${amount(kills)} kills` : `${amount(kills)} / ${amount(goal)}`}</span>
    </div>
  );
}

/** Everything you have learned about creatures and bosses by killing them. */
export function BestiaryWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "bestiary", "items");
  const [tab, setTab] = useState<keyof typeof TABS>("creatures");
  useEffect(() => {
    client.askBestiary();
    const asking = setInterval(() => client.askBestiary(), ASK_MS);
    return () => clearInterval(asking);
  }, [client]);
  const book = client.bestiary;
  return (
    <Window title="Bestiary" onClose={onClose} className="bestiary">
      <div className="tabs three" role="tablist">
        {(Object.keys(TABS) as (keyof typeof TABS)[]).map((key) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>
            {TABS[key]}
          </button>
        ))}
      </div>
      {!book && <p className="muted">Loading…</p>}
      {book && tab === "marks" && <Marks client={client} book={book} />}
      {book && tab !== "marks" && <Entries key={tab} client={client} book={book} bosses={tab === "bosses"} />}
    </Window>
  );
}

function Entries({ client, book, bosses }: { client: GameClient; book: Bestiary; bosses: boolean }) {
  const [search, setSearch] = useState("");
  const [show, setShow] = useState<keyof typeof SHOW>("all");
  const [open, setOpen] = useState("");
  const all = book.rows.filter(({ boss }) => boss === bosses);
  const rows = matching(all, search, show);
  const [, least, per, most, second] = book.rules;
  return (
    <>
      <p>
        {all.filter(({ step }) => step === STEPS).length} of {all.length} finished,{" "}
        <strong>{amount(bosses ? book.boss_points : book.earned)}</strong> {bosses ? "boss points" : `points earned, ${amount(book.points)} left to spend`}
      </p>
      {bosses && (
        <p>
          <small>
            Favorite bosses leave you {book.loot}% more: {least}% for a start and 1% for every {per} boss points, up to {most}%. You can have {book.slots}
            {book.slots < 2 && `, and a second one from ${second} boss points`}.
          </small>
        </p>
      )}
      <div className="search">
        <input type="search" aria-label="Search" placeholder="Search" value={search} onChange={(event) => setSearch(event.target.value)} />
        <select aria-label="Show" value={show} onChange={(event) => setShow(event.target.value as keyof typeof SHOW)}>
          {Object.entries(SHOW).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <ul className="entries">
        {rows.map((row) => (
          <li key={row.key} className={row.kills ? "" : "unknown"}>
            <button className="entry" aria-expanded={open === row.key} disabled={!row.kills} onClick={() => setOpen(open === row.key ? "" : row.key)}>
              {row.look ? <LookView look={row.look} /> : <span className="shadow">?</span>}
              <span>
                <strong>{nameOf(row)}</strong> {row.mark && <small className="good">{book.marks.find(([key]) => key === row.mark)?.[1]}</small>}
                {book.favorites.includes(row.key) && <small className="good">Favorite</small>}
                <KillBar kills={row.kills} needs={row.needs} />
              </span>
              <Steps step={row.step} />
            </button>
            {row.kills > 0 && open === row.key && <Details client={client} book={book} row={row} />}
          </li>
        ))}
      </ul>
      {!rows.length && <p className="muted">Nothing fits.</p>}
    </>
  );
}

function Details({ client, book, row }: { client: GameClient; book: Bestiary; row: BestiaryRow }) {
  const tracked = book.tracked.includes(row.key);
  const favorite = book.favorites.includes(row.key);
  const resist = Object.entries(row.resist ?? {}).filter(([, percent]) => percent);
  const price = book.rules[0] * row.level;
  return (
    <div className="details">
      <dl>
        <div>
          <dt>Level</dt>
          <dd>
            {row.level}, {row.group.toLowerCase()}
          </dd>
        </div>
        {row.hp !== undefined && (
          <>
            <div>
              <dt>Health</dt>
              <dd>{amount(row.hp)}</dd>
            </div>
            <div>
              <dt>Experience</dt>
              <dd>{amount(row.xp!)}</dd>
            </div>
            <div>
              <dt>Armor</dt>
              <dd>{row.armor}</dd>
            </div>
          </>
        )}
        {row.loot && (
          <div>
            <dt>Gold</dt>
            <dd>{row.gold![1] ? `${coinWords(row.gold![0])} to ${coinWords(row.gold![1])}` : "none"}</dd>
          </div>
        )}
        {!!row.homes?.length && (
          <div>
            <dt>Seen in</dt>
            <dd>{row.homes.join(", ")}</dd>
          </div>
        )}
        {resist.length > 0 && (
          <div>
            <dt>Resists</dt>
            <dd>{resist.map(([element, percent]) => `${capital(element)} ${percent}%`).join(", ")}</dd>
          </div>
        )}
        {row.warden && (
          <div>
            <dt>Warden</dt>
            <dd>beaten</dd>
          </div>
        )}
      </dl>
      {row.loot && (
        <ul className="loot">
          {row.loot.map(([key, chance], i) => (
            <li key={i}>
              <TipIcon client={client} itemKey={key} />
              <small>{typeof chance === "number" ? `${chance}%` : chance}</small>
            </li>
          ))}
        </ul>
      )}
      {row.step < STEPS && (
        <small>
          {["Kill more of them to learn how strong they are.", "The next step tells what they resist and what they leave.", "The last step tells how often they leave what."][row.step]}
          {row.points[row.step] > 0 && ` It earns ${row.points[row.step]} points.`}
        </small>
      )}
      <div className="buttons">
        <button aria-pressed={tracked} onClick={() => client.useBestiary("track", row.key, tracked ? "" : "1")}>
          {tracked ? "Stop following" : "Follow"}
        </button>
        {row.boss && (
          <button aria-pressed={favorite} onClick={() => client.useBestiary("favor", row.key)} title={favorite ? `Costs ${coinWords(price)}` : undefined}>
            {favorite ? `Give up as favorite, ${coinWords(price)}` : "Make it a favorite"}
          </button>
        )}
      </div>
    </div>
  );
}

function Marks({ client, book }: { client: GameClient; book: Bestiary }) {
  const known = book.rows.filter(({ boss, step }) => !boss && step === STEPS);
  return (
    <>
      <p>
        <strong>{amount(book.points)}</strong> points to spend
      </p>
      <p>
        <small>
          You earn points when you finish a creature, and {book.rules[5]} with your first warden of each kind. A mark works on one creature that you have finished. Each creature can have one.
          Taking a mark away from a creature costs {coinWords(book.rules[0])} for each of its levels.
        </small>
      </p>
      <ul className="rows">
        {book.marks.map((mark) => (
          <MarkRow key={mark[0]} client={client} book={book} mark={mark} known={known} />
        ))}
      </ul>
    </>
  );
}

function MarkRow({ client, book, mark: [key, name, effect, percent, price, on], known }: { client: GameClient; book: Bestiary; mark: Mark; known: BestiaryRow[] }) {
  const owned = on !== null;
  return (
    <li className={owned ? "" : "muted"}>
      <span />
      <span>
        <strong>{name}</strong>
        <small className="under">{EFFECTS[effect]?.(percent)}</small>
      </span>
      {owned ? (
        <select aria-label={`${name} works on`} value={on} onChange={(event) => client.useBestiary("mark", key, event.target.value)}>
          <option value="">Nothing</option>
          {on && !known.some((row) => row.key === on) && <option value={on}>{book.rows.find((row) => row.key === on)?.name ?? on}</option>}
          {known.map((row) => (
            <option key={row.key} value={row.key} disabled={!!row.mark && row.mark !== key}>
              {row.name}
            </option>
          ))}
        </select>
      ) : (
        <button disabled={book.points < price} onClick={() => client.useBestiary("buy", key)}>
          Learn for {price}
        </button>
      )}
    </li>
  );
}
