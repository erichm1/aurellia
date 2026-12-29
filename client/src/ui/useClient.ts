import { useEffect, useState } from "react";
import type { GameClient } from "../game/GameClient";

/** Re-renders whenever the client reports one of these events. */
export function useClientEvents(client: GameClient, ...events: Parameters<GameClient["on"]>[0][]): void {
  const [, refresh] = useState(0);
  useEffect(() => {
    const stops = events.map((event) => client.on(event, () => refresh((n) => n + 1)));
    refresh((n) => n + 1); // catch anything that changed before we were listening
    return () => stops.forEach((stop) => stop());
  }, [client, events.join()]);
}
