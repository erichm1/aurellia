// Editors for what a smith and an enchanter do besides tiers and enchantments.
import type { AffixEntry, Ascension, EvolutionRules, EvolutionStep, GemRules, RarityRules, Recipe, RefiningRules } from "../net/api";
import { deleteRecipe, saveRecipe } from "../net/api";
import { ItemIcon, SLOT_NAMES } from "../ui/items";
import { enchantEffect, MOST_PLUS, powerText, RARITIES, STAGES, WEARABLE } from "../ui/tiers";
import { EFFECTS, firstTarget, MOST, TARGETS } from "./EffectFields";
import { Choice, NumberField, Section, slug } from "./fields";
import { type EditorProps, EntryPage, ItemChoice, Materials, RulesPage } from "./pages";
import { EFFECT_NAMES } from "./WheelEditor";

const goods = (item: { kind: string }) => item.kind === "GOODS";
/** A copy of a list with one entry changed. */
const put = <T,>(list: T[], index: number, part: Partial<T>): T[] => list.map((entry, i) => (i === index ? { ...entry, ...part } : entry));

export function RefiningEditor(props: EditorProps) {
  const { studio } = props;
  return (
    <RulesPage {...props} file="refining" title="Refining">
      {({ ward, levels }, set) => {
        const change = (i: number, part: Partial<RefiningRules["levels"][number]>) => set({ levels: put(levels, i, part) });
        return (
          <>
            <Section title="Protection">
              <div className="grid">
                <ItemChoice studio={studio} label="Keeps equipment from harm" value={ward} fits={goods} onChange={(key) => set({ ward: key })} />
              </div>
              <p className="muted">How far an item can be refined is set on the Items tab. The gold is multiplied by the level the item needs.</p>
            </Section>
            {levels.map((level, i) => {
              const total = (level.success_bp + level.fail_bp + level.downgrade_bp + level.break_bp) / 100;
              const odds = (key: "success_bp" | "fail_bp" | "downgrade_bp" | "break_bp", label: string) => (
                <NumberField label={label} value={level[key]} max={10_000} per={100} onChange={(value) => change(i, { [key]: value })} />
              );
              return (
                <Section
                  key={i}
                  title={`To +${i + 1}`}
                  action={i > 0 && i === levels.length - 1 && <button className="quiet" onClick={() => set({ levels: levels.slice(0, -1) })}>Remove</button>}
                >
                  <div className="grid">
                    {odds("success_bp", "Works (%)")}
                    {odds("fail_bp", "Nothing happens (%)")}
                    {odds("downgrade_bp", "Loses a step (%)")}
                    {odds("break_bp", "Breaks (%)")}
                    <NumberField label="Stronger by (%), in all" value={level.power} max={1000} onChange={(power) => change(i, { power })} />
                    <NumberField label="Gold, times level" value={level.gold} max={1e6} onChange={(gold) => change(i, { gold })} />
                  </div>
                  {total !== 100 && <p className="notice bad">The four chances add up to {total}%, but it has to be 100%.</p>}
                  <Materials studio={studio} items={level.items} onChange={(items) => change(i, { items })} />
                </Section>
              );
            })}
            {levels.length < MOST_PLUS && <button onClick={() => set({ levels: [...levels, levels[levels.length - 1]] })}>Add +{levels.length + 1}</button>}
          </>
        );
      }}
    </RulesPage>
  );
}

