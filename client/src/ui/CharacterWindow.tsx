import type { GameClient } from "../game/GameClient";
import { ATTRIBUTE_CAP, ATTRIBUTES, SKILLS } from "../net/protocol";
import { enchantEffect, LEECHES, powerText } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const EFFECTS = [
  "Sword, axe and club damage",
  "Bow damage",
  "Spell and wand damage, healing, mana",
  "Health",
  "Damage taken, half as effective against magic",
  "Critical hit chance",
];

export function CharacterWindow({ client, onClose, onWheel }: { client: GameClient; onClose: () => void; onWheel: () => void }) {
  useClientEvents(client, "sheet");
  const sheet = client.sheet;
  if (!sheet) return null;
  return (
    <Window title="Character" onClose={onClose}>
      <p>
        Level {sheet.level} {sheet.class}
        {sheet.ascension > 0 && <span className="bonus"> Ascended {["once", "twice"][sheet.ascension - 1] ?? `${sheet.ascension} times`}</span>}
      </p>
      <h3>
        Attributes <small>{sheet.points} points to spend</small>
      </h3>
      <table>
        <tbody>
          {ATTRIBUTES.map((name, i) => {
            const value = sheet.attributes[i];
            const room = Math.min(sheet.points, ATTRIBUTE_CAP - value);
            return (
              <tr key={name}>
                <th scope="row">
                  {name}
                  <small>
                    {EFFECTS[i]}
                    {sheet.scaling[i] !== 1 && `. Worth ${Math.round(sheet.scaling[i] * 100)}% to your class`}
                  </small>
                </th>
                <td className="number">
                  {value}
                  {sheet.bonuses[i] !== 0 && <span className="bonus"> {sheet.bonuses[i] > 0 ? "+" : ""}{sheet.bonuses[i]}</span>}
                </td>
                <td className="steps">
                  {[1, 10, 100, 1000].map((step) => (
                    <button
                      key={step}
                      disabled={room < step}
                      onClick={() => client.spendPoints(i, step)}
                      aria-label={`Add ${step} to ${name}`}
                    >
                      +{step}
                    </button>
                  ))}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        <small>
          The limit is {ATTRIBUTE_CAP}, including what your equipment adds. Points above 1000 count half, and above 2000 a quarter.
        </small>{" "}
        <button className="link" onClick={onWheel}>
          Wheel of destiny{sheet.wheel_points > 0 && ` (${sheet.wheel_points} points)`}
        </button>
      </p>
      <h3>Equipment, pets and the wheel</h3>
      <p>
        Armor {sheet.armor}
        {Object.entries(sheet.resist).map(([element, percent]) => (
          <span key={element}>
            , {element.toLowerCase()} damage {percent > 0 ? "−" : "+"}
            {Math.abs(percent)}%
          </span>
        ))}
      </p>
      <p>
        Life leech {sheet.powers.LIFE_LEECH ?? 0}%, mana leech {sheet.powers.MANA_LEECH ?? 0}% <small className="muted">of your damage</small>
      </p>
      {(Object.values(sheet.powers).some(Boolean) || Object.keys(sheet.added).length > 0) && (
        <ul className="better">
          {Object.entries(sheet.powers).map(([key, percent]) => percent !== 0 && !LEECHES.includes(key) && <li key={key}>{powerText(key, percent)}</li>)}
          {Object.entries(sheet.added).map(([element, percent]) => (
            <li key={element}>{enchantEffect({ effect: "DAMAGE", target: element }, percent)}</li>
          ))}
        </ul>
      )}
      <h3>Skills</h3>
      <table>
        <tbody>
          {SKILLS.map((name, i) => {
            const [level, percent] = sheet.skills[i];
            return (
              <tr key={name}>
                <th scope="row">{name}</th>
                <td className="number">
                  {level}
                  {!!sheet.skill_bonuses[i] && <span className="bonus"> +{sheet.skill_bonuses[i]}</span>}
                </td>
                <td className="progress">
                  <progress value={percent} max={100} aria-label={`${name} progress`} /> {percent}%
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        <small>
          Current rates: experience {sheet.rates[0]}×, skills {sheet.rates[1]}×, magic {sheet.rates[2]}×, loot {sheet.rates[3]}×
        </small>
      </p>
    </Window>
  );
}
