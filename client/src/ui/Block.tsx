// A box with a title bar, at a side of the game or free over it. Drag it by its title to put it anywhere.
import { type DragEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { draggedItem, isItemDrag } from "./items";
import type { LayoutControl, PanelName, Spot } from "./layout";

/** Where a panel is: on which side and what else is there, or where on the screen. */
export interface Dock {
  name: PanelName;
  row: PanelName[];
  left: boolean;
  /** Set if it is not docked. */
  spot?: Spot;
}

interface BlockProps {
  layout: LayoutControl;
  name: string;
  title: ReactNode;
  /** What to call it, if the title is more than a text. */
  label?: string;
  /** Set for panels that can be moved. */
  dock?: Dock;
  /** How to close it, if it can be closed. */
  onClose?: () => void;
  className?: string;
  /** Something was dropped on it, but not into one of its slots. */
  onDropItem?: (id: number) => void;
  children: ReactNode;
}

export function Block({ layout, name, title, label = typeof title === "string" ? title : name, dock, onClose, className = "", onDropItem, children }: BlockProps) {
  const folded = layout.folded.includes(name);
  const box = useRef<HTMLElement>(null);
  const [over, setOver] = useState(false);
  const spot = dock?.spot;
  const moving = layout.moving?.name === name;
  const shown = layout.latest === name && !folded && !spot;
  useEffect(() => {
    if (shown) box.current?.scrollIntoView({ block: "nearest" });
  }, [shown, dock?.left, dock?.row.indexOf(dock.name)]);

  // A free panel can be pulled to another size at its corner.
  const free = !!spot && !moving;
  const resize = useRef(layout.resize);
  resize.current = layout.resize;
  useEffect(() => {
    if (!free || folded) return;
    const panel = box.current!;
    let last = `${panel.style.width} ${panel.style.height}`;
    let timer = 0;
    const watcher = new ResizeObserver(() => {
      const size = `${panel.style.width} ${panel.style.height}`;
      if (size === last) return;
      last = size;
      clearTimeout(timer);
      const pixels = (text: string) => Math.round(parseFloat(text)) || undefined;
      timer = window.setTimeout(() => resize.current(name as PanelName, { width: pixels(panel.style.width), height: pixels(panel.style.height) }), 200);
    });
    watcher.observe(panel);
    return () => (clearTimeout(timer), watcher.disconnect());
  }, [free, folded, name]);

  const at = dock ? dock.row.indexOf(dock.name) : -1;
  const next = dock?.row[at + 1] ?? null;
  const into = (event: DragEvent) => !!onDropItem && isItemDrag(event);
  const target = layout.moving?.target;
  const marked = !!dock && !spot && target?.left === dock.left && target.before === dock.name;
  return (
    <section
      ref={box}
      className={`block ${className} ${spot ? "free" : ""} ${moving ? "moving" : ""} ${folded ? "folded" : ""} ${over ? "over" : ""} ${marked ? "above" : ""}`}
      style={
        spot && {
          // However small the window has become, its title can be reached.
          left: moving ? spot.x : `min(${spot.x}px, 100vw - 5rem)`,
          top: moving ? spot.y : `min(${spot.y}px, 100vh - 2rem)`,
          width: spot.width,
          height: folded ? undefined : spot.height,
          zIndex: moving ? 1000 : 1 + layout.order.indexOf(name as PanelName),
        }
      }
      data-panel={dock && !spot ? name : undefined}
      data-tour={name}
      aria-label={label}
      onPointerDownCapture={() => spot && layout.toFront(name as PanelName)}
      onDragOver={(event) => {
        setOver(into(event));
        if (!into(event)) return;
        event.preventDefault();
        event.stopPropagation();
      }}
      onDragLeave={(event) => !event.currentTarget.contains(event.relatedTarget as Node | null) && setOver(false)}
      onDropCapture={() => setOver(false)}
      onDrop={(event) => {
        if (!into(event)) return;
        event.preventDefault();
        event.stopPropagation();
        onDropItem!(draggedItem(event)!);
      }}
    >
      <header
        onPointerDown={(event) => dock && layout.grab(event, dock.name)}
        onDoubleClick={(event) => !(event.target as Element).closest("button") && layout.fold(name)}
        title={dock && "Drag it anywhere, or to a side to dock it there"}
      >
        <strong>{title}</strong>
        {dock && !spot && (
          <span className="shift">
            <button onClick={() => layout.place(dock.name, dock.left, dock.row[at - 1])} disabled={at <= 0} title="Move up" aria-label={`Move ${label} up`}>
              ▴
            </button>
            <button onClick={() => layout.place(dock.name, dock.left, dock.row[at + 2] ?? null)} disabled={!next} title="Move down" aria-label={`Move ${label} down`}>
              ▾
            </button>
            <button onClick={() => layout.place(dock.name, !dock.left, dock.name)} title={dock.left ? "Move to the right side" : "Move to the left side"} aria-label={`Move ${label} to the other side`}>
              {dock.left ? "▸" : "◂"}
            </button>
          </span>
        )}
        <button onClick={() => layout.fold(name)} aria-expanded={!folded} title={folded ? "Unfold" : "Fold"} aria-label={`${folded ? "Unfold" : "Fold"} ${label}`}>
          {folded ? "+" : "−"}
        </button>
        {onClose && (
          <button onClick={onClose} title="Close" aria-label={`Close ${label}`}>
            ×
          </button>
        )}
      </header>
      {!folded && <div className="inside">{children}</div>}
    </section>
  );
}
