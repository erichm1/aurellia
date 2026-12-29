import { type FormEvent, useState } from "react";
import type { RaidNews } from "../net/protocol";
import { announce, bringBack, cancelRestart, getRanking, getStatus, type Live, type Ranking, restart, runRaid, saveEveryone } from "./api";
import { DayBars } from "./DayBars";
import { LineChart } from "./LineChart";
import { Ask, Card, CharacterLink, Fact, Page, Problem, Tile, useLoad, useStaff, Waiting } from "./parts";
import { duration, number, short, when } from "./words";

const REFRESH_MS = 3000;
const EVERY = 20; // ticks per second the game aims for

export function Overview() {
  const { may } = useStaff();
  const { data, error, reload } = useLoad(getStatus, [], REFRESH_MS);
  const week = useLoad(async () => (may("players.view") ? getRanking({ sort: "level", by: "xp" }) : null), [may], 60_000).data;
  if (!data) return <Waiting error={error} />;
  if (!data.running) {
    return (
      <Page title="The game is not running">
        <p className="alert alert-warning">
          {data.last_seen ? `It was last seen on ${when(data.last_seen)}. ` : ""}
          Until it is back, characters, items and gold cannot be changed. Bans, mutes, roles, rates and reports still work.
        </p>
      </Page>
    );
  }
  const people = data.players.filter((player) => !player.cpu).length;
  const [, , tps] = data.history.at(-1) ?? [];
  return (
    <Page title="Dashboard" tools={may("server.manage") && <Controls live={data} onDone={reload} />}>
      <Problem text={error} />
      {data.restart_at && (
        <p className="alert alert-warning" role="status">
          The game restarts in {duration(data.restart_at - data.now)}.
        </p>
      )}
      <div className="tiles">
        <Tile
          tone="primary"
          icon="people-fill"
          value={people}
          label={people === 1 ? "Player online" : "Players online"}
          more={may("players.view") ? ["All players", "#/players"] : undefined}
        />
        <Tile tone={tps !== undefined && tps < EVERY * 0.9 ? "danger" : "success"} icon="activity" value={tps ?? "–"} label={`Ticks per second, of ${EVERY}`} />
        {week && <Tile tone="warning" icon="graph-up-arrow" value={short(week.totals[0][0])} label="Experience earned today" more={["Ranking", "#/ranking"]} />}
        <Tile
          tone="info"
          icon="fire"
          value={data.bosses.filter((boss) => boss.health !== undefined).length}
          label={`Bosses alive, of ${data.bosses.length}`}
          more={["Boss fights", "#/victories"]}
        />
      </div>
      <Numbers live={data} />
      <div className="columns wide">
        <div className="stack">
          {week && <Week week={week} />}
          <Bosses live={data} onDone={reload} />
        </div>
        <div className="stack">
          {week && <Best week={week} />}
          {may("announce") && <Announce />}
          <Raids live={data} onDone={reload} />
          <Dungeons live={data} />
        </div>
      </div>
      <Players live={data} />
    </Page>
  );
}

function Week({ week }: { week: Ranking }) {
  const oldestFirst = week.days.map((day, i) => [day, week.totals[i]] as const).reverse();
  return (
    <Card title="Progress of everybody, 7 days" icon="bar-chart-fill">
      <div className="charts">
        <DayBars title="Experience" days={oldestFirst.map(([day, [xp]]) => [day, xp])} />
        <DayBars title="Level-ups" days={oldestFirst.map(([day, [, levels]]) => [day, levels])} />
      </div>
    </Card>
  );
}

