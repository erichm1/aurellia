// The action bar: buttons in rows, each with up to three spells and items and a key.
import { useEffect, useState } from "react";
import { type GameClient, itemAction } from "../game/GameClient";
import { BUTTON_ROWS, BUTTONS_IN_ROW, comboLabel, comboOf, comboProblem, filledBar, MOST_STEPS, swapped, waitText, withButton } from "../input/hotkeys";
import { type Hotkey, type HotkeySetup, saveHotkeys, type Spell, type Step } from "../net/api";
import { draggedItem, isItemDrag, KeyIcon, unusable } from "./items";
import { Steps } from "./Steps";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const DRAGGED = "application/x-button";
const ROWS = "action rows";

const empty = (place: number): Hotkey => ({ ctrl: false, shift: false, key: "", place, first: true, steps: [] });

/** What there is to show about a spell or an item, or null if it does not exist any more. */
function look(client: GameClient, spells: Spell[], step: Step) {
  const spell = spells.find((s) => s.key === step.spell);
  if (spell) {
    const locked = (client.sheet?.level ?? 1) < spell.level_required;
    return {
      title: `${spell.name} (${spell.mana_cost} mana)${locked ? `, from level ${spell.level_required}` : ""}`,
      icon: <span className="icon" style={{ backgroundPositionX: -32 * spell.icon }} />,
      usable: !locked && client.vitals[2] >= spell.mana_cost,
      locked: locked && spell.level_required,
      wait: locked ? null : client.cooldown(spell),
      count: null,
    };
  }
  const kind = client.kinds.get(step.item!);
  if (!kind) return null;
  const count = client.count(kind.key);
  const problem = unusable(client, kind);
  const action = itemAction(kind);
  return {
    title: `${kind.name}: ${count ? `${count} left` : "you have none"}${problem ? `. ${problem}` : ""}`,
    icon: (
      <span className="icon item">
        <KeyIcon client={client} itemKey={kind.key} />
      </span>
    ),
    usable: count > 0 && !problem,
    locked: false as const,
    wait: action && client.cooldown(action),
    count: kind.slot ? null : count,
  };
}

/** Counts down to `until` and is gone after that. It only draws again when its text changes. */
function Timer({ until }: { until: number }) {
  const [, redraw] = useState(0);
  const { text, next } = waitText(until - performance.now());
  useEffect(() => {
    if (!text) return;
    const timer = setTimeout(() => redraw((n) => n + 1), next);
    return () => clearTimeout(timer);
  });
  return text ? <span className="timer">{text}</span> : null;
}

interface ButtonProps {
  client: GameClient;
  spells: Spell[];
  place: number;
  hotkey?: Hotkey;
  onEdit: () => void;
  onSwap: (from: number) => void;
  onItem: (id: number) => void;
}

