import { useEffect, useMemo, useState } from "react";
import { AUTO, type Bot, OWN, type Settings } from "../game/bot";
import { type Cave, caves, places, suits } from "../game/caves";
import type { GameClient } from "../game/GameClient";
import { RARITIES } from "./tiers";
import { QuestChoice } from "./QuestChoice";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

/** Re-renders when the bot does something else, and every second while it runs. */
export function useBot(bot: Bot): void {
  const [, refresh] = useState(0);
  useEffect(() => {
    const again = () => refresh((n) => n + 1);
    const stop = bot.onChange(again);
    const timer = setInterval(() => bot.running && again(), 1000);
    return () => {
      stop();
      clearInterval(timer);
    };
  }, [bot]);
}

const TITLES = { off: "", walk: "", route: "Cavebot", hunt: "Automatic cavebot", quests: "Automatic quests", stair: "Endless Stair" };

function Earned({ bot }: { bot: Bot }) {
  const { xp, gold, minutes } = bot.earned;
  const hourly = (value: number) => Math.round((value / Math.max(1, minutes)) * 60).toLocaleString("en");
  return (
    <small>
      {Math.floor(minutes)} min, {bot.kills} kills, {hourly(xp)} xp/h, {hourly(gold)} gold/h
    </small>
  );
}

/** What it is doing now. Always in view, so that nobody forgets that it is on. */
export function BotBar({ bot }: { bot: Bot }) {
  useBot(bot);
  const [hidden, setHidden] = useState("");
  if (!bot.running && (!bot.doing || bot.doing === hidden)) return null;
  return (
    <div className="panel botbar" role="status">
      <span>
        {bot.running && TITLES[bot.mode] && <strong>{TITLES[bot.mode]}: </strong>}
        {bot.doing}
      </span>
      {bot.running && bot.mode !== "walk" && <Earned bot={bot} />}
      <button onClick={() => (bot.running ? bot.stop("") : setHidden(bot.doing))}>{bot.running ? "Stop" : "Close"}</button>
    </div>
  );
}

function Percent({ label, value, onChange }: { label: string; value: number; onChange: (value: number) => void }) {
  return (
    <label className="amount">
      <span>{label}</span>
      <input type="range" min={0} max={95} step={5} value={value} onChange={(event) => onChange(Number(event.target.value))} />
      <output>{value ? `${value}%` : "never"}</output>
    </label>
  );
}

const Check = ({ label, value, onChange }: { label: string; value: boolean; onChange: (value: boolean) => void }) => (
  <label className="check">
    <input type="checkbox" checked={value} onChange={(event) => onChange(event.target.checked)} /> {label}
  </label>
);

/** How much stronger than you the monsters of a cave may be for you to send the cavebot there. */
const DARING = 4;

/** The places to hunt, with the level each one is for. */
function Caves({ client, bot }: { client: GameClient; bot: Bot }) {
  const { atlas } = client;
  const level = client.sheet?.level ?? 1;
  const { cave: chosen } = bot.settings;
  const all = useMemo(() => (atlas ? caves(atlas) : []), [atlas]);
  const everything = useMemo(() => (atlas ? places(atlas) : []), [atlas]);
  // Shows the cave and its waypoints before it is started.
  useEffect(() => {
    if (atlas && !bot.running) bot.chooseCave();
  }, [atlas, bot, bot.running, chosen, level, bot.settings.floors]);
  const option = (cave: Cave) => (
    <option key={cave.key} value={cave.key} disabled={cave.from > level + DARING}>
      {`${suits(cave, level) ? "★ " : ""}Level ${cave.from} to ${cave.to}: ${cave.name}, ${cave.monsters.join(", ")}`}
    </option>
  );
  return (
    <label>
      Where
      <select value={chosen} disabled={bot.mode === "route"} onChange={(event) => bot.change({ cave: event.target.value })}>
        <option value={AUTO}>The best cave for my level</option>
        <option value={OWN}>My own waypoints</option>
        <optgroup label="Whole places: every floor, every monster, every boss">
          {everything.map((cave) => (
            <option key={cave.key} value={cave.key}>
              {`Level ${cave.from} to ${cave.to}: ${cave.name}, ${cave.floors.length > 1 ? `${cave.floors.length} floors, ` : ""}${cave.spawns.length} ${cave.spawns.length === 1 ? "respawn" : "respawns"}`}
            </option>
          ))}
        </optgroup>
        <optgroup label="Caves">{all.filter((cave) => cave.underground).map(option)}</optgroup>
        <optgroup label="Out in the open">{all.filter((cave) => !cave.underground).map(option)}</optgroup>
      </select>
    </label>
  );
}

