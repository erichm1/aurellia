import { useEffect, useState } from "react";
import { type ApiError, deleteEnchant, type EnchantEntry, saveEnchant, type Studio, type Versioned } from "../net/api";
import { ItemIcon, SLOT_NAMES } from "../ui/items";
import { enchantEffect, IMPROVABLE, STRENGTHS } from "../ui/tiers";
import { EFFECTS, firstTarget, MOST, TARGETS } from "./EffectFields";
import { Choice, NumberField, Section, same, slug } from "./fields";
import { SpritePicker } from "./ItemEditor";
import { ItemList } from "./ItemList";

const blank: EnchantEntry = {
  key: "",
  name: "New Enchantment",
  sprite: "star_crystal",
  slots: ["MAIN_HAND"],
  effect: "CRIT",
  target: "",
  hours: 20,
  levels: [{ value: 3, gold: 250, items: [] }],
};

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function EnchantEditor({ studio, onStudio, onDirty, leave }: Props) {
  const [saved, setSaved] = useState<Versioned<EnchantEntry>>(studio.enchants[0] ?? { value: blank, version: null });
  const [draft, setDraft] = useState(saved.value);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const fresh = saved.version === null;
  const dirty = fresh || !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const set = (part: Partial<EnchantEntry>) => setDraft({ ...draft, ...part });

  function open(entry: Versioned<EnchantEntry>) {
    setSaved(entry);
    setDraft(entry.value);
    setMessage(null);
  }

  async function save() {
    setSaving(true);
    try {
      const taken = new Set(studio.enchants.map(({ value }) => value.key));
      let key = draft.key || slug(draft.name) || "enchantment";
      if (fresh) for (let n = 2, base = key.slice(0, 46); taken.has(key); n++) key = `${base}_${n}`;
      const result = await saveEnchant({ value: { ...draft, key }, version: saved.version });
      onStudio({ ...studio, enchants: fresh ? [...studio.enchants, result] : studio.enchants.map((e) => (e.value.key === key ? result : e)) });
      open(result);
      setMessage({ good: true, text: `${result.value.name} is saved and live.` });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function remove() {
    if (!confirm(`Delete ${saved.value.name}? It will do nothing any more on equipment that has it.`)) return;
    try {
      await deleteEnchant(saved.value.key);
      const enchants = studio.enchants.filter(({ value }) => value.key !== saved.value.key);
      onStudio({ ...studio, enchants });
      open(enchants[0] ?? { value: blank, version: null });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  const targets = TARGETS[draft.effect];
  const most = MOST[draft.effect];
  const change = (index: number, part: Partial<EnchantEntry["levels"][number]>) => set({ levels: draft.levels.map((level, i) => (i === index ? { ...level, ...part } : level)) });
  const setEffect = (effect: EnchantEntry["effect"]) =>
    set({ effect, target: firstTarget(effect), levels: draft.levels.map((level, i) => ({ ...level, value: Math.min(level.value, MOST[effect] - draft.levels.length + 1 + i) })) });
  return (
    <div className="split">
      <nav className="side" aria-label="Enchantments">
        <button onClick={() => leave() && open({ value: blank, version: null })}>New enchantment</button>
        <ul>
          {studio.enchants.map((entry) => (
            <li key={entry.value.key}>
              <button aria-current={entry.value.key === saved.value.key} onClick={() => entry.value.key !== saved.value.key && leave() && open(entry)}>
                <ItemIcon sprite={entry.value.sprite} />
                <span>
                  {entry.value.name}
                  <small>{entry.value.slots.map((slot) => SLOT_NAMES[slot]).join(", ")}</small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main className="form">
        <div className="bar-top">
          <div>
            <h2>{draft.name || "No name"}</h2>
            {fresh && <small>Not saved yet</small>}
          </div>
          <div className="actions">
            {!fresh && (
              <>
                <button onClick={() => leave() && open({ value: { ...draft, key: "", name: `${draft.name} Copy`.slice(0, 40) }, version: null })}>Duplicate</button>
                <button onClick={remove}>Delete</button>
              </>
            )}
            <button className="primary" disabled={!dirty || saving} onClick={save}>
              Save enchantment
            </button>
          </div>
        </div>
        {message && (
          <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
            {message.text}
          </p>
        )}
        <Section title="Picture">
          <SpritePicker key={saved.value.key} chosen={draft.sprite} onChoose={(sprite) => set({ sprite })} />
        </Section>
        <Section title="What it does">
          <div className="grid">
            <label className="wide">
              Name
              <input value={draft.name} maxLength={40} onChange={(event) => set({ name: event.target.value })} />
            </label>
            <Choice label="Effect" value={draft.effect} options={EFFECTS} onChange={setEffect} />
            {targets && <Choice label="Which" value={draft.target ?? ""} options={targets} onChange={(target) => set({ target })} />}
            <NumberField label="Lasts (hours of fighting)" value={draft.hours} min={1} max={1000} onChange={(hours) => set({ hours })} />
          </div>
          <div className="row" role="group" aria-label="Goes on">
            {IMPROVABLE.map((slot) => (
              <label className="check" key={slot}>
                <input type="checkbox" checked={draft.slots.includes(slot)} onChange={(event) => set({ slots: IMPROVABLE.filter((s) => (s === slot ? event.target.checked : draft.slots.includes(s))) })} />
                {SLOT_NAMES[slot]}
              </label>
            ))}
          </div>
          <p className="muted">How many enchantments an item can hold is set on the Items tab.</p>
        </Section>
        {draft.levels.map((level, i) => (
          <Section
            key={i}
            title={`${STRENGTHS[i]} ${draft.name}`}
            action={
              i > 0 &&
              i === draft.levels.length - 1 && (
                <button className="quiet" onClick={() => set({ levels: draft.levels.slice(0, -1) })}>
                  Remove this strength
                </button>
              )
            }
          >
            <p className="muted">{enchantEffect(draft, level.value)}</p>
            <div className="grid">
              <NumberField label="How much" value={level.value} min={1} max={most} onChange={(value) => change(i, { value })} />
              <NumberField label="Gold" value={level.gold} onChange={(gold) => change(i, { gold })} />
            </div>
            <ItemList studio={studio} rows={level.items} onChange={(items) => change(i, { items })} create={(item) => ({ item: item.key, quantity: 1 })} max={10} empty="Needs no materials." once>
              {(row, _, changeRow) => <NumberField label="How many" value={row.quantity} min={1} max={1000} onChange={(quantity) => changeRow({ quantity })} />}
            </ItemList>
          </Section>
        ))}
        {draft.levels.length < STRENGTHS.length && (
          <button
            onClick={() => {
              const last = draft.levels[draft.levels.length - 1];
              set({ levels: [...draft.levels, { value: Math.min(most, last.value + Math.max(1, Math.round(last.value / 2))), gold: last.gold * 4, items: last.items }] });
            }}
          >
            Add {STRENGTHS[draft.levels.length]} {draft.name}
          </button>
        )}
      </main>
    </div>
  );
}
