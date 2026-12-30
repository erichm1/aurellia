// How your character looks, and how the game is drawn on this computer.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { GameClient } from "../game/GameClient";
import { getOptions, onOptions, setOptions } from "../game/options";
import type { Look } from "../game/worldmap";
import { LookView } from "./LookView";
import { OutfitPicker } from "./OutfitPicker";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

function Choice({ label, value, options, onChange }: { label: string; value: boolean; options: [on: string, off: string]; onChange: (on: boolean) => void }) {
  return (
    <div className="choice" role="group" aria-label={label}>
      {[true, false].map((on) => (
        <button key={String(on)} aria-pressed={value === on} onClick={() => value !== on && onChange(on)}>
          {options[on ? 0 : 1]}
        </button>
      ))}
    </div>
  );
}

/** Moving through the colours gives a lot of them; only the one you stay on is sent. */
const SETTLED_MS = 300;

/** Clothes and colours, to change while you play. */
function Clothes({ client }: { client: GameClient }) {
  const { worn: _, ...current }: Look = client.me.info.look;
  const [chosen, setChosen] = useState<Look | null>(null);
  const waiting = useRef<Look | null>(null);
  useEffect(() => {
    if (!chosen) return;
    waiting.current = chosen;
    const send = () => {
      if (waiting.current) client.putOn(waiting.current);
      waiting.current = null;
    };
    const timer = setTimeout(send, SETTLED_MS);
    return () => clearTimeout(timer);
  }, [client, chosen]);
  useEffect(() => () => void (waiting.current && client.putOn(waiting.current)), [client]); // closed before it was sent
  return (
    <>
      <OutfitPicker value={chosen ?? current} classLook={current} onChange={setChosen} />
      <button
        onClick={() => {
          waiting.current = null;
          setChosen(null);
          client.putOn(null);
        }}
      >
        Wear class clothes
      </button>
    </>
  );
}

interface Props {
  client: GameClient;
  full: boolean;
  onFull: () => void;
  onClose: () => void;
}

export function OptionsWindow({ client, full, onFull, onClose }: Props) {
  useClientEvents(client, "look", "autosell");
  const { fullHd } = useSyncExternalStore(onOptions, getOptions);
  return (
    <Window title="Options" className="options" onClose={onClose}>
      <h3>Your character</h3>
      <div className="appearance">
        {client.autosell.show && (
          <div className="stage-view">
            <LookView look={client.me.info.look} zoom={2} walking fine />
          </div>
        )}
        <div>
          <Choice label="What your character shows" value={client.autosell.show} options={["What I wear", "My outfit"]} onChange={(on) => client.setOutfit(on ? "show" : "hide")} />
          <small>{client.autosell.show ? "Everybody sees the things you have equipped. Choose “My outfit” to pick clothes and colours." : "Everybody sees the clothes and colours you pick here."}</small>
        </div>
      </div>
      {!client.autosell.show && <Clothes client={client} />}
      <h3>Graphics</h3>
      <dl>
        <dt>Full HD</dt>
        <dd>
          <Choice label="Full HD" value={fullHd} options={["On", "Off"]} onChange={(on) => setOptions({ fullHd: on })} />
          <small>On uses every pixel of your screen, with finer figures that move more smoothly. Off is easier for a slow computer.</small>
        </dd>
        <dt>Full screen</dt>
        <dd>
          <Choice label="Full screen" value={full} options={["On", "Off"]} onChange={onFull} />
          <small>F11 does the same.</small>
        </dd>
      </dl>
    </Window>
  );
}
