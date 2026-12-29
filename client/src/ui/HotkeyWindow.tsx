import { useState } from "react";
import type { GameClient } from "../game/GameClient";
import { comboLabel, comboOf, comboProblem, freeButton } from "../input/hotkeys";
import { type Hotkey, type HotkeySetup, saveHotkeys } from "../net/api";
import { Steps } from "./Steps";
import { Window } from "./Window";

interface Props {
  client: GameClient;
  character: { id: number; name: string };
  setup: HotkeySetup;
  onSaved: (setup: HotkeySetup) => void;
  onClose: () => void;
}

/** Rows need an identity of their own, because the key they are bound to is what gets edited. */
type Row = Omit<Hotkey, "key"> & { key: string | null; id: number };
let nextId = 0;
const toRows = (hotkeys: Hotkey[]): Row[] => hotkeys.map((hotkey) => ({ ...hotkey, key: hotkey.key || null, id: nextId++ }));

export function HotkeyWindow({ client, character, setup, onSaved, onClose }: Props) {
  const [rows, setRows] = useState(() => toRows(setup.hotkeys));
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);
  const { spells } = setup;

  const change = (id: number, update: Partial<Row>) => {
    setMessage(null);
    setRows((old) => old.map((row) => (row.id === id ? { ...row, ...update } : row)));
  };

  function assign(row: Row, event: React.KeyboardEvent) {
    if (event.key === "Tab" || event.key === "Escape") return;
    event.preventDefault();
    const combo = comboOf(event.nativeEvent);
    if (!combo) return;
    const problem = comboProblem(combo);
    if (problem) return setMessage({ bad: true, text: problem });
    // Pressing a key that is already used moves it here.
    setMessage(null);
    setRows((old) =>
      old.map((other) => {
        if (other.id === row.id) return { ...other, ...combo };
        return other.key && comboLabel(other as Hotkey) === comboLabel(combo) ? { ...other, ctrl: false, shift: false, key: null } : other;
      }),
    );
  }

  async function save(hotkeys: Hotkey[], done: string) {
    try {
      const saved = await saveHotkeys(character.id, hotkeys);
      onSaved(saved);
      setRows(toRows(saved.hotkeys));
      setMessage({ bad: false, text: done });
    } catch (error) {
      setMessage({ bad: true, text: (error as Error).message });
    }
  }

  const assigned = () => rows.filter((row) => row.key !== null || row.place !== null).map(({ id: _, key, ...hotkey }): Hotkey => ({ ...hotkey, key: key ?? "" }));

  function exportFile() {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(assigned(), null, 2)], { type: "application/json" }));
    link.download = `${character.name} hotkeys.json`;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  async function importFile(file: File | undefined) {
    if (!file) return;
    try {
      await save(JSON.parse(await file.text()), `Imported ${file.name}.`);
    } catch {
      setMessage({ bad: true, text: "That file does not contain hotkeys." });
    }
  }

  return (
    <Window title="Hotkeys" onClose={onClose}>
      <ul className="hotkeys">
        {rows.map((row) => (
          <li key={row.id}>
            <input
              className="key"
              readOnly
              value={row.key ? comboLabel(row as Hotkey) : ""}
              placeholder={row.place === null ? "Press a key" : `Button ${row.place + 1}`}
              aria-label="Key"
              onKeyDown={(event) => assign(row, event)}
            />
            <div>
              <Steps client={client} spells={spells} row={row} onChange={(update) => change(row.id, update)} />
            </div>
            <button className="quiet" onClick={() => setRows(rows.filter((r) => r.id !== row.id))}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {message && (
        <p className={`notice ${message.bad ? "bad" : "good"}`} role="status">
          {message.text}
        </p>
      )}
      <div className="actions">
        <button
          onClick={() =>
            setRows([
              ...rows,
              { id: nextId++, ctrl: false, shift: false, key: null, place: freeButton(rows), first: true, steps: [{ spell: spells[0].key, aim: "CURRENT_TARGET" }] },
            ])
          }
        >
          Add hotkey
        </button>
        <button onClick={exportFile}>Export</button>
        <label className="button">
          Import
          <input
            type="file"
            accept="application/json,.json"
            onChange={(event) => {
              void importFile(event.target.files?.[0]);
              event.target.value = "";
            }}
          />
        </label>
        <button onClick={() => save([], "Back to the defaults.")}>Defaults</button>
        <button className="primary" onClick={() => save(assigned(), "Saved.")}>
          Save
        </button>
      </div>
      <p>
        <small>
          A key or button can have up to three spells and items, numbered 0 to 2 in the order they are tried. Right-click a button of the action bar to change just that one. Equipment on a key goes on or comes off. Click a monster to target it, or press Space for
          the nearest.
        </small>
      </p>
    </Window>
  );
}