export function RarityEditor(props: EditorProps) {
  const { studio } = props;
  return (
    <RulesPage {...props} file="rarities" title="Rarities">
      {(rules, set) => {
        const { ranks, affixes } = rules;
        const all = ranks.reduce((sum, rank) => sum + rank.weight, 0);
        const change = (i: number, part: Partial<RarityRules["ranks"][number]>) => set({ ranks: put(ranks, i, part) });
        const alter = (i: number, part: Partial<AffixEntry>) => set({ affixes: put(affixes, i, part) });
        return (
          <>
            <Section title="Finding and melting">
              <div className="grid">
                <NumberField label="Rolls for a boss, best counts" value={rules.boss_rolls} min={1} max={20} onChange={(boss_rolls) => set({ boss_rolls })} />
                <ItemChoice studio={studio} label="Melting gives" value={rules.scrap} fits={goods} onChange={(scrap) => set({ scrap })} />
                <NumberField label="One more every … levels" value={rules.scrap_levels} min={1} max={1000} onChange={(scrap_levels) => set({ scrap_levels })} />
                <ItemChoice studio={studio} label="Rare things also give" value={rules.essence} fits={goods} onChange={(essence) => set({ essence })} />
              </div>
              <p className="muted">Equipment from monsters and from recipes is rolled. What shops, quests and chests give is always common.</p>
            </Section>
            <Section title="Item level">
              <div className="grid">
                <NumberField label="Stronger for each level (%)" value={rules.level_power} max={20} onChange={(level_power) => set({ level_power })} />
                <NumberField label="More for bosses" value={rules.boss_levels} max={100} onChange={(boss_levels) => set({ boss_levels })} />
                <NumberField label="Can be worn … levels early" value={rules.ahead} max={1000} onChange={(ahead) => set({ ahead })} />
              </div>
              <p className="muted">
                Whatever is not common has the level of the monster that left it, and more for its rarity. The bonuses below grow with it, and so do
                attack and armor. Things that players make have their own level, up to 10 more than usual for the item.
              </p>
            </Section>
            {ranks.map((rank, i) => (
              <Section key={i} title={RARITIES[i]}>
                <p className="muted">{all ? `${((rank.weight / all) * 100).toLocaleString("en", { maximumSignificantDigits: 3 })}% of everything found.` : ""}</p>
                <div className="grid">
                  <NumberField label="How likely" value={rank.weight} max={1e6} onChange={(weight) => change(i, { weight })} />
                  <NumberField label="Bonuses" value={rank.affixes} max={8} onChange={(value) => change(i, { affixes: value })} />
                  <NumberField label="Stronger by (%)" value={rank.power} max={1000} onChange={(power) => change(i, { power })} />
                  {i > 0 && <NumberField label="Item levels more" value={rank.levels} max={100} onChange={(levels) => change(i, { levels })} />}
                  {i > 0 && <NumberField label="Monsters from level" value={rank.from_level} min={1} max={1000} onChange={(from_level) => change(i, { from_level })} />}
                  <NumberField label="Extra from melting" value={rank.essence} max={1000} onChange={(essence) => change(i, { essence })} />
                  <NumberField label="Reforging: gold, times level" value={rank.gold} max={1e6} onChange={(gold) => change(i, { gold })} />
                  {i < RARITIES.length - 1 && <NumberField label="Reforging makes it rarer (%)" value={rank.rise} max={100} onChange={(rise) => change(i, { rise })} />}
                </div>
                <Materials studio={studio} items={rank.items} onChange={(items) => change(i, { items })} />
              </Section>
            ))}
            <h2>Bonuses</h2>
            {affixes.map((affix, i) => (
              <Section
                key={affix.key}
                title={`${affix.name}: ${enchantEffect(affix, affix.low)}${affix.high > affix.low ? ` to ${affix.high}` : ""}`}
                action={affixes.length > 1 && <button className="quiet" onClick={() => set({ affixes: affixes.filter((_, j) => j !== i) })}>Remove</button>}
              >
                <div className="grid">
                  <label>
                    Name
                    <input value={affix.name} maxLength={40} onChange={(event) => alter(i, { name: event.target.value })} />
                  </label>
                  <Choice
                    label="Effect"
                    value={affix.effect}
                    options={EFFECTS}
                    onChange={(effect) => alter(i, { effect, target: firstTarget(effect), low: Math.min(affix.low, MOST[effect]), high: Math.min(affix.high, MOST[effect]) })}
                  />
                  {TARGETS[affix.effect] && <Choice label="Which" value={affix.target} options={TARGETS[affix.effect]!} onChange={(target) => alter(i, { target })} />}
                  <NumberField label="At least" value={affix.low} min={1} max={affix.high} onChange={(low) => alter(i, { low })} />
                  <NumberField label="At most" value={affix.high} min={affix.low} max={MOST[affix.effect]} onChange={(high) => alter(i, { high })} />
                  <NumberField label="More per item level (%)" value={affix.growth} max={100} onChange={(growth) => alter(i, { growth })} />
                  <Choice label="From rarity" value={String(affix.rank)} options={Object.fromEntries([...RARITIES.entries()].slice(1))} onChange={(rank) => alter(i, { rank: Number(rank) })} />
                  <NumberField label="How likely" value={affix.weight} min={1} max={1e6} onChange={(weight) => alter(i, { weight })} />
                </div>
                <div className="row" role="group" aria-label="Appears on">
                  {WEARABLE.map((slot) => (
                    <label className="check" key={slot}>
                      <input
                        type="checkbox"
                        checked={affix.slots.includes(slot)}
                        onChange={(event) => alter(i, { slots: WEARABLE.filter((s) => (s === slot ? event.target.checked : affix.slots.includes(s))) })}
                      />
                      {SLOT_NAMES[slot]}
                    </label>
                  ))}
                </div>
              </Section>
            ))}
            <button onClick={() => set({ affixes: [...affixes, newAffix(affixes)] })}>Add a bonus</button>
          </>
        );
      }}
    </RulesPage>
  );
}

