import type { Hotkey, HotkeySetup, Spell, Step } from "../net/api";
import { isTyping } from "./keyboard";

export interface Combo {
  ctrl: boolean;
  shift: boolean;
  key: string;
}

/** How many spells and items one button or key can have. */
export const MOST_STEPS = 3;
/** On the action bar, in rows. The server knows the same number. */
export const BUTTONS_IN_ROW = 12;
export const BUTTON_ROWS = 3;

const REPEAT_MS = 200;

/** The combination being pressed, or null if it is not one that can be assigned. */
export function comboOf(event: Pick<KeyboardEvent, "code" | "ctrlKey" | "shiftKey" | "altKey" | "metaKey">): Combo | null {
  const key = /^(?:Key([A-Z])|Digit(\d)|(F(?:[1-9]|1[0-2])))$/.exec(event.code);
  if (!key || event.altKey || event.metaKey) return null;
  return { ctrl: event.ctrlKey, shift: event.shiftKey, key: key[1] ?? key[2] ?? key[3] };
}

/** Why a combination cannot be used, or null if it can. The server checks the same rules. */
export function comboProblem({ ctrl, shift, key }: Combo): string | null {
  if (!ctrl && !shift && "WASD".includes(key)) return "W, A, S and D are for walking. Add Shift or Ctrl.";
  if (ctrl && "NTW".includes(key)) return `Browsers keep Ctrl+${key} for themselves.`;
  return null;
}

export const comboLabel = ({ ctrl, shift, key }: Combo) => `${ctrl ? "Ctrl+" : ""}${shift ? "Shift+" : ""}${key}`;

/** Puts what is on one button of the action bar onto another, and what was there onto the first. */
export const swapped = (hotkeys: Hotkey[], from: number, to: number): Hotkey[] =>
  hotkeys.map((hotkey) => (hotkey.place === from ? { ...hotkey, place: to } : hotkey.place === to ? { ...hotkey, place: from } : hotkey));

/** Changes one button. A key can only be in one place, so whoever had it before loses it, and goes if it has no button either. Null clears it. */
export function withButton(hotkeys: Hotkey[], place: number, button: Hotkey | null): Hotkey[] {
  const others = hotkeys.filter((hotkey) => hotkey.place !== place);
  if (!button) return others;
  const taken = (hotkey: Hotkey) => !!button.key && comboLabel(hotkey) === comboLabel(button);
  return [...others.map((hotkey) => (taken(hotkey) ? { ...hotkey, ctrl: false, shift: false, key: "" } : hotkey)).filter(({ key, place }) => key || place !== null), { ...button, place }];
}

export const freeButton = (hotkeys: Pick<Hotkey, "place">[]): number | null => {
  for (let place = 0; place < BUTTONS_IN_ROW * BUTTON_ROWS; place++) if (!hotkeys.some((hotkey) => hotkey.place === place)) return place;
  return null;
};

/** Spells that somebody of this level can cast and that have not been put on their action bar yet. `mastered` knows about the ultimates of the wheel. */
export const newSpells = ({ spells, learned }: HotkeySetup, level: number, mastered: (spell: Spell) => boolean): string[] =>
  spells.filter((spell) => spell.level_required <= level && mastered(spell) && !learned.includes(spell.key)).map(({ key }) => key);

/** For the buttons of the action bar, in order. F11 is full screen. */
const KEYS: Combo[] = [
  ...[..."1234567890"].map((key) => ({ ctrl: false, shift: false, key })),
  ...[..."1234567890"].map((key) => ({ ctrl: false, shift: true, key })),
  ...Array.from({ length: 10 }, (_, i) => ({ ctrl: false, shift: false, key: `F${i + 1}` })),
];

/** A fresh action bar with everything somebody can cast, and after it the potions and other things they had on it. Nothing is there twice. */
export function filledBar({ spells, hotkeys }: HotkeySetup, level: number, mastered: (spell: Spell) => boolean): Hotkey[] {
  const cast: Step[] = spells.filter((spell) => spell.level_required <= level && mastered(spell)).map(({ key }) => ({ spell: key, aim: "CURRENT_TARGET" }));
  const items = new Map([...hotkeys].sort((a, b) => (a.place ?? Infinity) - (b.place ?? Infinity)).flatMap(({ steps }) => steps.filter(({ item }) => item).map((step) => [step.item, step] as const)));
  return [...cast, ...items.values()]
    .slice(0, BUTTONS_IN_ROW * BUTTON_ROWS)
    .map((step, place) => ({ ...(KEYS[place] ?? { ctrl: false, shift: false, key: "" }), place, first: true, steps: [step] }));
}

/** Calls `use` when an assigned key is pressed outside text boxes. Returns a function that stops listening. */
export function listenForHotkeys(current: () => Hotkey[], use: (hotkey: Hotkey) => void): () => void {
  let last = 0;
  const onKeyDown = (event: KeyboardEvent) => {
    if (isTyping(event.target)) return;
    const combo = comboOf(event);
    const label = combo && comboLabel(combo);
    const hotkey = current().find((h) => comboLabel(h) === label);
    if (!hotkey) return;
    event.preventDefault(); // F5 must not reload the page, and Shift+W must not also walk
    if (event.repeat && event.timeStamp - last < REPEAT_MS) return;
    last = event.timeStamp;
    use(hotkey);
  };
  // Capture, so this runs before the movement keys.
  window.addEventListener("keydown", onKeyDown, { capture: true });
  return () => window.removeEventListener("keydown", onKeyDown, { capture: true });
}

/** How long a wait of `ms` still is, in words for a button, and in how many ms that text changes. */
export function waitText(ms: number): { text: string; next: number } {
  if (ms <= 0) return { text: "", next: 0 };
  const step = ms > 60_000 ? 60_000 : ms > 3000 ? 1000 : 100;
  const count = Math.ceil(ms / step);
  const text = step === 60_000 ? `${count}m` : step === 1000 ? String(count) : (count / 10).toFixed(1);
  return { text, next: Math.max(1, Math.ceil(ms - (count - 1) * step)) };
}
