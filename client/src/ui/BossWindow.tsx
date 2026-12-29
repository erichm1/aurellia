import { useEffect, useState } from "react";
import type { Bot } from "../game/bot";
import type { GameClient } from "../game/GameClient";
import { type BossRecord, getBossRecord } from "../net/api";
import type { FightResult, OrdealNews } from "../net/protocol";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const ASK_MS = 5000;
const TABS = { now: "Now", ordeals: "Challenges", won: "Victories", rules: "Rewards" };
type Tab = keyof typeof TABS;

/** 75 as 1:15, and from an hour on 1:01:15. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  const two = (n: number) => String(n).padStart(2, "0");
  const [h, m, s] = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
  return h ? `${h}:${two(m)}:${two(s)}` : `${m}:${two(s)}`;
}

/** When something happens: soon as a countdown, later as a day and time. */
export function when(at: number, now = Date.now() / 1000): string {
  if (at - now < 3600) return `in ${clock(at - now)}`;
  const date = new Date(at * 1000);
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return date.toDateString() === new Date(now * 1000).toDateString() ? `at ${time}` : `${date.toLocaleDateString("en", { weekday: "long" })} at ${time}`;
}

function ago(at: number): string {
  const minutes = Math.floor((Date.now() / 1000 - at) / 60);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  return minutes < 48 * 60 ? `${Math.floor(minutes / 60)} h ago` : `${Math.floor(minutes / 1440)} days ago`;
}

interface Props {
  client: GameClient;
  bot: Bot;
  characterId: number;
  onClose: () => void;
}

