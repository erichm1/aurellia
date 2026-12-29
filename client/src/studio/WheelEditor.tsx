import { useEffect, useState } from "react";
import { type ApiError, saveWheel, type Studio, type Ultimate, type Wheel } from "../net/api";
import { powerText } from "../ui/tiers";
import { ATTRIBUTES } from "./EffectFields";
import { Choice, ELEMENTS, NumberField, Section, same, TextField } from "./fields";

/** What a slice can add and the most of it, as in server/game/wheel.py. */
const EFFECTS: Record<string, [name: string, most: number]> = {
  POWER: ["More damage", 50],
  HEALTH: ["More health", 50],
  MANA: ["More mana", 50],
  GUARD: ["Less damage taken", 40],
  HEALING: ["More healing", 50],
  CRIT: ["More critical hits", 25],
  DODGE: ["Dodge attacks", 25],
  CLARITY: ["Shorter waits after spells", 40],
  DEADLY: ["Hits for 60% more", 25],
  LIFE_LEECH: ["Life leech", 20],
  MANA_LEECH: ["Mana leech", 20],
  SPEED: ["Faster walking", 30],
};
export const EFFECT_NAMES = Object.fromEntries(Object.entries(EFFECTS).map(([key, [name]]) => [key, name]));
const TARGETS = { SINGLE: "One enemy", SPOT: "Around a tile you pick", AROUND: "Around the caster", CONE: "A cone in front", SELF: "The caster", FRIEND: "A friend" };
const HARMLESS = ["SELF", "FRIEND"];

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
}

export function WheelEditor({ studio, onStudio, onDirty }: Props) {
  const saved = studio.wheel;
  const [draft, setDraft] = useState(saved.value);
  const [chosen, setChosen] = useState(Object.keys(saved.value.classes)[0]);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const dirty = !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const set = (part: Partial<Wheel>) => setDraft({ ...draft, ...part });
  const slices = draft.classes[chosen];
  const change = (index: number, part: { attribute?: string; spell?: Ultimate }) =>
    set({ classes: { ...draft.classes, [chosen]: slices.map((slice, i) => (i === index ? { ...slice, ...part } : slice)) } });

  async function save() {
    setSaving(true);
    try {
      onStudio({ ...studio, wheel: await saveWheel({ value: draft, version: saved.version }) });
      setMessage({ good: true, text: "The wheel is saved and live." });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  return (
    <main className="form alone">
      <div className="bar-top">
        <h2>Wheel of destiny</h2>
        <div className="actions">
          <button disabled={!dirty} onClick={() => setDraft(saved.value)}>
            Undo changes
          </button>
          <button className="primary" disabled={!dirty || saving} onClick={save}>
            Save wheel
          </button>
        </div>
      </div>
      {message && (
        <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
          {message.text}
        </p>
      )}
      <Section title="Points and bonuses">
        <p className="muted">
          Every level brings points for the wheel, until all four sides are full. Every quarter of a side gives a quarter of its bonus, and a full side teaches the ultimate spell of the class.
        </p>
        <div className="short">
          <NumberField label="Points that fill a side" value={draft.full} min={4} max={3000} onChange={(full) => set({ full })} />
          <NumberField label="Points for each level" value={draft.per_level} min={1} max={100} onChange={(per_level) => set({ per_level })} />
        </div>
        <div className="tier-rows">
          {Object.entries(ATTRIBUTES).map(([key, name]) => {
            const bonus = draft.bonuses[key];
            const setBonus = (part: Partial<typeof bonus>) => {
              const next = { ...bonus, ...part };
              set({ bonuses: { ...draft.bonuses, [key]: { ...next, percent: Math.min(next.percent, EFFECTS[next.effect][1]) } } });
            };
            return (
              <div className="row" key={key} role="group" aria-label={name}>
                <strong>{name}</strong>
                <Choice label="Bonus" value={bonus.effect} options={EFFECT_NAMES} onChange={(effect) => setBonus({ effect })} />
                <NumberField label="When full (%)" value={bonus.percent} min={1} max={EFFECTS[bonus.effect][1]} onChange={(percent) => setBonus({ percent })} />
                <small>{powerText(bonus.effect, bonus.percent)}</small>
              </div>
            );
          })}
        </div>
      </Section>
      <nav className="tabs" aria-label="Class">
        {Object.keys(draft.classes).map((key) => (
          <button key={key} aria-pressed={key === chosen} onClick={() => setChosen(key)}>
            {studio.classes.find(({ value }) => value.key === key)?.value.name ?? key}
          </button>
        ))}
      </nav>
      {slices.map(({ attribute, spell }, i) => {
        const setSpell = (part: Partial<Ultimate>) => change(i, { spell: { ...spell, ...part } });
        const weapon = spell.scaling === "WEAPON";
        // Healing cannot be aimed at enemies, and nobody hurts a friend.
        const targets = Object.fromEntries(Object.entries(TARGETS).filter(([key]) => key === "AROUND" || HARMLESS.includes(key) === (spell.effect === "HEAL")));
        return (
          <Section key={spell.key} title={spell.name || "No name"} action={<span className="spell-icon" style={{ backgroundPositionX: -32 * spell.icon }} />}>
            <div className="grid">
              <Choice
                label="Attribute to master"
                value={attribute}
                options={Object.fromEntries(Object.entries(ATTRIBUTES).filter(([key]) => key === attribute || !slices.some((slice) => slice.attribute === key)))}
                onChange={(next) => change(i, { attribute: next })}
              />
              <label className="wide">
                Name
                <input value={spell.name} maxLength={50} onChange={(event) => setSpell({ name: event.target.value })} />
              </label>
              <label className="wide">
                Words that cast it
                <input value={spell.words ?? ""} maxLength={50} onChange={(event) => setSpell({ words: event.target.value })} />
              </label>
              <Choice label="Hits" value={spell.target} options={targets} onChange={(target) => setSpell({ target, ...(target === "SINGLE" || target === "SELF" || target === "FRIEND" ? {} : { size: spell.size || 3 }) })} />
              <Choice label="Element" value={spell.element} options={ELEMENTS} onChange={(element) => setSpell({ element })} />
              <NumberField
                label={weapon ? "Strength (times a hit of the weapon)" : "Strength"}
                value={spell.power}
                min={0.1}
                max={weapon ? 100 : 100_000}
                decimals
                onChange={(power) => setSpell({ power })}
              />
              <NumberField label="Mana" value={spell.mana_cost} max={1e6} onChange={(mana_cost) => setSpell({ mana_cost })} />
              <NumberField label="Wait between uses (s)" value={spell.cooldown_ms} min={1000} max={3_600_000} per={1000} onChange={(cooldown_ms) => setSpell({ cooldown_ms })} />
              {["SINGLE", "SPOT", "FRIEND"].includes(spell.target) && (
                <NumberField label="Range (tiles)" value={spell.range_tiles ?? 0} min={1} max={9} onChange={(range_tiles) => setSpell({ range_tiles })} />
              )}
              {["SPOT", "AROUND", "CONE"].includes(spell.target) && <NumberField label="Size (tiles)" value={spell.size ?? 0} min={1} max={8} onChange={(size) => setSpell({ size })} />}
            </div>
            <TextField label="Description" value={spell.description} max={200} onChange={(description) => setSpell({ description })} />
          </Section>
        );
      })}
    </main>
  );
}
