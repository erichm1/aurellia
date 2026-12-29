// Where the panels are: docked at a side of the screen or free over the game, and which are folded. Remembered in this browser.

import { type PointerEvent as Press, useState } from "react";

export type DockName = "battle" | "tracker" | "analyser" | "inventory" | "backpacks" | "skills";
export const DOCKS: DockName[] = ["tracker", "battle", "analyser", "inventory", "backpacks", "skills"];

/** A backpack that is open has a panel of its own, named after the item. */
export type PackName = `pack:${string}`;
/** The one you wear, whichever that is, or your pockets. */
export const MAIN: PackName = "pack:main";
export type PanelName = DockName | PackName;
const isPack = (name: string): name is PackName => name.startsWith("pack:");
const isPanel = (name: unknown): name is PanelName => typeof name === "string" && (isPack(name) || DOCKS.includes(name as DockName));

/** Where a free panel is on the screen, and how large if it was pulled to another size. In pixels. */
export interface Spot {
  x: number;
  y: number;
  width?: number;
  height?: number;
}

export interface Layout {
  /** What you wear has a fixed place below your health. The others can be anywhere. */
  open: DockName[];
  /** Backpacks that are open. */
  packs: PackName[];
  /** Of the docked ones, those on the left side. */
  left: PanelName[];
  /** From top to bottom on either side; of free ones, the last is in front. */
  order: PanelName[];
  /** Those that are not docked. */
  free: Record<string, Spot>;
  /** Any block can be folded, also the map, the menu and the chat. */
  folded: string[];
  /** Of docked backpacks that were pulled to another height, in pixels. */
  heights: Record<string, number>;
  /** Opened or unfolded last, to bring it into sight. Not remembered. */
  latest?: string;
}

export const FIRST: Layout = {
  open: ["tracker", "battle", "inventory"],
  packs: [MAIN],
  left: ["backpacks", "skills"],
  order: ["tracker", "battle", "analyser", "inventory", "backpacks", "skills"],
  free: {},
  folded: [],
  heights: {},
};
const PLACE = "layout";
const MOST = 100; // names that are remembered

/** Puts something into a list, or takes it out. */
export const flip = <T,>(list: T[], item: T, wanted = !list.includes(item)): T[] => (wanted ? [...list.filter((other) => other !== item), item] : list.filter((other) => other !== item));

const isSpot = (spot: unknown): spot is Spot => Number.isFinite((spot as Spot)?.x) && Number.isFinite((spot as Spot).y);

/** Makes sense of what was stored, whatever it is. */
export function readLayout(text: string | null): Layout {
  try {
    const stored = JSON.parse(text ?? "");
    const panels = (list: unknown, otherwise: PanelName[]) => (Array.isArray(list) ? [...new Set(list.filter(isPanel))].slice(-MOST) : otherwise);
    const docks = (list: unknown, otherwise: DockName[]) => (Array.isArray(list) ? DOCKS.filter((name) => list.includes(name)) : otherwise);
    const kept = <T,>(record: unknown, fits: (value: unknown) => value is T) => Object.fromEntries(Object.entries(record ?? {}).filter(([, value]) => fits(value)).slice(-MOST)) as Record<string, T>;
    const order = panels(stored.order, FIRST.order);
    // Before there were free panels, the inventory was one among the others and had all backpacks in it.
    const old = !stored.free;
    const open = docks(stored.open, FIRST.open);
    const left = panels(stored.left, FIRST.left);
    return {
      open: old ? flip(open, "inventory", true) : open,
      packs: panels(stored.packs, FIRST.packs).filter(isPack),
      left: old && left.includes("inventory") ? flip(left, "backpacks", true) : left,
      order: [...order, ...FIRST.order.filter((name) => !order.includes(name))],
      free: kept(stored.free, isSpot),
      folded: Array.isArray(stored.folded) ? stored.folded.filter((name: unknown) => typeof name === "string").slice(-MOST) : [],
      heights: kept(stored.heights, (height): height is number => Number.isFinite(height)),
    };
  } catch {
    return FIRST;
  }
}