/** Shows what the next press does, and below it which of its actions are ready. */
function Button({ client, spells, place, hotkey, onEdit, onSwap, onItem }: ButtonProps) {
  const [over, setOver] = useState(false);
  const known = hotkey?.steps.map((step) => look(client, spells, step)) ?? [];
  const next = hotkey && hotkey.steps.length > 1 ? client.nextStep(hotkey) : 0;
  const shown = known[next];
  const key = hotkey?.key && comboLabel(hotkey);
  const several = known.length > 1;
  const title = [
    ...known.map((one, i) => `${several ? `${i}: ` : ""}${one?.title ?? "This does not exist any more"}`),
    shown ? "Right-click to change it" : "Click to put something here, or drag an item onto it",
  ].join("\n");
  const name = `Button ${place + 1}${key ? `, key ${key}` : ""}: ${known.map((one) => one?.title).join(", then ") || "empty"}`;
  return (
    <button
      className={`slot ${shown ? (shown.usable ? "" : "unusable") : "empty"} ${over ? "over" : ""}`}
      title={title}
      aria-label={name}
      draggable={!!hotkey}
      onDragStart={(event) => {
        event.dataTransfer.setData(DRAGGED, String(place));
        event.dataTransfer.effectAllowed = "move";
      }}
      onDragOver={(event) => {
        if (!isItemDrag(event) && !event.dataTransfer.types.includes(DRAGGED)) return;
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        setOver(false);
        event.preventDefault();
        event.stopPropagation();
        const item = draggedItem(event);
        const from = event.dataTransfer.getData(DRAGGED);
        if (item) onItem(item);
        else if (from && Number(from) !== place) onSwap(Number(from));
      }}
      onDragEnd={(event) => event.currentTarget.blur()}
      onClick={(event) => {
        if (event.detail) event.currentTarget.blur(); // by mouse, not by keyboard
        if (hotkey && shown) client.useHotkey(hotkey);
        else onEdit();
      }}
      onContextMenu={(event) => {
        event.preventDefault();
        onEdit();
      }}
    >
      {shown?.icon}
      {shown?.locked && <span className="locked">{shown.locked}</span>}
      {shown?.wait && (
        <span
          key={shown.wait.until}
          className="sweep"
          style={{ animationDuration: `${shown.wait.total}ms`, animationDelay: `${shown.wait.until - shown.wait.total - performance.now()}ms` }}
        />
      )}
      {shown?.wait && <Timer until={shown.wait.until} />}
      {several && (
        <span className="order" aria-hidden>
          {hotkey!.steps.map((step, i) => (
            <i key={i} className={`${client.isReady(step) ? "ready" : ""} ${i === next && hotkey!.first ? "next" : ""}`}>
              {i}
            </i>
          ))}
        </span>
      )}
      {!several && typeof shown?.count === "number" && <span className="macro">{shown.count}</span>}
      {key && <kbd>{key}</kbd>}
    </button>
  );
}

interface BarProps {
  client: GameClient;
  character: { id: number };
  setup: HotkeySetup;
  onSaved: (setup: HotkeySetup) => void;
  onEdit: (place: number) => void;
}

function storedRows(): number {
  try {
    return Number(localStorage.getItem(ROWS)) || 1;
  } catch {
    return 1;
  }
}

