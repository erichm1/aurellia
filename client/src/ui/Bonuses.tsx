// What the passive tree and the wheel of destiny give you, added up, for the skills panel.
import { type ReactNode, useEffect, useMemo, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { family, Web } from "../game/passives";
import { type Bonus, getTree, getWheel, type Wheel } from "../net/api";
import { bonusText } from "./tiers";
import { useClientEvents } from "./useClient";
import { progress, QUARTERS } from "./WheelWindow";
import { amount, capital } from "./words";

const NAMES: Record<string, string> = {
  POWER: "Damage", CRIT: "Critical hits", DEADLY: "Deadly hits", SWIFT: "Attack speed", RAGE: "Rage", EXECUTE: "Execute", OPENING: "First strike",
  ARMOR: "Armor", GUARD: "Damage taken", DODGE: "Dodge", HEALTH: "Health", REGEN: "Recovery", HEALING: "Healing", LIFE_LEECH: "Life leech",
  MANA: "Mana", MANA_LEECH: "Mana leech", CLARITY: "Mana cost", COOLDOWN: "Cooldowns", SHIELD: "Mana shield", BLOOD: "Blood magic", SPEED: "Walking speed",
  LEGION: "Servants' strength", SERVANTS: "Servants",
}; // prettier-ignore
const LESS = ["GUARD", "CLARITY", "COOLDOWN"]; // the more of it, the less of what the name says

export interface Line {
  name: string;
  value: string;
  /** In a whole sentence. */
  text: string;
}

/** A bonus in two words and a number. */
export function short(effect: string, target: string, value: number): Line {
  const plain = effect === "SKILL" || effect === "ATTRIBUTE" || effect === "SERVANTS"; // the others are in percent
  const size = Math.round((LESS.includes(effect) ? -value : value) * 10) / 10;
  const name = plain && target ? capital(target) : effect === "DAMAGE" ? `${capital(target)} damage` : effect === "RESIST" ? `${capital(target)} resistance` : (NAMES[effect] ?? capital(effect));
  return { name, value: `${size > 0 ? "+" : ""}${size}${plain ? "" : "%"}`.replace("-", "−"), text: bonusText(effect, target, value) };
}

const ORDER = ["attack", "defence", "life", "mind", "body"];

/** Everything the tree does in total, what belongs together next to each other and the largest first. */
export function treeLines(web: Web, caps: Record<string, number>, passives: ReadonlyMap<number, number | null>, gemOf: (id: number) => Bonus | undefined): Line[] {
  const group = ({ effect, target, value }: Bonus) => ORDER.indexOf(family({ effects: [{ effect, target, value }] } as Parameters<typeof family>[0]));
  return [...web.totals(passives, gemOf, caps).values()]
    .filter(({ value }) => value)
    .sort((a, b) => group(a) - group(b) || a.effect.localeCompare(b.effect) || b.value - a.value)
    .map(({ effect, target, value }) => short(effect, target, Math.round(value * 10) / 10));
}

const Lines = ({ lines }: { lines: Line[] }) => (
  <dl>
    {lines.map(({ name, value, text }) => (
      <div key={name} title={text}>
        <dt>{name}</dt>
        <dd>{value}</dd>
      </div>
    ))}
  </dl>
);

function Part({ name, spent, all, children }: { name: string; spent: number; all: number; children: ReactNode }) {
  const place = `skills:${name}`;
  return (
    <details
      open={localStorage.getItem(place) !== "closed"}
      onToggle={(event) => {
        localStorage.setItem(place, event.currentTarget.open ? "open" : "closed");
      }}
    >
      <summary title="Points spent, of all you have">
        {name}{" "}
        <small>
          {amount(spent)} / {amount(all)}
        </small>
      </summary>
      {children}
    </details>
  );
}

export function Bonuses({ client }: { client: GameClient }) {
  useClientEvents(client, "tree", "sheet");
  const [tree, setTree] = useState<{ web: Web; caps: Record<string, number> } | null>(null);
  const [wheel, setWheel] = useState<Wheel | null>(null);
  useEffect(() => {
    const load = () => {
      getTree().then((rules) => setTree({ web: new Web(rules), caps: rules.caps }), () => undefined); // prettier-ignore
      getWheel().then(setWheel, () => undefined);
    };
    load();
    return client.on("map", load); // the content was edited
  }, [client]);
  const { sheet, passives, augments, kinds } = client;
  const lines = useMemo(() => tree && treeLines(tree.web, tree.caps, passives, (id) => kinds.get(augments.get(id) ?? "")?.gem?.armor), [tree, passives, augments, kinds]);
  if (!sheet) return null;
  const key = wheel && client.line.find((name) => name in wheel.classes);
  const slices = wheel && key ? progress(wheel, wheel.classes[key], sheet.wheel) : [];
  const filled = slices.reduce((sum, { points }) => sum + points, 0);
  return (
    <div className="bonuses">
      {lines && (
        <Part name="Tree" spent={passives.size} all={sheet.passives}>
          <Lines lines={lines} />
          {!lines.length && <p className="muted">Nothing learned yet</p>}
        </Part>
      )}
      {slices.length > 0 && (
        <Part name="Wheel" spent={filled} all={filled + sheet.wheel_points}>
          <Lines
            lines={slices
              .filter(({ quarters }) => quarters)
              .flatMap(({ attribute, quarters, effect, percent, spell }) => [
                { ...short(effect, "", percent), text: `${capital(attribute)}: ${quarters} of ${QUARTERS} quarters` },
                ...(quarters === QUARTERS ? [{ name: spell.name, value: "Spell", text: spell.description }] : []),
              ])}
          />
          {slices.every(({ quarters }) => !quarters) && <p className="muted">No quarter is full yet</p>}
        </Part>
      )}
    </div>
  );
}
