import { useEffect, useState } from "react";
import { isArea } from "../game/caster";
import type { GameClient } from "../game/GameClient";
import { type Below, type Helper, type HelperSettings, ORDERS } from "../game/helper";
import { plainName } from "../game/strains";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

/** Re-renders when a setting of the helper changes, and now and then, because the cavebot may start or stop. */
function useHelper(helper: Helper): void {
  const [, refresh] = useState(0);
  useEffect(() => {
    const again = () => refresh((n) => n + 1);
    const stop = helper.onChange(again);
    const timer = setInterval(again, 1000);
    return () => {
      stop();
      clearInterval(timer);
    };
  }, [helper]);
}

const PARTS: [key: "healing" | "targeting" | "shooting", label: string, title: string][] = [
  ["healing", "Heal", "healing, potions and haste"],
  ["targeting", "Target", "choosing whom you attack"],
  ["shooting", "Spells", "casting attack spells"],
];

/** Always in view while it is on, with a switch for each part. */
export function HelperBar({ helper, onOpen }: { helper: Helper; onOpen: () => void }) {
  useHelper(helper);
  const { settings } = helper;
  if (!settings.on || helper.waiting) return null;
  return (
    <div className="panel botbar helperbar" role="status">
      <button className="link" onClick={onOpen} title="Settings of the helper">
        Helper
      </button>
      {PARTS.map(([key, label, title]) => (
        <button key={key} aria-pressed={settings[key]} title={`${settings[key] ? "Stop" : "Start"} ${title}`} onClick={() => helper.change({ [key]: !settings[key] })}>
          {label}
        </button>
      ))}
      <button onClick={() => helper.change({ on: false })}>Stop</button>
    </div>
  );
}

interface RuleProps {
  label: string;
  rule: Below;
  /** What to choose from, the best first. */
  choices: { key: string; name: string }[];
  best: string;
  of: "health" | "mana";
  onChange: (rule: Below) => void;
}

