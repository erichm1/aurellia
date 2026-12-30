import { useEffect, useState } from "react";
import { type ApiError, deleteItem, type ItemEntry, type ItemUse, saveItem, type Studio, type Versioned } from "../net/api";
import { facts, ItemIcon, SKILL_NAMES, SLOT_NAMES } from "../ui/items";
import { useArt } from "../ui/LookView";
import { CLASSES, IMPROVABLE, MOST_PLUS, STAGES, WEARABLE } from "../ui/tiers";
import { ATTRIBUTES, EffectFields } from "./EffectFields";
import { Choice, ELEMENTS, NumberField, Section, same, slug } from "./fields";
import { KINDS } from "./ItemList";

const WEAPONS = SKILL_NAMES;
const EXERCISES = { NONE: "Nothing", ...SKILL_NAMES, SHIELDING: "Shielding" };
const AMMO = { ARROW: "Arrows", BOLT: "Bolts" };
const RUNES = { SINGLE: "One target", SPOT: "Around a tile you pick", AROUND: "All around you" };

const blank: ItemEntry = { key: "", name: "New Item", sprite: "short_sword", kind: "EQUIPMENT", slot: "MAIN_HAND", weapon_skill: "SWORD", attack: 15, value: 10 };

/** What a new item of some kind or slot starts with. Fields that make no sense for it are dropped. */
function reshape({ key, name, description, sprite, level_required, vocations, value }: ItemEntry, kind: ItemEntry["kind"], slot = "MAIN_HAND"): ItemEntry {
  const common = { key, name, description, sprite, kind, level_required, vocations, value };
  if (kind === "GOODS") return { ...common, max_stack: 100 };
  if (kind === "POTION") return { ...common, max_stack: 100, use: { effect: "HEAL", power: 50, cooldown_ms: 1000 } };
  if (kind === "RUNE") {
    return { ...common, max_stack: 100, use: { effect: "DAMAGE", target: "SINGLE", element: "FIRE", power: 30, range_tiles: 6, cooldown_ms: 2000 } };
  }
  if (slot === "MAIN_HAND") return { ...common, slot, weapon_skill: "SWORD", attack: 15 };
  if (slot === "AMMO") return { ...common, slot, ammo: "ARROW", attack: 4, max_stack: 1000 };
  return { ...common, slot, ...(slot === "BACKPACK" ? { room: 20 } : { armor: 1 }) };
}