// About as much as a full backpack needs, and what is left clear for other things.
const [WIDE, HIGH] = [212, 330];
const [FROM_LEFT, FROM_TOP, FOR_CHAT] = [440, 10, 180];

/** A place for a new free panel where none is yet: in rows, from the left to the right. */
export function freeSpot(taken: Spot[], width: number, height: number): Spot {
  const columns = Math.max(1, Math.floor((width - FROM_LEFT - 230) / WIDE));
  const rows = Math.max(1, Math.floor((height - FROM_TOP - FOR_CHAT) / HIGH));
  for (let i = 0; i < columns * rows; i++) {
    const spot = { x: FROM_LEFT + (i % columns) * WIDE, y: FROM_TOP + Math.floor(i / columns) * HIGH };
    if (!taken.some(({ x, y }) => Math.abs(x - spot.x) < WIDE / 2 && Math.abs(y - spot.y) < HIGH / 2)) return spot;
  }
  const more = 24 * (1 + ((taken.length - columns * rows) % 10)); // one over the other, but each title can be seen
  return { x: FROM_LEFT + more, y: FROM_TOP + more };
}

const inFront = (layout: Layout, name: PanelName): Layout => (layout.free[name] ? { ...layout, order: flip(layout.order, name, true) } : layout);

/** Backpacks open freely, unless you have docked them: then, and once you have moved them, where they were before. */
export function settled(layout: Layout, width = innerWidth, height = innerHeight): Layout {
  return layout.packs.reduce((next, name) => {
    if (next.free[name] || next.order.includes(name)) return next;
    const taken = next.packs.flatMap((other) => next.free[other] ?? []);
    return { ...next, free: { ...next.free, [name]: freeSpot(taken, width, height) }, order: [...next.order, name] };
  }, layout);
}

/** Opens or closes a panel. Whatever you open does not turn up folded, or behind another one. */
export function toggled(layout: Layout, name: PanelName, wanted?: boolean): Layout {
  const next = { ...layout, folded: flip(layout.folded, name, false), latest: name };
  if (isPack(name)) next.packs = flip(layout.packs, name, wanted);
  else next.open = flip(layout.open, name, wanted);
  return inFront(next, name);
}

/** Docks a panel at a side, in front of another one or, without one, at the end. */
export function placed(layout: Layout, name: PanelName, left: boolean, before: PanelName | null): Layout {
  const { [name]: _, ...free } = layout.free;
  const next = { ...layout, free, left: flip(layout.left, name, left), latest: name };
  if (before === name) return next;
  const order = layout.order.filter((other) => other !== name);
  const at = before ? order.indexOf(before) : -1;
  return { ...next, order: order.toSpliced(at < 0 ? order.length : at, 0, name) };
}

/** Puts a panel anywhere on the screen, in front of the others. */
export function floated(layout: Layout, name: PanelName, spot: Partial<Spot>): Layout {
  return inFront({ ...layout, free: { ...layout.free, [name]: { ...(layout.free[name] ?? { x: 0, y: 0 }), ...spot } }, latest: undefined }, name);
}

/** What is docked on one side, from top to bottom. */
export const onSide = (layout: Layout, shown: PanelName[], left: boolean): PanelName[] =>
  shown.filter((name) => !layout.free[name] && layout.left.includes(name) === left).sort((a, b) => layout.order.indexOf(a) - layout.order.indexOf(b));

/** Where a panel would be docked if you let go of it now. */
export interface Target {
  left: boolean;
  before: PanelName | null;
}

/** The panel that is being dragged. */
export interface Moving extends Spot {
  name: PanelName;
  target: Target | null;
}

const EDGE = 16; // so near to the left edge, it docks there even if nothing else does
const STEADY = 5; // pixels that a click may move

