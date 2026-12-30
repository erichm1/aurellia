// The sides of the game with the map, your health, what you wear and the menu, and the panels you opened there or over the game.

import { type ReactNode, useState } from "react";
import { percentText, xpBonus } from "../game/bonus";
import type { Bot } from "../game/bot";
import type { GameClient } from "../game/GameClient";
import type { Character } from "../net/api";
import { SKILLS } from "../net/protocol";
import { AnalyserPanel } from "./AnalyserPanel";
import { BattleFilters, BattleList } from "./BattleList";
import { Block } from "./Block";
import { Bonuses } from "./Bonuses";
import { Bar } from "./Hud";
import { BackpacksPanel, InventoryPanel } from "./InventoryWindow";
import { type DockName, type LayoutControl, onSide, type PanelName } from "./layout";
import { MiniMap } from "./MapWindow";
import { packLabel, PackPanel, panelOf } from "./PackPanels";
import { isStaff } from "./StaffWindow";
import { TrackerPanel } from "./TrackerPanel";
import { useClientEvents } from "./useClient";

function Vitals({ client }: { client: GameClient }) {
  useClientEvents(client, "vitals");
  const [hp, maxHp, mp, maxMp, , safe] = client.vitals;
  return (
    <div className="vitals">
      <Bar kind="hp" value={hp} max={maxHp} label={`${hp} / ${maxHp}`} />
      <Bar kind="mp" value={mp} max={maxMp} label={`${mp} / ${maxMp}`} />
      <small className={safe ? "safe" : "muted"}>{safe ? "Safe zone" : "Monsters may attack here"}</small>
    </div>
  );
}

