import type { EchoGroupEntry, Ladder, MarkEntry } from "../net/api";
import { EFFECTS } from "../ui/BestiaryWindow";
import { Choice, NumberField, Section, slug } from "./fields";
import { type EditorProps, RulesPage } from "./pages";

const DOES = { DAMAGE: "More damage to it", GUARD: "Less damage from it", LOOT: "More loot", XP: "More experience" };
const put = <T,>(list: T[], i: number, value: T) => list.map((old, j) => (j === i ? value : old));
const without = <T,>(list: T[], i: number) => list.filter((_, j) => j !== i);

function NameField({ value, max, onChange }: { value: string; max: number; onChange: (value: string) => void }) {
  return (
    <label>
      Name
      <input value={value} maxLength={max} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

/** A key nobody else has. */
function keyFor(name: string, taken: string[]): string {
  let key = slug(name);
  for (let n = 2; taken.includes(key); n++) key = `${slug(name)}_${n}`;
  return key;
}

function Ladders({ title, rows, onChange }: { title: string; rows: Ladder[]; onChange: (rows: Ladder[]) => void }) {
  const last = rows[rows.length - 1];
  return (
    <Section
      title={title}
      action={rows.length < 10 && <button onClick={() => onChange([...rows, { ...last, name: "Harder", from_level: last.from_level + 10 }])}>Add a group</button>}
    >
      {rows.map((row, i) => (
        <div className="grid" key={i}>
          <NameField value={row.name} max={30} onChange={(name) => onChange(put(rows, i, { ...row, name }))} />
          <NumberField label="From level" value={row.from_level} min={1} max={1000} onChange={(from_level) => onChange(put(rows, i, { ...row, from_level }))} />
          {row.kills.map((kills, n) => (
            <NumberField key={`k${n}`} label={`Kills, step ${n + 1}`} value={kills} min={1} max={1e6} onChange={(value) => onChange(put(rows, i, { ...row, kills: put(row.kills, n, value) }))} />
          ))}
          {row.points.map((points, n) => (
            <NumberField key={`p${n}`} label={`Points, step ${n + 1}`} value={points} max={1000} onChange={(value) => onChange(put(rows, i, { ...row, points: put(row.points, n, value) }))} />
          ))}
          {rows.length > 1 && i > 0 && (
            <button className="quiet" onClick={() => onChange(without(rows, i))}>
              Remove {row.name}
            </button>
          )}
        </div>
      ))}
    </Section>
  );
}

/** How many kills it takes to know a creature, and what that is good for. */
export function BestiaryEditor(props: EditorProps) {
  return (
    <RulesPage {...props} file="bestiary" title="Bestiary">
      {(rules, set) => {
        const change = (i: number, part: Partial<MarkEntry>) => set({ marks: put(rules.marks, i, { ...rules.marks[i], ...part }) });
        return (
          <>
            <p className="muted">Players keep their kills. When you change the numbers here, everybody's steps and points follow at once.</p>
            <Ladders title="Creatures" rows={rules.creatures} onChange={(creatures) => set({ creatures })} />
            <Ladders title="Bosses" rows={rules.bosses} onChange={(bosses) => set({ bosses })} />
            <Section title="Favorite bosses">
              <div className="grid">
                <NumberField label="More loot (%)" value={rules.loot} max={500} onChange={(loot) => set({ loot })} />
                <NumberField label="Boss points for 1% more" value={rules.loot_per} min={1} max={1e5} onChange={(loot_per) => set({ loot_per })} />
                <NumberField label="At most (%)" value={rules.loot_most} max={1000} onChange={(loot_most) => set({ loot_most })} />
                <NumberField label="Boss points for a second one" value={rules.second} max={1e6} onChange={(second) => set({ second })} />
              </div>
            </Section>
            <Section
              title="Marks"
              action={
                rules.marks.length < 30 && (
                  <button onClick={() => set({ marks: [...rules.marks, { key: keyFor("New mark", rules.marks.map(({ key }) => key)), name: "New mark", effect: "DAMAGE", percent: 5, price: 10 }] })}>
                    Add a mark
                  </button>
                )
              }
            >
              <NumberField label="Gold to change one" value={rules.move_gold} max={1e6} onChange={(move_gold) => set({ move_gold })} hint="For each level of the creature. The same for favorites." />
              {rules.marks.map((mark, i) => (
                <div className="grid" key={i}>
                  <NameField value={mark.name} max={30} onChange={(name) => change(i, { name })} />
                  <Choice label="What it does" value={mark.effect} options={DOES} onChange={(effect) => change(i, { effect })} />
                  <NumberField label="Strength (%)" value={mark.percent} min={1} max={75} onChange={(percent) => change(i, { percent })} hint={EFFECTS[mark.effect](mark.percent)} />
                  <NumberField label="Price in points" value={mark.price} min={1} max={1e5} onChange={(price) => change(i, { price })} />
                  <button className="quiet" onClick={() => set({ marks: without(rules.marks, i) })}>
                    Remove {mark.name}
                  </button>
                </div>
              ))}
            </Section>
          </>
        );
      }}
    </RulesPage>
  );
}

/** Echo raids: how often monsters leave an echo, and what comes when somebody steps on it. */
export function EchoEditor(props: EditorProps) {
  const strains = { "": "Ordinary ones", ...Object.fromEntries(props.studio.strains.value.strains.map(({ key, name }) => [key, name])) };
  return (
    <RulesPage {...props} file="echoes" title="Echo raids">
      {(rules, set) => {
        const { groups, warden } = rules;
        const change = (i: number, part: Partial<EchoGroupEntry>) => set({ groups: put(groups, i, { ...groups[i], ...part }) });
        const total = groups.reduce((sum, { weight }) => sum + weight, 0);
        const led = (part: Partial<typeof warden>) => set({ warden: { ...warden, ...part } });
        const times = (key: "damage" | "health" | "xp" | "gold" | "loot", label: string) => (
          <NumberField label={label} value={warden[key]} min={100} max={10_000} per={100} onChange={(value) => led({ [key]: value })} />
        );
        return (
          <>
            <Section title="Echoes">
              <p className="muted">Ordinary monsters outside dungeons can leave one where they die. Nothing happens until a player steps on it.</p>
              <div className="grid">
                <NumberField label="Chance (%)" value={rules.chance_bp} max={10_000} per={100} decimals onChange={(chance_bp) => set({ chance_bp })} hint={rules.chance_bp ? `About every ${Math.round(10_000 / rules.chance_bp)} kills.` : "Never."} />
                <NumberField label="Monsters from level" value={rules.from_level} min={1} max={1000} onChange={(from_level) => set({ from_level })} />
                <NumberField label="Waits (seconds)" value={rules.seconds} min={10} max={3600} onChange={(seconds) => set({ seconds })} />
                <NumberField label="Raid lasts (minutes)" value={rules.minutes} min={1} max={120} onChange={(minutes) => set({ minutes })} />
                <NumberField label="Tiles around it" value={rules.radius} min={2} max={10} onChange={(radius) => set({ radius })} />
                <NumberField label="Each kill counts" value={rules.counts} min={1} max={20} onChange={(counts) => set({ counts })} hint="In the bestiary." />
                <NumberField label="Reward for beating all" value={rules.reward} max={1000} onChange={(reward) => set({ reward })} hint="The experience of so many of them." />
              </div>
            </Section>
            <Section
              title="What comes"
              action={groups.length < 8 && <button onClick={() => set({ groups: [...groups, { name: "Another group", weight: 10, strain: "", waves: [{ after: 0, amount: 4 }] }] })}>Add a group</button>}
            >
              {groups.map((group, i) => (
                <div key={i} className="section">
                  <div className="grid">
                    <NameField value={group.name} max={30} onChange={(name) => change(i, { name })} />
                    <NumberField label="How likely" value={group.weight} min={1} max={1e6} onChange={(weight) => change(i, { weight })} hint={`${Math.round((100 * group.weight) / total)}% of all`} />
                    <Choice label="Monsters" value={group.strain} options={strains} onChange={(strain) => change(i, { strain })} />
                  </div>
                  {group.waves.map((wave, n) => (
                    <div className="grid" key={n}>
                      <NumberField label={`Wave ${n + 1} after (seconds)`} value={wave.after} max={rules.minutes * 60 - 1} onChange={(after) => change(i, { waves: put(group.waves, n, { ...wave, after }) })} />
                      <NumberField label="How many" value={wave.amount} min={1} max={12} onChange={(amount) => change(i, { waves: put(group.waves, n, { ...wave, amount }) })} />
                      {group.waves.length > 1 && (
                        <button className="quiet" onClick={() => change(i, { waves: without(group.waves, n) })}>
                          Remove wave {n + 1}
                        </button>
                      )}
                    </div>
                  ))}
                  <div className="actions">
                    {group.waves.length < 10 && (
                      <button onClick={() => change(i, { waves: [...group.waves, { after: Math.min(group.waves[group.waves.length - 1].after + 30, rules.minutes * 60 - 1), amount: 4 }] })}>Add a wave</button>
                    )}
                    {groups.length > 1 && (
                      <button className="quiet" onClick={() => set({ groups: without(groups, i) })}>
                        Remove this group
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </Section>
            <Section title="The warden">
              <p className="muted">Sometimes one comes with the last wave. The others near it hit harder as long as it lives.</p>
              <div className="grid">
                <NameField value={warden.name} max={20} onChange={(name) => led({ name })} />
                <NumberField label="Chance (%)" value={warden.chance} max={100} onChange={(chance) => led({ chance })} />
                <NumberField label="Chance once known (%)" value={warden.chance_known} max={100} onChange={(chance_known) => led({ chance_known })} hint="If somebody in the group has finished the creature." />
                {times("damage", "Damage, times")}
                {times("health", "Health, times")}
                {times("xp", "Experience, times")}
                {times("gold", "Gold, times")}
                {times("loot", "Chance of loot, times")}
                <NumberField label="Rolls for rarity" value={warden.rolls} min={1} max={20} onChange={(rolls) => led({ rolls })} />
                <NumberField label="More item levels" value={warden.item_levels} max={100} onChange={(item_levels) => led({ item_levels })} />
                <NumberField label="Others hit harder (%)" value={warden.stronger} max={1000} onChange={(stronger) => led({ stronger })} />
                <NumberField label="Up to (tiles)" value={warden.reach} min={1} max={14} onChange={(reach) => led({ reach })} />
                <NumberField label="Points for the first" value={warden.points} max={1000} onChange={(points) => led({ points })} hint="Of each kind of creature." />
                <NumberField label="Size (%)" value={warden.scale} min={100} max={200} onChange={(scale) => led({ scale })} />
                <label>
                  Glow
                  <input type="color" value={warden.aura} onChange={(event) => led({ aura: event.target.value })} />
                </label>
              </div>
            </Section>
          </>
        );
      }}
    </RulesPage>
  );
}