/** Items remember bonuses by key, so a new one must never get the key of another. */
function newAffix(affixes: AffixEntry[]): AffixEntry {
  let n = affixes.length + 1;
  while (affixes.some(({ key }) => key === `bonus_${n}`)) n++;
  return { key: `bonus_${n}`, name: `Bonus ${n}`, effect: "CRIT", target: "", slots: ["MAIN_HAND"], rank: 1, low: 1, high: 2, growth: 0, weight: 100 };
}

export function GemEditor(props: EditorProps) {
  const { studio } = props;
  const families = new Map<string, string[]>();
  for (const { value } of studio.items) if (value.gem) (families.get(value.gem.family) ?? families.set(value.gem.family, []).get(value.gem.family)!)[value.gem.grade - 1] = value.name;
  return (
    <RulesPage {...props} file="gems" title="Gems">
      {({ combine, grades }, set) => {
        const change = (i: number, part: Partial<GemRules["grades"][number]>) => set({ grades: put(grades, i, part) });
        return (
          <>
            <Section title="Combining">
              <div className="grid">
                <NumberField label="How many make a better one" value={combine} min={2} max={10} onChange={(value) => set({ combine: value })} />
              </div>
            </Section>
            <Section
              title="Grades"
              action={
                <div className="row">
                  <button disabled={grades.length <= 1} onClick={() => set({ grades: grades.slice(0, -1) })}>Remove grade {grades.length}</button>
                  <button disabled={grades.length >= 6} onClick={() => set({ grades: [...grades, grades[grades.length - 1]] })}>Add grade {grades.length + 1}</button>
                </div>
              }
            >
              <div className="tier-rows">
                {grades.map((grade, i) => (
                  <div className="row" key={i} role="group" aria-label={`Grade ${i + 1}`}>
                    <strong>Grade {i + 1}</strong>
                    <NumberField label="Combining: gold" value={grade.gold} max={1e8} onChange={(gold) => change(i, { gold })} />
                    <NumberField label="Combining works (%)" value={grade.chance} min={1} max={100} onChange={(chance) => change(i, { chance })} />
                    <NumberField label="Shatters when pried out (%)" value={grade.shatter} max={100} onChange={(shatter) => change(i, { shatter })} />
                    <NumberField label="Gold to take it out whole" value={grade.safe_gold} max={1e8} onChange={(safe_gold) => change(i, { safe_gold })} />
                  </div>
                ))}
              </div>
            </Section>
            <Section title="Gems there are">
              {[...families].map(([family, names]) => (
                <p key={family} className="muted">
                  {Array.from(names, (name) => name ?? "nothing").join(" → ")}
                </p>
              ))}
              <p className="muted">What a gem does, and how many sockets equipment has, is set on the Items tab.</p>
            </Section>
          </>
        );
      }}
    </RulesPage>
  );
}

