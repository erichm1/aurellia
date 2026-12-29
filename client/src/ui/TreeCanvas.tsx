// Draws the passive tree, for playing and for the studio: drag to look around, turn the wheel to zoom.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { type Family, family, type Web } from "../game/passives";
import type { TreeNode } from "../net/api";

export const FAMILY_COLORS: Record<Family, string> = { attack: "#ec7a52", defence: "#6fa8dc", life: "#76c46a", mind: "#b48cf0", body: "#d8c07a" };
const RADIUS = { START: 46, ATTRIBUTE: 15, SMALL: 17, NOTABLE: 28, KEYSTONE: 38, SOCKET: 24 };
const [NEAREST, FURTHEST] = [1.8, 0.09];
/** Names are drawn from this size on. */
const NAMES = { START: 0.2, KEYSTONE: 0.3, NOTABLE: 0.6 } as Partial<Record<TreeNode["kind"], number>>;

interface Props {
  web: Web;
  taken: { has(id: number): boolean };
  /** Marked as well, but not yet learned. */
  planned?: { has(id: number): boolean };
  /** Where somebody begins. */
  start?: number | null;
  chosen: number | null;
  /** What was searched for. The rest is dimmed. */
  found?: { has(id: number): boolean } | null;
  /** The colour of the gem in a socket. */
  gem?: (id: number) => string | undefined;
  /** Called when the mouse goes to another node. */
  onHover?: (id: number | null) => void;
  onPick: (id: number | null, at: { x: number; y: number }) => void;
  /** Lets nodes be dragged to another place. */
  onMove?: (id: number, x: number, y: number) => void;
  tip: (node: TreeNode) => ReactNode;
  /** Change it to look at another node. Without one, everything is shown. */
  look: { id: number | null; zoom?: number };
  label: string;
}

