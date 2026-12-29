import { useEffect, useState } from "react";
import { type ApiError, type ClassEntry, type Studio, saveClass } from "../net/api";
import { LookView } from "../ui/LookView";
import { Choice, NumberField, Section, same } from "./fields";
import { ItemList } from "./ItemList";
import { LookEditor } from "./LookEditor";

const ATTRIBUTES = {
  STRENGTH: "Strength",
  DEXTERITY: "Dexterity",
  INTELLIGENCE: "Intelligence",
  VITALITY: "Vitality",
  DEFENSE: "Defense",
  LUCK: "Luck",
};
const SKILLS = {
  MELEE: "Fist fighting",
  SWORD: "Sword",
  AXE: "Axe",
  CLUB: "Club",
  DISTANCE: "Distance",
  SHIELDING: "Shielding",
  MAGIC: "Magic level",
};

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function ClassEditor({ studio, onStudio, onDirty, leave }: Props) {
  const [key, setKey] = useState(studio.classes[0].value.key);
  const saved = studio.classes.find(({ value }) => value.key === key)!;
  const [draft, setDraft] = useState<ClassEntry>(saved.value);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const dirty = !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const names = Object.fromEntries(studio.classes.map(({ value }) => [value.key, value.name]));
  const set = (part: Partial<ClassEntry>) => setDraft({ ...draft, ...part });

  async function save() {
    setSaving(true);
    try {
      const result = await saveClass({ value: draft, version: saved.version });
      onStudio({ ...studio, classes: studio.classes.map((c) => (c.value.key === key ? result : c)) });
      setDraft(result.value);
      setMessage({ good: true, text: `${result.value.name} is saved and live.` });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  return (
    <div className="split">
      <nav className="side" aria-label="Classes">
        <ul>
          {[...studio.classes].sort((a, b) => a.value.tier - b.value.tier).map(({ value }) => (
            <li key={value.key}>
              <button
                aria-current={value.key === key}
                onClick={() => {
                  if (value.key === key || !leave()) return;
                  setKey(value.key);
                  setDraft(value);
                  setMessage(null);
                }}
              >
                <LookView look={value.look} />
                <span>
                  {value.name}
                  {value.tier > 1 && <small>Tier {value.tier}</small>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main className="form">
        <div className="bar-top">
          <h2>{draft.name || "No name"}</h2>
          <div className="actions">
            <button className="primary" disabled={!dirty || saving} onClick={save}>
              Save class
            </button>
          </div>
        </div>
        {message && (
          <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
            {message.text}
          </p>
        )}
        <Section title="Look">
          <p className="muted">Players who chose their own outfit keep it.</p>
          <LookEditor look={draft.look} onChange={(look) => set({ look })} />
        </Section>
        <Section title="Basics">
          <div className="grid">
            <label className="wide">
              Name
              <input value={draft.name} maxLength={30} onChange={(e) => set({ name: e.target.value })} />
            </label>
            <label className="wide">
              Description
              <input value={draft.description} maxLength={200} onChange={(e) => set({ description: e.target.value })} />
            </label>
            <NumberField label="Health per level" value={draft.hp_per_level} min={1} max={10000} onChange={(hp_per_level) => set({ hp_per_level })} />
            <NumberField label="Mana per level" value={draft.mp_per_level} max={10000} onChange={(mp_per_level) => set({ mp_per_level })} />
            <NumberField label="Health back per 10 s" value={draft.hp_regen_per_10s} max={10000} onChange={(hp_regen_per_10s) => set({ hp_regen_per_10s })} />
            <NumberField label="Mana back per 10 s" value={draft.mp_regen_per_10s} max={10000} onChange={(mp_regen_per_10s) => set({ mp_regen_per_10s })} />
            <NumberField label="Lost on death, %" value={draft.death_loss_bp} max={10000} per={100} onChange={(death_loss_bp) => set({ death_loss_bp })} />
          </div>
        </Section>
        {draft.tier > 1 && (
          <Section title="Promotion">
            <p className="muted">
              A {names[draft.promotes_from!]} becomes one with the help of somebody in town who promotes players. They keep every spell they had.
            </p>
            <div className="grid">
              <NumberField label="From level" value={draft.required_level ?? 1} min={1} max={1000} onChange={(required_level) => set({ required_level })} />
              <NumberField label="Price in gold" value={draft.promotion_gold ?? 0} max={1e9} onChange={(promotion_gold) => set({ promotion_gold })} />
              <Choice
                label="After the quest"
                value={draft.promotion_quest ?? ""}
                options={{ "": "None", ...Object.fromEntries(studio.quests.map(({ value }) => [value.key, value.name])) }}
                onChange={(promotion_quest) => set({ promotion_quest })}
              />
            </div>
          </Section>
        )}
        {draft.tier > 1 && (
          <Section title="What attributes are worth">
            <p className="muted">In percent. The limit of 3,000 points stays, but every point does more.</p>
            <div className="grid">
              {Object.entries(ATTRIBUTES).map(([attribute, label]) => (
                <NumberField
                  key={attribute}
                  label={label}
                  value={draft.scaling?.[attribute] ?? 100}
                  min={50}
                  max={300}
                  onChange={(value) => set({ scaling: { ...draft.scaling, [attribute]: value } })}
                />
              ))}
            </div>
          </Section>
        )}
        {draft.starting_items && <Section title="What a new character owns">
          <p className="muted">Equipment is put on straight away, the rest goes into the backpack. Weapons decide how somebody attacks.</p>
          <ItemList
            studio={studio}
            rows={draft.starting_items}
            onChange={(starting_items) => set({ starting_items })}
            create={(item) => ({ item: item.key, quantity: 1 })}
            max={30}
            empty="Nothing. They would have to fight with bare hands."
          >
            {(row, item, change) =>
              (item?.max_stack ?? 1) > 1 && (
                <NumberField label="How many" value={row.quantity} min={1} max={item!.max_stack} onChange={(quantity) => change({ quantity })} />
              )
            }
          </ItemList>
        </Section>}
        {draft.base_attributes && <Section title="Starting attributes">
          <p className="muted">Only new characters start with these. Existing characters keep theirs.</p>
          <div className="grid">
            {Object.entries(ATTRIBUTES).map(([attribute, label]) => (
              <NumberField
                key={attribute}
                label={label}
                value={draft.base_attributes![attribute]}
                max={3000}
                onChange={(value) => set({ base_attributes: { ...draft.base_attributes, [attribute]: value } })}
              />
            ))}
          </div>
        </Section>}
        <Section title="How fast skills get harder">
          <p className="muted">Each advance needs this many times the training of the one before. Lower learns faster.</p>
          <div className="grid">
            {Object.entries(SKILLS).map(([skill, label]) => (
              <NumberField
                key={skill}
                label={label}
                value={draft.skill_factors[skill]}
                min={1.01}
                max={10}
                decimals
                onChange={(value) => set({ skill_factors: { ...draft.skill_factors, [skill]: value } })}
              />
            ))}
          </div>
        </Section>
      </main>
    </div>
  );
}
