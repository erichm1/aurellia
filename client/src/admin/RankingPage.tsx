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

const total = (days: DayDone[]): DayDone => [days.reduce((sum, [xp]) => sum + xp, 0), days.reduce((sum, [, levels]) => sum + levels, 0)];

function Done({ done: [xp, levels] }: { done: DayDone }) {
  if (!xp && !levels) return <td className="number zero">–</td>;
  return (
    <td className="number" title={`${number(xp)} experience, ${number(levels)} level-ups`}>
      {short(xp)}
      <small className="text-body-secondary">+{number(levels)} lvl</small>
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
        Experience earned and level-ups of each day, by the server's clock. Experience lost by dying is not taken off. Click a heading to rank by it.
      </p>
      <div className="buttons ranking-tools">
        <label className="check">
          <input className="form-check-input" type="checkbox" checked={cpu} onChange={(event) => setCpu(event.target.checked)} /> Computer players
        </label>
        <label className="check">
          Rank days by{" "}
          <select className="form-select form-select-sm" value={by} onChange={(event) => setBy(event.target.value as RankBy)}>
            <option value="xp">experience</option>
            <option value="levels">level-ups</option>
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
                      {row.ascension > 0 && <small className="text-body-secondary">ascended {row.ascension}×</small>}
                    </td>
                    <td className="number" title={number(row.xp)}>
                      {short(row.xp)}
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