function Best({ week }: { week: Ranking }) {
  const { matrix } = useStaff();
  return (
    <Card title="Highest levels" icon="trophy-fill" tools={<a href="#/ranking">Whole ranking</a>}>
      <table className="table table-hover">
        <thead>
          <tr>
            <th className="number">#</th>
            <th>Player</th>
            <th className="number">Level</th>
            <th className="number">Experience today</th>
          </tr>
        </thead>
        <tbody>
          {week.rows.slice(0, 5).map((row, i) => (
            <tr key={row.id}>
              <td className="number">{i + 1}</td>
              <td>
                <CharacterLink id={row.id} name={row.name} /> <small className="text-body-secondary">{matrix.classes[row.class] ?? row.class}</small>
                {row.cpu && <span className="badge text-bg-secondary">computer</span>}
              </td>
              <td className="number">{number(row.level)}</td>
              <td className="number">{short(row.days[0][0])}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Controls({ live, onDone }: { live: Live; onDone: () => void }) {
  const [saved, setSaved] = useState("");
  return (
    <>
      <small role="status">{saved}</small>
      <button
        className="btn btn-sm btn-outline-secondary"
        onClick={() =>
          saveEveryone().then(
            ({ result }) => setSaved(`Saved ${result} ${result === 1 ? "character" : "characters"}.`),
            (error: Error) => setSaved(error.message),
          )
        }
      >
        Save everyone
      </button>
      {live.restart_at ? (
        <button className="btn btn-sm btn-outline-secondary" onClick={() => cancelRestart().then(onDone, (error: Error) => setSaved(error.message))}>
          Call off the restart
        </button>
      ) : (
        <Ask
          label="Restart the game"
          title="Restart the game"
          confirm="Restart"
          reason={false}
          onDone={onDone}
          onSend={(form) => restart(Number(form.get("minutes")) * 60, String(form.get("why")))}
        >
          <label>
            Start in
            <select className="form-select form-select-sm" name="minutes" defaultValue="5">
              <option value="0">Now, without a warning</option>
              <option value="1">1 minute</option>
              <option value="5">5 minutes</option>
              <option value="10">10 minutes</option>
              <option value="30">30 minutes</option>
            </select>
          </label>
          <label>
            What to tell players (optional)
            <input className="form-control form-control-sm" name="why" maxLength={200} placeholder="An update with a new boss." autoComplete="off" />
          </label>
          <p className="text-body-secondary">Everybody is warned several times and saved. Whatever lies on the ground is lost.</p>
        </Ask>
      )}
    </>
  );
}

function Numbers({ live }: { live: Live }) {
  const { stats, history } = live;
  return (
    <Card title="Server, last hour" icon="hdd-rack-fill">
      <div className="charts">
        <LineChart title="Players" points={history.map(([at, players]) => [at, players])} atLeast={10} />
        <LineChart title="Ticks per second" points={history.map(([at, , tps]) => [at, tps])} atLeast={EVERY} />
        <LineChart title="Processor" unit="%" points={history.map(([at, , , cpu]) => [at, cpu])} atLeast={100} />
      </div>
      <dl className="facts">
        <Fact name="Running for">{duration(live.now - live.started_at)}</Fact>
        {"memory_mb" in stats && (
          <>
            <Fact name="Memory">{stats.memory_mb} MB</Fact>
            <Fact name="Tick: usual, slow, worst" hint={`There are ${1000 / EVERY} ms for each tick.`}>
              {stats.tick_ms!.join(" / ")} ms
            </Fact>
          </>
        )}
        <Fact name="Monsters">{number(live.monsters)}</Fact>
        <Fact name="Piles on the ground">{number(live.piles)}</Fact>
      </dl>
      <details>
        <summary>Last hour as a table</summary>
        <div className="table-responsive short">
          <table className="table table-hover">
            <thead>
              <tr>
                <th>Time</th>
                <th className="number">Players</th>
                <th className="number">Ticks per second</th>
                <th className="number">Processor</th>
              </tr>
            </thead>
            <tbody>
              {history.toReversed().map(([at, players, tps, cpu]) => (
                <tr key={at}>
                  <td>{new Date(at * 1000).toLocaleTimeString("en-GB")}</td>
                  <td className="number">{players}</td>
                  <td className="number">{tps}</td>
                  <td className="number">{cpu}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  );
}

function Announce() {
  const [result, setResult] = useState<{ good: boolean; text: string } | null>(null);
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      await announce(String(new FormData(form).get("text")));
      form.reset();
      setResult({ good: true, text: "Everybody in the game can read it now." });
    } catch (error) {
      setResult({ good: false, text: (error as Error).message });
    }
  }
  return (
    <Card title="Announcement" icon="megaphone-fill">
      <form className="line" onSubmit={send}>
        <input
          className="form-control form-control-sm"
          name="text"
          required
          maxLength={200}
          aria-label="Message to everybody"
          placeholder="Message to everybody in the game"
          autoComplete="off"
        />
        <button className="btn btn-sm btn-primary">Send</button>
      </form>
      {result && (
        <p className={`alert alert-${result.good ? "success" : "danger"}`} role="status">
          {result.text}
        </p>
      )}
    </Card>
  );
}

/** Does something right away, and says so if it did not work. */
function Do({ label, act, onDone }: { label: string; act: () => Promise<unknown>; onDone: () => void }) {
  const [error, setError] = useState("");
  return (
    <>
      <button
        className="btn btn-sm btn-outline-secondary"
        onClick={() =>
          act().then(
            () => (setError(""), onDone()),
            (problem: Error) => setError(problem.message),
          )
        }
      >
        {label}
      </button>
      <Problem text={error} />
    </>
  );
}

function Raids({ live, onDone }: { live: Live; onDone: () => void }) {
  const { may } = useStaff();
  const state = (raid: RaidNews) =>
    raid.until
      ? `going on, ${raid.left} ${raid.left === 1 ? "monster" : "monsters"} left, ends in ${duration(raid.until - live.now)}`
      : raid.at
        ? `begins ${when(raid.at)}`
        : "not planned";
  if (!live.raids.length) return null;
  return (
    <Card title="Raids" icon="shield-exclamation">
      <table className="table table-hover">
        <tbody>
          {live.raids.map((raid) => (
            <tr key={raid.key}>
              <td>
                {raid.name}
                <small className="text-body-secondary"> {raid.place}</small>
              </td>
              <td>{state(raid)}</td>
              {may("game.spawn") && (
                <td>
                  {raid.until ? (
                    <Do label="End it" act={() => runRaid(raid.key, "stop")} onDone={onDone} />
                  ) : (
                    <Ask
                      label="Start"
                      title={`Start ${raid.name}`}
                      confirm="Start"
                      reason={false}
                      onDone={onDone}
                      onSend={(form) => runRaid(raid.key, "start", Number(form.get("minutes")) * 60)}
                    >
                      <label>
                        When
                        <select className="form-select form-select-sm" name="minutes" defaultValue="0">
                          <option value="0">Now, without a warning</option>
                          <option value="5">In 5 minutes</option>
                          <option value="15">In 15 minutes</option>
                          <option value="30">In 30 minutes</option>
                          <option value="60">In an hour</option>
                        </select>
                      </label>
                      <p className="text-body-secondary">Everybody in the game hears of it.</p>
                    </Ask>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Bosses({ live, onDone }: { live: Live; onDone: () => void }) {
  const { may } = useStaff();
  return (
    <Card title="Bosses" icon="fire">
      {live.bosses.length === 0 && <p className="text-body-secondary">There are none on the map.</p>}
      <div className="table-responsive short">
        <table className="table table-hover">
          <tbody>
            {live.bosses.map((boss, i) => (
              <tr key={i}>
                <td className="wraps">{boss.name}</td>
                <td className="wraps text-body-secondary">
                  {boss.map} {boss.x}, {boss.y}
                </td>
                <td>
                  {boss.health === undefined
                    ? `back in ${duration(boss.seconds)}`
                    : boss.fighters
                      ? `${Math.ceil(boss.health / 10)}% health, fighting ${boss.fighters}`
                      : "waiting"}
                </td>
                {may("game.spawn") && <td>{boss.health === undefined && boss.spot && <Do label="Bring back now" act={() => bringBack(boss.spot!)} onDone={onDone} />}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        <a href="#/victories">Victories so far</a>
      </p>
    </Card>
  );
}

function Dungeons({ live }: { live: Live }) {
  if (!live.dungeons.length) return null;
  return (
    <Card title="Open dungeons" icon="door-open-fill">
      <table className="table table-hover">
        <tbody>
          {live.dungeons.map((dungeon, i) => (
            <tr key={i}>
              <td>{dungeon.name}</td>
              <td>{dungeon.players === 1 ? "1 player" : `${dungeon.players} players`}</td>
              <td className="text-body-secondary">closes in {duration(dungeon.seconds)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function Players({ live }: { live: Live }) {
  const { matrix } = useStaff();
  if (!live.players.length) return null;
  const sorted = live.players.toSorted((a, b) => a.name.localeCompare(b.name));
  return (
    <Card title="In the game" icon="controller">
      <div className="table-responsive">
        <table className="table table-hover">
          <thead>
            <tr>
              <th>Character</th>
              <th className="number">Level</th>
              <th>Class</th>
              <th>Position</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {sorted.map((player) => (
              <tr key={player.id}>
                <td>
                  <CharacterLink id={player.id} name={player.name} /> {player.title && <span className="badge text-bg-info">{player.title}</span>}
                </td>
                <td className="number">{player.level}</td>
                <td>{matrix.classes[player.class] ?? player.class}</td>
                <td>
                  {player.map} {player.x}, {player.y}
                </td>
                <td>
                  {player.modes.map((mode) => (
                    <span key={mode} className="badge text-bg-info">
                      {mode}
                    </span>
                  ))}
                  {player.jailed && <span className="badge text-bg-danger">jail</span>}
                  {player.muted && <span className="badge text-bg-danger">muted</span>}
                  {!player.connected && (
                    <span className="badge text-bg-secondary" title="Left in the middle of a fight. The character stays until it is over.">
                      disconnected
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
