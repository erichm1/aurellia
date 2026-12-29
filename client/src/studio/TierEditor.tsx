import { useEffect, useState } from "react";
import { type ApiError, type ForgeRules, saveForge, type Studio } from "../net/api";
import { facts, ItemIcon } from "../ui/items";
import { CLASSES, improved, tierEffect, titled } from "../ui/tiers";
import { NumberField, Section, same } from "./fields";

const MOST_TIERS = 15; // the same limits as in server/apps/world/sync.py

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
}

/** One more tier, a bit further than the last two. */
function nextTier(tiers: ForgeRules["tiers"]): ForgeRules["tiers"][number] {
  const last = tiers[tiers.length - 1];
  const step = (of: (tier: typeof last) => number, least: number) => of(last) + Math.max(least, of(last) - (tiers.length > 1 ? of(tiers[tiers.length - 2]) : 0));
  return {
    gold: Math.min(1e8, last.gold * 2),
    dust: Math.min(1000, step((t) => t.dust, 1)),
    power: Math.min(1000, step((t) => t.power, 1)),
    effect_bp: Math.min(5000, step((t) => t.effect_bp, 0)),
  };
}

export function TierEditor({ studio, onStudio, onDirty }: Props) {
  const saved = studio.forge;
  const [draft, setDraft] = useState(saved.value);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const dirty = !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const set = (part: Partial<ForgeRules>) => setDraft({ ...draft, ...part });
  const setTiers = (tiers: ForgeRules["tiers"]) => set({ tiers, most: draft.most.map((most) => Math.min(most, tiers.length)) });
  const change = (index: number, part: Partial<ForgeRules["tiers"][number]>) => setTiers(draft.tiers.map((tier, i) => (i === index ? { ...tier, ...part } : tier)));

  async function save() {
    setSaving(true);
    try {
      onStudio({ ...studio, forge: await saveForge({ value: draft, version: saved.version }) });
      setMessage({ good: true, text: "The tiers are saved and live." });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  const goods = studio.items.filter(({ value }) => value.kind === "GOODS").sort((a, b) => a.value.name.localeCompare(b.value.name));
  const material = (key: "dust" | "core", label: string) => (
    <label>
      {label}
      <select value={draft[key]} onChange={(event) => set({ [key]: event.target.value })}>
        {goods.map(({ value }) => (
          <option key={value.key} value={value.key} disabled={value.key === draft[key === "dust" ? "core" : "dust"]}>
            {value.name}
          </option>
        ))}
      </select>
    </label>
  );
  const last = draft.tiers.length;
  return (
    <main className="form alone">
      <div className="bar-top">
        <h2>Tiers</h2>
        <div className="actions">
          <button disabled={!dirty} onClick={() => setDraft(saved.value)}>
            Undo changes
          </button>
          <button className="primary" disabled={!dirty || saving} onClick={save}>
            Save tiers
          </button>
        </div>
      </div>
      {message && (
        <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
          {message.text}
        </p>
      )}
      <Section title="Fusion">
        <p className="muted">A smith turns two of the same item into one of the next tier. When it fails, one of the two loses a tier, or breaks if it has none.</p>
        <div className="grid">
          <NumberField label="Works (%)" value={draft.chance} max={100} onChange={(chance) => set({ chance })} />
          <NumberField label="Core for odds adds (%)" value={draft.core_chance} max={100} onChange={(core_chance) => set({ core_chance })} />
          <NumberField label="Core for safety saves both (%)" value={draft.core_saves} max={100} onChange={(core_saves) => set({ core_saves })} />
          {material("dust", "Used up by every step")}
          {material("core", "Core")}
        </div>
      </Section>
      <Section
        title="Steps"
        action={
          <div className="row">
            <button disabled={last <= 1} onClick={() => setTiers(draft.tiers.slice(0, -1))}>
              Remove tier {last}
            </button>
            <button disabled={last >= MOST_TIERS} onClick={() => setTiers([...draft.tiers, nextTier(draft.tiers)])}>
              Add tier {last + 1}
            </button>
          </div>
        }
      >
        <div className="tier-rows">
          {draft.tiers.map((tier, i) => (
            <div className="row" key={i} role="group" aria-label={`Tier ${i + 1}`}>
              <strong>Tier {i + 1}</strong>
              <NumberField label="Gold" value={tier.gold} max={1e8} onChange={(gold) => change(i, { gold })} />
              <NumberField label="Material" value={tier.dust} max={1000} onChange={(dust) => change(i, { dust })} />
              <NumberField label="Attack and armor (+%)" value={tier.power} max={1000} onChange={(power) => change(i, { power })} />
              <NumberField label="Effect (%)" value={tier.effect_bp} max={5000} per={100} onChange={(effect_bp) => change(i, { effect_bp })} />
            </div>
          ))}
        </div>
        <p className="muted">
          The effect is the chance that a weapon hits for 60% more, that body armor dodges an attack, or that a helmet halves the wait after a spell. If you remove a tier, items that have it count
          as the highest one left.
        </p>
      </Section>
      <Section title="Classes of items">
        <p className="muted">Every item belongs to a class, which you choose on the Items tab. Tiers can only be moved within a class.</p>
        <div className="tier-rows">
          {draft.most.map((most, i) => (
            <div className="row" key={i} role="group" aria-label={CLASSES[i + 1]}>
              <strong>{CLASSES[i + 1]}</strong>
              <NumberField label="Highest tier" value={most} max={last} onChange={(value) => set({ most: draft.most.map((old, j) => (j === i ? value : old)) })} />
              <NumberField label="Gold, times" value={draft.cost[i]} min={1} max={1000} onChange={(value) => set({ cost: draft.cost.map((old, j) => (j === i ? value : old)) })} />
              <small>{studio.items.filter(({ value }) => value.tier_class === i + 1).length} items</small>
            </div>
          ))}
        </div>
      </Section>
      <Preview studio={studio} forge={draft} />
    </main>
  );
}

function Preview({ studio, forge }: { studio: Studio; forge: ForgeRules }) {
  const items = studio.items.map(({ value }) => value).filter((item) => item.tier_class);
  const [chosen, setChosen] = useState(items.find((item) => item.tier_class === 4)?.key ?? items[0]?.key);
  const item = items.find(({ key }) => key === chosen);
  if (!item) return null;
  const most = Math.min(forge.most[item.tier_class! - 1], forge.tiers.length);
  return (
    <Section title="Try it out">
      <label className="short">
        Item
        <select value={chosen} onChange={(event) => setChosen(event.target.value)}>
          {items.map(({ key, name }) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <table className="preview">
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Attack</th>
            <th scope="col">Armor</th>
            <th scope="col">Effect</th>
            <th scope="col">Gold for this step</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: most + 1 }, (_, tier) => {
            const better = improved(item, { forge }, tier);
            return (
              <tr key={tier}>
                <th scope="row">
                  <ItemIcon sprite={item.sprite} /> {titled(item.name, tier)}
                </th>
                <td className="number">{better.attack || "–"}</td>
                <td className="number">{better.armor || "–"}</td>
                <td>{tierEffect(item, tier, forge) ?? "–"}</td>
                <td className="number">{tier ? (forge.tiers[tier - 1].gold * forge.cost[item.tier_class! - 1]).toLocaleString("en") : "–"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted">{facts(item).join(" · ")}</p>
    </Section>
  );
}
