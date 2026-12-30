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
  return by ? { by, text: short(Math.abs(by)), tone: by > 0 ? "up" : "down" } : null;
}

/** The whole story of a day, for the tooltip. */
export function story([xp, levels, lostXp, lostLevels]: DayDone): string {
  const line = (gained: number, lost: number, one: string, many: string) => {
    const by = gained - lost;
    if (!gained && !lost) return "";
    return `${by < 0 ? "Down" : "Up"} ${number(Math.abs(by))} ${Math.abs(by) === 1 ? one : many}${lost ? ` (${number(gained)} gained, ${number(lost)} lost by dying)` : ""}`;
  };
  return [line(xp, lostXp, "experience", "experience"), line(levels, lostLevels, "level", "levels")].filter(Boolean).join("\n");
}

const Arrow = ({ tone }: { tone: "up" | "down" }) => (
  <i className={`arrow ${tone}`} role="img" aria-label={tone}>
    {tone === "up" ? "▲" : "▼"}
  </i>
);

/** A day: the experience with an arrow, and the levels in small letters below it. */
function Done({ done }: { done: DayDone }) {
  const [xp, levels, lostXp, lostLevels] = done;
  if (!done.some(Boolean)) return <td className="number zero">–</td>;
  const [experience, level] = [change(xp, lostXp), change(levels, lostLevels)];
  return (
    <td className="number" title={story(done)}>
      {experience ? experience.text : "±0"}
      {experience && <Arrow tone={experience.tone} />}
      {level && (
        <small>
          {level.tone === "down" && "−"}
          {level.text} lvl
        </small>
      )}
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
        How much experience and how many levels everybody went up <Arrow tone="up" /> or down <Arrow tone="down" /> on each day, by the server's clock. Before version 1.3, what dying costs was not counted. Click a heading to rank by it.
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
