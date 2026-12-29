import type { Bonus, Effect } from "../net/api";
import { SKILL_NAMES } from "../ui/items";
import { Choice, ELEMENTS, NumberField } from "./fields";

export const ATTRIBUTES = { STRENGTH: "Strength", DEXTERITY: "Dexterity", INTELLIGENCE: "Intelligence", VITALITY: "Vitality", DEFENSE: "Defense", LUCK: "Luck" };
/** Everything an enchantment, a gem, a bonus of rare items or a pet can do. */
export const EFFECTS: Record<string, string> = {
  LIFE_LEECH: "Life leech",
  MANA_LEECH: "Mana leech",
  CRIT: "More critical hits",
  DAMAGE: "Extra damage of an element",
  RESIST: "Less damage of an element",
  SKILL: "Better skill",
  ATTRIBUTE: "Better attribute",
  SPEED: "Faster walking",
  HEALTH: "More health",
  MANA: "More mana",
  GUARD: "Less damage taken",
};
export const TARGETS: Partial<Record<Effect, Record<string, string>>> = {
  DAMAGE: ELEMENTS,
  RESIST: ELEMENTS,
  SKILL: { ...SKILL_NAMES, SHIELDING: "Shielding" },
  ATTRIBUTE: ATTRIBUTES,
};
/** The most of an effect that makes sense, as on the server. */
export const MOST: Record<Effect, number> = {
  LIFE_LEECH: 30, MANA_LEECH: 20, CRIT: 25, SPEED: 30, DAMAGE: 60, RESIST: 75, SKILL: 100, ATTRIBUTE: 3000, HEALTH: 40, MANA: 40, GUARD: 20, RIDE: 100,
};
export const firstTarget = (effect: Effect) => Object.keys(TARGETS[effect] ?? { "": "" })[0];

/** Which effect, on what, and how much. */
export function EffectFields({ bonus, onChange, ride = false, much = "How much" }: { bonus: Bonus; onChange: (bonus: Bonus) => void; ride?: boolean; much?: string }) {
  const targets = TARGETS[bonus.effect];
  return (
    <>
      <Choice
        label="Effect"
        value={bonus.effect}
        options={ride ? { ...EFFECTS, RIDE: "Faster while riding" } : EFFECTS}
        onChange={(effect) => onChange({ effect, target: firstTarget(effect), value: Math.min(bonus.value, MOST[effect]) })}
      />
      {targets && <Choice label="Which" value={bonus.target} options={targets} onChange={(target) => onChange({ ...bonus, target })} />}
      <NumberField label={much} value={bonus.value} min={1} max={MOST[bonus.effect]} onChange={(value) => onChange({ ...bonus, value })} />
    </>
  );
}
