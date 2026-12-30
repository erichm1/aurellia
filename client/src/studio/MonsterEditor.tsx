import { type ReactNode, useEffect, useState } from "react";
import {
  type Ability,
  type ApiError,
  type Draft,
  deleteMonster,
  type Estimate,
  estimateMonster,
  generateMonsters,
  type MonsterEntry,
  type Phase,
  saveMonster,
  type Studio,
  type Versioned,
} from "../net/api";
import { LookView } from "../ui/LookView";
import { Choice, ELEMENTS, NumberField, Section, same, slug } from "./fields";
import { ItemList } from "./ItemList";
import { LookEditor } from "./LookEditor";

const KINDS = { MELEE: "Melee hit", RANGED: "Ranged shot", AOE: "Area attack", HEAL: "Heal itself" };
const SHAPES = { CIRCLE: "Circle on the target", NOVA: "Circle around itself", CONE: "Cone in front", LINE: "Line to the target", RING: "Ring around itself", CROSS: "Cross through itself", EACH: "Circle on everybody near" };
const TARGETS = {
  HIGHEST_THREAT: "Whoever hurt it most",
  NEAREST: "The nearest player",
  LOWEST_HP: "Whoever has the least health",
  RANDOM: "Anyone, at random",
};

const blank = (boss: boolean): MonsterEntry => ({
  key: "",
  name: boss ? "New Boss" : "New Monster",
  look: boss ? { sprite: "dragon", scale: 150 } : { sprite: "larva" },
  level: boss ? 20 : 1,
  hp_max: boss ? 4000 : 30,
  xp_reward: boss ? 2000 : 8,
  step_ms: 400,
  ...(boss ? { is_boss: true, phases: [] } : {}),
  abilities: [
    { key: "hit", kind: "MELEE", element: "PHYSICAL", power_min: boss ? 30 : 2, power_max: boss ? 60 : 7, cooldown_ms: 2000 },
  ],
});

