import { useEffect, useState } from "react";
import { canFight } from "../game/pvp";
import { strainColor } from "../game/strains";
import { Skull } from "./Skull";
import type { GameClient } from "../game/GameClient";
import { MEMBER, OFFICER } from "../net/protocol";
import { clock } from "./BossWindow";
import { useClientEvents } from "./useClient";

export function Bar({ kind, value, max, label }: { kind: string; value: number; max: number; label: string }) {
  return (
    <div className={`bar ${kind}`} role="meter" aria-label={kind.toUpperCase()} aria-valuenow={value} aria-valuemax={max}>
      <div style={{ width: `${max ? Math.min(100, (value / max) * 100) : 0}%` }} />
      <span>{label}</span>
    </div>
  );
}

export function TargetFrame({ client, onReport }: { client: GameClient; onReport: (name: string) => void }) {
  useClientEvents(client, "target", "trade", "party", "guild", "pvp");
  const info = client.target?.info;
  if (!info || client.boss() === client.target) return null; // the boss bar shows it already
  const members = client.party?.members ?? [];
  const mayInvite = !members.length || (members[0][0] === client.me.info.id && !members.some(([id]) => id === info.id));
  return (
    <div className="panel target">
      {info.title && <span className="title">{info.title} </span>}
      <Skull kind={info.skull} />
      <strong style={{ color: strainColor(info) }}>{info.name}</strong> {!!info.ascension && <span className="stars">{"★".repeat(info.ascension)} </span>}
      <small>
        Level {info.level}
        {info.guild && ` [${info.guild}]`}
      </small>
      {info.strain && <small className="strain">Hits {info.strain[1]} times as hard</small>}
      <Bar kind="hp" value={info.hp} max={1000} label={`${Math.ceil(info.hp / 10)}%`} />
      {!info.monster && (
        <div className="buttons">
          {canFight(client.pvp, client.me.info.level, info, members.map(([id]) => id)) && !client.fair(client.target!) && (
            <button onClick={() => client.setSecure(false)} title="Switches secure mode off. Then you hit every player you attack, and those your spells reach.">
              Attack
            </button>
          )}
          {!client.trade && <button onClick={() => client.askToTrade(info.id)}>Trade</button>}
          {mayInvite && <button onClick={() => client.askToGroup(info.id)}>Invite</button>}
          {!info.guild && (client.guild.guild?.rank ?? MEMBER) >= OFFICER && <button onClick={() => client.guildAct("invite", info.name)}>To the guild</button>}
          <button onClick={() => onReport(info.name)}>Report</button>
        </div>
      )}
    </div>
  );
}

