import { useState } from "react";
import type { GameClient } from "../game/GameClient";
import { type GuildNews, LEADER, MEMBER, OFFICER } from "../net/protocol";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";
import { coinWords } from "./words";

// The same as in server/game/guild.py.
const FOUNDING_LEVEL = 20;
const FOUNDING_PRICE = 10_000;
const RANKS = ["Member", "Officer", "Leader"];

export function GuildWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "guild", "items", "sheet");
  const { guild, invitations } = client.guild;
  return (
    <Window title={guild ? `${guild.name} [${guild.tag}]` : "Guild"} onClose={onClose}>
      {invitations.length > 0 && !guild && (
        <ul className="rows">
          {invitations.map(([id, name, tag, by]) => (
            <li key={id}>
              <span />
              <span>
                {name} [{tag}] <small>{by} invites you</small>
              </span>
              <button className="primary" onClick={() => client.guildAct("accept", id)}>
                Join
              </button>
              <button onClick={() => client.guildAct("decline", id)}>No</button>
            </li>
          ))}
        </ul>
      )}
      {guild ? <Members key={guild.id} client={client} guild={guild} /> : <Found client={client} />}
    </Window>
  );
}

function Found({ client }: { client: GameClient }) {
  const [name, setName] = useState("");
  const [tag, setTag] = useState("");
  const level = client.sheet?.level ?? 1;
  const missing = level < FOUNDING_LEVEL ? `You need level ${FOUNDING_LEVEL} to found a guild.` : client.gold < FOUNDING_PRICE ? `You need to carry ${coinWords(FOUNDING_PRICE)}.` : "";
  return (
    <form
      className="report"
      onSubmit={(event) => {
        event.preventDefault();
        client.guildAct("found", name, tag);
      }}
    >
      <p>You are not in a guild. Officers of a guild can invite you, or you can found your own for {coinWords(FOUNDING_PRICE)}.</p>
      <label>
        Name
        <input value={name} minLength={3} maxLength={30} required onChange={(event) => setName(event.target.value)} />
        <small>Letters and single spaces</small>
      </label>
      <label>
        Tag
        <input value={tag} minLength={2} maxLength={4} pattern="[A-Za-z0-9]{2,4}" required onChange={(event) => setTag(event.target.value.toUpperCase())} />
        <small>2 to 4 letters or digits, shown behind the name of every member</small>
      </label>
      {missing && <p className="muted">{missing}</p>}
      <div className="actions">
        <button className="primary" disabled={!!missing}>
          Found the guild
        </button>
      </div>
    </form>
  );
}

function Members({ client, guild }: { client: GameClient; guild: NonNullable<GuildNews["guild"]> }) {
  const [name, setName] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const officer = guild.rank >= OFFICER;
  const here = guild.members.filter(([, , , , online]) => online).length;
  return (
    <>
      {notice === null ? (
        <p>
          {guild.notice || <span className="muted">No message for the members yet.</span>}{" "}
          {officer && (
            <button className="link" onClick={() => setNotice(guild.notice)}>
              Change
            </button>
          )}
        </p>
      ) : (
        <form
          className="report"
          onSubmit={(event) => {
            event.preventDefault();
            client.guildAct("notice", notice);
            setNotice(null);
          }}
        >
          <textarea aria-label="Message for the members" rows={3} maxLength={300} value={notice} onChange={(event) => setNotice(event.target.value)} />
          <div className="actions">
            <button type="button" onClick={() => setNotice(null)}>
              Cancel
            </button>
            <button className="primary">Save message</button>
          </div>
        </form>
      )}
      <h3>
        Members{" "}
        <small>
          {here} of {guild.members.length} in the game
        </small>
      </h3>
      <ul className="rows members">
        {guild.members.map(([id, member, level, rank, online]) => {
          const other = id !== client.me.info.id;
          return (
            <li key={id} className={online ? "" : "muted"}>
              <span className={`presence ${online ? "on" : ""}`} role="img" aria-label={online ? "In the game" : "Away"} />
              <span>
                {member}{" "}
                <small>
                  Level {level}
                  {rank > MEMBER && `, ${RANKS[rank].toLowerCase()}`}
                </small>
              </span>
              {other && guild.rank === LEADER && (
                <select
                  aria-label={`Rank of ${member}`}
                  value={rank}
                  onChange={(event) => {
                    const next = Number(event.target.value);
                    if (next < LEADER) client.guildAct("rank", id, next);
                    else if (confirm(`Make ${member} the leader? You become an officer.`)) client.guildAct("lead", id);
                  }}
                >
                  {RANKS.map((label, i) => (
                    <option key={label} value={i}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
              {other && officer && guild.rank > rank && <button onClick={() => confirm(`Remove ${member} from the guild?`) && client.guildAct("kick", id)}>Remove</button>}
            </li>
          );
        })}
      </ul>
      {officer && (
        <form
          className="command"
          onSubmit={(event) => {
            event.preventDefault();
            client.guildAct("invite", name);
            setName("");
          }}
        >
          <label>
            Invite somebody who is in the game
            <input value={name} maxLength={20} placeholder="Name" required onChange={(event) => setName(event.target.value)} />
          </label>
          <button>Invite</button>
        </form>
      )}
      <div className="actions">
        <button className="quiet" onClick={() => confirm(guild.members.length > 1 ? `Leave ${guild.name}?` : `Leave ${guild.name}? You are the last member, so it will be gone.`) && client.guildAct("leave")}>
          Leave the guild
        </button>
      </div>
    </>
  );
}