export function TreeCanvas({ web, taken, planned, start, chosen, found, gem, onHover, onPick, onMove, tip, look, label }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [view, setView] = useState({ x: 0, y: 0, zoom: 0.4 });
  const [hover, setHover] = useState<number | null>(null);
  const drag = useRef<{ x: number; y: number; from: typeof view; node: TreeNode | null; moved: boolean } | null>(null);

  useEffect(() => {
    const node = look.id === null ? null : web.nodes.get(look.id);
    if (node) setView((old) => ({ x: node.x, y: node.y, zoom: look.zoom ?? old.zoom }));
    else {
      const [across, down] = [web.rules.nodes.map(({ x }) => x), web.rules.nodes.map(({ y }) => y)];
      const [left, right, top, bottom] = [Math.min(...across), Math.max(...across), Math.min(...down), Math.max(...down)];
      const { width, height } = canvas.current!.getBoundingClientRect();
      const zoom = Math.min(width / (right - left + 200), height / (bottom - top + 200));
      setView({ x: (left + right) / 2, y: (top + bottom) / 2, zoom: Math.max(FURTHEST, zoom || 0) });
    }
    // Only when asked to look somewhere, not when the tree is edited.
  }, [look]);
  useEffect(() => {
    const watch = new ResizeObserver(([{ contentRect }]) => setSize({ width: Math.round(contentRect.width), height: Math.round(contentRect.height) }));
    watch.observe(canvas.current!);
    return () => watch.disconnect();
  }, []);
  // React listens passively, and then the page around it would scroll.
  useEffect(() => {
    const element = canvas.current!;
    const turn = (event: WheelEvent) => {
      event.preventDefault();
      const box = element.getBoundingClientRect();
      const [dx, dy] = [event.clientX - box.left - box.width / 2, event.clientY - box.top - box.height / 2];
      setView((old) => {
        const zoom = Math.min(NEAREST, Math.max(FURTHEST, old.zoom * (event.deltaY < 0 ? 1.2 : 1 / 1.2)));
        return { zoom, x: old.x + dx / old.zoom - dx / zoom, y: old.y + dy / old.zoom - dy / zoom };
      });
    };
    element.addEventListener("wheel", turn, { passive: false });
    return () => element.removeEventListener("wheel", turn);
  }, []);

  const screen = ({ x, y }: { x: number; y: number }) => [(x - view.x) * view.zoom + size.width / 2, (y - view.y) * view.zoom + size.height / 2] as const;

  useEffect(() => {
    const context = canvas.current!.getContext("2d")!;
    const sharp = window.devicePixelRatio || 1;
    canvas.current!.width = size.width * sharp;
    canvas.current!.height = size.height * sharp;
    context.scale(sharp, sharp);
    const { zoom } = view;
    const mine = (id: number) => taken.has(id) || id === start;
    const soon = (id: number) => planned?.has(id) ?? false;
    const visible = ([x, y]: readonly [number, number], margin = 60) => x > -margin && y > -margin && x < size.width + margin && y < size.height + margin;

    // Lines in three goes, so that the bright ones are on top.
    const strokes: Record<string, [readonly [number, number], readonly [number, number]][]> = { "#3d4a42": [], "#8fb8e8": [], "#e8b64c": [] };
    for (const [a, b] of web.rules.links) {
      const [from, to] = [web.nodes.get(a), web.nodes.get(b)];
      if (!from || !to) continue;
      const [p, q] = [screen(from), screen(to)];
      if (!visible(p, 400) && !visible(q, 400)) continue;
      const known = [a, b].map((id) => (mine(id) ? 2 : soon(id) ? 1 : 0));
      strokes[known[0] === 2 && known[1] === 2 ? "#e8b64c" : known[0] && known[1] ? "#8fb8e8" : "#3d4a42"].push([p, q]);
    }
    Object.entries(strokes).forEach(([color, lines], i) => {
      context.strokeStyle = color;
      context.lineWidth = Math.max(1, (i ? 7 : 4) * zoom);
      context.beginPath();
      for (const [p, q] of lines) {
        context.moveTo(...p);
        context.lineTo(...q);
      }
      context.stroke();
    });

    context.textAlign = "center";
    context.textBaseline = "top";
    for (const node of web.rules.nodes) {
      const at = screen(node);
      if (!visible(at)) continue;
      const { id, kind } = node;
      const [x, y] = at;
      const radius = Math.max(kind === "KEYSTONE" ? 5 : kind === "NOTABLE" || kind === "SOCKET" ? 3.5 : 2, RADIUS[kind] * zoom);
      const color = kind === "START" ? "#e9e6d8" : kind === "SOCKET" ? (gem?.(id) ?? "#7fd6c2") : kind === "KEYSTONE" ? "#f0c04c" : kind === "ATTRIBUTE" ? "#b9b39c" : FAMILY_COLORS[family(node)];
      const has = mine(id);
      context.globalAlpha = found && !found.has(id) && !has ? 0.25 : 1;
      context.beginPath();
      if (kind === "KEYSTONE" || kind === "SOCKET") {
        // A diamond, so that the special ones can be told apart without colours.
        const reach = radius * (kind === "KEYSTONE" ? 1.2 : 1.1);
        context.moveTo(x, y - reach);
        context.lineTo(x + reach, y);
        context.lineTo(x, y + reach);
        context.lineTo(x - reach, y);
        context.closePath();
      } else context.arc(x, y, radius, 0, Math.PI * 2);
      context.fillStyle = has ? color : "#1a231e";
      context.fill();
      if (soon(id)) {
        context.fillStyle = `${color}66`;
        context.fill();
      }
      context.lineWidth = Math.max(1, (kind === "NOTABLE" || kind === "KEYSTONE" ? 6 : 4) * zoom);
      context.strokeStyle = has ? "#fff2cf" : color;
      context.stroke();
      if (kind === "SOCKET" && gem?.(id)) {
        context.beginPath();
        context.arc(x, y, radius * 0.5, 0, Math.PI * 2);
        context.fillStyle = has ? "#1a231e" : color;
        context.fill();
      }
      if (id === chosen || id === hover || found?.has(id)) {
        context.beginPath();
        context.arc(x, y, radius * 1.25 + 4, 0, Math.PI * 2);
        context.lineWidth = 2;
        context.strokeStyle = id === chosen ? "#fff" : id === hover ? "#ffffffaa" : "#ffe27a";
        context.stroke();
      }
      if (zoom >= (NAMES[kind] ?? 9)) {
        context.font = `${kind === "NOTABLE" ? "" : "600 "}${Math.max(11, Math.min(15, 26 * zoom))}px system-ui, sans-serif`;
        context.lineWidth = 3;
        context.strokeStyle = "#0d1411";
        context.fillStyle = has ? "#ffe9a8" : "#e9e6d8";
        context.strokeText(node.name, x, y + radius * 1.2 + 4);
        context.fillText(node.name, x, y + radius * 1.2 + 4);
      }
    }
    context.globalAlpha = 1;
  });

  const world = (event: { clientX: number; clientY: number }) => {
    const box = canvas.current!.getBoundingClientRect();
    return { x: (event.clientX - box.left - box.width / 2) / view.zoom + view.x, y: (event.clientY - box.top - box.height / 2) / view.zoom + view.y };
  };
  /** The node under the mouse. Small ones are easier to hit than they look. */
  const under = (event: { clientX: number; clientY: number }): TreeNode | null => {
    const { x, y } = world(event);
    let best: TreeNode | null = null;
    let least = Infinity;
    for (const node of web.rules.nodes) {
      const away = Math.hypot(node.x - x, node.y - y);
      if (away < least && away <= Math.max(RADIUS[node.kind] + 6, 9 / view.zoom)) [best, least] = [node, away];
    }
    return best;
  };
  const point = (id: number | null) => {
    if (id === hover) return;
    setHover(id);
    onHover?.(id);
  };

  const shown = hover === null ? null : web.nodes.get(hover);
  const [tipX, tipY] = shown ? screen(shown) : [0, 0];
  return (
    <div className="tree-view">
      <canvas
        ref={canvas}
        role="img"
        aria-label={label}
        onPointerDown={(event) => {
          drag.current = { x: event.clientX, y: event.clientY, from: view, node: onMove ? under(event) : null, moved: false };
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          const held = drag.current;
          if (!held) return point(under(event)?.id ?? null);
          const [dx, dy] = [event.clientX - held.x, event.clientY - held.y];
          held.moved ||= Math.hypot(dx, dy) > 4;
          if (!held.moved) return;
          point(null);
          if (held.node) onMove!(held.node.id, Math.round(held.node.x + dx / view.zoom), Math.round(held.node.y + dy / view.zoom));
          else setView({ ...view, x: held.from.x - dx / view.zoom, y: held.from.y - dy / view.zoom });
        }}
        onPointerUp={(event) => {
          if (drag.current && !drag.current.moved) onPick(under(event)?.id ?? null, world(event));
          drag.current = null;
        }}
        onPointerCancel={() => (drag.current = null)}
        onPointerLeave={() => point(null)}
        style={{ cursor: hover === null ? "grab" : "pointer" }}
      />
      {shown && (
        <div
          className="panel tree-tip"
          style={{
            ...(tipX > size.width / 2 ? { right: size.width - tipX + 24 } : { left: tipX + 24 }),
            ...(tipY > size.height / 2 ? { bottom: size.height - tipY - 10 } : { top: tipY - 10 }),
          }}
        >
          {tip(shown)}
        </div>
      )}
    </div>
  );
}
