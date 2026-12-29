import { useEffect, useState } from "react";
import { type ApiError, deleteProduct, type Product, saveProduct, type Studio, type Versioned } from "../net/api";
import { ItemIcon } from "../ui/items";
import { BOOSTS } from "../ui/words";
import { Choice, NumberField, Section, same, slug, TextField } from "./fields";
import { SpritePicker } from "./ItemEditor";
import { ItemList } from "./ItemList";

const MONTH = 43_200; // minutes: the longest boost the server allows

const blank: Product = { key: "", name: "New Product", sprite: "coins", category: "Supplies", description: "What it is.", price: 50, items: [{ item: "health_potion", quantity: 10 }] };

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function StoreEditor({ studio, onStudio, onDirty, leave }: Props) {
  const [saved, setSaved] = useState<Versioned<Product>>(studio.store[0] ?? { value: blank, version: null });
  const [draft, setDraft] = useState(saved.value);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const fresh = saved.version === null;
  const dirty = fresh || !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const set = (part: Partial<Product>) => setDraft({ ...draft, ...part });

  function open(entry: Versioned<Product>) {
    setSaved(entry);
    setDraft(entry.value);
    setMessage(null);
  }

  async function save() {
    setSaving(true);
    try {
      const taken = new Set(studio.store.map(({ value }) => value.key));
      let key = draft.key || slug(draft.name) || "product";
      if (fresh) for (let n = 2, base = key.slice(0, 46); taken.has(key); n++) key = `${base}_${n}`;
      const result = await saveProduct({ value: { ...draft, key }, version: saved.version });
      onStudio({ ...studio, store: fresh ? [...studio.store, result] : studio.store.map((e) => (e.value.key === key ? result : e)) });
      open(result);
      setMessage({ good: true, text: `${result.value.name} is saved and live.` });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function remove() {
    if (!confirm(`Delete ${saved.value.name}? Nobody can buy it any more. What was bought stays.`)) return;
    try {
      await deleteProduct(saved.value.key);
      const store = studio.store.filter(({ value }) => value.key !== saved.value.key);
      onStudio({ ...studio, store });
      open(store[0] ?? { value: blank, version: null });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  const { boost } = draft;
  return (
    <div className="split">
      <nav className="side" aria-label="Products">
        <button onClick={() => leave() && open({ value: blank, version: null })}>New product</button>
        <ul>
          {studio.store.map((entry) => (
            <li key={entry.value.key}>
              <button aria-current={entry.value.key === saved.value.key} onClick={() => entry.value.key !== saved.value.key && leave() && open(entry)}>
                <ItemIcon sprite={entry.value.sprite} />
                <span>
                  {entry.value.name}
                  <small>
                    {entry.value.price} crowns, {entry.value.category}
                  </small>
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
                <button onClick={() => leave() && open({ value: { ...draft, key: "", name: `${draft.name} Copy`.slice(0, 50) }, version: null })}>Duplicate</button>
                <button onClick={remove}>Delete</button>
              </>
            )}
            <button className="primary" disabled={!dirty || saving} onClick={save}>
              Save product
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
        <Section title="In the store">
          <div className="grid">
            <label className="wide">
              Name
              <input value={draft.name} maxLength={50} onChange={(event) => set({ name: event.target.value })} />
            </label>
            <label>
              Category
              <input value={draft.category} maxLength={30} list="categories" onChange={(event) => set({ category: event.target.value })} />
            </label>
            <datalist id="categories">
              {[...new Set(studio.store.map(({ value }) => value.category))].map((category) => (
                <option key={category} value={category} />
              ))}
            </datalist>
            <NumberField label="Price (crowns)" value={draft.price} min={1} max={1e6} onChange={(price) => set({ price })} />
          </div>
          <TextField label="Description" value={draft.description} max={200} onChange={(description) => set({ description })} />
        </Section>
        <Section title="Items">
          <ItemList studio={studio} rows={draft.items ?? []} onChange={(items) => set({ items })} create={(item) => ({ item: item.key, quantity: 1 })} max={10} empty="No items." once>
            {(row, _, change) => <NumberField label="How many" value={row.quantity} min={1} max={1000} onChange={(quantity) => change({ quantity })} />}
          </ItemList>
        </Section>
        <Section title="Boost">
          <label className="check">
            <input type="checkbox" checked={!!boost} onChange={(event) => set({ boost: event.target.checked ? { rate: "XP", percent: 25, minutes: 60 } : null })} />
            Improves something for a while
          </label>
          {boost && (
            <>
              <div className="grid">
                <Choice label="What" value={boost.rate} options={BOOSTS} onChange={(rate) => set({ boost: { ...boost, rate } })} />
                <NumberField label="How much more (%)" value={boost.percent} min={1} max={500} onChange={(percent) => set({ boost: { ...boost, percent } })} />
                <NumberField label="For how many minutes" value={boost.minutes} min={1} max={MONTH} onChange={(minutes) => set({ boost: { ...boost, minutes } })} />
              </div>
              <p className="muted">It is for the character who buys it, and also runs while they are away. Buying the same again makes it last longer, not stronger.</p>
            </>
          )}
        </Section>
      </main>
    </div>
  );
}
