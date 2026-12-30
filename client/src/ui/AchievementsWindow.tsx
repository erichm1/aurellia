// What you have achieved, for this character and for the account, and the VIP level it leads to.
import { useEffect, useState } from "react";
import type { GameClient, Honors } from "../game/GameClient";
import { type Achievement, getAchievements, type VipLevel } from "../net/api";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount } from "./words";

/** How often to ask how far you are, while the window is open. */
const REFRESH_MS = 5000;

/** What was earned last comes first, then what is closest to being done. */
export function inOrder(rows: Achievement[], account: boolean, honors: Honors): (Achievement & { earned: number; done: number })[] {
  const earned = account ? honors.account : honors.mine;
  return rows
    .filter((row) => row.account === account)
    .map((row) => ({ ...row, earned: earned[row.key] ?? 0, done: Math.min(row.amount, honors.progress[row.key] ?? 0) }))
    .sort((a, b) => b.earned - a.earned || b.done / b.amount - a.done / a.amount);
}

/** How far it is to the next VIP level, or null at the last one. */
export function toNext(levels: VipLevel[], points: number, vip: number): { need: number; percent: number } | null {
  const [from, to] = [levels[vip]?.points ?? 0, levels[vip + 1]?.points];
  return to === undefined ? null : { need: to - points, percent: Math.floor((100 * (points - from)) / (to - from)) };
}

function Vip({ levels, honors: { points, vip } }: { levels: VipLevel[]; honors: Honors }) {
  const next = toNext(levels, points, vip);
  return (
    <section className="vip-level">
      <h3>
        <span className="vip">VIP {vip}</span> <small>{amount(points)} points, for all your characters</small>
      </h3>
      {next ? (
        <div className="progress" role="progressbar" aria-valuenow={next.percent} aria-valuemin={0} aria-valuemax={100} aria-label={`Progress to VIP ${vip + 1}`}>
          <span style={{ width: `${next.percent}%` }} />
          <small>
            {amount(next.need)} points to VIP {vip + 1}
          </small>
        </div>
      ) : (
        <p className="bonus">This is the highest level there is.</p>
      )}
      <details>
        <summary>What each level gives</summary>
        <table className="levels">
          <thead>
            <tr>
              <th>VIP</th>
              <th>Points</th>
              <th>Experience</th>
              <th>Skills</th>
              <th>Loot</th>
              <th>Lost by dying</th>
            </tr>
          </thead>
          <tbody>
            {levels.map((level, n) => (
              <tr key={level.points} aria-current={n === vip || undefined}>
                <th scope="row">{n}</th>
                <td>{amount(level.points)}</td>
                <td>+{level.xp}%</td>
                <td>+{level.skill}%</td>
                <td>+{level.loot}%</td>
                <td>{level.death ? `−${level.death}%` : "0%"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <small>Achievements bring points, and so does every crown you spend in the store.</small>
      </details>
    </section>
  );
}

export function AchievementsWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "honors");
  const [known, setKnown] = useState<{ achievements: Achievement[]; vip: VipLevel[] } | null>(null);
  const [error, setError] = useState("");
  const [account, setAccount] = useState(false);
  useEffect(() => {
    getAchievements().then(setKnown, (reason: Error) => setError(reason.message));
    client.askHonors();
    const timer = setInterval(() => client.askHonors(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [client]);
  const count = (of: boolean) => {
    const rows = known?.achievements.filter((row) => row.account === of) ?? [];
    const earned = of ? client.honors.account : client.honors.mine;
    return `${rows.filter((row) => earned[row.key]).length} of ${rows.length}`;
  };
  return (
    <Window title="Achievements" onClose={onClose} className="achievements">
      {error && <p className="notice bad">{error}</p>}
      {!known && !error && <p>Loading…</p>}
      {known && (
        <>
          <Vip levels={known.vip} honors={client.honors} />
          <div className="tabs">
            <button aria-pressed={!account} onClick={() => setAccount(false)}>
              This character <small>{count(false)}</small>
            </button>
            <button aria-pressed={account} onClick={() => setAccount(true)}>
              Account <small>{count(true)}</small>
            </button>
          </div>
          <p className="muted">{account ? "Earned once, by whichever of your characters gets there." : "Every one of your characters can earn these, each for itself."}</p>
          <ul>
            {inOrder(known.achievements, account, client.honors).map((row) => (
              <li key={row.key} className={row.earned ? "earned" : ""}>
                <span className="medal" aria-hidden>
                  {row.earned ? "★" : "☆"}
                </span>
                <div>
                  <strong>{row.name}</strong> <small>+{row.points} VIP</small>
                  <p>{row.description}</p>
                  {row.earned ? (
                    <small>Earned {new Date(row.earned * 1000).toLocaleDateString("en", { day: "numeric", month: "short", year: "numeric" })}</small>
                  ) : (
                    row.amount > 1 && (
                      <div className="progress">
                        <span style={{ width: `${(100 * row.done) / row.amount}%` }} />
                        <small>
                          {amount(row.done)} of {amount(row.amount)}
                        </small>
                      </div>
                    )
                  )}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </Window>
  );
}
