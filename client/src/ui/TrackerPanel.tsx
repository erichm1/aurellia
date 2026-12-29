import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";
import { KillBar, Steps } from "./BestiaryWindow";
import { clock } from "./BossWindow";
import { useClientEvents } from "./useClient";

/** The creatures and bosses you follow, and the echo raid around you. */
export function TrackerPanel({ client, onOpen }: { client: GameClient; onOpen: () => void }) {
  useClientEvents(client, "tracker");
  const { rows, echo } = client.tracker;
  return (
    <div className="following">
      {echo && <EchoNews echo={echo} />}
      {rows.map(([key, name, kills, step, needs, boss]) => (
        <div key={key} className={boss ? "boss-row" : ""}>
          <span>
            <span className="who">{name || "Unknown"}</span>
            <Steps step={step} />
            <button title={`Stop following ${name || "it"}`} aria-label={`Stop following ${name || "it"}`} onClick={() => client.useBestiary("track", key)}>
              ×
            </button>
          </span>
          <KillBar kills={kills} needs={needs} />
        </div>
      ))}
      <button onClick={onOpen}>{rows.length ? "Open the bestiary" : "Choose creatures to follow"}</button>
    </div>
  );
}

function EchoNews({ echo: [name, left, until, warden] }: { echo: NonNullable<GameClient["tracker"]["echo"]> }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="echo-news" role="status">
      <strong>Echo of {name}</strong>
      <small>
        {left} left, ends in {clock(until - Date.now() / 1000)}
      </small>
      {warden && <small className="bad">A warden makes them stronger</small>}
    </div>
  );
}
