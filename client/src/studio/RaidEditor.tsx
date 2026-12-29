import type { RaidEntry, RewardRank, Wave } from "../net/api";
import { Choice, NumberField, Section, slug, TextField } from "./fields";
import { type EditorProps, RulesPage } from "./pages";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const TIME = /^([01]?\d|2[0-3]):[0-5]\d$/;

/** "9:00, 20:30" as ["09:00", "20:30"]. Whatever is no time is left out. */
export const readTimes = (text: string) => [...new Set(text.split(/[,;\s]+/).filter((part) => TIME.test(part)).map((part) => part.padStart(5, "0")))].sort();
export const readNumbers = (text: string) => [...new Set((text.match(/\d+/g) ?? []).map(Number).filter((n) => n >= 1 && n <= 1440))].sort((a, b) => b - a).slice(0, 6);

/** A list typed as text. When you leave the field it shows what was understood. */
function ListField({ label, value, read, onChange }: { label: string; value: string; read: (text: string) => string; onChange: (text: string) => void }) {
  return (
    <label>
      {label}
      <input
        key={value}
        defaultValue={value}
        onBlur={(event) => {
          const text = read(event.target.value);
          event.target.value = text;
          if (text !== value) onChange(text);
        }}
      />
    </label>
  );
}

function NameField({ value, max, onChange }: { value: string; max: number; onChange: (value: string) => void }) {
  return (
    <label>
      Name
      <input value={value} maxLength={max} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

/** What fighting a boss earns, and attacks on the world with their waves of monsters. */
export function RaidEditor(props: EditorProps) {
  const { monsters, maps } = props.studio;
  const monsterNames = Object.fromEntries([...monsters].sort((a, b) => a.value.level - b.value.level).map(({ value }) => [value.key, `${value.name} (${value.level}${value.is_boss ? ", boss" : ""})`]));
  // Every group has its own copy of a dungeon, so raids cannot happen there.
  const open = maps.filter(({ kind }) => kind !== "DUNGEON");
  const mapNames = Object.fromEntries(open.map(({ key, name }) => [key, name]));
  return (
    <RulesPage {...props} file="raids" title="Raids and rewards">
      {({ healing, taken, ranks, raids }, set) => {
        const changeRank = (i: number, part: Partial<RewardRank>) => set({ ranks: ranks.map((old, j) => (j === i ? { ...old, ...part } : old)) });
        const change = (i: number, part: Partial<RaidEntry>) => set({ raids: raids.map((old, j) => (j === i ? { ...old, ...part } : old)) });
        return (
          <>
            <Section title="What counts in a boss fight">
              <p className="muted">In percent of a point of damage. Damage from attacks that were marked on the ground never counts.</p>
              <div className="grid">
                <NumberField label="Healing others (%)" value={healing} max={1000} onChange={(value) => set({ healing: value })} />
                <NumberField label="Damage taken (%)" value={taken} max={1000} onChange={(value) => set({ taken: value })} />
              </div>
            </Section>
            <Section
              title="Ranks, the lowest first"
              action={ranks.length < 5 && <button onClick={() => set({ ranks: [...ranks, { name: "Hero", share: Math.min(100, (ranks.at(-1)?.share ?? 0) + 15), loot: 200, gold: 200, rolls: 3 }] })}>Add rank</button>}
            >
              <p className="muted">Whoever does not reach the lowest one gets nothing. With more than ten fighters the shares needed become smaller.</p>
              {ranks.map((rank, i) => (
                <div key={i} className="entry">
                  <header>
                    <strong>{rank.name || "No name"}</strong>
                    {ranks.length > 1 && (
                      <button className="quiet" onClick={() => set({ ranks: ranks.filter((_, j) => j !== i) })}>
                        Remove
                      </button>
                    )}
                  </header>
                  <div className="grid">
                    <NameField value={rank.name} max={20} onChange={(name) => changeRank(i, { name })} />
                    <NumberField label="From a share of (%)" value={rank.share} max={100} onChange={(share) => changeRank(i, { share })} />
                    <NumberField label="Chance of loot (%)" value={rank.loot} max={1000} onChange={(loot) => changeRank(i, { loot })} />
                    <NumberField label="Gold (%)" value={rank.gold} max={1000} onChange={(gold) => changeRank(i, { gold })} />
                    <NumberField label="More rolls for rarity" value={rank.rolls} max={20} onChange={(rolls) => changeRank(i, { rolls })} />
                  </div>
                </div>
              ))}
            </Section>
            {raids.map((raid, i) => {
              const changeWave = (n: number, part: Partial<Wave>) => change(i, { waves: raid.waves.map((old, j) => (j === n ? { ...old, ...part } : old)) });
              return (
                <Section key={raid.key} title={raid.name || "No name"} action={<button className="quiet" onClick={() => set({ raids: raids.filter((_, j) => j !== i) })}>Remove</button>}>
                  <div className="grid">
                    <NameField value={raid.name} max={50} onChange={(name) => change(i, { name })} />
                    <ListField label="Begins at, such as 20:30, 23:00" value={raid.times.join(", ")} read={(text) => readTimes(text).join(", ")} onChange={(text) => change(i, { times: readTimes(text) })} />
                    <ListField label="Warnings, minutes before" value={readNumbers(raid.warn.join()).join(", ")} read={(text) => readNumbers(text).join(", ")} onChange={(text) => change(i, { warn: readNumbers(text) })} />
                    <NumberField label="Ends after (minutes)" value={raid.minutes} min={1} max={1440} onChange={(minutes) => change(i, { minutes })} />
                  </div>
                  <div className="line" role="group" aria-label="Days">
                    {DAYS.map((day, n) => (
                      <label key={day} className="check">
                        <input
                          type="checkbox"
                          checked={!raid.days.length || raid.days.includes(n)}
                          onChange={(event) => {
                            const now = raid.days.length ? raid.days : DAYS.map((_, d) => d);
                            const days = event.target.checked ? [...now, n].sort() : now.filter((d) => d !== n);
                            change(i, { days: days.length === 7 ? [] : days });
                          }}
                        />{" "}
                        {day}
                      </label>
                    ))}
                  </div>
                  <p className="muted">Times are those of the server. Without any, only staff can start it.</p>
                  <TextField label="What everybody hears before" value={raid.warning} max={200} onChange={(warning) => change(i, { warning })} />
                  <TextField label="What everybody hears when it begins" value={raid.text} max={200} onChange={(text) => change(i, { text })} />
                  <h4>Waves</h4>
                  {raid.waves.map((wave, n) => (
                    <div key={n} className="entry">
                      <header>
                        <strong>{monsterNames[wave.monster] ?? wave.monster}</strong>
                        {raid.waves.length > 1 && (
                          <button className="quiet" onClick={() => change(i, { waves: raid.waves.filter((_, j) => j !== n) })}>
                            Remove
                          </button>
                        )}
                      </header>
                      <div className="grid">
                        <Choice label="Monster" value={wave.monster} options={monsterNames} onChange={(monster) => changeWave(n, { monster })} />
                        <NumberField label="How many" value={wave.amount} min={1} max={50} onChange={(amount) => changeWave(n, { amount })} />
                        <NumberField label="Seconds after the start" value={wave.after} max={7200} onChange={(after) => changeWave(n, { after })} />
                        <Choice label="Map" value={wave.map} options={mapNames} onChange={(map) => changeWave(n, { map })} />
                        <NumberField label="Column" value={wave.x} max={1023} onChange={(x) => changeWave(n, { x })} />
                        <NumberField label="Row" value={wave.y} max={1023} onChange={(y) => changeWave(n, { y })} />
                        <NumberField label="Spread (tiles)" value={wave.radius} max={20} onChange={(radius) => changeWave(n, { radius })} />
                      </div>
                    </div>
                  ))}
                  {raid.waves.length < 30 && (
                    <button onClick={() => change(i, { waves: [...raid.waves, { ...raid.waves.at(-1)!, after: raid.waves.at(-1)!.after + 30 }] })}>Add a wave</button>
                  )}
                </Section>
              );
            })}
            {raids.length < 50 && open.length > 0 && monsters.length > 0 && (
              <button
                onClick={() => {
                  const taken = new Set(raids.map(({ key }) => key));
                  let [key, n] = [slug("New raid"), 2];
                  while (taken.has(key)) key = `${slug("New raid")}_${n++}`;
                  const wave: Wave = raids.at(-1)?.waves[0] ?? { after: 0, monster: monsters[0].value.key, map: open[0].key, x: 10, y: 10, radius: 5, amount: 5 };
                  set({ raids: [...raids, { key, name: "New raid", warning: "", text: "", days: [], times: [], warn: [10, 3], minutes: 30, waves: [{ ...wave, after: 0 }] }] });
                }}
              >
                Add a raid
              </button>
            )}
          </>
        );
      }}
    </RulesPage>
  );
}
