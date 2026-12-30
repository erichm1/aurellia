// What a key or a button does: up to three spells and items, tried in order.
import { type GameClient, itemAction } from "../game/GameClient";
import { MOST_STEPS } from "../input/hotkeys";
import type { Aim, Hotkey, Spell, Step } from "../net/api";

const AIMS: [Aim, string][] = [
  ["CURRENT_TARGET", "at my target"],
  ["SELF", "on myself"],
  ["CROSSHAIR", "where I click"],
];

interface Props {
  client: GameClient;
  spells: Spell[];
  row: Pick<Hotkey, "steps" | "first">;
  onChange: (change: Partial<Pick<Hotkey, "steps" | "first">>) => void;
  /** Whether everything can be taken away. */
  mayBeEmpty?: boolean;
}

export function Steps({ client, spells, row: { steps, first }, onChange, mayBeEmpty }: Props) {
  // Whatever you own that can be used or worn, and what is already here.
  const items = [...client.kinds.values()].filter((kind) => (kind.kind !== "GOODS" || kind.exercise) && (client.count(kind.key) > 0 || steps.some(({ item }) => item === kind.key)));
  return (
    <>
      {steps.map((step, i) => {
        const set = (update: Partial<Step>) => onChange({ steps: steps.with(i, { ...step, ...update }) });
        const target = step.item ? (itemAction(client.kinds.get(step.item))?.target ?? "SELF") : spells.find((s) => s.key === step.spell)?.target;
        return (
          <div className="step" key={i}>
            {steps.length > 1 && <span className="order">{i}</span>}
            <select
              value={step.item ? `item:${step.item}` : `spell:${step.spell}`}
              onChange={(event) => {
                const [sort, key] = event.target.value.split(":");
                set({ spell: undefined, item: undefined, [sort]: key });
              }}
              aria-label={`Spell or item ${i}`}
            >
              <optgroup label="Spells">
                {spells.map((spell) => (
                  <option key={spell.key} value={`spell:${spell.key}`}>
                    {spell.name}
                    {spell.mastery && ` (ultimate, from a full wheel side: ${spell.mastery.toLowerCase()})`}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Items">
                {items.map((kind) => (
                  <option key={kind.key} value={`item:${kind.key}`}>
                    {kind.name}
                  </option>
                ))}
              </optgroup>
            </select>
            {target !== "SELF" && target !== "AROUND" && (
              <select value={step.aim} onChange={(event) => set({ aim: event.target.value as Aim })} aria-label={`Aim of ${i}`}>
                {AIMS.filter(([aim]) => aim !== "SELF" || target === "FRIEND").map(([aim, label]) => (
                  <option key={aim} value={aim}>
                    {label}
                  </option>
                ))}
              </select>
            )}
            {i > 0 && (
              <button onClick={() => onChange({ steps: steps.with(i, steps[i - 1]).with(i - 1, step) })} aria-label={`Try ${i} earlier`} title="Try it earlier">
                ↑
              </button>
            )}
            {(steps.length > 1 || mayBeEmpty) && (
              <button onClick={() => onChange({ steps: steps.toSpliced(i, 1) })} aria-label={`Remove ${i}`} title="Remove">
                ×
              </button>
            )}
          </div>
        );
      })}
      {steps.length < MOST_STEPS && (
        <button className="link" onClick={() => onChange({ steps: [...steps, { spell: spells[0].key, aim: "CURRENT_TARGET" }] })}>
          {steps.length ? "Add another" : "Add a spell or item"}
        </button>
      )}
      {steps.length > 1 && (
        <select value={first ? "first" : "all"} onChange={(event) => onChange({ first: event.target.value === "first" })} aria-label="What one press does">
          <option value="first">One press uses the first that is ready</option>
          <option value="all">One press uses all that are ready</option>
        </select>
      )}
    </>
  );
}