/** What you have brought upon yourself by attacking players: a skull, and no way into safe zones for a while. */
export function PvpFrame({ client }: { client: GameClient }) {
  useClientEvents(client, "pvp");
  const [, refresh] = useState(0);
  const { skull, lockedUntil } = client.pvp;
  const left = lockedUntil - performance.now();
  useEffect(() => {
    if (lockedUntil <= performance.now()) return;
    const timer = setInterval(() => refresh((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, [lockedUntil]);
  if (!skull && left <= 0) return null;
  return (
    <div className="panel pvp" role="status">
      {skull && (
        <span>
          <Skull kind={skull} /> You wear a {skull} skull
        </span>
      )}
      {left > 0 && <span title="Because you have attacked a player">No safe zone for {clock(left / 1000)}</span>}
    </div>
  );
}

/** Your group, and what its leader can do. */
export function PartyFrame({ client }: { client: GameClient }) {
  useClientEvents(client, "party");
  const { party } = client;
  if (!party) return null;
  const leading = party.members[0][0] === client.me.info.id;
  return (
    <section className="panel party" aria-label="Your group">
      {party.members.map(([id, name, level, hp], i) => (
        <div key={id}>
          <small>
            {name} {level}
            {i === 0 && " (leader)"}
          </small>
          <Bar kind="hp" value={hp} max={1000} label={`${Math.ceil(hp / 10)}%`} />
          {leading && i > 0 && (
            <div className="lead">
              <button className="quiet" onClick={() => client.leadGroup("lead", id)} aria-label={`Make ${name} the leader`}>
                Make leader
              </button>
              <button className="quiet" onClick={() => client.leadGroup("kick", id)} aria-label={`Remove ${name} from the group`}>
                Remove
              </button>
            </div>
          )}
        </div>
      ))}
      {leading ? (
        <label className="check">
          <input type="checkbox" checked={party.shared} onChange={() => client.leadGroup("share")} />
          Share experience (+{party.bonus}%)
        </label>
      ) : null}
      {party.shared && !party.problem && <small>Everybody earns the same, and {party.bonus}% more.</small>}
      {party.shared && party.problem && <small className="error">{party.problem}</small>}
      <button className="quiet" onClick={() => client.askToGroup(0)}>
        Leave the group
      </button>
    </section>
  );
}

/** Up to how many milliseconds the way to the server and back is good, or still fair. */
export const quality = (ping: number): "good" | "fair" | "bad" => (ping <= 40 ? "good" : ping <= 200 ? "fair" : "bad");

/** A small light that shows how fast the connection is. The number shows when you point at it. */
export function Connection({ ping }: { ping: number | null }) {
  if (ping === null) return null;
  const text = `Connection: ${ping} ms`;
  return <span className={`connection ${quality(ping)}`} role="img" aria-label={text} title={text} />;
}

/** Shows the name of a place when you get there. */
export function PlaceName({ client }: { client: GameClient }) {
  const [shown, setShown] = useState({ name: client.place?.name ?? "", key: 0 });
  useEffect(() => client.on("place", () => setShown({ name: client.place?.name ?? "", key: performance.now() })), [client]);
  return (
    <p key={shown.key} className="place" role="status">
      {shown.name}
    </p>
  );
}

/** Underground you only see well close by. */
export function Darkness({ client }: { client: GameClient }) {
  useClientEvents(client, "map");
  const kind = client.place?.kind;
  return kind && kind !== "OVERWORLD" ? <div className={`darkness ${kind.toLowerCase()}`} aria-hidden /> : null;
}

/** A wide bar for the boss being fought, whoever is your target: its phases, and what it is about to do. */
export function BossFrame({ client }: { client: GameClient }) {
  useClientEvents(client, "others", "target", "fight");
  const [, refresh] = useState(0);
  const info = client.boss()?.info;
  const fight = info && client.fights.get(info.id);
  useEffect(() => {
    if (!fight) return;
    const timer = setInterval(() => refresh((n) => n + 1), 100);
    return () => clearInterval(timer);
  }, [fight]);
  if (!info) return null;
  const now = performance.now();
  const cast = fight?.cast && fight.cast.until > now ? fight.cast : null;
  const rage = fight?.rage;
  const left = rage ? Math.max(0, Math.ceil((rage - now) / 1000)) : 0;
  return (
    <div className={`panel boss ${fight?.guarded ? "guarded" : ""}`}>
      <strong>{info.name}</strong> <small>Level {info.level}</small>
      <div className="phased">
        <Bar kind="hp" value={info.hp} max={1000} label={`${Math.ceil(info.hp / 10)}%`} />
        {info.phases?.filter((percent) => percent > 0 && percent < 100).map((percent) => <i key={percent} style={{ left: `${percent}%` }} />)}
      </div>
      {cast && <Bar kind="cast" value={now - cast.from} max={cast.until - cast.from} label={cast.name} />}
      {fight?.guarded && <small className="guard">Protected. Defeat its helpers first!</small>}
      {rage === 0 || (rage && !left) ? (
        <small className="error">Enraged!</small>
      ) : (
        rage && left <= 120 && <small>Enraged in {clock(left)}</small>
      )}
    </div>
  );
}

/** What staff want everybody to read, at the top for a while. It stays in the chat. */
export function Announcement({ client }: { client: GameClient }) {
  const [shown, setShown] = useState<{ text: string; key: number } | null>(null);
  useEffect(() => client.on("announce", (text) => setShown({ text, key: performance.now() })), [client]);
  return (
    shown && (
      <p key={shown.key} className="panel announcement" role="status" onAnimationEnd={() => setShown(null)}>
        {shown.text}
      </p>
    )
  );
}

/** Short messages in the middle of the screen. */
export function Hint({ client }: { client: GameClient }) {
  const [hint, setHint] = useState<{ text: string; key: number; seen: boolean } | null>(null);
  useClientEvents(client, "aiming");
  useEffect(() => {
    const show = (seen: boolean) => (text: string) => setHint({ text, seen, key: performance.now() });
    const stops = [client.on("hint", show(false)), client.on("seen", show(true))];
    return () => stops.forEach((stop) => stop());
  }, [client]);
  const { aiming } = client;
  useEffect(() => {
    document.body.classList.toggle("aiming", !!aiming);
    return () => document.body.classList.remove("aiming");
  }, [aiming]);
  if (aiming) return <p className="hint steady">{aiming.item ? `Use ${aiming.name} with …` : aiming.name}: left-click the target. Right-click or Esc cancels.</p>;
  return hint && <p key={hint.key} className={`hint ${hint.seen ? "seen" : ""}`} role="status" onAnimationEnd={() => setHint(null)}>{hint.text}</p>;
}
