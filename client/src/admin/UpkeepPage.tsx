import { type FormEvent, useState } from "react";
import type { ApiError } from "../net/api";
import { backUp, getUpkeep, setUpkeep, type Upkeep } from "./api";
import { Card, Page, Problem, useLoad, Waiting } from "./parts";
import type { World } from "../game/pvp";
import { size, when } from "./words";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const HOURS: [hours: number, label: string][] = [
  [0, "Never"],
  [1, "Every hour"],
  [3, "Every 3 hours"],
  [6, "Every 6 hours"],
  [12, "Every 12 hours"],
  [24, "Once a day"],
];

/** What the game does by itself: restarts, backups and computer players. */
export function UpkeepPage() {
  const { data, error, reload } = useLoad(getUpkeep, [], 15_000);
  if (!data) return <Waiting error={error} />;
  return (
    <Page title="Maintenance">
      <Problem text={error} />
      <Plan key={JSON.stringify(data.plan)} upkeep={data} onDone={reload} />
      <Backups upkeep={data} onDone={reload} />
    </Page>
  );
}

function Plan({ upkeep, onDone }: { upkeep: Upkeep; onDone: () => void }) {
  const { plan, clock, next_restart } = upkeep;
  const [restarts, setRestarts] = useState(plan.restarts);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await setUpkeep({
        restarts,
        restart_days: form.getAll("day").map(Number),
        restart_times: String(form.get("times"))
          .split(/[\s,;]+/)
          .filter(Boolean)
          .map((time) => time.padStart(5, "0")),
        restart_message: String(form.get("message")).trim(),
        backup_hours: Number(form.get("hours")),
        cpu_players: form.has("cpu"),
        auto_sell_percent: Number(form.get("percent")),
        monster_density: Number(form.get("density")),
        pvp: form.get("pvp") as World,
        pvp_level: Number(form.get("pvp_level")),
      });
      setError("");
      setNotice("Saved. The game follows it within a few seconds.");
      onDone();
    } catch (problem) {
      const { message, fields } = problem as ApiError;
      setNotice("");
      setError("restart_times" in fields ? "Write times like 05:00, with a comma between them." : message);
    }
  }
  // They stay in the form while restarts are off, so that nothing has to be entered twice.
  return (
    <form className="page p-0" onSubmit={save} onChange={() => setNotice("")}>
      <div className="columns">
        <Card title="Planned restarts" icon="arrow-repeat">
          <label className="check">
            <input className="form-check-input" type="checkbox" checked={restarts} onChange={(event) => setRestarts(event.target.checked)} />
            Restart the game by itself
          </label>
          <div className="stack" hidden={!restarts}>
            <label>
              Times
              <input className="form-control form-control-sm" name="times" required defaultValue={plan.restart_times.join(", ")} autoComplete="off" />
            </label>
            <p className="text-body-secondary">
              By the server's clock, where it is {clock} now.
              {plan.restarts && next_restart ? ` The next one is on ${when(next_restart)}, by your own clock.` : ""}
            </p>
            <fieldset>
              <legend>Days (none for every day)</legend>
              {DAYS.map((day, index) => (
                <label key={day} className="check">
                  <input className="form-check-input" type="checkbox" name="day" value={index} defaultChecked={plan.restart_days.includes(index)} />
                  {day}
                </label>
              ))}
            </fieldset>
            <label>
              What to tell players (optional)
              <input className="form-control form-control-sm" name="message" maxLength={200} defaultValue={plan.restart_message} autoComplete="off" />
            </label>
            <p className="text-body-secondary">
              The first warning comes 10 minutes before. Everybody is saved and comes back by themselves. Whatever lies on the ground is lost. The overview can call off a single
              restart.
            </p>
          </div>
        </Card>
        <Card title="Backups" icon="database-fill">
          <label>
            Make one
            <select className="form-select form-select-sm" name="hours" defaultValue={plan.backup_hours}>
              {HOURS.some(([hours]) => hours === plan.backup_hours) || <option value={plan.backup_hours}>Every {plan.backup_hours} hours</option>}
              {HOURS.map(([hours, label]) => (
                <option key={hours} value={hours}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </Card>
        <Card title="Computer players" icon="cpu">
          <label className="check">
            <input className="form-check-input" type="checkbox" name="cpu" defaultChecked={plan.cpu_players} />
            Let the computer play one character of each class
          </label>
          <p className="text-body-secondary">
            They hunt, shop and grow by themselves, with "CPU" in front of their names. They leave the monsters and the loot of people alone and keep what they have reached while
            they are switched off.
          </p>
        </Card>
        <Card title="Auto sell" icon="currency-exchange">
          <label>
            Percent of the merchants' price for what players sell where they find it
            <input className="form-control form-control-sm" type="number" name="percent" min={0} max={100} required defaultValue={plan.auto_sell_percent} />
          </label>
          <p className="text-body-secondary">0 switches that off. Selling by itself at a merchant always pays the full price.</p>
        </Card>
        <Card title="Monsters in caves" icon="bug-fill">
          <label>
            Percent of the monsters that the maps ask for
            <input className="form-control form-control-sm" type="number" name="density" min={50} max={400} step={10} required defaultValue={plan.monster_density} />
          </label>
          <p className="text-body-secondary">
            200 is twice as many. It counts for ordinary monsters from level 20 on every floor of a cave, not for bosses, dungeons and the open country.
          </p>
        </Card>
        <Card title="Players against players" icon="crosshair">
          <label>
            Kind of world
            <select className="form-select form-select-sm" name="pvp" defaultValue={plan.pvp}>
              <option value="OFF">Optional: nobody can attack a player</option>
              <option value="OPEN">Open: everybody can, but attacking without a reason gives skulls</option>
              <option value="HARDCORE">Hardcore: no skulls, and killing a player gives experience</option>
            </select>
          </label>
          <label>
            Players are protected below level
            <input className="form-control form-control-sm" type="number" name="pvp_level" min={1} max={100000} required defaultValue={plan.pvp_level} />
          </label>
          <p className="text-body-secondary">Nobody fights in safe zones or within a group. Computer players never attack a player first, but they hit back.</p>
        </Card>
      </div>
      <Problem text={error} />
      <div className="buttons">
        <button className="btn btn-primary">Save</button>
        <small role="status">{notice}</small>
      </div>
    </form>
  );
}

function Backups({ upkeep, onDone }: { upkeep: Upkeep; onDone: () => void }) {
  const { backups, backup_problem } = upkeep;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function make() {
    setBusy(true);
    try {
      await backUp();
      setError("");
    } catch (problem) {
      setError((problem as Error).message);
    }
    setBusy(false);
    onDone();
  }
  return (
    <Card
      title="Backups so far"
      icon="archive-fill"
      tools={
        <button className="btn btn-sm btn-outline-secondary" onClick={make} disabled={busy}>
          {busy ? "Making a backup…" : "Back up now"}
        </button>
      }
    >
      <Problem text={error} />
      <Problem text={backup_problem && `The last backup by plan failed: ${backup_problem}`} />
      <p className="text-body-secondary">
        Each holds the whole database and everything the studio has written. All of the last two days are kept, then one for each day of two weeks, then one for each week of ten.
        They are on the same computer as the game, so copy them somewhere else now and then.
        <code> manage.py restore</code> puts one back while the game is stopped.
      </p>
      {backups.length === 0 ? (
        <p>None yet.</p>
      ) : (
        <div className="table-responsive">
          <table className="table table-hover">
            <thead>
              <tr>
                <th>Made</th>
                <th>Why</th>
                <th className="number">Size</th>
                <th>File</th>
              </tr>
            </thead>
            <tbody>
              {backups.map((backup) => (
                <tr key={backup.name}>
                  <td>{when(backup.made_at)}</td>
                  <td>{backup.reason}</td>
                  <td className="number">{size(backup.size)}</td>
                  <td>
                    <small className="text-body-secondary">{backup.name}</small>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
