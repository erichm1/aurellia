// Every spell of your class: what it looks like, what to say, and what it needs.
import type { GameClient } from "../game/GameClient";
import type { Spell } from "../net/api";
import { SKILLS } from "../net/protocol";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount, capital } from "./words";

const MAGIC = SKILLS.indexOf("Magic");

interface Props {
  client: GameClient;
  spells: Spell[];
  onClose: () => void;
}

export function SpellWindow({ client, spells, onClose }: Props) {
  useClientEvents(client, "sheet");
  const level = client.sheet?.level ?? 1;
  const magic = client.sheet?.skills[MAGIC][0] ?? 0;
  return (
    <Window title="Spells" className="spells" onClose={onClose}>
      <p>
        <small>You learn each spell by yourself as soon as you have its level, and it goes onto a free button of the action bar. You can also say its words in the chat, on the tab All.</small>
      </p>
      <table>
        <thead>
          <tr>
            <th colSpan={2}>Spell</th>
            <th>Words</th>
            <th className="number">Level</th>
            <th className="number">Mana</th>
          </tr>
        </thead>
        <tbody>
          {spells.map((spell) => {
            const mastered = client.mastered(spell);
            const known = level >= spell.level_required && magic >= spell.magic_required && mastered;
            return (
              <tr key={spell.key} className={known ? "" : "locked"}>
                <td>
                  <span className={`spell-icon ${known ? "" : "locked"}`} style={{ backgroundPositionX: -32 * spell.icon }} />
                </td>
                <td>
                  {spell.name}
                  <small>{spell.description}</small>
                  {!mastered && <small className="bad">Ultimate: fill {capital(spell.mastery)} on the wheel</small>}
                </td>
                <td>{spell.words && <code>{spell.words}</code>}</td>
                <td className={`number ${level < spell.level_required ? "bad" : ""}`}>
                  {spell.level_required}
                  {spell.magic_required > 0 && <small className={magic < spell.magic_required ? "bad" : ""}>Magic {spell.magic_required}</small>}
                </td>
                <td className="number">{amount(spell.mana_cost)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Window>
  );
}
