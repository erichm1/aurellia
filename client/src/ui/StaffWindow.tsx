// Only shown to staff. Everything here types a command into the chat, and the server checks each one.
import { type FormEvent, useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { CHAT_LOCAL } from "../net/protocol";
import { ask } from "./ask";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const MODES: Record<string, [name: string, permission: string, help: string]> = {
  ghost: ["Ghost", "game.ghost", "Players and monsters cannot see you."],
  noclip: ["Walk through walls", "game.ghost", "Only the edge of the map stops you."],
  god: ["Invulnerable", "game.god", "Nothing hurts you, and magic is free."],
  slayer: ["Kill at a stroke", "game.god", "Whatever you hit dies."],
};

/** Whether any of the commands below would work for this player. */
export const isStaff = (client: GameClient) => client.may.some((permission) => permission.startsWith("game.") || permission === "items.test" || permission === "players.punish");

function Command({ label, name, placeholder, list, onRun }: { label: string; name: string; placeholder: string; list?: string; onRun: (text: string) => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = String(new FormData(event.currentTarget).get("text")).trim();
    if (text) onRun(`/${name} ${text}`);
  }
  return (
    <form className="command" onSubmit={submit}>
      <label>
        {label}
        <input name="text" placeholder={placeholder} list={list} autoComplete="off" maxLength={200} />
      </label>
      <button>Go</button>
    </form>
  );
}

export function StaffWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "staff", "target", "items");
  const [answer, setAnswer] = useState("");
  useEffect(() => client.on("chat", (line) => line.channel === "note" && setAnswer(line.text)), [client]);
  const may = (permission: string) => client.may.includes(permission);
  const run = (text: string) => client.chat(CHAT_LOCAL, text);
  const target = client.target?.info;
  const player = target && !target.monster && !target.npc && !target.servant ? target : null;

  return (
    <Window title="Staff" onClose={onClose} className="small staff">
      {Object.entries(MODES)
        .filter(([, [, permission]]) => may(permission))
        .map(([mode, [name, , help]]) => (
          <label key={mode} className="check" title={help}>
            <input type="checkbox" checked={client.modes.includes(mode)} onChange={(event) => run(`/${mode} ${event.target.checked ? "on" : "off"}`)} />
            {name}
          </label>
        ))}
      {may("game.teleport") && <Command label="Go to" name="goto" placeholder="Player, boss, map or 48 46" onRun={run} />}
      {may("items.test") && <Command label="Give yourself a test item" name="item" placeholder="20 Health potion" list="item-names" onRun={run} />}
      {may("game.spawn") && <Command label="Make monsters appear" name="monster" placeholder="3 Wild Boar" onRun={run} />}
      {may("announce") && <Command label="Tell everybody" name="announce" placeholder="The event starts now!" onRun={run} />}
      <datalist id="item-names">
        {[...client.kinds.values()].map((kind) => (
          <option key={kind.key} value={kind.name} />
        ))}
      </datalist>
      {player ? (
        <>
          <h3>{player.name}</h3>
          <div className="buttons">
            {may("players.move") && <button onClick={() => run(`/bring ${player.name}`)}>Bring here</button>}
            {may("players.move") && <button onClick={() => run(`/town ${player.name}`)}>Send to town</button>}
            {may("players.punish") && (
              <button
                onClick={async () => {
                  const reason = (await ask(`Why do you kick ${player.name}? They will read this.`, "Kick"))?.trim();
                  if (reason) run(`/kick ${player.name} ${reason}`);
                }}
              >
                Kick
              </button>
            )}
            {may("players.view") && (
              <a className="button" href={`/admin.html#/character/${player.id}`} target="staff-panel">
                Open in panel
              </a>
            )}
          </div>
        </>
      ) : (
        <p className="muted">Click a player to see what you can do to them.</p>
      )}
      {answer && (
        <p role="status">
          <small>{answer}</small>
        </p>
      )}
    </Window>
  );
}
