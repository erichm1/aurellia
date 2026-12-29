import { useEffect, useState } from "react";
import { type ApiError, deleteQuest, type Goal, type QuestEntry, saveQuest, type Studio, type Versioned } from "../net/api";
import { Choice, NumberField, Section, same, slug, TextField } from "./fields";
import { ItemList } from "./ItemList";

const REPEATS = { NEVER: "Only once", DAILY: "Every day", WEEKLY: "Every week", ALWAYS: "Any time" };
const GOALS = { KILL: "Kill monsters", DELIVER: "Bring something", EXPLORE: "Find a place", TALK: "Talk to somebody" };
const MOST_STAGES = 12;
const MOST_GOALS = 8;

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function QuestEditor({ studio, onStudio, onDirty, leave }: Props) {
  const people: Record<string, string> = Object.assign({}, ...studio.maps.map((map) => map.people));
  const places = Object.fromEntries(studio.maps.flatMap((map) => map.places.map((key) => [key, `${key.replaceAll("_", " ")} (${map.name})`])));
  const monsters = Object.fromEntries([...studio.monsters].sort((a, b) => a.value.level - b.value.level).map(({ value }) => [value.key, `${value.name} (${value.level})`]));
  const items = Object.fromEntries([...studio.items].sort((a, b) => a.value.name.localeCompare(b.value.name)).map(({ value }) => [value.key, value.name]));
  const first = (choices: Record<string, string>) => Object.keys(choices)[0] ?? "";
  const kill = (): Goal => ({ kind: "KILL", target: first(monsters), amount: 5 });
  const blank = (): Versioned<QuestEntry> => ({
    value: { key: "", name: "New Quest", level: 1, giver: first(people), offer: "", done: "", stages: [{ journal: "", objectives: [kill()] }], xp: 100, gold: 100 },
    version: null,
  });

  const [saved, setSaved] = useState<Versioned<QuestEntry>>(studio.quests[0] ?? blank);
  const [draft, setDraft] = useState(saved.value);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const fresh = saved.version === null;
  const dirty = fresh || !same(draft, saved.value);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  const set = (part: Partial<QuestEntry>) => setDraft((old) => ({ ...old, ...part }));

  function open(entry: Versioned<QuestEntry>) {
    setSaved(entry);
    setDraft(entry.value);
    setMessage(null);
  }

  function freeKey(name: string): string {
    const base = slug(name) || "quest";
    const taken = new Set(studio.quests.map(({ value }) => value.key));
    let key = base;
    for (let n = 2; taken.has(key); n++) key = `${base.slice(0, 46)}_${n}`;
    return key;
  }

  async function save() {
    setSaving(true);
    try {
      const result = await saveQuest({ value: fresh ? { ...draft, key: freeKey(draft.name) } : draft, version: saved.version });
      onStudio({ ...studio, quests: fresh ? [...studio.quests, result] : studio.quests.map((q) => (q.value.key === result.value.key ? result : q)) });
      open(result);
      setMessage({ good: true, text: `${result.value.name} is saved and live.` });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function remove() {
    if (!confirm(`Delete ${saved.value.name}? Players who are doing it lose it from their log.`)) return;
    try {
      await deleteQuest(saved.value.key);
      const quests = studio.quests.filter(({ value }) => value.key !== saved.value.key);
      onStudio({ ...studio, quests });
      open(quests[0] ?? blank());
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  const setStage = (index: number, part: Partial<QuestEntry["stages"][number]>) =>
    set({ stages: draft.stages.map((stage, i) => (i === index ? { ...stage, ...part } : stage)) });
  const setGoal = (index: number, number: number, goal: Goal) =>
    setStage(index, { objectives: draft.stages[index].objectives.map((old, i) => (i === number ? goal : old)) });
  /** What a goal needs when its kind changes. */
  const reshape = (kind: Goal["kind"]): Goal => {
    if (kind === "KILL") return kill();
    if (kind === "DELIVER") return { kind, target: first(items), npc: draft.giver, amount: 1 };
    if (kind === "EXPLORE") return { kind, target: first(places) };
    return { kind, npc: first(people), say: "Hello." };
  };

  return (
    <div className="split">
      <nav className="side" aria-label="Quests">
        <button onClick={() => leave() && open(blank())}>New quest</button>
        {Object.entries(REPEATS).map(([repeat, label]) => {
          const list = studio.quests.filter(({ value }) => (value.repeat ?? "NEVER") === repeat);
          return (
            list.length > 0 && (
              <section key={repeat}>
                <h3>{label}</h3>
                <ul>
                  {list.map((entry) => (
                    <li key={entry.value.key}>
                      <button aria-current={entry.value.key === saved.value.key} onClick={() => entry.value.key !== saved.value.key && leave() && open(entry)}>
                        <span>
                          {entry.value.name}
                          <small>
                            Level {entry.value.level ?? 1}, {people[entry.value.giver] ?? entry.value.giver}
                          </small>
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
      <main className="form" key={saved.value.key}>
        <div className="bar-top">
          <div>
            <h2>{draft.name || "No name"}</h2>
            {fresh && <small>Not saved yet</small>}
          </div>
          <div className="actions">
            {!fresh && <button onClick={remove}>Delete</button>}
            <button className="primary" disabled={!dirty || saving} onClick={save}>
              Save quest
            </button>
          </div>
        </div>
        {message && (
          <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
            {message.text}
          </p>
        )}
        <Section title="Basics">
          <div className="grid">
            <label className="wide">
              Name
              <input value={draft.name} maxLength={60} onChange={(e) => set({ name: e.target.value })} />
            </label>
            <NumberField label="From level" value={draft.level ?? 1} min={1} max={1000} onChange={(level) => set({ level })} />
            <Choice label="Can be done" value={draft.repeat ?? "NEVER"} options={REPEATS} onChange={(repeat) => set({ repeat })} />
            <Choice label="Given by" value={draft.giver} options={people} onChange={(giver) => set({ giver })} />
            <Choice label="Reward from" value={draft.receiver ?? ""} options={{ "": "The same person", ...people }} onChange={(receiver) => set({ receiver })} />
            <Choice
              label="Only after"
              value={draft.requires ?? ""}
              options={{ "": "Nothing", ...Object.fromEntries(studio.quests.filter(({ value }) => value.key !== draft.key).map(({ value }) => [value.key, value.name])) }}
              onChange={(requires) => set({ requires })}
            />
          </div>
          <TextField label="What they ask for" value={draft.offer} max={600} onChange={(offer) => set({ offer })} />
          <TextField label="What they say when it is done" value={draft.done} max={600} onChange={(done) => set({ done })} />
        </Section>
        <Section
          title="Steps"
          action={
            draft.stages.length < MOST_STAGES && (
              <button onClick={() => set({ stages: [...draft.stages, { journal: "", objectives: [kill()] }] })}>Add a step</button>
            )
          }
        >
          <p className="muted">The next step begins once every goal of the one before is met.</p>
          {draft.stages.map((stage, index) => (
            <div key={index} className="entry" role="group" aria-label={`Step ${index + 1}`}>
              <header>
                <strong>Step {index + 1}</strong>
                {index > 0 && (
                  <button
                    className="quiet"
                    onClick={() => {
                      const stages = [...draft.stages];
                      [stages[index - 1], stages[index]] = [stages[index], stages[index - 1]];
                      set({ stages });
                    }}
                  >
                    Move up
                  </button>
                )}
                {draft.stages.length > 1 && (
                  <button className="quiet" onClick={() => set({ stages: draft.stages.filter((_, i) => i !== index) })}>
                    Remove
                  </button>
                )}
              </header>
              <TextField label="In the quest log" value={stage.journal} max={500} onChange={(journal) => setStage(index, { journal })} />
              {stage.objectives.map((goal, number) => (
                <div key={number} className="goal" role="group" aria-label={`Goal ${number + 1}`}>
                  <div className="grid">
                    <Choice label="Goal" value={goal.kind} options={GOALS} onChange={(kind) => setGoal(index, number, reshape(kind))} />
                    {goal.kind !== "TALK" && (
                      <Choice
                        label={goal.kind === "KILL" ? "Monster" : goal.kind === "DELIVER" ? "Item" : "Place"}
                        value={goal.target ?? ""}
                        options={goal.kind === "KILL" ? monsters : goal.kind === "DELIVER" ? items : places}
                        onChange={(target) => setGoal(index, number, { ...goal, target })}
                      />
                    )}
                    {(goal.kind === "DELIVER" || goal.kind === "TALK") && (
                      <Choice label="Who" value={goal.npc ?? ""} options={people} onChange={(npc) => setGoal(index, number, { ...goal, npc })} />
                    )}
                    {(goal.kind === "KILL" || goal.kind === "DELIVER") && (
                      <NumberField label="How many" value={goal.amount ?? 1} min={1} max={10000} onChange={(amount) => setGoal(index, number, { ...goal, amount })} />
                    )}
                    <label className="wide">
                      Shown as
                      <input
                        value={goal.text ?? ""}
                        maxLength={100}
                        placeholder="Chosen for you"
                        onChange={(e) => setGoal(index, number, { ...goal, text: e.target.value })}
                      />
                    </label>
                  </div>
                  {goal.kind === "TALK" && (
                    <TextField label="What they say" value={goal.say ?? ""} max={500} onChange={(say) => setGoal(index, number, { ...goal, say })} />
                  )}
                  {stage.objectives.length > 1 && (
                    <button className="quiet" onClick={() => setStage(index, { objectives: stage.objectives.filter((_, i) => i !== number) })}>
                      Remove this goal
                    </button>
                  )}
                </div>
              ))}
              {stage.objectives.length < MOST_GOALS && (
                <button onClick={() => setStage(index, { objectives: [...stage.objectives, kill()] })}>Add a goal</button>
              )}
            </div>
          ))}
          {!Object.keys(places).length && <p className="muted">To send players somewhere, draw a zone of the kind “place” on a map first.</p>}
        </Section>
        <Section title="Reward">
          <div className="grid">
            <NumberField label="Experience" value={draft.xp ?? 0} max={1e9} hint="Multiplied by the experience rate for the player's level." onChange={(xp) => set({ xp })} />
            <NumberField label="Gold" value={draft.gold ?? 0} max={1e9} onChange={(gold) => set({ gold })} />
          </div>
          <p className="muted">Experience is multiplied by the server's rate, like that of monsters.</p>
          <ItemList
            studio={studio}
            rows={draft.items ?? []}
            onChange={(next) => set({ items: next })}
            create={(item) => ({ item: item.key, quantity: 1 })}
            max={8}
            empty="No items."
            once
          >
            {(row, _, change) => <NumberField label="How many" value={row.quantity} min={1} max={1000} onChange={(quantity) => change({ quantity })} />}
          </ItemList>
        </Section>
      </main>
    </div>
  );
}
