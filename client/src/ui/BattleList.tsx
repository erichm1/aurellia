import { type MouseEvent, useEffect, useRef, useState } from "react";
import { type BattleOptions, SORTS, steps } from "../game/battle";
import type { Entity, GameClient } from "../game/GameClient";
import { strainColor } from "../game/strains";
import { Skull } from "./Skull";
import { LookView } from "./LookView";
import { useClientEvents } from "./useClient";

const REFRESH_MS = 250; // distances change with every step
const FILTERS: [key: Exclude<keyof BattleOptions, "sort">, label: string, title: string][] = [
  ["monsters", "Monsters", "monsters"],
  ["players", "Players", "other players"],
  ["group", "Group", "members of your group"],
  ["people", "Town", "the people in town"],
];

const colorOf = (client: GameClient, { info }: Entity) =>
  info.monster ? (strainColor(info) ?? (info.boss ? "#ff7a5c" : "#ffb59c")) : info.npc ? "#9fe0b0" : client.pvp.foes.has(info.id) ? "#ff8f7d" : client.party?.members.some(([id]) => id === info.id) ? "#8fe08a" : "#fff";

/** Which creatures to show, and in which order. */
export function BattleFilters({ client }: { client: GameClient }) {
  const [, refresh] = useState(0);
  const { battle } = client;
  const change = (part: Partial<BattleOptions>) => {
    client.setBattle(part);
    refresh((n) => n + 1);
  };
  return (
    <div className="filters">
      {FILTERS.map(([key, label, title]) => (
        <button key={key} aria-pressed={battle[key]} disabled={key === "group" && !battle.players} title={`${battle[key] ? "Hide" : "Show"} ${title}`} onClick={() => change({ [key]: !battle[key] })}>
          {label}
        </button>
      ))}
      <select aria-label="Order" value={battle.sort} onChange={(event) => (change({ sort: event.target.value as BattleOptions["sort"] }), event.target.blur())}>
        {Object.entries(SORTS).map(([key, label]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Everything around you. A click on a monster attacks it, another click stops. */
export function BattleList({ client }: { client: GameClient }) {
  useClientEvents(client, "others", "target", "party", "pvp");
  const [, refresh] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => refresh((n) => n + 1), REFRESH_MS);
    return () => {
      clearInterval(timer);
      client.pointed = null;
    };
  }, [client]);
  const before = useRef<Entity | null>(null); // whom you attacked before the first of two buttons went down
  const press = (event: MouseEvent, entity: Entity) => {
    const { info } = entity;
    if (event.buttons === 3) {
      if (event.button === 2 && !info.npc) client.setTarget(before.current);
      client.look(entity);
    } else if (event.button !== 0) return;
    else if (client.aiming) client.castAt(info.x, info.y);
    else {
      before.current = client.target;
      if (info.npc) client.talk(info.id);
      else client.pick(entity);
    }
  };
  const here = client.position();
  const list = client.around();
  return (
    <>
      {!list.length && <small className="muted">Nobody is near.</small>}
      <ul>
        {list.map((entity) => {
          const { info } = entity;
          const attacked = client.target === entity;
          const far = steps(info, here);
          return (
            <li key={info.id}>
              <button
                aria-pressed={attacked}
                className={info.monster ? "foe" : ""}
                title={info.npc ? `Talk to ${info.name}` : info.monster || client.fair(entity) ? (attacked ? `Stop attacking ${info.name}` : `Attack ${info.name}`) : `Select ${info.name}`}
                // On press rather than on release: the list may move in between.
                onMouseDown={(event) => press(event, entity)}
                onContextMenu={(event) => event.preventDefault()}
                onKeyDown={(event) => (event.key === "Enter" || event.key === " ") && (event.preventDefault(), event.stopPropagation(), info.npc ? client.talk(info.id) : client.pick(entity))}
                onMouseEnter={() => (client.pointed = entity)}
                onMouseLeave={() => client.pointed === entity && (client.pointed = null)}
              >
                <LookView look={info.look} fine />
                <span>
                  <span className="who" style={{ color: colorOf(client, entity) }}>
                    <Skull kind={info.skull} />
                    {info.name}
                  </span>
                  {!info.npc && (
                    <span className={`life ${info.hp > 600 ? "" : info.hp > 250 ? "hurt" : "dying"}`}>
                      <span style={{ width: `${info.hp / 10}%` }} />
                    </span>
                  )}
                </span>
                <small title={`Level ${info.level}, ${far} ${far === 1 ? "step" : "steps"} away`}>{info.npc ? "" : info.level}</small>
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}