/** Which bosses are about, when raids begin, and who won lately. */
export function BossWindow({ client, bot, characterId, onClose }: Props) {
  useClientEvents(client, "board", "atlas");
  const [tab, setTab] = useState<Tab>("now");
  const [mine, setMine] = useState<BossRecord[] | null>(null);
  const [, tick] = useState(0);
  useEffect(() => {
    client.askBosses();
    client.loadAtlas().catch(() => undefined); // then there is just no way to walk there
    const asking = setInterval(() => client.askBosses(), ASK_MS);
    const ticking = setInterval(() => tick((n) => n + 1), 1000);
    return () => {
      clearInterval(asking);
      clearInterval(ticking);
    };
  }, [client]);
  useEffect(() => {
    if (tab === "won") getBossRecord(characterId).then(setMine, () => setMine([]));
  }, [tab, characterId]);
  const { board } = client;
  const now = Date.now() / 1000;
  const slotOf = (map: string) => client.atlas?.guide.maps.find(({ name }) => name === map)?.slot;
  const walk = (slot: number | undefined, x: number, y: number) =>
    slot !== undefined && (
      <button onClick={() => void bot.walkTo({ slot, x, y }, 6)} title="Stops a few steps away">
        Walk there
      </button>
    );
  return (
    <Window title="Bosses and raids" onClose={onClose} className="bosses">
      <div className="tabs four" role="tablist">
        {(Object.keys(TABS) as Tab[]).map((key) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>
            {TABS[key]}
          </button>
        ))}
      </div>
      {!board && <p className="muted">Loading…</p>}
      {board && tab === "now" && (
        <>
          <h3>Raids</h3>
          <ul className="rows">
            {board.raids.map((raid) => (
              <li key={raid.key}>
                <span />
                <span>
                  <strong>{raid.name}</strong> <small>level {raid.level}</small>
                  <small className="under">
                    {raid.place}
                    {raid.bosses.length > 0 && `, led by ${raid.bosses.join(" and ")}`}
                  </small>
                  {raid.until ? (
                    <span className="bad">
                      Under attack! {raid.left} {raid.left === 1 ? "monster" : "monsters"} left, ends in {clock(raid.until - now)}
                    </span>
                  ) : (
                    <span>{raid.at ? `Begins ${when(raid.at)}` : "Nobody knows when it begins"}</span>
                  )}
                </span>
                {walk(...raid.spot)}
              </li>
            ))}
            {!board.raids.length && <li className="muted">There are none.</li>}
          </ul>
          <h3>Bosses</h3>
          <ul className="rows">
            {board.bosses.map(([name, level, map, x, y, until, health, dungeon]) => (
              <li key={`${name} ${map} ${x} ${y}`} className={until > now ? "muted" : ""}>
                <span />
                <span>
                  <strong>{name}</strong> <small>level {level}</small>
                  <small className="under">
                    {map}
                    {dungeon > 0 && `, a dungeon from level ${dungeon}`}
                  </small>
                  {dungeon > 0
                    ? until > now
                      ? `You can go in again ${when(until)}`
                      : "Open to you"
                    : until > now
                      ? `Back ${when(until)}`
                      : health && health < 1000
                        ? `Being fought, ${Math.ceil(health / 10)}% health left`
                        : "There now"}
                </span>
                {walk(slotOf(map), x, y)}
              </li>
            ))}
          </ul>
        </>
      )}
      {board && tab === "ordeals" && (
        <>
          {board.endurance && (
            <section className="ordeal">
              <h3>
                Endurance <small>from level {board.endurance.level}</small>
              </h3>
              <p>
                {board.endurance.map}, through a portal in the middle of town. The monsters of the first room have level {board.endurance.level}, and those of every room after it{" "}
                {board.endurance.step} more. Each room you clear pays experience, {board.endurance.bonus}% more than the one before it, and loot for your class and level. If you die
                you lose nothing, but the room you die in pays nothing, and you begin again at the first.
              </p>
              <p>{board.endurance.best ? `Your best: room ${board.endurance.best}.` : "You have not cleared a room yet."}</p>
            </section>
          )}
          {board.ordeals.map((ordeal) => (
            <Ordeal key={ordeal.key} ordeal={ordeal} />
          ))}
        </>
      )}
      {board && tab === "won" && (
        <>
          <h3>Yours</h3>
          {mine?.length === 0 && <p className="muted">You have not been rewarded for a boss yet.</p>}
          <ul className="rows">
            {mine?.map(({ name, times, best, last }) => (
              <li key={name}>
                <span />
                <span>
                  <strong>{name}</strong> {times === 1 ? "once" : `${times} times`}
                  <small className="under">
                    Your best share was {percent(best * 10)}, the last one {ago(Date.parse(last) / 1000)}
                  </small>
                </span>
              </li>
            ))}
          </ul>
          <h3>Everybody's, the latest first</h3>
          <ul className="rows">
            {board.kills.map(([name, map, at, best, fighters, seconds]) => (
              <li key={`${name} ${at}`}>
                <span />
                <span>
                  <strong>{name}</strong> <small>{ago(at)}</small>
                  <small className="under">
                    {map}, after {clock(seconds)}: {best.join(", ")}
                    {fighters > best.length && ` and ${fighters - best.length} more`}
                  </small>
                </span>
              </li>
            ))}
            {!board.kills.length && <li className="muted">No boss has fallen yet.</li>}
          </ul>
        </>
      )}
      {board && tab === "rules" && (
        <>
          <p>
            Everybody who does enough against a boss gets their own loot. A point of damage counts in full, a point of healing for others {board.counts[0]}%, and a point of
            damage you take from it {board.counts[1]}%. Attacks marked on the ground don't count: step out of them.
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Share needed</th>
                <th scope="col">Loot chance</th>
                <th scope="col">Gold</th>
              </tr>
            </thead>
            <tbody>
              {board.ranks.map(([name, share, loot, gold]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{share}%</td>
                  <td>{loot}%</td>
                  <td>{gold}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            <small>With more than ten fighters the shares needed become smaller. The rarest things only fall to the higher ranks.</small>
          </p>
        </>
      )}
    </Window>
  );
}

/** One of the great quests: whom you have beaten, and what that has done to you. */
function Ordeal({ ordeal }: { ordeal: OrdealNews }) {
  const { name, text, level, final, bosses, taints, loot, wins, until } = ordeal;
  const done = bosses.filter(([, beaten]) => beaten).length;
  const carried = taints.filter(([, , onYou]) => onYou).length;
  return (
    <section className="ordeal">
      <h3>
        {name} <small>from level {level}</small>
      </h3>
      <p>{text}</p>
      <ul className="marks">
        {bosses.map(([boss, beaten]) => (
          <li key={boss} className={beaten ? "good" : ""}>
            {beaten ? `✓ ${boss}, beaten` : `○ ${boss}`}
          </li>
        ))}
        <li className={done < bosses.length ? "muted" : ""}>
          <strong>{final}</strong> {done < bosses.length ? `opens after ${bosses.length - done} more` : "is open to you"}
        </li>
      </ul>
      {taints.length > 0 && (
        <ul className="marks">
          {taints.map(([taint, what, onYou]) => (
            <li key={taint} className={onYou ? "bad" : "muted"}>
              <strong>{taint}</strong>
              {onYou && " (on you)"}: {what}
            </li>
          ))}
        </ul>
      )}
      <p>
        <small>
          {carried > 0 && `Loot there is ${carried * loot}% better for you. `}
          {until > 0 && `Your progress is kept until ${new Date(until * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}. `}
          {wins > 0 && `You have finished it ${wins === 1 ? "once" : `${wins} times`}.`}
        </small>
      </p>
    </section>
  );
}

const percent = (thousandths: number) => `${(thousandths / 10).toFixed(thousandths < 100 ? 1 : 0)}%`;

/** How a fight against a boss went. */
export function ResultWindow({ result, me, onClose }: { result: FightResult; me: string; onClose: () => void }) {
  return (
    <Window title={`${result.boss} is defeated`} onClose={onClose} className="bosses">
      <p>
        {result.fighters === 1 ? "You did it alone" : `${result.fighters} of you did it`} in {clock(result.seconds)}.{" "}
        {result.rank ? (
          <>
            You came {result.place === 1 ? "first" : `in place ${result.place}`} and are rewarded as a <strong>{result.rank}</strong>.
          </>
        ) : (
          "You did too little to be rewarded this time."
        )}
      </p>
      <table>
        <thead>
          <tr>
            {["", "Fighter", "Damage", "Healing", "Taken", "Share"].map((name, i) => (
              <th key={name} scope="col" className={i > 1 ? "number" : ""}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map(([place, name, damage, healing, taken, share, rank]) => (
            <tr key={place} className={name === me ? "mine" : ""}>
              <td>{place}</td>
              <th scope="row">
                {name} <small>{rank}</small>
              </th>
              {[damage, healing, taken].map((n, i) => (
                <td key={i} className="number">
                  {n.toLocaleString("en")}
                </td>
              ))}
              <td className="number">{percent(share)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {result.loot.length > 0 ? (
        <>
          <h3>Your loot</h3>
          <p>{result.loot.join(", ")}</p>
          <p>
            <small>It is in your bag. Whatever did not fit lies where the boss fell, and only you can see and take it.</small>
          </p>
        </>
      ) : (
        result.rank && <p>It carried nothing for you this time.</p>
      )}
    </Window>
  );
}