export function ActionBar({ client, character, setup, onSaved, onEdit }: BarProps) {
  useClientEvents(client, "cooldown", "vitals", "sheet", "items");
  const [rows, setRows] = useState(storedRows);
  const show = (wanted: number) => {
    setRows(wanted);
    try {
      localStorage.setItem(ROWS, String(wanted));
    } catch {
      // Then it is forgotten next time.
    }
  };
  /** Shows the change at once, and takes it back if the server refuses it. */
  const save = (hotkeys: Hotkey[]) => {
    onSaved({ ...setup, hotkeys });
    saveHotkeys(character.id, hotkeys).then(onSaved, (error: Error) => {
      onSaved(setup);
      client.explain(error.message);
    });
  };
  const fill = () => {
    const hotkeys = filledBar(setup, client.sheet?.level ?? 1, (spell) => client.mastered(spell));
    if (!hotkeys.length || !window.confirm("Reset the action bar? Every spell you can cast goes onto it once, in order, with new keys. Your potions and other items come after them.")) return;
    save(hotkeys);
    show(Math.ceil(hotkeys.length / BUTTONS_IN_ROW));
  };
  const addItem = (place: number, id: number) => {
    const item = client.owned.get(id);
    const kind = item && client.kinds.get(item.key);
    if (!kind) return;
    if (kind.kind === "GOODS" && !kind.exercise) return client.explain("That cannot be used.");
    const button = setup.hotkeys.find((hotkey) => hotkey.place === place) ?? empty(place);
    if (button.steps.some((step) => step.item === kind.key)) return;
    if (button.steps.length >= MOST_STEPS) return client.explain(`A button can have ${MOST_STEPS} actions. Right-click it to remove one.`);
    save(withButton(setup.hotkeys, place, { ...button, steps: [...button.steps, { item: kind.key, aim: "CURRENT_TARGET" }] }));
  };
  const count = Math.min(BUTTON_ROWS, Math.max(1, rows));
  return (
    <div className="actionbar" data-tour="actions">
      <div className="hotbar" role="toolbar" aria-label="Action bar">
        {Array.from({ length: count }, (_, row) => count - 1 - row).map((row) => (
          <div key={row}>
            {Array.from({ length: BUTTONS_IN_ROW }, (_, i) => row * BUTTONS_IN_ROW + i).map((place) => (
              <Button
                key={place}
                client={client}
                spells={setup.spells}
                place={place}
                hotkey={setup.hotkeys.find((hotkey) => hotkey.place === place)}
                onEdit={() => onEdit(place)}
                onSwap={(from) => save(swapped(setup.hotkeys, from, place))}
                onItem={(id) => addItem(place, id)}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="more">
        <button disabled={count >= BUTTON_ROWS} onClick={() => show(count + 1)} aria-label="Show another row" title="Another row">
          +
        </button>
        <button disabled={count <= 1} onClick={() => show(count - 1)} aria-label="Hide a row" title="One row less. Its keys still work.">
          −
        </button>
        <button onClick={fill} aria-label="Reset the action bar" title="Reset the action bar and fill it with all your spells, each one once">
          ↻
        </button>
      </div>
    </div>
  );
}

interface WindowProps extends Omit<BarProps, "onEdit"> {
  place: number;
  onClose: () => void;
}

/** What one button does, and which key it is on. */
export function ButtonWindow({ client, character, setup, place, onSaved, onClose }: WindowProps) {
  useClientEvents(client, "items");
  const [button, setButton] = useState(() => setup.hotkeys.find((hotkey) => hotkey.place === place) ?? empty(place));
  const [problem, setProblem] = useState("");
  const change = (update: Partial<Hotkey>) => {
    setProblem("");
    setButton((old) => ({ ...old, ...update }));
  };
  const before = button.key && setup.hotkeys.find((hotkey) => hotkey.place !== place && comboLabel(hotkey) === comboLabel(button));

  function assign(event: React.KeyboardEvent) {
    if (event.key === "Tab" || event.key === "Escape") return;
    event.preventDefault();
    const combo = comboOf(event.nativeEvent);
    if (!combo) return;
    const wrong = comboProblem(combo);
    if (wrong) setProblem(wrong);
    else change(combo);
  }

  async function save(wanted: Hotkey | null) {
    try {
      const hotkeys = withButton(setup.hotkeys, place, wanted?.steps.length ? wanted : null);
      if (!hotkeys.length) return setProblem("This is the last button with something on it, so it cannot be cleared.");
      onSaved(await saveHotkeys(character.id, hotkeys));
      onClose();
    } catch (error) {
      setProblem((error as Error).message);
    }
  }

  return (
    <Window title={`Button ${place + 1}`} onClose={onClose}>
      <div className="hotkeys one">
        <label>
          Key
          <span className="line">
            <input readOnly value={button.key ? comboLabel(button) : ""} placeholder="Click here, then press a key" onKeyDown={assign} />
            <button disabled={!button.key} onClick={() => change({ ctrl: false, shift: false, key: "" })}>
              No key
            </button>
          </span>
        </label>
        {before && <small>It moves here from {before.place === null ? "another hotkey" : `button ${before.place + 1}`}.</small>}
        <Steps client={client} spells={setup.spells} row={button} onChange={change} mayBeEmpty />
      </div>
      {problem && (
        <p className="notice bad" role="alert">
          {problem}
        </p>
      )}
      <div className="actions">
        <button onClick={() => save(null)}>Clear</button>
        <button className="primary" onClick={() => save(button)}>
          Save
        </button>
      </div>
    </Window>
  );
}
