import type { GameClient } from "../game/GameClient";
import type { Quest } from "../net/protocol";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const REPEATS = { NEVER: "", DAILY: "Every day", WEEKLY: "Every week", ALWAYS: "Any time" };

/** The goals that are not met yet. */
export const waiting = (quest: Quest) => quest.goals.filter(([, done, needed]) => done < needed);

/** How long until a quest can be done again, or null if it can be now. */
export function untilAgain(quest: Quest, now: number): string | null {
  const minutes = Math.ceil((quest.again - now / 1000) / 60);
  if (minutes <= 0) return null;
  if (minutes < 90) return `${minutes} min`;
  return minutes < 48 * 60 ? `${Math.round(minutes / 60)} hours` : `${Math.round(minutes / 1440)} days`;
}

export function QuestWindow({ client, onClose }: { client: GameClient; onClose: () => void }) {
  useClientEvents(client, "quests");
  const all = [...client.quests];
  const active = all.filter(([, quest]) => quest.state !== "DONE");
  const done = all.filter(([, quest]) => quest.state === "DONE");
  return (
    <Window title="Quests" onClose={onClose}>
      {!active.length && <p className="muted">You have nothing to do. People with a ! over their head have work for you.</p>}
      {active.map(([key, quest]) => (
        <section key={key} className="quest" aria-label={quest.name}>
          <h3>
            {quest.name} <small>{REPEATS[quest.repeat]}</small>
          </h3>
          <p>{quest.text}</p>
          <ul>
            {quest.goals.map(([text, count, needed]) => (
              <li key={text} className={count >= needed ? "done" : ""}>
                {text} {needed > 1 && `${count}/${needed}`}
              </li>
            ))}
          </ul>
          <button
            className="quiet"
            onClick={() => confirm(`Give up "${quest.name}"? You lose the progress you made.`) && client.abandonQuest(key)}
          >
            Give up
          </button>
        </section>
      ))}
      {done.length > 0 && (
        <details>
          <summary>Finished ({done.length})</summary>
          <ul className="rows">
            {done.map(([key, quest]) => {
              const again = untilAgain(quest, Date.now());
              return (
                <li key={key}>
                  <span />
                  <span>{quest.name}</span>
                  <small>{quest.repeat === "NEVER" ? "" : again ? `Again in ${again}` : "Can be done again"}</small>
                </li>
              );
            })}
          </ul>
        </details>
      )}
    </Window>
  );
}
