import type { GameClient } from "../game/GameClient";
import { SKILL_NAMES } from "./items";
import { useClientEvents } from "./useClient";
import { amount } from "./words";

/** One charge takes this long, as on the server. */
const SECONDS = 2;

export function longFor(charges: number): string {
  const minutes = Math.ceil((charges * SECONDS) / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** While you train with an exercise weapon: which one, and how long it lasts. */
export function ExerciseBar({ client }: { client: GameClient }) {
  useClientEvents(client, "sheet", "items");
  const kind = client.kinds.get(client.sheet?.exercise ?? "");
  if (!kind) return null;
  const charges = client.count(kind.key);
  return (
    <div className="panel botbar" role="status">
      <span>
        <strong>{kind.name}: </strong>
        {SKILL_NAMES[kind.exercise] ?? "Shielding"} training
      </span>
      <small>
        {amount(charges)} {charges === 1 ? "charge" : "charges"}, {longFor(charges)}
      </small>
      <button onClick={() => client.useKind(kind.key)}>Stop</button>
    </div>
  );
}
