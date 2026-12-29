import { useEffect, useState } from "react";
import { getVictories } from "./api";
import { Card, CharacterLink, Page, Problem, usePages } from "./parts";
import { duration, number, when } from "./words";

/** Which bosses were beaten, by whom, and what each of them did. */
export function VictoriesPage({ character }: { character?: string }) {
  const [typed, setTyped] = useState("");
  const [boss, setBoss] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setBoss(typed), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const { rows, loaded, error, button, reload } = usePages((before) => getVictories({ boss, character, before }), [boss, character]);
  return (
    <Page
      title="Boss fights"
      tools={
        <>
          <button className="btn btn-sm btn-outline-secondary" onClick={reload}>
            Refresh
          </button>
        </>
      }
    >
      {character && (
        <p>
          Only one character. <a href="#/victories">Show all</a>
        </p>
      )}
      <div className="line filters">
        <input
          className="form-control form-control-sm"
          type="search"
          aria-label="Search"
          placeholder="Name of a boss"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </div>
      <Problem text={error} />
      {loaded && !rows.length && <p>No boss has been beaten{boss || character ? " that fits this" : " yet"}.</p>}
      {rows.map((kill) => (
        <Card
          key={kill.id}
          title={
            <>
              {kill.name} <small className="text-body-secondary">level {kill.level}</small>
            </>
          }
        >
          <p className="text-body-secondary">
            {when(kill.killed_at)}, {kill.map} {kill.x}, {kill.y}. The fight took {duration(kill.seconds)}
            {kill.raid && `, as part of ${kill.raid}`}.
          </p>
          <div className="table-responsive">
            <table className="table table-hover">
              <thead>
                <tr>
                  <th>Fighter</th>
                  <th className="number">Damage</th>
                  <th className="number">Healing</th>
                  <th className="number">Damage taken</th>
                  <th className="number">Share</th>
                  <th>Rank</th>
                </tr>
              </thead>
              <tbody>
                {kill.fighters.map((fighter) => (
                  <tr key={fighter.id}>
                    <td>
                      <CharacterLink id={fighter.id} name={fighter.name} />
                    </td>
                    <td className="number">{number(fighter.damage)}</td>
                    <td className="number">{number(fighter.healing)}</td>
                    <td className="number">{number(fighter.taken)}</td>
                    <td className="number">{fighter.share.toFixed(1)}%</td>
                    <td>{fighter.rank || <span className="text-body-secondary">no reward</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ))}
      {button && <div>{button}</div>}
    </Page>
  );
}
