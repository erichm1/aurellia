// The wheel of destiny: four slices, filled with points of their own that come with every level.
import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { getWheel, type Wheel, type WheelSlice } from "../net/api";
import { ATTRIBUTES } from "../net/protocol";
import { powerText } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount, capital } from "./words";

export const QUARTERS = 4;

/** How far you are with every slice. The same sums as in server/game/wheel.py. */
export function progress(wheel: Wheel, slices: WheelSlice[], filled: number[]) {
  return slices.map(({ attribute, spell }) => {
    const points = filled[ATTRIBUTES.findIndex((name) => name.toUpperCase() === attribute)] ?? 0;
    const quarters = Math.min(QUARTERS, Math.floor((points * QUARTERS) / wheel.full));
    const { effect, percent } = wheel.bonuses[attribute];
    return { attribute, spell, points, quarters, effect, percent: (percent * quarters) / QUARTERS, most: percent, next: Math.ceil((wheel.full * (quarters + 1)) / QUARTERS) };
  });
}

const CENTER = 120;
const INNER = 26;
const RING = 20;

/** A piece of a ring: a quarter of the circle, with a gap between the pieces. */
function piece(slice: number, quarter: number): string {
  const [from, to] = [INNER + quarter * RING, INNER + (quarter + 1) * RING - 2];
  const point = (radius: number, end: boolean) => {
    const gap = 1.5 / radius; // the same width everywhere
    const angle = (Math.PI / 2) * (slice + (end ? 1 : 0)) - Math.PI / 2 + (end ? -gap : gap);
    return `${(CENTER + radius * Math.cos(angle)).toFixed(2)} ${(CENTER + radius * Math.sin(angle)).toFixed(2)}`;
  };
  return `M${point(from, false)} L${point(to, false)} A${to} ${to} 0 0 1 ${point(to, true)} L${point(from, true)} A${from} ${from} 0 0 0 ${point(from, false)} Z`;
}

/** Puts points into a slice. */
function Spend({ client, attribute, points, next }: { client: GameClient; attribute: string; points: number; next: number | null }) {
  if (next === null) return <p className="bonus">This slice is full.</p>;
  const free = client.sheet?.wheel_points ?? 0;
  const index = ATTRIBUTES.findIndex((name) => name.toUpperCase() === attribute);
  const steps = [...new Set([1, 10, 100, next - points])].sort((a, b) => a - b);
  return (
    <div className="spend">
      <small>{free ? "Put in:" : "No points left. Every level brings some."}</small>
      {steps.map((step) => (
        <button key={step} disabled={free < step} onClick={() => client.fillSlice(index, step)} aria-label={`Add ${step} to ${capital(attribute)}`} title={step === next - points ? "To the next quarter" : undefined}>
          +{amount(step)}
        </button>
      ))}
    </div>
  );
}

export function WheelWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "sheet");
  const [wheel, setWheel] = useState<Wheel | null>(null);
  const [error, setError] = useState("");
  const [chosen, setChosen] = useState(0);
  useEffect(() => {
    getWheel().then(setWheel, (reason: Error) => setError(reason.message));
  }, []);
  const key = wheel && client.line.find((name) => name in wheel.classes);
  const parts = wheel && key && client.sheet ? progress(wheel, wheel.classes[key], client.sheet.wheel) : null;
  const free = client.sheet?.wheel_points ?? 0;
  const done = parts?.every(({ quarters }) => quarters === QUARTERS);
  const part = parts?.[chosen];
  return (
    <Window title="Wheel of destiny" onClose={onClose}>
      {error && <p className="notice bad">{error}</p>}
      {!parts && !error && <p>Loading…</p>}
      {wheel && parts && part && (
        <>
          <p>
            <small>
              Every level brings {wheel.per_level} points for the wheel, until all four sides are full. They are not the points for attributes or for the passive tree. Each quarter of a side makes its bonus
              stronger, and a full side, at {amount(wheel.full)} points, teaches an ultimate spell.
            </small>
          </p>
          <p>
            <strong>{done ? "The whole wheel is yours." : `${amount(free)} points to spend`}</strong>{" "}
            {parts.some(({ points }) => points > 0) && (
              <button onClick={() => client.emptyWheel()} title="All points come back, for nothing. Not in a fight.">
                Start over
              </button>
            )}
          </p>
          <div className="wheel">
            <svg viewBox="0 0 240 240" aria-hidden>
              {parts.map(({ quarters }, slice) => (
                <g key={slice} className={slice === chosen ? "chosen" : ""} onClick={() => setChosen(slice)}>
                  {Array.from({ length: QUARTERS }, (_, quarter) => (
                    <path key={quarter} d={piece(slice, quarter)} className={quarter < quarters ? "full" : ""} />
                  ))}
                </g>
              ))}
            </svg>
            {parts.map(({ attribute, spell, quarters }, slice) => (
              <button key={attribute} className={`corner corner-${slice}`} aria-pressed={slice === chosen} onClick={() => setChosen(slice)}>
                <span className={`spell-icon ${quarters < QUARTERS ? "locked" : ""}`} style={{ backgroundPositionX: -32 * spell.icon }} />
                {capital(attribute)}
              </button>
            ))}
          </div>
          <section aria-live="polite">
            <h3>
              {capital(part.attribute)}{" "}
              <small>
                {amount(Math.min(part.points, wheel.full))} of {amount(wheel.full)} points
              </small>
            </h3>
            <progress className="wide" value={part.points} max={wheel.full} aria-label={`${capital(part.attribute)} mastered`} />
            <p className={part.quarters ? "bonus" : "muted"}>
              {part.quarters ? powerText(part.effect, part.percent) : "No bonus yet."}
              {part.quarters < QUARTERS && (
                <small>
                  {" "}
                  At {amount(part.next)} points: {powerText(part.effect, (part.most * (part.quarters + 1)) / QUARTERS)}
                </small>
              )}
            </p>
            <Spend client={client} attribute={part.attribute} points={part.points} next={part.quarters < QUARTERS ? part.next : null} />
            <div className="ultimate">
              <span className={`spell-icon ${part.quarters < QUARTERS ? "locked" : ""}`} style={{ backgroundPositionX: -32 * part.spell.icon }} />
              <div>
                <strong>{part.spell.name}</strong> <small>{part.quarters < QUARTERS ? `from ${amount(wheel.full)} points` : "yours"}</small>
                <p>{part.spell.description}</p>
                <small>
                  {amount(part.spell.mana_cost)} mana, every {part.spell.cooldown_ms / 1000} s. {part.quarters === QUARTERS && "Put it on a key in the Hotkeys window."}
                </small>
              </div>
            </div>
          </section>
        </>
      )}
    </Window>
  );
}