interface Props {
  studio: Studio;
  boss: boolean;
  onStudio: (studio: Studio) => void;
  /** Tells the studio whether leaving would lose something. */
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function MonsterEditor({ studio, boss, onStudio, onDirty, leave }: Props) {
  const list = studio.monsters.filter(({ value }) => !!value.is_boss === boss);
  const [saved, setSaved] = useState<Versioned<MonsterEntry>>(list[0] ?? { value: blank(boss), version: null });
  const [draft, setDraft] = useState(saved.value);
  const [generating, setGenerating] = useState(false);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const fresh = saved.version === null;
  const dirty = !generating && (fresh || !same(draft, saved.value));
  const what = boss ? "boss" : "monster";

  useEffect(() => onDirty(dirty), [dirty, onDirty]);

  function open(entry: Versioned<MonsterEntry>) {
    setSaved(entry);
    setDraft(entry.value);
    setGenerating(false);
    setMessage(null);
  }

  /** The key comes from the name once, when a monster is first saved. Maps refer to it afterwards. */
  function freeKey(name: string): string {
    const base = slug(name) || what;
    const taken = new Set(studio.monsters.map(({ value }) => value.key));
    let key = base;
    for (let n = 2; taken.has(key); n++) key = `${base.slice(0, 46)}_${n}`;
    return key;
  }

  async function save() {
    setSaving(true);
    try {
      const result = await saveMonster({ value: fresh ? { ...draft, key: freeKey(draft.name) } : draft, version: saved.version });
      const others = studio.monsters.filter(({ value }) => value.key !== result.value.key);
      onStudio({
        ...studio,
        monsters: fresh ? [...others, result] : studio.monsters.map((m) => (m.value.key === result.value.key ? result : m)),
      });
      setSaved(result);
      setDraft(result.value);
      setMessage({
        good: true,
        text: fresh ? `${result.value.name} is saved. Place it on the map to meet it in the game.` : `${result.value.name} is saved and live.`,
      });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function remove() {
    if (!confirm(`Delete ${saved.value.name}?`)) return;
    try {
      await deleteMonster(saved.value.key);
      const monsters = studio.monsters.filter(({ value }) => value.key !== saved.value.key);
      onStudio({ ...studio, monsters });
      open(monsters.find(({ value }) => !!value.is_boss === boss) ?? { value: blank(boss), version: null });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  return (
    <div className="split">
      <nav className="side" aria-label={boss ? "Bosses" : "Monsters"}>
        <div className="row">
          <button onClick={() => leave() && open({ value: blank(boss), version: null })}>New</button>
          <button className="primary" onClick={() => leave() && (open(saved), setGenerating(true))}>
            Generate
          </button>
        </div>
        <ul>
          {[...list]
            .sort((a, b) => a.value.level - b.value.level)
            .map((entry) => (
              <li key={entry.value.key}>
                <button
                  aria-current={!generating && entry.value.key === saved.value.key}
                  onClick={() => (entry.value.key !== saved.value.key || generating) && leave() && open(entry)}
                >
                  <LookView look={entry.value.look} />
                  <span>
                    {entry.value.name}
                    <small>Level {entry.value.level}</small>
                  </span>
                </button>
              </li>
            ))}
        </ul>
      </nav>
      {generating ? (
        <Generator studio={studio} boss={boss} onPick={(value) => open({ value: { ...value, key: "" }, version: null })} />
      ) : (
        <main className="form">
          <div className="bar-top">
            <div>
              <h2>{draft.name || "No name"}</h2>
              {fresh && <small>Not saved yet</small>}
            </div>
            <Strength monster={draft} />
            <div className="actions">
              {!fresh && (
                <>
                  <button
                    onClick={() => leave() && open({ value: { ...draft, key: "", name: `${draft.name} Copy`.slice(0, 50) }, version: null })}
                  >
                    Duplicate
                  </button>
                  <button onClick={remove}>Delete</button>
                </>
              )}
              <button className="primary" disabled={!dirty || saving} onClick={save}>
                Save {what}
              </button>
            </div>
          </div>
          {message && (
            <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
              {message.text}
            </p>
          )}
          <MonsterForm key={saved.value.key + saved.version} monster={draft} studio={studio} onChange={setDraft} />
        </main>
      )}
    </div>
  );
}

function time(seconds: number): string {
  return seconds < 120 ? `${seconds} s` : `${Math.round(seconds / 60)} min`;
}

const Fight = ({ estimate }: { estimate: Estimate }) => (
  <>
    dies in {time(estimate.kill_seconds)}, kills in {time(estimate.survive_seconds)}
  </>
);

/** How a lone fighter of the same level would do, kept up to date while you edit. */
function Strength({ monster }: { monster: MonsterEntry }) {
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      estimateMonster(monster).then(
        (result) => current && setEstimate(result),
        () => current && setEstimate(null),
      );
    }, 300);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [monster]);
  return (
    <small className="strength" title="Against one fighter of the same level who only uses basic attacks">
      {estimate ? (
        <>
          Against one level {monster.level} fighter: <Fight estimate={estimate} />
        </>
      ) : (
        "No estimate yet"
      )}
    </small>
  );
}

function MonsterForm({ monster, studio, onChange }: { monster: MonsterEntry; studio: Studio; onChange: (monster: MonsterEntry) => void }) {
  const set = (part: Partial<MonsterEntry>) => onChange({ ...monster, ...part });
  const phases = monster.phases ?? [];
  const setPhases = (next: Phase[]) =>
    set({
      phases: next,
      // Abilities cannot wait for a phase that is gone.
      abilities: monster.abilities.map((a) => ((a.from_phase ?? 0) > next.length ? { ...a, from_phase: next.length } : a)),
    });
  const setAbility = (index: number, ability: Ability) => set({ abilities: monster.abilities.map((a, i) => (i === index ? ability : a)) });
  const helpers: Record<string, string> = { "": "Nobody" };
  for (const { value } of studio.monsters) if (!value.is_boss && !value.is_dummy) helpers[value.key] = `${value.name} (${value.level})`;
  const ranks = Object.fromEntries([["0", "Everybody rewarded"], ...studio.raids.value.ranks.map(({ name }, i) => [`${i + 1}`, `${name}${i < studio.raids.value.ranks.length - 1 ? " and better" : ""}`])]);
  const phaseNames = Object.fromEntries([["0", "From the start"], ...phases.map((_, i) => [`${i + 1}`, `From phase ${i + 1}`])]);
  return (
    <>
      <Section title="Look">
        <LookEditor look={monster.look} onChange={(look) => set({ look })} />
      </Section>
      <Section title="Basics">
        <div className="grid">
          <label className="wide">
            Name
            <input value={monster.name} maxLength={50} onChange={(e) => set({ name: e.target.value })} />
          </label>
          <NumberField label="Level" value={monster.level} min={1} max={1000} onChange={(level) => set({ level })} />
          <NumberField label="Health" value={monster.hp_max} min={1} onChange={(hp_max) => set({ hp_max })} />
          <NumberField label="Experience" value={monster.xp_reward} onChange={(xp_reward) => set({ xp_reward })} />
          <NumberField label="Armor" value={monster.armor ?? 0} max={100000} onChange={(armor) => set({ armor })} />
          <NumberField label="Seconds per step" value={monster.step_ms} min={100} max={5000} per={1000} onChange={(step_ms) => set({ step_ms })} />
        </div>
        {!monster.is_boss && (
          <label className="check">
            <input
              type="checkbox"
              checked={!!monster.is_dummy}
              onChange={(e) => set(e.target.checked ? { is_dummy: true, xp_reward: 0, gold_min: 0, gold_max: 0, loot: [] } : { is_dummy: false, is_exercise: false })}
            />
            Training dummy: it stands still, cannot be destroyed, pays nothing, and hits back gently to teach shielding
          </label>
        )}
        {monster.is_dummy && (
          <label className="check">
            <input type="checkbox" checked={!!monster.is_exercise} onChange={(e) => set({ is_exercise: e.target.checked })} />
            Only for exercise weapons: it never hits back
          </label>
        )}
      </Section>
      <Section title="What it leaves behind">
        <p className="muted">
          {monster.is_boss ? `Everybody who did at least ${studio.raids.value.ranks[0]?.share ?? 0}% of the work gets their own. How much depends on their rank, which you set under Raids.` : "Whoever did the most damage may take it first."} The loot rate
          multiplies all of this.
        </p>
        <div className="grid">
          <NumberField label="Least gold" value={monster.gold_min ?? 0} max={monster.gold_max ?? 0} onChange={(gold_min) => set({ gold_min })} />
          <NumberField label="Most gold" value={monster.gold_max ?? 0} min={monster.gold_min ?? 0} onChange={(gold_max) => set({ gold_max })} />
        </div>
        <ItemList
          studio={studio}
          rows={monster.loot ?? []}
          onChange={(loot) => set({ loot })}
          create={(item) => ({ item: item.key, chance_ppm: 50_000, quantity_min: 1, quantity_max: 1 })}
          max={40}
          empty="No items."
        >
          {(row, _, change) => (
            <>
              <NumberField label="Chance %" value={row.chance_ppm} min={1} max={1e6} per={10_000} onChange={(chance_ppm) => change({ chance_ppm })} />
              <NumberField label="Least" value={row.quantity_min ?? 1} min={1} max={row.quantity_max ?? 1} onChange={(quantity_min) => change({ quantity_min })} />
              <NumberField label="Most" value={row.quantity_max ?? 1} min={row.quantity_min ?? 1} max={1000} onChange={(quantity_max) => change({ quantity_max })} />
              {monster.is_boss && <Choice label="For" value={`${row.rank ?? 0}`} options={ranks} onChange={(rank) => change({ rank: Number(rank) })} />}
            </>
          )}
        </ItemList>
      </Section>
      <Section title="Damage it resists, in percent">
        <p className="muted">Below zero it takes extra damage. At 100 it is immune.</p>
        <div className="grid">
          {(Object.keys(ELEMENTS) as (keyof typeof ELEMENTS)[]).map((element) => (
            <NumberField
              key={element}
              label={ELEMENTS[element]}
              value={monster.resist?.[element] ?? 0}
              min={-200}
              max={100}
              onChange={(percent) => {
                const { [element]: _, ...others } = monster.resist ?? {};
                set({ resist: percent ? { ...others, [element]: percent } : others });
              }}
            />
          ))}
        </div>
      </Section>
      <Section title="Behaviour">
        <div className="grid">
          <NumberField label="Notices from (tiles)" value={monster.aggro_range ?? 7} max={14} onChange={(aggro_range) => set({ aggro_range })} />
          <NumberField label="Chases up to (tiles)" value={monster.leash_range ?? 20} min={1} max={60} onChange={(leash_range) => set({ leash_range })} />
          <NumberField label="Keeps a distance of" value={monster.preferred_range ?? 1} min={1} max={9} hint="1 means it fights up close" onChange={(preferred_range) => set({ preferred_range })} />
          <NumberField label="Flees below % health" value={monster.flee_hp_bp ?? 0} max={10000} per={100} hint="Only those that keep a distance. Whoever fights close never backs off" onChange={(flee_hp_bp) => set({ flee_hp_bp })} />
          <Choice label="Attacks" value={monster.retarget_rule ?? "HIGHEST_THREAT"} options={TARGETS} onChange={(retarget_rule) => set({ retarget_rule })} />
          <NumberField label="Thinks again every (s)" value={monster.retarget_ms ?? 4000} max={600000} per={1000} onChange={(retarget_ms) => set({ retarget_ms })} />
        </div>
      </Section>
      {monster.is_boss && (
        <Section
          title="Phases and rage"
          action={
            phases.length < 5 && (
              <button
                onClick={() => {
                  const last = phases.at(-1)?.below ?? 100;
                  setPhases([...phases, { below: Math.max(1, Math.round(last / 2)), power: 120, speed: 110, say: "", summon: "", amount: 0 }]);
                }}
              >
                Add phase
              </button>
            )
          }
        >
          <div className="grid">
            <NumberField label="Enraged after (minutes)" value={monster.enrage_seconds ?? 0} max={7200} per={60} hint="Then it hits three times as hard. 0 for never." onChange={(enrage_seconds) => set({ enrage_seconds })} />
          </div>
          {phases.length === 0 && <p className="muted">Without phases it fights the same way until it dies.</p>}
          {phases.map((phase, i) => {
            const change = (part: Partial<Phase>) => setPhases(phases.map((p, j) => (j === i ? { ...p, ...part } : p)));
            return (
              <Card key={i} title={`Phase ${i + 1}`} onRemove={() => setPhases(phases.filter((_, j) => j !== i))}>
                <NumberField label="Starts below % health" value={phase.below} min={1} max={99} onChange={(below) => change({ below })} />
                <NumberField label="Damage %" value={phase.power} min={50} max={500} onChange={(power) => change({ power })} />
                <NumberField label="Speed %" value={phase.speed} min={50} max={300} onChange={(speed) => change({ speed })} />
                <Choice label="Calls" value={phase.summon} options={helpers} onChange={(summon) => change({ summon, amount: summon ? phase.amount || 2 : 0, guard: !!summon && phase.guard })} />
                {phase.summon && <NumberField label="How many" value={phase.amount} min={1} max={8} onChange={(amount) => change({ amount })} />}
                {phase.summon && (
                  <label className="check wide">
                    <input type="checkbox" checked={!!phase.guard} onChange={(event) => change({ guard: event.target.checked })} /> Protected until they are dead, for a minute at most
                  </label>
                )}
                <label className="wide">
                  Says
                  <input value={phase.say} maxLength={80} onChange={(e) => change({ say: e.target.value })} />
                </label>
              </Card>
            );
          })}
        </Section>
      )}
      <Section
        title="Abilities"
        action={
          monster.abilities.length < 12 && (
            <button
              onClick={() => {
                let key = "attack";
                for (let n = 2; monster.abilities.some((a) => a.key === key); n++) key = `attack_${n}`;
                const [first] = monster.abilities;
                const { power_min, power_max } = first ?? { power_min: 5, power_max: 10 };
                const added: Ability = { key, kind: "RANGED", element: "FIRE", power_min, power_max, cooldown_ms: 5000, range_tiles: 5 };
                set({ abilities: [added, ...monster.abilities] });
              }}
            >
              Add ability
            </button>
          )
        }
      >
        <p className="muted">It uses the first one in this list that is ready and in reach, so put the special ones on top.</p>
        {monster.abilities.map((ability, i) => (
          <AbilityCard
            key={i}
            ability={ability}
            phaseNames={phases.length ? phaseNames : null}
            onChange={(next) => setAbility(i, next)}
            onUp={
              i > 0
                ? () => {
                    const abilities = [...monster.abilities];
                    [abilities[i - 1], abilities[i]] = [abilities[i], abilities[i - 1]];
                    set({ abilities });
                  }
                : undefined
            }
            onRemove={monster.abilities.length > 1 ? () => set({ abilities: monster.abilities.filter((_, j) => j !== i) }) : undefined}
          />
        ))}
      </Section>
    </>
  );
}

function Card({ title, onUp, onRemove, children }: { title: string; onUp?: () => void; onRemove?: () => void; children: ReactNode }) {
  return (
    <div className="entry" role="group" aria-label={title}>
      <header>
        <strong>{title}</strong>
        {onUp && (
          <button className="quiet" onClick={onUp}>
            Move up
          </button>
        )}
        {onRemove && (
          <button className="quiet" onClick={onRemove}>
            Remove
          </button>
        )}
      </header>
      <div className="grid">{children}</div>
    </div>
  );
}

interface AbilityProps {
  ability: Ability;
  phaseNames: Record<string, string> | null;
  onChange: (ability: Ability) => void;
  onUp?: () => void;
  onRemove?: () => void;
}

function AbilityCard({ ability, phaseNames, onChange, onUp, onRemove }: AbilityProps) {
  const set = (part: Partial<Ability>) => onChange({ ...ability, ...part });
  const { kind } = ability;
  const area = kind === "AOE";
  const shape = ability.shape ?? "CIRCLE";
  const title = ability.key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  function changeKind(next: Ability["kind"]) {
    const { shape: _shape, radius: _radius, telegraph_ms: _warning, linger_ms: _linger, range_tiles: _range, ...rest } = ability;
    const reach = ability.range_tiles ?? 1;
    onChange({
      ...rest,
      kind: next,
      ...(next === "RANGED" || next === "AOE" ? { range_tiles: Math.max(4, reach) } : {}),
      ...(next === "AOE" ? { shape: "CIRCLE", radius: 2, telegraph_ms: 1500 } : {}),
    });
  }
  return (
    <Card title={title || "No name"} onUp={onUp} onRemove={onRemove}>
      <label>
        Name
        <input value={ability.key.replace(/_/g, " ")} maxLength={50} onChange={(e) => set({ key: e.target.value.toLowerCase().replace(/[^a-z0-9]/g, "_") })} />
      </label>
      <Choice label="Kind" value={kind} options={KINDS} onChange={changeKind} />
      <Choice label="Element" value={ability.element} options={ELEMENTS} onChange={(element) => set({ element })} />
      <NumberField label={kind === "HEAL" ? "Least healing" : "Least damage"} value={ability.power_min} max={ability.power_max} onChange={(power_min) => set({ power_min })} />
      <NumberField label={kind === "HEAL" ? "Most healing" : "Most damage"} value={ability.power_max} min={ability.power_min} max={100_000_000} onChange={(power_max) => set({ power_max })} />
      <NumberField label="Every (s)" value={ability.cooldown_ms} min={200} max={600000} per={1000} onChange={(cooldown_ms) => set({ cooldown_ms })} />
      <NumberField label="Chance %" value={ability.chance_bp ?? 10000} max={10000} per={100} onChange={(chance_bp) => set({ chance_bp })} />
      {kind !== "HEAL" && (
        <NumberField label="Used within (tiles)" value={ability.range_tiles ?? 1} min={1} max={9} onChange={(range_tiles) => set({ range_tiles })} />
      )}
      {area && (
        <>
          <Choice label="Shape" value={shape} options={SHAPES} onChange={(next) => set({ shape: next, radius: Math.max(next === "RING" ? 2 : 1, ability.radius ?? 0) })} />
          <NumberField
            label={shape === "CONE" || shape === "LINE" || shape === "CROSS" ? "Length (tiles)" : "Radius (tiles)"}
            value={ability.radius ?? 0}
            min={shape === "CIRCLE" || shape === "EACH" ? 0 : shape === "RING" ? 2 : 1}
            max={8}
            onChange={(radius) => set({ radius })}
          />
          <NumberField label="Warning (s)" value={ability.telegraph_ms ?? 0} max={10000} per={1000} hint="Time to step off the marked ground" onChange={(telegraph_ms) => set({ telegraph_ms })} />
          <NumberField label="Burns on (s)" value={ability.linger_ms ?? 0} max={30000} per={1000} hint="A quarter of the damage each second" onChange={(linger_ms) => set({ linger_ms })} />
        </>
      )}
      {phaseNames && (
        <Choice label="Used" value={`${ability.from_phase ?? 0}`} options={phaseNames} onChange={(phase) => set({ from_phase: Number(phase) })} />
      )}
    </Card>
  );
}

function Generator({ studio, boss, onPick }: { studio: Studio; boss: boolean; onPick: (value: MonsterEntry) => void }) {
  const [level, setLevel] = useState(boss ? 30 : 10);
  const [theme, setTheme] = useState("");
  const [role, setRole] = useState("");
  const [seed, setSeed] = useState("");
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function roll() {
    setBusy(true);
    try {
      setDrafts(await generateMonsters({ level, boss, theme, role, ...(seed.trim() ? { seed: Number(seed) } : {}) }));
      setError("");
    } catch (reason) {
      setError((reason as ApiError).message);
    }
    setBusy(false);
  }

  return (
    <main className="form">
      <h2>Generate {boss ? "bosses" : "monsters"}</h2>
      <p className="muted">
        Pick one to open it in the editor. Nothing is saved until you save it there. The same seed and choices always give the same results.
      </p>
      <div className="grid">
        <NumberField label="Level" value={level} min={1} max={500} onChange={setLevel} />
        <Choice label="Family" value={theme} options={{ "": "Any", ...studio.themes }} onChange={setTheme} />
        <Choice label="Fighting style" value={role} options={{ "": "Any", ...studio.roles }} onChange={setRole} />
        <label>
          Seed
          <input inputMode="numeric" placeholder="Random" value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, "").slice(0, 9))} />
        </label>
        <button className="primary" disabled={busy} onClick={roll}>
          {drafts.length ? "Generate again" : "Generate"}
        </button>
      </div>
      {error && <p className="notice bad">{error}</p>}
      <ul className="drafts">
        {drafts.map(({ seed: number, value, estimate }) => (
          <li key={number}>
            <button onClick={() => onPick(value)}>
              <LookView look={value.look} zoom={2} fit={boss ? 200 : 130} />
              <strong>{value.name}</strong>
              <small>
                Level {value.level}, {value.hp_max.toLocaleString("en")} health
              </small>
              <small>{value.abilities.map((a) => a.key.replace(/_/g, " ")).join(", ")}</small>
              <small>
                {value.gold_min} to {value.gold_max} gold
                {value.loot?.map(({ item }) => `, ${studio.items.find((i) => i.value.key === item)?.value.name ?? item}`)}
              </small>
              <small>
                <Fight estimate={estimate} />
              </small>
              <small>Seed {number}</small>
            </button>
          </li>
        ))}
      </ul>
    </main>
  );
}
