import { useState } from "react";
import { type DayDone, getRanking, type RankBy } from "./api";
import { Card, CharacterLink, Page, Problem, useLoad, useStaff } from "./parts";
import { dayName, number, short } from "./words";

const WEEK = 7;

/** "2026-12-28" and -7: "2026-12-21" */
export function moveDay(day: string, by: number): string {
  const date = new Date(`${day}T00:00Z`);
  date.setUTCDate(date.getUTCDate() + by);
  return date.toISOString().slice(0, 10);
}

const total = (days: DayDone[]): DayDone => days.reduce<DayDone>((sum, day) => sum.map((value, i) => value + day[i]) as DayDone, [0, 0, 0, 0]);

/** How much something went up or down: gained, less what deaths took. */
export function change(gained: number, lost: number): { by: number; text: string; tone: "up" | "down" } | null {
  const by = gained - lost;
  return by ? { by, text: `${by > 0 ? "▲" : "▼"} ${short(Math.abs(by))}`, tone: by > 0 ? "up" : "down" } : null;
}

function Change({ gained, lost, what, when }: { gained: number; lost: number; what: "XP" | "lvl"; when?: string }) {
  const it = change(gained, lost);
  if (!it) return null;
  const unit = what === "XP" ? "experience" : Math.abs(it.by) === 1 ? "level" : "levels";
  const hint = `${it.by > 0 ? "Up" : "Down"} ${number(Math.abs(it.by))} ${unit}${when ? ` ${when}` : ""}${lost ? `: ${number(gained)} gained, ${number(lost)} lost by dying` : ""}`;
  return (
    <span className={`badge change ${it.tone}`} title={hint}>
      {it.text} {what}
    </span>
  );
}

function Done({ done }: { done: DayDone }) {
  const [xp, levels, lostXp, lostLevels] = done;
  if (!done.some(Boolean)) return <td className="number zero">–</td>;
  return (
    <td className="number">
      <Change gained={xp} lost={lostXp} what="XP" />
      <Change gained={levels} lost={lostLevels} what="lvl" />
      {xp === lostXp && levels === lostLevels && "±0"}
    </td>
  );
}

/** The best players, and the experience and the level-ups of each on every day of a week. */
export function RankingPage() {
  const { matrix } = useStaff();
  const [sort, setSort] = useState("level");
  const [by, setBy] = useState<RankBy>("xp");
  const [until, setUntil] = useState<string>();
  const [cpu, setCpu] = useState(true);
  const { data, error, reload } = useLoad(() => getRanking({ sort, by, until, cpu: cpu ? undefined : 0 }), [sort, by, until, cpu], 15000);

  const thisWeek = data?.days[0] === data?.today;
  const go = (weeks: number) => {
    const day = moveDay(data!.days[0], weeks * WEEK);
    setUntil(day < data!.today ? day : undefined);
    if (sort !== "level") setSort("week"); // the day it was sorted by is out of sight now
  };
  const head = (key: string, name: string, hint: string) => (
    <th className="number" key={key} aria-sort={sort === key ? "descending" : undefined}>
      <button className="btn btn-sm btn-outline-secondary" title={hint} onClick={() => setSort(key)}>
        {name}
      </button>
    </th>
  );
  return (
    <Page
      title="Ranking"
      tools={
        <>
          <button className="btn btn-sm btn-outline-secondary" onClick={reload}>
            Refresh
          </button>
        </>
      }
    >
      <p className="text-body-secondary">
        How much experience and how many levels everybody went <span className="badge change up">▲ up</span> or <span className="badge change down">▼ down</span> on each day, by the server's clock. Before version 1.3, what dying costs was not counted. Click a heading to rank by it.
      </p>
      <div className="buttons ranking-tools">
        <label className="check">
          <input className="form-check-input" type="checkbox" checked={cpu} onChange={(event) => setCpu(event.target.checked)} /> Computer players
        </label>
        <label className="check">
          Rank days by{" "}
          <select className="form-select form-select-sm" value={by} onChange={(event) => setBy(event.target.value as RankBy)}>
            <option value="xp">experience</option>
            <option value="levels">levels</option>
          </select>
        </label>
        {data && (
          <>
            <button className="btn btn-sm btn-outline-secondary" onClick={() => go(-1)}>
              Earlier week
            </button>
            <button className="btn btn-sm btn-outline-secondary" onClick={() => go(1)} disabled={data.days[0] >= data.today}>
              Later week
            </button>
          </>
        )}
      </div>
      <Problem text={error} />
      {!data && !error && <p>Loading…</p>}
      {data && (
        <Card aria-label="Ranking">
          <div className="table-responsive">
            <table className="table table-hover ranking">
              <thead>
                <tr>
                  <th className="number">#</th>
                  <th>Player</th>
                  {head("level", "Level", "Rank by level")}
                  <th className="number">Experience</th>
                  {data.days.map((day) => head(day, day === data.today ? "Today" : dayName(day), `Rank by ${dayName(day)}`))}
                  {head("week", "7 days", "Rank by the seven days together")}
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row, i) => (
                  <tr key={row.id}>
                    <td className="number">{i + 1}</td>
                    <td className="name">
                      <CharacterLink id={row.id} name={row.name} /> <small className="text-body-secondary">{matrix.classes[row.class] ?? row.class}</small>
                      {row.online && <span className="badge text-bg-success">online</span>}
                      {row.cpu && <span className="badge text-bg-secondary">computer</span>}
                    </td>
                    <td className="number">
                      {number(row.level)}
                      {thisWeek && <Change gained={row.days[0][1]} lost={row.days[0][3]} what="lvl" when="today" />}
                      {row.ascension > 0 && <small className="text-body-secondary">ascended {row.ascension}×</small>}
                    </td>
                    <td className="number" title={number(row.xp)}>
                      {short(row.xp)}
                      {thisWeek && <Change gained={row.days[0][0]} lost={row.days[0][2]} what="XP" when="today" />}
                    </td>
                    {row.days.map((done, day) => (
                      <Done key={data.days[day]} done={done} />
                    ))}
                    <Done done={total(row.days)} />
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td />
                  <td>
                    All {number(data.players)} {data.players === 1 ? "player" : "players"}
                  </td>
                  <td />
                  <td />
                  {data.totals.map((done, day) => (
                    <Done key={data.days[day]} done={done} />
                  ))}
                  <Done done={total(data.totals)} />
                </tr>
              </tfoot>
            </table>
          </div>
        </Card>
      )}
      {data && data.players > data.rows.length && <p className="text-body-secondary">Only the first {data.rows.length} are listed.</p>}
    </Page>
  );
}
