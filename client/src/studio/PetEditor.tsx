import { type Bonus, deletePet, type PetEntry, savePet } from "../net/api";
import { LookView } from "../ui/LookView";
import { enchantEffect } from "../ui/tiers";
import { EffectFields } from "./EffectFields";
import { Choice, NumberField, Section } from "./fields";
import { LookEditor } from "./LookEditor";
import { type EditorProps, EntryPage, ItemChoice } from "./pages";

const blank: PetEntry = { key: "", name: "New Pet", look: { sprite: "cat" }, item: "", mount: false, most_level: 30, bonuses: [{ effect: "ATTRIBUTE", target: "LUCK", value: 10 }] };

export function PetEditor(props: EditorProps) {
  const { studio } = props;
  return (
    <EntryPage<PetEntry>
      {...props}
      file="pets"
      word="pet"
      blank={blank}
      name={(pet) => pet.name}
      icon={(pet) => <LookView look={pet.look} />}
      note={(pet) => (pet.mount ? "To ride" : "Walks beside you")}
      save={savePet}
      remove={deletePet}
      warning="Players who have one will no longer see it."
    >
      {(draft, set) => {
        const change = (index: number, bonus: Bonus) => set({ bonuses: draft.bonuses.map((old, i) => (i === index ? bonus : old)) });
        const taken = new Set(studio.pets.filter(({ value }) => value.key !== draft.key).map(({ value }) => value.item));
        return (
          <>
            <Section title="Look">
              <LookEditor key={draft.key} look={draft.look} onChange={(look) => set({ look })} />
            </Section>
            <Section title="Basics">
              <div className="grid">
                <label>
                  Name
                  <input value={draft.name} maxLength={40} onChange={(event) => set({ name: event.target.value })} />
                </label>
                <Choice
                  label="What it does"
                  value={draft.mount ? "RIDE" : "WALK"}
                  options={{ WALK: "Walks beside you", RIDE: "Carries you" }}
                  onChange={(kind) => {
                    const left = draft.bonuses.filter(({ effect }) => kind === "RIDE" || effect !== "RIDE");
                    set({ mount: kind === "RIDE", bonuses: left.length ? left : blank.bonuses });
                  }}
                />
                <ItemChoice studio={studio} label="Won over with" value={draft.item} fits={(item) => item.kind === "GOODS" && !item.gem && !taken.has(item.key)} onChange={(item) => set({ item })} />
                <NumberField label="Highest level" value={draft.most_level} min={2} max={200} onChange={(most_level) => set({ most_level })} />
              </div>
            </Section>
            <Section title="Bonuses at its highest level">
              <p className="muted">At level 1 it gives about half of this. Evolving it adds more.</p>
              {draft.bonuses.map((bonus, i) => (
                <div className="row" key={i} role="group" aria-label={enchantEffect(bonus, bonus.value)}>
                  <EffectFields bonus={bonus} ride={draft.mount} onChange={(next) => change(i, next)} />
                  {draft.bonuses.length > 1 && (
                    <button className="quiet" onClick={() => set({ bonuses: draft.bonuses.filter((_, j) => j !== i) })}>
                      Remove
                    </button>
                  )}
                </div>
              ))}
              {draft.bonuses.length < 5 && <button onClick={() => set({ bonuses: [...draft.bonuses, { effect: "HEALTH", target: "", value: 5 }] })}>Add a bonus</button>}
            </Section>
          </>
        );
      }}
    </EntryPage>
  );
}
