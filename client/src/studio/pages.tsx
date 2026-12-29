// What editors have in common: loading, saving, undoing, and lists of entries on the left.
import { type ReactNode, useEffect, useState } from "react";
import { type ApiError, type Goods, type RulesKey, saveRules, type Studio, type Versioned } from "../net/api";
import { NumberField, same, slug } from "./fields";
import { ItemList } from "./ItemList";

export interface EditorProps {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

type Message = { good: boolean; text: string } | null;

function Notice({ message }: { message: Message }) {
  return (
    message && (
      <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
        {message.text}
      </p>
    )
  );
}

interface RulesProps<K extends RulesKey> extends EditorProps {
  file: K;
  title: string;
  children: (draft: Studio[K]["value"], set: (part: Partial<Studio[K]["value"]>) => void) => ReactNode;
}

/** An editor for rules of which there is only one set. */
export function RulesPage<K extends RulesKey>({ studio, onStudio, onDirty, file, title, children }: RulesProps<K>) {
  const saved = studio[file];
  const [draft, setDraft] = useState<Studio[K]["value"]>(saved.value);
  const [message, setMessage] = useState<Message>(null);
  const [saving, setSaving] = useState(false);
  const dirty = !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);

  async function save() {
    setSaving(true);
    try {
      const result = await saveRules(file, { value: draft, version: saved.version } as Studio[K]);
      onStudio({ ...studio, [file]: result });
      setDraft(result.value);
      setMessage({ good: true, text: "Saved and live." });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  return (
    <main className="form alone">
      <div className="bar-top">
        <h2>{title}</h2>
        <div className="actions">
          <button disabled={!dirty} onClick={() => setDraft(saved.value)}>
            Undo changes
          </button>
          <button className="primary" disabled={!dirty || saving} onClick={save}>
            Save
          </button>
        </div>
      </div>
      <Notice message={message} />
      {children(draft, (part) => setDraft({ ...draft, ...part }))}
    </main>
  );
}

interface EntryProps<T extends { key: string }> extends EditorProps {
  file: "recipes" | "pets";
  /** What one of them is called. */
  word: string;
  blank: T;
  name: (entry: T) => string;
  icon: (entry: T) => ReactNode;
  note: (entry: T) => string;
  save: (entry: Versioned<T>) => Promise<Versioned<T>>;
  remove: (key: string) => Promise<void>;
  warning: string;
  children: (draft: T, set: (part: Partial<T>) => void) => ReactNode;
}

/** An editor for a list of things with a key each. */
export function EntryPage<T extends { key: string }>({ studio, onStudio, onDirty, leave, file, word, blank, name, icon, note, save, remove, warning, children }: EntryProps<T>) {
  const entries = studio[file] as unknown as Versioned<T>[];
  const [saved, setSaved] = useState<Versioned<T>>(entries[0] ?? { value: blank, version: null });
  const [draft, setDraft] = useState(saved.value);
  const [message, setMessage] = useState<Message>(null);
  const [saving, setSaving] = useState(false);
  const fresh = saved.version === null;
  const dirty = fresh || !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);

  function open(entry: Versioned<T>) {
    setSaved(entry);
    setDraft(entry.value);
    setMessage(null);
  }

  async function send() {
    setSaving(true);
    try {
      const taken = new Set(entries.map(({ value }) => value.key));
      const base = (slug(name(draft)) || word).slice(0, 46);
      let key = fresh ? base : draft.key;
      if (fresh) for (let n = 2; taken.has(key); n++) key = `${base}_${n}`;
      const result = await save({ value: { ...draft, key }, version: saved.version });
      onStudio({ ...studio, [file]: fresh ? [...entries, result] : entries.map((entry) => (entry.value.key === key ? result : entry)) });
      open(result);
      setMessage({ good: true, text: `${name(result.value)} is saved and live.` });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function drop() {
    if (!confirm(`Delete ${name(saved.value)}? ${warning}`)) return;
    try {
      await remove(saved.value.key);
      const left = entries.filter(({ value }) => value.key !== saved.value.key);
      onStudio({ ...studio, [file]: left });
      open(left[0] ?? { value: blank, version: null });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  return (
    <div className="split">
      <nav className="side" aria-label={`All: ${word}`}>
        <button onClick={() => leave() && open({ value: blank, version: null })}>New {word}</button>
        <ul>
          {entries.map((entry) => (
            <li key={entry.value.key}>
              <button aria-current={entry.value.key === saved.value.key} onClick={() => entry.value.key !== saved.value.key && leave() && open(entry)}>
                {icon(entry.value)}
                <span>
                  {name(entry.value)}
                  <small>{note(entry.value)}</small>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main className="form">
        <div className="bar-top">
          <div>
            <h2>{name(draft) || "No name"}</h2>
            {fresh && <small>Not saved yet</small>}
          </div>
          <div className="actions">
            {!fresh && <button onClick={drop}>Delete</button>}
            <button className="primary" disabled={!dirty || saving} onClick={send}>
              Save {word}
            </button>
          </div>
        </div>
        <Notice message={message} />
        {children(draft, (part) => setDraft({ ...draft, ...part }))}
      </main>
    </div>
  );
}

/** What something costs besides gold. */
export function Materials({ studio, items, onChange }: { studio: Studio; items: Goods[]; onChange: (items: Goods[]) => void }) {
  return (
    <ItemList studio={studio} rows={items} onChange={onChange} create={(item) => ({ item: item.key, quantity: 1 })} max={10} empty="Needs no materials." once>
      {(row, _, change) => <NumberField label="How many" value={row.quantity} min={1} max={1000} onChange={(quantity) => change({ quantity })} />}
    </ItemList>
  );
}

/** One item out of all that fit. */
export function ItemChoice({ studio, label, value, onChange, fits = () => true }: { studio: Studio; label: string; value: string; onChange: (key: string) => void; fits?: (item: Studio["items"][number]["value"]) => boolean }) {
  const items = studio.items.map((entry) => entry.value).filter((item) => item.key === value || fits(item));
  items.sort((a, b) => a.name.localeCompare(b.name));
  return (
    <label>
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {!items.some((item) => item.key === value) && <option value={value}>Choose…</option>}
        {items.map((item) => (
          <option key={item.key} value={item.key}>
            {item.name}
          </option>
        ))}
      </select>
    </label>
  );
}