/** Where that would be, from what is on the screen. */
function targetAt(x: number, y: number, name: PanelName): Target | null {
  for (const left of [true, false]) {
    const side = document.querySelector(`.sidebar.${left ? "left" : "right"}`);
    const box = side?.getBoundingClientRect();
    if (left ? x > (box?.right ?? EDGE) : !box || x < box.left) continue;
    const row = [...(side?.querySelectorAll<HTMLElement>("[data-panel]") ?? [])].filter((other) => other.dataset.panel !== name);
    const next = row.find((other) => {
      const { top, height } = other.getBoundingClientRect();
      return y < top + height / 2;
    });
    return { left, before: (next?.dataset.panel as PanelName) ?? null };
  }
  return null;
}

export interface LayoutControl extends Layout {
  moving: Moving | null;
  /** Opens or closes a panel. */
  toggle: (name: PanelName, wanted?: boolean) => void;
  place: (name: PanelName, left: boolean, before: PanelName | null) => void;
  /** Begins to drag a panel by its title. */
  grab: (event: Press<HTMLElement>, name: PanelName) => void;
  resize: (name: PanelName, size: { width?: number; height?: number }) => void;
  toFront: (name: PanelName) => void;
  fold: (name: string, wanted?: boolean) => void;
  closePacks: () => void;
  setHeight: (name: string, height: number) => void;
}

export function useLayout(): LayoutControl {
  const [layout, setLayout] = useState(() => {
    try {
      return settled(readLayout(localStorage.getItem(PLACE)));
    } catch {
      return settled(FIRST);
    }
  });
  const [moving, setMoving] = useState<Moving | null>(null);
  const change = (next: (old: Layout) => Layout) =>
    setLayout((old) => {
      const changed = settled(next(old));
      try {
        localStorage.setItem(PLACE, JSON.stringify({ ...changed, latest: undefined }));
      } catch {
        // Then it is forgotten next time.
      }
      return changed;
    });

  function grab(event: Press<HTMLElement>, name: PanelName) {
    if (event.button || (event.target as Element).closest("button")) return;
    const box = event.currentTarget.closest(".block")!.getBoundingClientRect();
    const [fromX, fromY] = [event.clientX, event.clientY];
    let now: Moving | null = null;
    const move = (to: PointerEvent) => {
      if (!now && Math.hypot(to.clientX - fromX, to.clientY - fromY) < STEADY) return;
      const spot = { x: Math.max(0, box.left + to.clientX - fromX), y: Math.max(0, box.top + to.clientY - fromY) };
      const target = targetAt(to.clientX, to.clientY, name);
      const same = now && now.target?.left === target?.left && now.target?.before === target?.before;
      now = { name, target, ...spot, width: box.width };
      // The panel follows the pointer without drawing all of them anew each time.
      const panel = document.querySelector<HTMLElement>(".block.moving");
      if (panel) Object.assign(panel.style, { left: `${spot.x}px`, top: `${spot.y}px` });
      if (!same || !panel) setMoving(now);
    };
    const end = (to: PointerEvent) => {
      for (const [type, listener] of Object.entries(listeners)) removeEventListener(type, listener as EventListener);
      setMoving(null);
      if (!now || to.type === "pointercancel") return;
      const { target, x, y } = now;
      change((old) => (target ? placed(old, name, target.left, target.before) : floated(old, name, { x, y })));
    };
    const listeners = { pointermove: move, pointerup: end, pointercancel: end };
    for (const [type, listener] of Object.entries(listeners)) addEventListener(type, listener as EventListener);
  }

  return {
    ...layout,
    moving,
    grab,
    toggle: (name, wanted) => change((old) => (wanted && [...old.open, ...old.packs].includes(name as never) && !old.folded.includes(name) ? inFront(old, name) : toggled(old, name, wanted))),
    place: (name, left, before) => change((old) => placed(old, name, left, before)),
    resize: (name, size) => change((old) => (old.free[name] ? floated(old, name, size) : old)),
    toFront: (name) => layout.order.at(-1) !== name && change((old) => inFront(old, name)),
    fold: (name, wanted) => change((old) => ({ ...old, folded: flip(old.folded, name, wanted), latest: name })),
    closePacks: () => change((old) => ({ ...old, packs: [], latest: undefined })),
    setHeight: (name, height) => change((old) => ({ ...old, heights: { ...old.heights, [name]: height }, latest: undefined })),
  };
}
