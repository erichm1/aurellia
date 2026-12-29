import type { StrainEntry } from "../net/api";
import { NumberField, Section, slug } from "./fields";
import { type EditorProps, RulesPage } from "./pages";

const blank: StrainEntry = { key: "", name: "Fierce", chance_bp: 100, from_level: 5, damage: 200, health: 200, xp: 300, gold: 200, loot: 200, rolls: 1, scale: 110, aura: "#7fb8ff", minutes: 0, announce: false, item_levels: 0 };

/** Elite and infernal monsters, and whatever else ordinary ones can appear as. */
export function StrainEditor(props: EditorProps) {
  return (
    <RulesPage {...props} file="strains" title="Elite and infernal monsters">
      {({ strains }, set) => {
        const change = (i: number, part: Partial<StrainEntry>) => set({ strains: strains.map((old, j) => (j === i ? { ...old, ...part } : old)) });
        return (
          <>
            <p className="muted">Every ordinary monster has a chance to appear as one of these, and is then so many times as strong. Bosses and summoned helpers never do.</p>
            {strains.map((strain, i) => {
              const times = (key: "damage" | "health" | "xp" | "gold" | "loot", label: string) => (
                <NumberField label={label} value={strain[key]} min={100} max={10_000} per={100} onChange={(value) => change(i, { [key]: value })} />
              );
              return (
                <Section key={i} title={strain.name || "No name"} action={<button className="quiet" onClick={() => set({ strains: strains.filter((_, j) => j !== i) })}>Remove</button>}>
                  <div className="grid">
                    <label>
                      Name
                      <input value={strain.name} maxLength={20} onChange={(event) => change(i, { name: event.target.value })} />
                    </label>
                    <NumberField label="How often (%)" value={strain.chance_bp} max={5000} per={100} onChange={(chance_bp) => change(i, { chance_bp })} />
                    <NumberField label="Monsters from level" value={strain.from_level} min={1} max={1000} onChange={(from_level) => change(i, { from_level })} />
                    {times("damage", "Damage, times")}
                    {times("health", "Health, times")}
                    {times("xp", "Experience, times")}
                    {times("gold", "Gold, times")}
                    {times("loot", "Chance of loot, times")}
                    <NumberField label="Rolls for rarity" value={strain.rolls} min={1} max={20} onChange={(rolls) => change(i, { rolls })} hint="The best of so many rolls counts." />
                    <NumberField label="More item levels" value={strain.item_levels} max={100} onChange={(item_levels) => change(i, { item_levels })} hint="For the rare things it leaves." />
                    <NumberField label="Size (%)" value={strain.scale} min={100} max={200} onChange={(scale) => change(i, { scale })} />
                    <label>
                      Glow
                      <input type="color" value={strain.aura} onChange={(event) => change(i, { aura: event.target.value })} />
                    </label>
                    <NumberField label="Leaves after (minutes)" value={strain.minutes} max={1440} onChange={(minutes) => change(i, { minutes })} hint="If nobody fights it. 0 for never." />
                  </div>
                  <label className="check">
                    <input type="checkbox" checked={strain.announce} onChange={(event) => change(i, { announce: event.target.checked })} /> Tell everybody when one appears
                  </label>
                </Section>
              );
            })}
            {strains.length < 6 && (
              <button
                onClick={() => {
                  const taken = new Set(strains.map(({ key }) => key));
                  let key = slug(blank.name);
                  for (let n = 2; taken.has(key); n++) key = `${slug(blank.name)}_${n}`;
                  set({ strains: [...strains, { ...blank, key }] });
                }}
              >
                Add another kind
              </button>
            )}
          </>
        );
      }}
    </RulesPage>
  );
}