export function EvolutionEditor(props: EditorProps) {
  const { studio } = props;
  return (
    <RulesPage {...props} file="evolution" title="Evolution">
      {({ stages, pets, ascensions }, set) => {
        const step = <T extends EvolutionStep>(list: T[], i: number, title: string, save: (list: T[]) => void, more?: (entry: T, change: (part: Partial<T>) => void) => React.ReactNode) => {
          const change = (part: Partial<T>) => save(put(list, i, part));
          return (
            <Section key={i} title={title}>
              <div className="grid">
                {more?.(list[i], change)}
                <NumberField label="Stronger by (%), in all" value={list[i].power} min={1} max={5000} onChange={(power) => change({ power } as Partial<T>)} />
                <NumberField label="Gold" value={list[i].gold} onChange={(gold) => change({ gold } as Partial<T>)} />
              </div>
              <Materials studio={studio} items={list[i].items} onChange={(items) => change({ items } as Partial<T>)} />
            </Section>
          );
        };
        const alter = (i: number, part: Partial<Ascension>) => set({ ascensions: put(ascensions, i, part) });
        return (
          <>
            <h2>Items</h2>
            {stages.map((_, i) =>
              step<EvolutionRules["stages"][number]>(stages, i, `To ${STAGES[i + 1]}`, (list) => set({ stages: list }), (entry, change) => (
                <NumberField label="Refined to at least +" value={entry.plus} max={MOST_PLUS} onChange={(plus) => change({ plus })} />
              )),
            )}
            <h2>Pets</h2>
            {pets.map((_, i) => step(pets, i, `To ${STAGES[i + 1]}`, (list) => set({ pets: list })))}
            <h2>Ascension of players</h2>
            {ascensions.map((entry, i) => (
              <Section
                key={i}
                title={`Ascension ${i + 1}`}
                action={i === ascensions.length - 1 && <button className="quiet" onClick={() => set({ ascensions: ascensions.slice(0, -1) })}>Remove</button>}
              >
                <div className="grid">
                  <NumberField label="From level" value={entry.level} min={2} max={1000} onChange={(level) => alter(i, { level, back_to: Math.min(entry.back_to, level - 1) })} />
                  <NumberField label="Starts again from level" value={entry.back_to} min={1} max={entry.level - 1} onChange={(back_to) => alter(i, { back_to })} />
                  <NumberField label="Gold" value={entry.gold} onChange={(gold) => alter(i, { gold })} />
                  <NumberField label="Attribute points" value={entry.points} max={3000} onChange={(points) => alter(i, { points })} />
                </div>
                <Materials studio={studio} items={entry.items} onChange={(items) => alter(i, { items })} />
                {entry.powers.map((power, j) => {
                  const others = entry.powers.filter((_, k) => k !== j).map(({ effect }) => effect);
                  return (
                    <div className="row" key={power.effect} role="group" aria-label={EFFECT_NAMES[power.effect]}>
                      <Choice
                        label="For good"
                        value={power.effect}
                        options={Object.fromEntries(Object.entries(EFFECT_NAMES).filter(([key]) => !others.includes(key)))}
                        onChange={(effect) => alter(i, { powers: put(entry.powers, j, { effect }) })}
                      />
                      <NumberField label="Percent" value={power.percent} min={1} max={100} onChange={(percent) => alter(i, { powers: put(entry.powers, j, { percent }) })} />
                      <small>{powerText(power.effect, power.percent)}</small>
                      <button className="quiet" onClick={() => alter(i, { powers: entry.powers.filter((_, k) => k !== j) })}>
                        Remove
                      </button>
                    </div>
                  );
                })}
                {entry.powers.length < 8 && (
                  <button
                    onClick={() => {
                      const effect = Object.keys(EFFECT_NAMES).find((key) => !entry.powers.some((power) => power.effect === key))!;
                      alter(i, { powers: [...entry.powers, { effect, percent: 5 }] });
                    }}
                  >
                    Add a bonus
                  </button>
                )}
              </Section>
            ))}
            {ascensions.length < 10 && (
              <button onClick={() => set({ ascensions: [...ascensions, ascensions[ascensions.length - 1] ?? { level: 100, back_to: 60, gold: 100_000, items: [], points: 100, powers: [] }] })}>
                Add an ascension
              </button>
            )}
          </>
        );
      }}
    </RulesPage>
  );
}

const newRecipe: Recipe = { key: "", item: "", quantity: 1, level: 1, gold: 0, items: [], chance: 100 };

export function RecipeEditor(props: EditorProps) {
  const { studio } = props;
  const item = (key: string) => studio.items.find(({ value }) => value.key === key)?.value;
  const name = ({ key, item: made }: Recipe) => (item(made)?.name ?? "") + (key && slug(key) !== made ? ` (${key.replaceAll("_", " ")})` : "");
  return (
    <EntryPage<Recipe>
      {...props}
      file="recipes"
      word="recipe"
      blank={newRecipe}
      name={name}
      icon={(recipe) => <ItemIcon sprite={item(recipe.item)?.sprite ?? "satchel"} />}
      note={(recipe) => `Level ${recipe.level}`}
      save={saveRecipe}
      remove={deleteRecipe}
      warning="Smiths will no longer know it."
    >
      {(draft, set) => (
        <>
          <Section title="What comes out">
            <div className="grid">
              <ItemChoice studio={studio} label="Item" value={draft.item} onChange={(key) => set({ item: key })} />
              <NumberField label="How many" value={draft.quantity} min={1} max={1000} onChange={(quantity) => set({ quantity })} />
              <NumberField label="Works (%)" value={draft.chance} min={1} max={100} onChange={(chance) => set({ chance })} />
              <NumberField label="Level needed" value={draft.level} min={1} max={1000} onChange={(level) => set({ level })} />
            </div>
          </Section>
          <Section title="What goes in">
            <div className="grid">
              <NumberField label="Gold" value={draft.gold} onChange={(gold) => set({ gold })} />
            </div>
            <Materials studio={studio} items={draft.items} onChange={(items) => set({ items })} />
            <p className="muted">What goes in must be worth at least as much to merchants as what comes out.</p>
          </Section>
        </>
      )}
    </EntryPage>
  );
}
