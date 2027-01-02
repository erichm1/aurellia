import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { type Deaths, getDeaths, type Kills } from "../net/api";
import { ATTRIBUTE_CAP, ATTRIBUTES, SKILLS } from "../net/protocol";
import { enchantEffect, LEECHES, powerText } from "./tiers";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { amount } from "./words";

const EFFECTS = [
  "Sword, axe and club damage",
  "Bow damage",
  "Spell and wand damage, healing, mana",
  "Health",
  "Damage taken, half as effective against magic",
  "Critical hit chance",
];

/** How long the server may take until a death is stored. */
const STORED_MS = 2000;

/** Who killed you, when, where and what it cost, the latest first, and likewise the players you killed. */
function DeathList({ client }: { client: GameClient }) {
  const [deaths, setDeaths] = useState<(Deaths & { kills: Kills }) | null>(null);
  const { id } = client.me.info;
  useEffect(() => {
    const load = () => void getDeaths(id).then(setDeaths, () => undefined);
    let timer = 0;
    load();
    const stop = client.on("died", () => {
      timer = window.setTimeout(load, STORED_MS);
    });
    return () => {
      stop();
      clearTimeout(timer);
    };
  }, [client, id]);
  if (!deaths) return null;
  return (
    <>
      <h3>
        Deaths <small>{amount(deaths.count)}</small>
      </h3>
      {!deaths.count && <p className="muted">None since deaths are being written down.</p>}
      <ul className="deaths">
        {deaths.latest.map((it) => (
          <li key={it.died_at}>
            <small>{new Date(it.died_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</small>
            <span>
              Killed at level {amount(it.level)} by <strong>{it.killer}</strong>
              {it.map && ` in ${it.map}`}
            </span>
            <small className="muted">{it.xp_lost ? `Lost ${amount(it.xp_lost)} experience${it.levels_lost ? ` and ${amount(it.levels_lost)} level${it.levels_lost > 1 ? "s" : ""}` : ""}` : "Lost nothing"}</small>
          </li>
        ))}
      </ul>
      {deaths.count > deaths.latest.length && <small className="muted">The latest {deaths.latest.length}.</small>}
      {(deaths.kills.count > 0 || client.pvp.world !== "OFF") && (
        <h3>
          Players killed <small>{amount(deaths.kills.count)}</small>
        </h3>
      )}
      <ul className="deaths">
        {deaths.kills.latest.map((it) => (
          <li key={it.killed_at}>
            <small>{new Date(it.killed_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</small>
            <span>
              Killed <strong>{it.victim}</strong> at level {amount(it.level)}
              {it.map && ` in ${it.map}`}
            </span>
            <small className={it.unjust ? "bad" : "muted"}>{it.unjust ? "Not justified" : it.xp ? `Gained ${amount(it.xp)} experience` : "Gained nothing"}</small>
          </li>
        ))}
      </ul>
      {deaths.kills.count > deaths.kills.latest.length && <small className="muted">The latest {deaths.kills.latest.length}.</small>}
    </>
  );
}

export function CharacterWindow({ client, onClose, onWheel }: { client: GameClient; onClose: () => void; onWheel: () => void }) {
  useClientEvents(client, "sheet");
  const sheet = client.sheet;
  if (!sheet) return null;
  const used = sheet.attributes.reduce((sum, value) => sum + value, 0);
  return (
    <Window title="Character" onClose={onClose}>
      <p>
        Level {sheet.level} {sheet.class}
        {sheet.vip[0] > 0 && <span className="vip"> VIP {sheet.vip[0]}</span>}
        {sheet.ascension > 0 && <span className="bonus"> Ascended {["once", "twice"][sheet.ascension - 1] ?? `${sheet.ascension} times`}</span>}
      </p>
      <h3>
        Attributes{" "}
        <small>
          {amount(used)} of {amount(ATTRIBUTE_CAP)} used, {amount(sheet.points)} to spend
        </small>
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
                  {value + sheet.bonuses[i] > ATTRIBUTE_CAP ? (
                    <span className="bonus" title={`${value} of your own and ${sheet.bonuses[i]} from what you wear, but no more than ${ATTRIBUTE_CAP} count`}>
                      {" "}
                      {value < ATTRIBUTE_CAP && `+${ATTRIBUTE_CAP - value} `}
                      limit
                    </span>
                  ) : (
                    sheet.bonuses[i] !== 0 && <span className="bonus"> {sheet.bonuses[i] > 0 ? "+" : ""}{sheet.bonuses[i]}</span>
                  )}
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
          All six together can have {amount(ATTRIBUTE_CAP)} points. What your equipment adds comes on top, but no attribute counts for more than {amount(ATTRIBUTE_CAP)}. Points above 1,000 in one count half,
          and above 2,000 a quarter.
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
            if (name === "Fist" && !client.line.includes("monk")) return null;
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
      <DeathList client={client} />
    </Window>
  );
}