type Tab = "route" | "hunt" | "quests" | "stair" | "rules";

export function BotWindow({ client, bot, onClose }: { client: GameClient; bot: Bot; onClose: () => void }) {
  useBot(bot);
  useClientEvents(client, "atlas", "sheet", "board");
  const [tab, setTab] = useState<Tab>(bot.running && bot.mode !== "walk" ? (bot.mode as Tab) : "route");
  const { settings } = bot;
  const set = (changes: Partial<Settings>) => bot.change(changes);
  useEffect(() => {
    if (!client.atlas) client.loadAtlas().catch(() => undefined);
  }, [client]);
  const maps = client.atlas?.guide.maps ?? [];
  if (client.atlas && !client.atlas.guide.bots) {
    return (
      <Window title="Bots" onClose={onClose}>
        <p>This server does not allow bots.</p>
      </Window>
    );
  }
  const mode = tab === "rules" ? null : tab;
  const button = mode && (
    <div className="buttons">
      {bot.mode === mode ? (
        <button className="primary" onClick={() => bot.stop("")}>
          Stop
        </button>
      ) : (
        <button className="primary" disabled={mode === "route" && !bot.route.length} onClick={() => bot.start(mode)}>
          Start
        </button>
      )}
    </div>
  );
  const level = client.sheet?.level ?? 1;
  const spells = [...client.spells.values()].filter((spell) => spell.level_required <= level && client.mastered(spell) && ["DAMAGE", "HEAL", "RAISE", "BURST"].includes(spell.effect));
  const hastes = [...client.spells.values()].filter((spell) => spell.level_required <= level && client.mastered(spell) && spell.effect === "HASTE").sort((a, b) => b.level_required - a.level_required);
  const haste = hastes.find(({ key }) => key === settings.haste);
  const near = client.atlas ? [...new Set(Object.values(client.atlas.guide.monsters).filter((m) => !m.boss && m.xp).sort((a, b) => a.level - b.level).map((m) => m.name))] : []; // prettier-ignore
  const toggle = (list: string[], key: string, on: boolean) => (on ? list.filter((other) => other !== key) : [...list, key]);
  return (
    <Window title="Bots" className="bots" onClose={onClose}>
      <div className="tabs five" role="tablist">
        {(
          [
            ["route", "Cavebot"],
            ["hunt", "Automatic"],
            ["quests", "Quests"],
            ["stair", "Stair"],
            ["rules", "Rules"],
          ] as const
        ).map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </div>
      {tab === "route" && (
        <>
          <p>Goes to a cave for your level, walks its waypoints round and round, and fights what it meets. When you outgrow the cave, it picks the next one.</p>
          <Caves client={client} bot={bot} />
          {settings.cave !== OWN && !bot.cave?.whole && (
            <Check label="Walk all floors and fight everything there that I can beat" value={settings.floors} onChange={(floors) => set({ floors })} />
          )}
          {settings.cave !== OWN && (
            <p>
              {bot.cave
                ? bot.cave.whole
                  ? `${bot.cave.name}: everything from level ${bot.cave.from} to ${bot.cave.to}, and you are level ${level}.`
                  : `${bot.cave.name}: ${bot.cave.monsters.join(", ")}. For level ${bot.cave.from} to ${bot.cave.to}, and you are level ${level}.`
                : client.atlas
                  ? "There is no way there for you yet."
                  : "Looking at the map…"}
            </p>
          )}
          {settings.cave !== OWN && bot.cave && !bot.route.length && <p>{bot.obstacle(bot.cave)}</p>}
          {bot.cave?.whole && bot.route.length > 0 && bot.cave.to > level + DARING && (
            <p className="muted">It fights everything there, also what is far too strong for you, up to level {bot.cave.to}. You will probably die.</p>
          )}
          {bot.route.length > 0 && bot.closedFloors.length > 0 && (
            <details>
              <summary>{bot.closedFloors.length === 1 ? "One floor is closed" : `${bot.closedFloors.length} floors are closed`} to you now</summary>
              {bot.closedFloors.map(({ slot, why }) => (
                <div key={slot}>
                  {maps.find((map) => map.slot === slot)?.name}: {why || "There is no way there."}
                </div>
              ))}
            </details>
          )}
          {button}
          <div className="buttons">
            <button disabled={bot.mode === "route" && settings.cave !== OWN} onClick={() => bot.addWaypoint(client.here())}>Add where I stand</button>
            <button aria-pressed={bot.recording} onClick={() => bot.record(!bot.recording)}>
              {bot.recording ? "Stop recording" : "Record my way"}
            </button>
            <button
              className="quiet"
              hidden={settings.cave !== OWN}
              disabled={!settings.waypoints.length}
              onClick={() => confirm("Delete all waypoints?") && set({ waypoints: [] })}
            >
              Delete all
            </button>
          </div>
          {settings.cave === OWN && !settings.waypoints.length && <p className="muted">There are no waypoints. You can also set them on the map (M).</p>}
          {settings.cave !== OWN && bot.route.length > 0 && (
            <button
              className="link"
              disabled={bot.mode === "route"}
              onClick={() => (!settings.waypoints.length || confirm("Replace your own waypoints with these?")) && set({ cave: OWN, waypoints: bot.route })}
            >
              Change these waypoints
            </button>
          )}
          <ol className="rows stops">
            {settings.cave !== OWN &&
              bot.route.map((stop, i) => (
                <li key={i} className={bot.mode === "route" && bot.stopNumber === i ? "active" : ""}>
                  <span>{i + 1}</span>
                  <span>
                    {maps.find(({ slot }) => slot === stop.slot)?.name ?? "Map"} {stop.x}, {stop.y}
                  </span>
                </li>
              ))}
            {settings.cave === OWN && settings.waypoints.map((stop, i) => (
              <li key={i} className={bot.mode === "route" && bot.stopNumber === i ? "active" : ""}>
                <span>{i + 1}</span>
                <span>
                  {maps.find(({ slot }) => slot === stop.slot)?.name ?? "Map"} {stop.x}, {stop.y}
                </span>
                <label>
                  stay{" "}
                  <input
                    type="number"
                    min={0}
                    max={600}
                    value={stop.stay}
                    aria-label={`Seconds to stay at waypoint ${i + 1}`}
                    onChange={(event) =>
                      set({ waypoints: settings.waypoints.with(i, { ...stop, stay: Math.min(600, Math.max(0, Math.round(Number(event.target.value)) || 0)) }) })
                    }
                  />{" "}
                  s
                </label>
                <button aria-label={`Move waypoint ${i + 1} up`} disabled={!i} onClick={() => set({ waypoints: settings.waypoints.with(i, settings.waypoints[i - 1]).with(i - 1, stop) })}>
                  ↑
                </button>
                <button aria-label={`Delete waypoint ${i + 1}`} onClick={() => set({ waypoints: settings.waypoints.toSpliced(i, 1) })}>
                  ×
                </button>
              </li>
            ))}
          </ol>
        </>
      )}
      {tab === "hunt" && (
        <>
          <p>
            Looks for the best hunting ground for your level, walks there by itself and moves on when you have outgrown it. After dying it picks something easier.
          </p>
          {button}
          {bot.mode === "hunt" && bot.ground && (
            <p>
              Hunting ground: {maps.find(({ slot }) => slot === bot.ground!.slot)?.name}, with {bot.ground.names.join(", ")}, up to level {bot.ground.level}.
            </p>
          )}
        </>
      )}
      {tab === "quests" && (
        <>
          <p>Accepts quests, does them and gets the rewards. If a quest is still too hard, it trains until you are strong enough. If a quest, a boss or a dungeon is not available yet, it does another quest first, or hunts until it can go on.</p>
          {button}
          <QuestChoice client={client} chosen={settings.quests} onChange={(quests) => set({ quests })} />
          {!settings.quests.length && <Check label="Also try quests that need a boss or a dungeon" value={settings.bosses} onChange={(bosses) => set({ bosses })} />}
          <small className="muted">Bosses usually take a group. Alone you will often die.</small>
        </>
      )}
      {tab === "stair" && (
        <>
          <p>
            Climbs the Endless Stair by itself: it walks to the portal, clears room after room and goes on. After a fall it recovers, buys what it needs in town and begins again. Falling there costs
            nothing, so it also goes on when "Go on after dying" is off.
          </p>
          <label className="amount">
            Leave and begin again after room
            <input type="number" min={0} max={9999} value={settings.lastRoom} onChange={(event) => set({ lastRoom: Math.min(9999, Math.max(0, Math.round(Number(event.target.value)) || 0)) })} />
          </label>
          <small className="muted">{settings.lastRoom ? `It clears ${settings.lastRoom === 1 ? "one room" : `${settings.lastRoom} rooms`}, walks out and starts from the first one.` : "0 means it goes on until it falls."}</small>
          {button}
          {bot.mode === "stair" && (
            <dl className="pairs">
              <dt>Room now</dt>
              <dd>{bot.roomNumber || "–"}</dd>
              <dt>Cleared since you started</dt>
              <dd>{bot.topRoom ? `up to room ${bot.topRoom}` : "none yet"}</dd>
              <dt>Falls</dt>
              <dd>{bot.falls}</dd>
            </dl>
          )}
          {!!client.board?.endurance && <p>{Math.max(client.board.endurance.best, bot.topRoom) ? `Your best: room ${Math.max(client.board.endurance.best, bot.topRoom)}.` : "You have not cleared a room yet."}</p>}
        </>
      )}
      {tab === "rules" && (
        <div className="rules">
          <Percent label="Heal below" value={settings.heal} onChange={(heal) => set({ heal })} />
          <Percent label="Drink mana below" value={settings.mana} onChange={(mana) => set({ mana })} />
          <Percent label="Go home below" value={settings.retreat} onChange={(retreat) => set({ retreat })} />
          <Check label="Step out of marked attacks" value={settings.dodge} onChange={(dodge) => set({ dodge })} />
          <small className="muted">{settings.dodge ? "It leaves the marked ground and waits until it is safe. That is slower, but helps against bosses." : "It goes straight on and keeps fighting, even if it is hit."}</small>
          <Check label="Pick up loot" value={settings.loot} onChange={(loot) => set({ loot })} />
          <Check label="Walk to town to sell loot and buy supplies" value={settings.trips} onChange={(trips) => set({ trips })} />
          {settings.trips && (
            <label className="amount">
              Potions of each kind to buy
              <input type="number" min={0} max={500} value={settings.stock} onChange={(event) => set({ stock: Math.min(500, Math.max(0, Math.round(Number(event.target.value)) || 0)) })} />
            </label>
          )}
          {settings.trips && (
            <>
              <Check label="Buy more backpacks when they are full, up to the limit" value={settings.packs} onChange={(packs) => set({ packs })} />
              <Check label="Sell everything that is not locked or better than what you wear" value={settings.everything} onChange={(everything) => set({ everything })} />
              {settings.everything && (
                <label className="amount">
                  With full backpacks
                  <select value={settings.town ? "town" : "here"} onChange={(event) => set({ town: event.target.value === "town" })}>
                    <option value="here">Sell at once, on the spot</option>
                    <option value="town">Walk to town and sell there</option>
                  </select>
                </label>
              )}
            </>
          )}
          {settings.trips && !settings.everything && (
            <>
              <label className="amount">
                Sell equipment it finds, up to
                <select value={settings.rarity} onChange={(event) => set({ rarity: Number(event.target.value) })}>
                  {RARITIES.map((name, i) => (
                    <option key={name} value={i}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
              <Check label="Keep what craftsmen can use" value={settings.materials} onChange={(materials) => set({ materials })} />
            </>
          )}
          <small className="muted">
            {settings.everything
              ? `${settings.town ? "In town it gets the full price, but the way costs time." : `On the spot it gets ${client.autosell.percent}% of the price and goes on at once.`} Gems, treasures and improved things go too: lock what you want to keep. It only leaves itself what is better than what you wear, the potions and ammunition set above, keys, and what the quests want that it does.`
              : settings.materials
              ? "It only sells what it found itself, and nothing that a craftsman or a quest could use."
              : "It sells what it finds. It keeps gems, improved things, keys, what a quest still needs, and equipment that you had before or are not ready for."}
          </small>
          <Check label="Go on after dying, up to 3 times" value={settings.goOn} onChange={(goOn) => set({ goOn })} />
          <h3>Spells</h3>
          <div className="amount haste">
            <span className={`item-slot ${haste ? "" : "none"}`} aria-hidden="true">
              {haste ? <span className="spell-icon" style={{ backgroundPositionX: -32 * haste.icon }} /> : <span className="empty">Haste</span>}
            </span>
            <label>
              Haste spell to keep going
              <select value={haste?.key ?? ""} onChange={(event) => set({ haste: event.target.value })}>
                <option value="">None</option>
                {hastes.map((spell) => (
                  <option key={spell.key} value={spell.key}>
                    {spell.name}, {spell.mana_cost} mana, {spell.duration_ms / 1000} s
                  </option>
                ))}
              </select>
            </label>
          </div>
          {spells.map((spell) => (
            <Check key={spell.key} label={spell.name} value={!settings.skip.includes(spell.key)} onChange={(on) => set({ skip: toggle(settings.skip, spell.key, on) })} />
          ))}
          <label className="amount">
            Spells that hit an area, for this many monsters
            <input type="number" min={1} max={9} value={settings.crowd} onChange={(event) => set({ crowd: Math.min(9, Math.max(1, Math.round(Number(event.target.value)) || 1)) })} />
          </label>
          <details>
            <summary>Monsters to attack</summary>
            {near.map((name) => (
              <Check key={name} label={name} value={!settings.avoid.includes(name)} onChange={(on) => set({ avoid: toggle(settings.avoid, name, on) })} />
            ))}
          </details>
        </div>
      )}
    </Window>
  );
}