function SkillsPanel({ client, onMore }: { client: GameClient; onMore: () => void }) {
  useClientEvents(client, "sheet", "party");
  const { sheet } = client;
  if (!sheet) return null;
  const bonus = xpBonus(sheet, client.party, Date.now() / 1000);
  const [earned, needed] = [sheet.xp - sheet.xp_from, Math.max(1, sheet.xp_to - sheet.xp_from)];
  const advance = Math.floor((10000 * earned) / needed) / 100; // never 100 before the level is there
  const rows: [name: string, value: number, extra: number, percent: number | null][] = [
    ...SKILLS.map((name, i): [string, number, number, number] => [name, sheet.skills[i][0], sheet.skill_bonuses[i], sheet.skills[i][1]]),
    ["Armor", sheet.armor, 0, null],
    ["Life leech %", sheet.powers.LIFE_LEECH ?? 0, 0, null],
    ["Mana leech %", sheet.powers.MANA_LEECH ?? 0, 0, null],
  ];
  return (
    <div className="skills">
      <div className="advance" title={`${earned.toLocaleString("en")} of ${needed.toLocaleString("en")} xp for level ${sheet.level + 1}`}>
        <span>Level {sheet.level}</span>
        <span>{sheet.level + 1}</span>
        <Bar kind="xp" value={earned} max={needed} label={`${advance.toFixed(2)}%`} />
        <small>{(sheet.xp_to - sheet.xp).toLocaleString("en")} xp to go</small>
      </div>
      <dl className="xp-bonus" title="How much more experience you earn than a monster is worth. Marks from the bestiary come on top, for their monster.">
        <div>
          <dt>Bonus XP</dt>
          <dd className={bonus.percent < 0 ? "bad" : "good"}>{percentText(bonus.percent)}</dd>
        </div>
        {bonus.parts.map(([name, value]) => (
          <div key={name} className="muted">
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <dl>
        {rows.map(([name, value, extra, done]) => (
          <div key={name} title={done === null ? undefined : `${100 - done}% to go`}>
            <dt>{name}</dt>
            <dd>
              {value}
              {!!extra && <span className="bonus"> +{extra}</span>}
            </dd>
            {done !== null && (
              <span className="thin">
                <span style={{ width: `${done}%` }} />
              </span>
            )}
          </div>
        ))}
      </dl>
      <Bonuses client={client} />
      <button onClick={onMore}>
        Attributes{sheet.points > 0 && ` (${sheet.points} to spend)`}
      </button>
    </div>
  );
}

export interface MenuEntry {
  label: string;
  /** The key that does the same. */
  shortcut?: string;
  open?: boolean;
  /** Something is waiting for you there. */
  news?: string | false;
  act: () => void;
}

/** One button for each window. It stays pressed in while the window is open. */
function Menu({ entries, online, ping }: { entries: MenuEntry[]; online: number; ping: number | null }) {
  return (
    <>
      <div className="menu">
        {entries.map(({ label, shortcut, open, news, act }) => (
          <button key={label} data-tour={label} onClick={act} aria-pressed={open} title={`${open === undefined ? label : open ? `Close ${label}` : `Open ${label}`}${shortcut ? ` (${shortcut})` : ""}`}>
            {label}
            {news && <span className="unread" aria-label={news} />}
          </button>
        ))}
      </div>
      <small className="muted online">
        {online} online{ping !== null && `, ${ping} ms`}
      </small>
    </>
  );
}

interface Props {
  client: GameClient;
  bot: Bot;
  character: Character;
  layout: LayoutControl;
  entries: MenuEntry[];
  online: number;
  ping: number | null;
  mapOpen: boolean;
  onMap: () => void;
  onAttributes: () => void;
  onBestiary: () => void;
}

export function Sidebars({ client, bot, character, layout, entries, online, ping, mapOpen, onMap, onAttributes, onBestiary }: Props) {
  useClientEvents(client, "guild", "tree", "sheet", "staff", "place", "items", "depot", "trade", "autosell");
  const [selected, setSelected] = useState<number | null>(null);
  const selection = { id: selected, select: (id: number | null) => setSelected((old) => (old === id ? null : id)) };
  const { sheet } = client;
  const left = (sheet?.passives ?? 0) - client.passives.size;
  const menu = entries
    .filter(({ label }) => label !== "Staff" || isStaff(client))
    .map((entry) => ({
      ...entry,
      news: entry.label === "Wheel" ? (sheet?.wheel_points ?? 0) > 0 && `${sheet!.wheel_points} points left` : entry.label === "Tree" ? left > 0 && `${left} points left` : entry.label === "Guild" ? client.guild.invitations.length > 0 && "invitation" : false,
    }));
  const content: Record<Exclude<DockName, "inventory">, [title: string, panel: ReactNode]> = {
    battle: ["Battle", <><BattleFilters client={client} /><BattleList client={client} /></>], // prettier-ignore
    tracker: ["Tracker", <TrackerPanel client={client} onOpen={onBestiary} />],
    backpacks: ["Backpacks", <BackpacksPanel client={client} layout={layout} selection={selection} />],
    analyser: ["Analyser", <AnalyserPanel client={client} />],
    skills: ["Skills", <SkillsPanel client={client} onMore={onAttributes} />],
  };
  const packs = new Map<PanelName, ReturnType<GameClient["packs"]>[number]>(client.packs().map((pack) => [panelOf(pack), pack]));
  const shown = [...layout.open.filter((name) => name !== "inventory"), ...layout.packs.filter((name) => packs.has(name))];
  const panel = (name: PanelName, row: PanelName[], left: boolean) => {
    const pack = packs.get(name);
    const { moving } = layout;
    const spot = moving?.name === name ? { ...moving, height: undefined } : layout.free[name];
    const shared = { layout, name, dock: { name, row, left, spot }, onClose: () => layout.toggle(name, false) };
    if (!pack) {
      const [title, inside] = content[name as keyof typeof content];
      return (
        <Block key={name} {...shared} title={title} className={name}>
          {inside}
        </Block>
      );
    }
    return (
      <Block key={name} {...shared} title={packLabel(client, pack)} className="inventory" onDropItem={(id) => client.putInto(id, pack)}>
        <PackPanel client={client} layout={layout} selection={selection} pack={pack} free={!!spot} />
      </Block>
    );
  };
  const docked = shown.filter((name) => name !== layout.moving?.name);
  const side = (left: boolean) => onSide(layout, docked, left).map((name, _, row) => panel(name, row, left));
  const free = shown.filter((name) => layout.free[name] || name === layout.moving?.name);
  const target = layout.moving?.target;
  /** A panel that is let go of now comes after the last one. */
  const end = (left: boolean) => (target?.left === left && !target.before ? "end" : "");
  const onLeft = side(true);
  return (
    <>
      {onLeft.length > 0 && <aside className={`sidebar left ${end(true)}`}>{onLeft}</aside>}
      {!onLeft.length && target?.left && <div className="left-edge" />}
      <div className="sidebar floating">{free.map((name) => panel(name, [], false))}</div>
      <aside className={`sidebar right ${end(false)}`}>
        <Block layout={layout} name="map" title={client.place?.name || "Map"} className="minimap">
          <MiniMap client={client} bot={bot} open={mapOpen} onOpen={onMap} />
        </Block>
        <Block layout={layout} name="health" title={`${character.name}, ${sheet?.level ?? character.level}`}>
          <Vitals client={client} />
        </Block>
        {layout.open.includes("inventory") && (
          <Block layout={layout} name="inventory" title="Inventory" onClose={() => layout.toggle("inventory", false)}>
            <InventoryPanel client={client} layout={layout} selection={selection} />
          </Block>
        )}
        <Block layout={layout} name="menu" title="Menu">
          <Menu entries={menu} online={online} ping={ping} />
        </Block>
        {side(false)}
      </aside>
    </>
  );
}
