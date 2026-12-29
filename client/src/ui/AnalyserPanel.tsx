// The hunt analyser: what you gain in an hour, what you do in a fight, and how your group shares it.
import { type ReactNode, useEffect, useState } from "react";
import { balance, DAMAGE, duration, HEALING, LOOT, MINUTES, perHour, splitLoot, splitText, SUPPLIES, TAKEN, XP } from "../game/analysis";
import type { GameClient } from "../game/GameClient";
import { useClientEvents } from "./useClient";
import { amount, capital } from "./words";

const TABS = ["Hunt", "Impact", "Group"] as const;
const LISTED = 8; // rows of a list

export function AnalyserPanel({ client }: { client: GameClient }) {
  useClientEvents(client, "hunt", "party");
  const [tab, setTab] = useState<(typeof TABS)[number]>("Hunt");
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  const Tab = { Hunt: HuntTab, Impact: ImpactTab, Group: GroupTab }[tab];
  return (
    <div className="analysis">
      <div className="switch">
        {TABS.map((name) => (
          <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>
            {name}
          </button>
        ))}
      </div>
      <Tab client={client} now={Date.now()} />
    </div>
  );
}

interface TabProps {
  client: GameClient;
  now: number;
}

function Rows({ rows }: { rows: [name: string, value: ReactNode][] }) {
  return (
    <dl>
      {rows.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const Gold = ({ gold }: { gold: number }) => <span className={gold < 0 ? "loss" : gold > 0 ? "gain" : ""}>{`${gold > 0 ? "+" : ""}${amount(gold)}`}</span>;

/** A number an hour, on average and lately, and how it went minute by minute. */
function Rate({ client, now, what, name }: TabProps & { what: number; name: string }) {
  const { analysis } = client;
  const [pointed, setPointed] = useState<number | null>(null);
  const minutes = analysis.minutes(what, now);
  const most = Math.max(1, ...minutes);
  const empty = MINUTES - minutes.length;
  const shown = pointed === null ? undefined : minutes[pointed - empty];
  return (
    <div className="rate">
      <span>{name} per hour</span>
      <strong>{amount(perHour(analysis.mine!.sums[what], analysis.elapsed(analysis.mine, now)))}</strong>
      <svg viewBox={`0 0 ${MINUTES * 7} 34`} role="img" aria-label={`${name} per hour in each of the last ${minutes.length} minutes, at most ${amount(most)}`} onMouseLeave={() => setPointed(null)}>
        <line x1="0" x2={MINUTES * 7} y1="33.5" y2="33.5" />
        {minutes.map((value, i) => {
          const height = value && Math.max(2, (value / most) * 32);
          return <path key={i} className={pointed === i + empty ? "pointed" : ""} d={bar((i + empty) * 7 + 1, 33 - height, 5, height)} />;
        })}
        {Array.from({ length: MINUTES }, (_, i) => (
          <rect key={i} x={i * 7} y="0" width="7" height="34" onMouseEnter={() => setPointed(i)} />
        ))}
      </svg>
      <small>
        {shown === undefined || pointed === null
          ? `Last 5 minutes: ${amount(analysis.lately(what, now))} an hour`
          : `${pointed === MINUTES - 1 ? "Now" : `${MINUTES - 1 - pointed} min ago`}: ${amount(shown)} an hour`}
      </small>
    </div>
  );
}

/** Round at the top, flat on the ground. */
function bar(x: number, y: number, width: number, height: number): string {
  if (!height) return "";
  const r = Math.min(2, height);
  return `M${x} ${y + height}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + width - r}Q${x + width} ${y} ${x + width} ${y + r}V${y + height}Z`;
}

function List({ title, rows }: { title: string; rows: [name: string, many: number][] }) {
  if (!rows.length) return null;
  return (
    <details>
      <summary>{title}</summary>
      <ul>
        {rows.slice(0, LISTED).map(([name, many]) => (
          <li key={name}>
            <span>{name}</span> {amount(many)}
          </li>
        ))}
        {rows.length > LISTED && <li className="muted">and {rows.length - LISTED} more</li>}
      </ul>
    </details>
  );
}

const Nothing = () => <p className="muted">It begins with your next fight.</p>;

function Again({ client }: { client: GameClient }) {
  return <button onClick={() => client.clearHunt("mine")}>Start again</button>;
}

function HuntTab({ client, now }: TabProps) {
  const { analysis, sheet } = client;
  const { mine } = analysis;
  if (!mine?.seconds) return <Nothing />;
  const seconds = analysis.elapsed(mine, now);
  const rate = analysis.lately(XP, now) || perHour(mine.sums[XP], seconds);
  const named = (rows: [key: string, many: number][]) => rows.map(([key, many]): [string, number] => [key === "gold" ? "Gold" : (client.kinds.get(key)?.name ?? capital(key)), many]);
  return (
    <>
      <Rate client={client} now={now} what={XP} name="Experience" />
      <Rows
        rows={[
          ["Time", duration(seconds)],
          ["Experience", amount(mine.sums[XP])],
          ["Next level in", sheet && rate ? duration(((sheet.xp_to - sheet.xp) * 3600) / rate) : "–"],
          ["Loot", amount(mine.sums[LOOT])],
          ["Supplies", amount(mine.sums[SUPPLIES])],
          ["Balance", <Gold gold={balance(mine.sums)} />],
          ["Balance per hour", <Gold gold={perHour(balance(mine.sums), seconds)} />],
        ]}
      />
      <List title={`Defeated: ${amount(mine.kills.reduce((sum, [, many]) => sum + many, 0))}`} rows={mine.kills} />
      <List title="Loot" rows={named(mine.found)} />
      <List title="Used up" rows={named(mine.used)} />
      <Again client={client} />
    </>
  );
}

function ImpactTab({ client, now }: TabProps) {
  const { analysis } = client;
  const { mine } = analysis;
  if (!mine?.seconds) return <Nothing />;
  const seconds = analysis.elapsed(mine, now);
  const rows = ([["Damage", DAMAGE], ["Healing", HEALING], ["Damage taken", TAKEN]] as const).flatMap(([name, what]): [string, string][] => [
    [name, amount(mine.sums[what])], [`${name} per hour`, amount(perHour(mine.sums[what], seconds))], [`${name} per second`, amount(Math.round(perHour(mine.sums[what], seconds) / 360) / 10)],
  ]); // prettier-ignore
  return (
    <>
      <Rate client={client} now={now} what={DAMAGE} name="Damage" />
      <Rate client={client} now={now} what={HEALING} name="Healing" />
      <Rows rows={rows.filter(([name]) => !/^(Damage|Healing) per hour$/.test(name))} />
      <small>Healing counts spells, potions and life leech.</small>
      {mine.elements.length > 0 && (
        <Rows rows={mine.elements.map(([element, damage]) => [`${capital(element)} damage`, `${Math.round((100 * damage) / Math.max(1, mine.sums[DAMAGE]))}%`])} />
      )}
      <Again client={client} />
    </>
  );
}

function GroupTab({ client, now }: TabProps) {
  const { analysis, party } = client;
  const [copied, setCopied] = useState(false);
  const { group } = analysis;
  if (!party || !group) return <p className="muted">You are not in a group. Choose a player in the battle list and press Invite. Then what you do together is counted here.</p>;
  if (!group.seconds) return <Nothing />;
  const seconds = analysis.elapsed(group, now);
  const { total, each, payments } = splitLoot(group.members);
  const all = (what: number) => group.members.reduce((sum, [, , , sums]) => sum + sums[what], 0);
  const copy = () =>
    navigator.clipboard.writeText(splitText(group.members, seconds)).then(
      () => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      },
      () => undefined,
    );
  return (
    <>
      <Rows
        rows={[
          ["Time", duration(seconds)],
          ["Experience per hour", amount(perHour(all(XP), seconds))],
          ["Damage per hour", amount(perHour(all(DAMAGE), seconds))],
          ["Healing per hour", amount(perHour(all(HEALING), seconds))],
          ["Loot", amount(all(LOOT))],
          ["Supplies", amount(all(SUPPLIES))],
          ["Balance", <Gold gold={total} />],
        ]}
      />
      {group.members.map(([id, name, here, sums]) => (
        <section key={id} aria-label={name}>
          <strong>
            {name}
            {!here && <small> has left</small>}
          </strong>
          <Rows
            rows={[
              ["Experience / h", amount(perHour(sums[XP], seconds))],
              ["Damage / h", `${amount(perHour(sums[DAMAGE], seconds))} (${Math.round((100 * sums[DAMAGE]) / Math.max(1, all(DAMAGE)))}%)`],
              ["Healing / h", `${amount(perHour(sums[HEALING], seconds))} (${Math.round((100 * sums[HEALING]) / Math.max(1, all(HEALING)))}%)`],
              ["Balance", <Gold gold={balance(sums)} />],
            ]}
          />
        </section>
      ))}
      <section aria-label="Sharing the loot">
        <strong>Sharing the loot</strong>
        <small>
          {amount(each)} gold for each of {group.members.length}
        </small>
        <ul>
          {payments.map(({ from, to, gold }) => (
            <li key={`${from}/${to}`}>
              <span>
                {from} gives {to}
              </span>{" "}
              {amount(gold)}
            </li>
          ))}
        </ul>
      </section>
      <button onClick={copy}>{copied ? "Copied" : "Copy as text"}</button>
      {party.members[0][0] === client.me.info.id && <button onClick={() => client.clearHunt("group")}>Start again for everybody</button>}
    </>
  );
}
