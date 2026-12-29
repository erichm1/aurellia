import { type ReactNode, useState } from "react";

interface NumberProps {
  label: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  /** How many stored units one shown unit is, e.g. 1000 to edit milliseconds as seconds. */
  per?: number;
  /** For the few numbers that are stored with decimals. */
  decimals?: boolean;
  hint?: string;
}

/** Keeps what you type while you type it, and only passes on numbers within the limits. */
export function NumberField({ label, value, onChange, min = 0, max = 1e9, per = 1, decimals = false, hint }: NumberProps) {
  const [text, setText] = useState<string | null>(null);
  const parse = (typed: string) => {
    const stored = Number(typed) * per;
    return typed.trim() === "" || !Number.isFinite(stored) ? Number.NaN : decimals ? stored : Math.round(stored);
  };
  const typed = text === null ? value : parse(text);
  const wrong = !(typed >= min && typed <= max);
  return (
    <label title={hint}>
      {label}
      <input
        type="number"
        step={per === 1 && !decimals ? 1 : "any"}
        min={min / per}
        max={max / per}
        value={text ?? value / per}
        aria-invalid={wrong || undefined}
        onChange={(event) => {
          setText(event.target.value);
          const next = parse(event.target.value);
          if (next >= min && next <= max) onChange(next);
        }}
        onBlur={() => setText(null)}
      />
      {wrong && (
        <small className="error">
          {min / per} to {(max / per).toLocaleString("en")}
        </small>
      )}
    </label>
  );
}

interface ChoiceProps<T extends string> {
  label: string;
  value: T;
  options: Record<T, string> | Record<string, string>;
  onChange: (value: T) => void;
}

export function Choice<T extends string>({ label, value, options, onChange }: ChoiceProps<T>) {
  return (
    <label>
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value as T)}>
        {Object.entries(options).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

export function Section({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="block">
      <header>
        <h3>{title}</h3>
        {action}
      </header>
      {children}
    </section>
  );
}

export const ELEMENTS = {
  PHYSICAL: "Physical",
  FIRE: "Fire",
  ICE: "Ice",
  NATURE: "Nature",
  ARCANE: "Arcane",
  HOLY: "Holy",
};

/** The same as `slug` in server/game/generator.py. */
export const slug = (name: string) =>
  name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 50);

export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** A few sentences. With `lazy` they are only passed on when you leave the field, so that undo takes back a sentence and not a letter. */
export function TextField({ label, value, max, lazy = false, onChange }: { label: string; value: string; max: number; lazy?: boolean; onChange: (value: string) => void }) {
  return (
    <label>
      {label}
      <textarea
        rows={3}
        maxLength={max}
        {...(lazy
          ? { key: value, defaultValue: value, onBlur: (event) => event.target.value !== value && onChange(event.target.value) }
          : { value, onChange: (event) => onChange(event.target.value) })}
      />
    </label>
  );
}