/** One line: whether, what, and below how many percent. */
function Rule({ label, rule, choices, best, of, onChange }: RuleProps) {
  return (
    <div className={`helper-rule ${rule.on ? "" : "off"}`}>
      <label className="check">
        <input type="checkbox" checked={rule.on} onChange={(event) => onChange({ ...rule, on: event.target.checked })} /> {label}
      </label>
      <select aria-label={`${label}: which`} value={choices.some(({ key }) => key === rule.key) ? rule.key : ""} onChange={(event) => onChange({ ...rule, key: event.target.value })}>
        <option value="">{best}</option>
        {choices.map(({ key, name }) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
      <label className="amount">
        below
        <input type="number" min={1} max={99} value={rule.below} aria-label={`${label}: below how many percent of ${of}`} onChange={(event) => onChange({ ...rule, below: Math.min(99, Math.max(1, Math.round(Number(event.target.value)) || 1)) })} />%
      </label>
    </div>
  );
}

type Tab = (typeof PARTS)[number][0];

/** Healing, attacking and casting by itself while you walk. */
export function HelperWindow({ client, helper, onClose }: { client: GameClient; helper: Helper; onClose: () => void }) {
  useHelper(helper);
  useClientEvents(client, "sheet", "others", "atlas", "pvp");
  const [tab, setTab] = useState<Tab>("healing");
  useEffect(() => {
    if (!client.atlas) client.loadAtlas().catch(() => undefined);
  }, [client]);
  const { settings } = helper;
  const set = (changes: Partial<HelperSettings>) => helper.change(changes);
  if (client.atlas && !client.atlas.guide.bots) {
    return (
      <Window title="Helper" onClose={onClose}>
        <p>This server does not allow bots, and the helper is one.</p>
      </Window>
    );
  }
  const shots = helper.shots();
  const order = shots.map(({ shot }) => shot);
  const near = [...client.others.values()].filter(({ info }) => info.monster && !info.dummy).map(({ info }) => plainName(info));
  const names = [...new Set([...settings.avoid, ...near])].sort();
  const hastes = helper.hastes();
  const check = (label: string, key: "bosses" | "rivals" | "wake") => (
    <label className="check">
      <input type="checkbox" checked={settings[key]} onChange={(event) => set({ [key]: event.target.checked })} /> {label}
    </label>
  );
  return (
    <Window title="Helper" className="bots helper" onClose={onClose}>
      <p>You walk, and it heals you, chooses whom you attack and casts your spells. While the cavebot runs it waits, because that does all of it by its own rules.</p>
      <div className="buttons">
        <button className="primary" onClick={() => set({ on: !settings.on })}>
          {settings.on ? "Stop" : "Start"}
        </button>
        {helper.waiting && <small>Waiting for the cavebot</small>}
      </div>
      <div className="tabs three" role="tablist">
        {PARTS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>
            {key === "healing" ? "Healing" : label}
          </button>
        ))}
      </div>
      <label className="check part">
        <input type="checkbox" checked={settings[tab]} onChange={(event) => set({ [tab]: event.target.checked })} />{" "}
        {tab === "healing" ? "Heal and drink by itself" : tab === "targeting" ? "Choose whom to attack by itself" : "Cast attack spells by itself"}
      </label>
      {tab === "healing" && (
        <div className="rules">
          <Rule label="Healing spell" rule={settings.heal} choices={helper.healers()} best="Strongest" of="health" onChange={(heal) => set({ heal })} />
          <Rule label="Emergency spell" rule={settings.rescue} choices={helper.healers()} best="Strongest" of="health" onChange={(rescue) => set({ rescue })} />
          <Rule label="Health potion" rule={settings.potion} choices={helper.drinks("HEAL")} best="Best fit" of="health" onChange={(potion) => set({ potion })} />
          <Rule label="Mana potion" rule={settings.mana} choices={helper.drinks("MANA")} best="Best fit" of="mana" onChange={(mana) => set({ mana })} />
          {helper.friendly().length > 0 && <Rule label="Heal my group" rule={settings.friend} choices={helper.friendly()} best="Strongest" of="health" onChange={(friend) => set({ friend })} />}
          {hastes.length > 0 && (
            <label className="amount">
              <span>Keep haste going</span>
              <select value={hastes.some(({ key }) => key === settings.haste) ? settings.haste : ""} onChange={(event) => set({ haste: event.target.value })}>
                <option value="">None</option>
                {hastes.map(({ key, name }) => (
                  <option key={key} value={key}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      )}
      {tab === "targeting" && (
        <div className="rules">
          <label className="amount">
            <span>Attack first</span>
            <select value={settings.order} onChange={(event) => set({ order: event.target.value as HelperSettings["order"] })}>
              {Object.entries(ORDERS).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="amount">
            <span>Up to so many steps away</span>
            <input type="number" min={1} max={9} value={settings.reach} onChange={(event) => set({ reach: Math.min(9, Math.max(1, Math.round(Number(event.target.value)) || 1)) })} />
          </label>
          {check("Also bosses", "bosses")}
          {client.pvp.world !== "OFF" && check("Hit back at players who attack me", "rivals")}
          <small className="muted">What you choose yourself it leaves alone, and after Escape it waits a moment. With Chase on you also walk after them.</small>
          {names.length > 0 && <h3>Leave alone</h3>}
          {names.map((name) => (
            <label key={name} className="check">
              <input type="checkbox" checked={settings.avoid.includes(name)} onChange={(event) => set({ avoid: event.target.checked ? [...settings.avoid, name] : settings.avoid.filter((other) => other !== name) })} /> {name}
            </label>
          ))}
        </div>
      )}
      {tab === "shooting" && (
        <div className="rules">
          <label className="amount">
            <span>Only above so much mana</span>
            <input type="range" min={0} max={95} step={5} value={settings.spare} onChange={(event) => set({ spare: Number(event.target.value) })} />
            <output>{settings.spare}%</output>
          </label>
          {!!client.sheet?.servants && check("Wake corpses as servants", "wake")}
          <h3>Spells, the first that is ready</h3>
          {!shots.length && <p className="muted">You know no attack spells yet.</p>}
          <ol className="rows shots">
            {shots.map(({ spell, shot }, i) => (
              <li key={spell.key}>
                <label className="check">
                  <input type="checkbox" checked={shot.on} onChange={(event) => set({ shots: order.with(i, { ...shot, on: event.target.checked }) })} /> {spell.name}
                </label>
                {isArea(spell) && (
                  <label title="It hits an area: how many monsters it should hit at once">
                    from <input type="number" min={1} max={9} value={shot.many} onChange={(event) => set({ shots: order.with(i, { ...shot, many: Math.min(9, Math.max(1, Math.round(Number(event.target.value)) || 1)) }) })} /> monsters
                  </label>
                )}
                <button aria-label={`Move ${spell.name} up`} disabled={!i} onClick={() => set({ shots: order.with(i, order[i - 1]).with(i - 1, shot) })}>
                  ↑
                </button>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Window>
  );
}
