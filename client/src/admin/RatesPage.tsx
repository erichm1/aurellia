import { type FormEvent, useState } from "react";
import type { ApiError } from "../net/api";
import { addEvent, type Bracket, endEvent, getRates, type RateKind, type Rates, setStages } from "./api";
import { Card, Page, Problem, useLoad, useStaff, Waiting } from "./parts";
import { EVENT_NAMES, RATE_NAMES, when } from "./words";

const KINDS = Object.keys(RATE_NAMES) as RateKind[];

export function RatesPage() {
  const { may } = useStaff();
  const { data, error, reload } = useLoad(getRates, []);
  if (!data) return <Waiting error={error} />;
  const editable = may("rates.edit");
  return (
    <Page title="Rates and events">
      <p className="text-body-secondary">A multiplier of 2 means twice as much. The game picks up changes within seconds, without a restart. Levels that no line covers use 1.</p>
      <Problem text={error} />
      <Events rates={data} editable={editable} onDone={reload} />
      <div className="columns rates">
        {KINDS.map((kind) => (
          <Stages key={kind + JSON.stringify(data.stages[kind])} kind={kind} saved={data.stages[kind]} editable={editable} onDone={reload} />
        ))}
      </div>
    </Page>
  );
}

function Events({ rates, editable, onDone }: { rates: Rates; editable: boolean; onDone: () => void }) {
  const [error, setError] = useState("");
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const target = event.currentTarget;
    const form = new FormData(target);
    const start = String(form.get("start"));
    try {
      await addEvent({
        name: String(form.get("name")).trim(),
        kinds: form.getAll("kind").map(String),
        multiplier: Number(form.get("multiplier")),
        starts_at: start ? new Date(start).toISOString() : null,
        hours: Number(form.get("hours")),
      });
      target.reset();
      setError("");
      onDone();
    } catch (problem) {
      const { message, fields } = problem as ApiError;
      setError("kinds" in fields ? "Choose what the event multiplies." : message);
    }
  }
  const now = Date.now();
  return (
    <Card title="Events" icon="calendar-event">
      {rates.events.length === 0 && <p className="text-body-secondary">None running or planned.</p>}
      {rates.events.length > 0 && (
        <div className="table-responsive">
          <table className="table table-hover">
            <tbody>
              {rates.events.map((event) => (
                <tr key={event.id}>
                  <td>
                    {event.name}{" "}
                    {Date.parse(event.starts_at) <= now ? <span className="badge text-bg-success">running</span> : <span className="badge text-bg-secondary">planned</span>}
                  </td>
                  <td>
                    {EVENT_NAMES[event.kind]} ×{event.multiplier}
                  </td>
                  <td>
                    {when(event.starts_at)} to {when(event.ends_at)}
                  </td>
                  <td>
                    {editable && (
                      <button
                        className="btn btn-sm btn-outline-danger"
                        onClick={() =>
                          confirm(`End “${event.name}” (${EVENT_NAMES[event.kind].toLowerCase()}) now?`) &&
                          endEvent(event.id).then(onDone, (problem: Error) => setError(problem.message))
                        }
                      >
                        End
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editable && (
        <form className="event" onSubmit={add}>
          <label>
            Name
            <input className="form-control form-control-sm" name="name" required maxLength={100} placeholder="Double experience weekend" autoComplete="off" />
          </label>
          <label>
            Multiplier
            <input className="form-control form-control-sm" name="multiplier" type="number" required min={0} max={1000} step="any" defaultValue={2} />
          </label>
          <label>
            Starts (empty for now)
            <input className="form-control form-control-sm" name="start" type="datetime-local" />
          </label>
          <label>
            Hours
            <input className="form-control form-control-sm" name="hours" type="number" required min={0.01} max={8760} step="any" defaultValue={48} />
          </label>
          <fieldset>
            {Object.entries(EVENT_NAMES).map(([kind, name]) => (
              <label key={kind} className="check" title={kind === "RESPAWN" ? "Monsters come back this many times as fast. Bosses do not." : undefined}>
                <input className="form-check-input" type="checkbox" name="kind" value={kind} defaultChecked={kind === "XP"} />
                {name}
              </label>
            ))}
          </fieldset>
          <button className="btn btn-sm btn-primary">Add event</button>
        </form>
      )}
      <Problem text={error} />
      <p className="text-body-secondary">Events multiply the normal rates. With <b>Rapid respawn</b>, monsters come back that many times as fast; bosses do not. Players see every event you add in their <b>Calendar</b> at once, also those that begin later, and a message when one begins and ends.</p>
    </Card>
  );
}

function Stages({ kind, saved, editable, onDone }: { kind: RateKind; saved: Bracket[]; editable: boolean; onDone: () => void }) {
  const [rows, setRows] = useState(saved);
  const [error, setError] = useState("");
  const dirty = JSON.stringify(rows) !== JSON.stringify(saved);
  const change = (index: number, part: Partial<Bracket>) => setRows(rows.map((row, i) => (i === index ? { ...row, ...part } : row)));
  const last = rows.at(-1);
  return (
    <Card title={`Normal rate: ${RATE_NAMES[kind].toLowerCase()}`} icon="speedometer">
      <form
        className="stack"
        onSubmit={async (event) => {
          event.preventDefault();
          try {
            await setStages(kind, rows);
            setError("");
            onDone();
          } catch (problem) {
            setError((problem as Error).message);
          }
        }}
      >
        <table className="table table-hover">
          <thead>
            <tr>
              <th>From level</th>
              <th>To level</th>
              <th>Multiplier</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>
                <td>
                  <input
                    className="form-control form-control-sm"
                    type="number"
                    aria-label="From level"
                    required
                    min={1}
                    readOnly={!editable}
                    value={row.level_min || ""}
                    onChange={(e) => change(i, { level_min: e.target.valueAsNumber || 0 })}
                  />
                </td>
                <td>
                  <input
                    className="form-control form-control-sm"
                    type="number"
                    aria-label="To level"
                    min={row.level_min}
                    readOnly={!editable}
                    placeholder="no end"
                    value={row.level_max ?? ""}
                    onChange={(e) => change(i, { level_max: e.target.value ? e.target.valueAsNumber : null })}
                  />
                </td>
                <td>
                  <Decimal label="Multiplier" value={row.multiplier} readOnly={!editable} onChange={(multiplier) => change(i, { multiplier })} />
                </td>
                <td>
                  {editable && rows.length > 1 && (
                    <button
                      className="btn btn-sm btn-outline-secondary"
                      type="button"
                      aria-label="Remove this line"
                      onClick={() => setRows(rows.filter((_, other) => other !== i))}
                    >
                      ×
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Problem text={error} />
        {editable && (
          <div className="buttons">
            <button
              className="btn btn-sm btn-outline-secondary"
              type="button"
              onClick={() => {
                const from = last ? (last.level_max ?? last.level_min + 98) + 1 : 1;
                const closed = last && last.level_max === null ? [...rows.slice(0, -1), { ...last, level_max: from - 1 }] : rows;
                setRows([...closed, { level_min: from, level_max: null, multiplier: last?.multiplier ?? 1 }]);
              }}
            >
              Add line
            </button>
            {dirty && <button className="btn btn-sm btn-primary">Save</button>}
            {dirty && (
              <button className="btn btn-sm btn-outline-secondary" type="button" onClick={() => setRows(saved)}>
                Undo
              </button>
            )}
          </div>
        )}
      </form>
    </Card>
  );
}

/** Keeps "1." while you are typing 1.5. */
function Decimal({ label, value, readOnly, onChange }: { label: string; value: number; readOnly: boolean; onChange: (value: number) => void }) {
  const [text, setText] = useState(String(value));
  return (
    <input
      className="form-control form-control-sm"
      type="number"
      aria-label={label}
      required
      min={0}
      max={1000}
      step="any"
      readOnly={readOnly}
      value={text}
      onChange={(event) => {
        setText(event.target.value);
        if (event.target.value !== "") onChange(event.target.valueAsNumber);
      }}
    />
  );
}