/** Missing fields and fields with their default value are the same thing. */
const tidy = (item: ItemEntry): ItemEntry =>
  Object.fromEntries(Object.entries(item).filter(([, value]) => value !== undefined && value !== null && value !== "" && value !== false)) as unknown as ItemEntry;

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function ItemEditor({ studio, onStudio, onDirty, leave }: Props) {
  const [saved, setSaved] = useState<Versioned<ItemEntry>>(studio.items[0] ?? { value: blank, version: null });
  const [draft, setDraft] = useState(saved.value);
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const fresh = saved.version === null;
  const dirty = fresh || !same(tidy(draft), tidy(saved.value));
  useEffect(() => onDirty(dirty), [dirty, onDirty]);

  function open(entry: Versioned<ItemEntry>) {
    setSaved(entry);
    setDraft(entry.value);
    setMessage(null);
  }

  function freeKey(name: string): string {
    const base = slug(name) || "item";
    const taken = new Set(["gold", "bag", ...studio.items.map(({ value }) => value.key)]);
    let key = base;
    for (let n = 2; taken.has(key); n++) key = `${base.slice(0, 46)}_${n}`;
    return key;
  }

  async function save() {
    setSaving(true);
    try {
      const result = await saveItem({ value: tidy(fresh ? { ...draft, key: freeKey(draft.name) } : draft), version: saved.version });
      onStudio({
        ...studio,
        items: fresh ? [...studio.items, result] : studio.items.map((i) => (i.value.key === result.value.key ? result : i)),
      });
      open(result);
      setMessage({
        good: true,
        text: fresh ? `${result.value.name} is saved. Give it to a monster or a shop to bring it into the game.` : `${result.value.name} is saved and live.`,
      });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function remove() {
    if (!confirm(`Delete ${saved.value.name}? Players who own one keep it.`)) return;
    try {
      await deleteItem(saved.value.key);
      const items = studio.items.filter(({ value }) => value.key !== saved.value.key);
      onStudio({ ...studio, items });
      open(items[0] ?? { value: blank, version: null });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  const found = studio.items.filter(({ value }) => value.name.toLowerCase().includes(search.trim().toLowerCase()));
  return (
    <div className="split">
      <nav className="side" aria-label="Items">
        <button onClick={() => leave() && open({ value: blank, version: null })}>New item</button>
        <input type="search" placeholder="Search" aria-label="Search items" value={search} onChange={(e) => setSearch(e.target.value)} />
        {Object.entries(KINDS).map(([kind, label]) => {
          const list = found.filter(({ value }) => value.kind === kind);
          return (
            list.length > 0 && (
              <section key={kind}>
                <h3>{label}</h3>
                <ul>
                  {list.map((entry) => (
                    <li key={entry.value.key}>
                      <button
                        aria-current={entry.value.key === saved.value.key}
                        onClick={() => entry.value.key !== saved.value.key && leave() && open(entry)}
                      >
                        <ItemIcon sprite={entry.value.sprite} />
                        <span>
                          {entry.value.name}
                          {(entry.value.level_required ?? 1) > 1 && <small>Level {entry.value.level_required}</small>}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )
          );
        })}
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
                <button onClick={() => leave() && open({ value: { ...draft, key: "", name: `${draft.name} Copy`.slice(0, 50) }, version: null })}>
                  Duplicate
                </button>
                <button onClick={remove}>Delete</button>
              </>
            )}
            <button className="primary" disabled={!dirty || saving} onClick={save}>
              Save item
            </button>
          </div>
        </div>
        {message && (
          <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
            {message.text}
          </p>
        )}
        <ItemForm key={saved.value.key + saved.version} item={draft} studio={studio} fresh={fresh} onChange={setDraft} />
      </main>
    </div>
  );
}

interface FormProps {
  item: ItemEntry;
  studio: Studio;
  fresh: boolean;
  onChange: (item: ItemEntry) => void;
}

function ItemForm({ item, studio, fresh, onChange }: FormProps) {
  const set = (part: Partial<ItemEntry>) => onChange({ ...item, ...part });
  const setUse = (part: Partial<ItemUse>) => set({ use: { ...item.use!, ...part } });
  const { kind, slot, use } = item;
  const weapon = slot === "MAIN_HAND";
  const className = (key: string) => studio.classes.find(({ value }) => value.key === key)?.value.name ?? key;
  /** Keeps only what is not zero. */
  const put = (field: "bonuses" | "resist", key: string, value: number) => {
    const { [key]: _old, ...others } = (item[field] ?? {}) as Record<string, number>;
    set({ [field]: value ? { ...others, [key]: value } : others });
  };
  return (
    <>
      <Section title="Picture">
        <SpritePicker chosen={item.sprite} onChoose={(sprite) => set({ sprite })} />
        <p className="muted">{facts(item, className).join(" · ") || "Does nothing yet."}</p>
      </Section>
      <Section title="Basics">
        <div className="grid">
          <label className="wide">
            Name
            <input value={item.name} maxLength={50} onChange={(e) => set({ name: e.target.value })} />
          </label>
          <label className="wide">
            Description
            <input value={item.description ?? ""} maxLength={200} onChange={(e) => set({ description: e.target.value })} />
          </label>
          {fresh && <Choice label="Kind" value={kind} options={KINDS} onChange={(next) => onChange(reshape(item, next))} />}
          {fresh && kind === "EQUIPMENT" && (
            <Choice label="Worn on" value={slot!} options={SLOT_NAMES} onChange={(next) => onChange(reshape(item, kind, next))} />
          )}
          <NumberField label="Merchants pay" value={item.value ?? 0} max={1e9} hint="0 means they do not want it" onChange={(value) => set({ value })} />
          <NumberField label="Level needed" value={item.level_required ?? 1} min={1} max={10000} onChange={(level_required) => set({ level_required })} />
          {(kind !== "EQUIPMENT" || slot === "AMMO") && (
            <NumberField label="Most in one stack" value={item.max_stack ?? 1} min={1} max={item.exercise ? 100000 : 1000} hint={item.exercise ? "How many charges it has when it is new" : undefined} onChange={(max_stack) => set({ max_stack })} />
          )}
        </div>
        {!fresh && <p className="muted">An item keeps its kind and its place on the body, because players may own it already.</p>}
        <div className="row" role="group" aria-label="Classes that can use it">
          {studio.classes.map(({ value }) => {
            const chosen = item.vocations ?? [];
            return (
              <label className="check" key={value.key}>
                <input
                  type="checkbox"
                  checked={chosen.includes(value.key)}
                  onChange={(e) => set({ vocations: e.target.checked ? [...chosen, value.key] : chosen.filter((key) => key !== value.key) })}
                />
                {value.name}
              </label>
            );
          })}
          <small>{item.vocations?.length ? "Only these classes can use it." : "Everybody can use it."}</small>
        </div>
      </Section>
      {kind === "EQUIPMENT" && (
        <>
          <Section title={weapon ? "Weapon" : slot === "AMMO" ? "Ammunition" : "Protection"}>
            <div className="grid">
              {weapon && <Choice label="Skill" value={item.weapon_skill!} options={WEAPONS} onChange={(weapon_skill) => set({ weapon_skill, ammo: "" })} />}
              {(weapon || slot === "AMMO") && (
                <>
                  <NumberField label={slot === "AMMO" ? "Adds to attack" : "Attack"} value={item.attack ?? 0} max={10000} onChange={(attack) => set({ attack })} />
                  <Choice label="Element" value={item.element ?? "PHYSICAL"} options={ELEMENTS} onChange={(element) => set({ element })} />
                </>
              )}
              {weapon && <NumberField label="Range (tiles)" value={item.attack_range ?? 1} min={1} max={9} onChange={(attack_range) => set({ attack_range })} />}
              {weapon && item.weapon_skill === "DISTANCE" && (
                <Choice label="Shoots" value={item.ammo ?? ""} options={{ "": "Nothing, it is thrown", ...AMMO }} onChange={(ammo) => set({ ammo })} />
              )}
              {slot === "AMMO" && <Choice label="Kind" value={item.ammo!} options={AMMO} onChange={(ammo) => set({ ammo })} />}
              {slot !== "AMMO" && <NumberField label="Armor" value={item.armor ?? 0} max={10000} onChange={(armor) => set({ armor })} />}
              {slot === "BACKPACK" && <NumberField label="Slots" value={item.room ?? 0} min={1} max={20} onChange={(room) => set({ room })} />}
            </div>
            {weapon && (
              <label className="check">
                <input type="checkbox" checked={!!item.two_handed} onChange={(e) => set({ two_handed: e.target.checked })} />
                Needs both hands
              </label>
            )}
          </Section>
          {WEARABLE.includes(slot!) && (
            <Section title="Refining, gems and evolution">
              <div className="grid">
                <NumberField label="Can be refined to +" value={item.most_plus ?? 0} max={MOST_PLUS} onChange={(most_plus) => set({ most_plus })} />
                <NumberField label="Sockets for gems" value={item.sockets ?? 0} max={4} onChange={(sockets) => set({ sockets })} />
                <Choice
                  label="Can evolve to"
                  value={String(item.most_stage ?? 0)}
                  options={{ 0: "It cannot evolve", ...Object.fromEntries([...STAGES.entries()].slice(1)) }}
                  onChange={(value) => set({ most_stage: Number(value) })}
                />
              </div>
            </Section>
          )}
          {IMPROVABLE.includes(slot!) && (
            <Section title="Tiers and enchantments">
              <div className="grid">
                <Choice label="Tiers" value={String(item.tier_class ?? 0)} options={Object.fromEntries(CLASSES.entries())} onChange={(value) => set({ tier_class: Number(value) })} />
                <NumberField label="Enchantments it can hold" value={item.enchant_slots ?? 0} max={3} onChange={(enchant_slots) => set({ enchant_slots })} />
              </div>
              {!!item.tier_class && <p className="muted">Can reach tier {Math.min(studio.forge.value.most[item.tier_class - 1], studio.forge.value.tiers.length)}. What tiers cost and do is on the Tiers tab.</p>}
            </Section>
          )}
          <Section title="Attributes it adds">
            <div className="grid">
              {Object.entries(ATTRIBUTES).map(([key, label]) => (
                <NumberField key={key} label={label} value={item.bonuses?.[key] ?? 0} min={-3000} max={3000} onChange={(value) => put("bonuses", key, value)} />
              ))}
              <NumberField label="Life leech, percent" value={item.bonuses?.LIFE_LEECH ?? 0} max={30} onChange={(value) => put("bonuses", "LIFE_LEECH", value)} />
              <NumberField label="Mana leech, percent" value={item.bonuses?.MANA_LEECH ?? 0} max={20} onChange={(value) => put("bonuses", "MANA_LEECH", value)} />
            </div>
          </Section>
          <Section title="Damage it keeps away, in percent">
            <div className="grid">
              {(Object.keys(ELEMENTS) as (keyof typeof ELEMENTS)[]).map((key) => (
                <NumberField key={key} label={ELEMENTS[key]} value={item.resist?.[key] ?? 0} min={-100} max={75} onChange={(value) => put("resist", key, value)} />
              ))}
            </div>
          </Section>
        </>
      )}
      {kind === "GOODS" && !item.gem && (
        <Section title="As an exercise weapon">
          <Choice label="Trains" value={item.exercise || "NONE"} options={EXERCISES} onChange={(skill) => set(skill === "NONE" ? { exercise: "", max_stack: Math.min(item.max_stack ?? 1, 1000) } : { exercise: skill })} />
          <p className="muted">It is used on an exercise dummy, one charge every two seconds. Charges are how many there are in a stack.</p>
        </Section>
      )}
      {kind === "GOODS" && !item.exercise && (
        <Section title="As a gem">
          <label className="check">
            <input
              type="checkbox"
              checked={!!item.gem}
              onChange={(e) =>
                set({
                  gem: e.target.checked
                    ? { family: item.key || slug(item.name), grade: 1, weapon: { effect: "DAMAGE", target: "FIRE", value: 3 }, armor: { effect: "RESIST", target: "FIRE", value: 3 } }
                    : null,
                })
              }
            />
            Can be set into sockets
          </label>
          {item.gem && (
            <>
              <div className="grid">
                <label>
                  Family
                  <input value={item.gem.family} maxLength={30} onChange={(e) => set({ gem: { ...item.gem!, family: e.target.value } })} />
                </label>
                <NumberField label="Grade" value={item.gem.grade} min={1} max={6} hint="Several of one grade are combined into one of the next, within the family" onChange={(grade) => set({ gem: { ...item.gem!, grade } })} />
              </div>
              {(["weapon", "armor"] as const).map((where) => (
                <div className="row" key={where} role="group" aria-label={where === "weapon" ? "In a weapon" : "In anything else"}>
                  <strong>{where === "weapon" ? "In a weapon" : "In anything else"}</strong>
                  <EffectFields bonus={item.gem![where]} onChange={(bonus) => set({ gem: { ...item.gem!, [where]: bonus } })} />
                </div>
              ))}
            </>
          )}
        </Section>
      )}
      {use && (
        <Section title="When it is used">
          <div className="grid">
            {kind === "POTION" ? (
              <Choice label="Restores" value={use.effect} options={{ HEAL: "Health", MANA: "Mana" }} onChange={(effect) => setUse({ effect })} />
            ) : (
              <>
                <Choice label="Hits" value={use.target!} options={RUNES} onChange={(target) => setUse({ target, size: target === "SINGLE" ? 0 : use.size || 1 })} />
                <Choice label="Element" value={use.element ?? "PHYSICAL"} options={ELEMENTS} onChange={(element) => setUse({ element })} />
                {use.target !== "AROUND" && <NumberField label="Range (tiles)" value={use.range_tiles ?? 0} max={9} onChange={(range_tiles) => setUse({ range_tiles })} />}
                {use.target !== "SINGLE" && <NumberField label="Radius (tiles)" value={use.size ?? 0} max={8} onChange={(size) => setUse({ size })} />}
                <NumberField label="Magic level needed" value={use.magic_required ?? 0} max={1000} onChange={(magic_required) => setUse({ magic_required })} />
              </>
            )}
            <NumberField label={kind === "POTION" ? "How much" : "Power"} value={use.power} min={1} max={1e6} hint={kind === "RUNE" ? "Grows with level, magic level and Intelligence, like a spell" : undefined} onChange={(power) => setUse({ power })} />
            <NumberField label="Wait before the next (s)" value={use.cooldown_ms ?? 1000} min={200} max={600000} per={1000} onChange={(cooldown_ms) => setUse({ cooldown_ms })} />
          </div>
        </Section>
      )}
    </>
  );
}

export function SpritePicker({ chosen, onChoose }: { chosen: string; onChoose: (sprite: string) => void }) {
  const art = useArt();
  const sprites = Object.entries(art?.tileset.items ?? {});
  const groups = [...new Set(sprites.map(([, { group }]) => group))];
  const [group, setGroup] = useState<string | null>(null);
  if (!art) return <p>Loading the pictures…</p>;
  const shown = group ?? art.tileset.items[chosen]?.group ?? groups[0];
  return (
    <div className="look-editor">
      <span className="stage-view">
        <ItemIcon sprite={chosen} zoom={3} />
      </span>
      <div className="look-options">
        <Choice label="Group" value={shown} options={Object.fromEntries(groups.map((g) => [g, g]))} onChange={setGroup} />
        <div className="choices" role="group" aria-label="Picture">
          {sprites
            .filter(([, info]) => info.group === shown)
            .map(([sprite, { label }]) => (
              <button key={sprite} type="button" title={label} aria-label={label} aria-pressed={sprite === chosen} onClick={() => onChoose(sprite)}>
                <ItemIcon sprite={sprite} />
              </button>
            ))}
        </div>
      </div>
    </div>
  );
}
