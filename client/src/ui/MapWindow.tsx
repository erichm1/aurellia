import { useEffect, useRef, useState } from "react";
import type { Bot } from "../game/bot";
import type { GameClient } from "../game/GameClient";
import { strainColor } from "../game/strains";
import type { WorldMap } from "../game/worldmap";
import type { Spot } from "../net/api";
import { mapPicture } from "./mapPicture";
import { useClientEvents } from "./useClient";
import { Window } from "./Window";

const REDRAW_MS = 100;
const MINI = 164;
const ZOOMS = [1.5, 2, 3, 4, 6, 8, 12];

interface View {
  slot: number;
  /** The tile in the middle, and how many pixels a tile has. */
  x: number;
  y: number;
  zoom: number;
}

const COLORS = { me: "#ffffff", player: "#7fb8ff", group: "#8fe08a", person: "#ffd84a", monster: "#ff6b5e", way: "#9fe8ff", stop: "#ffb454" };

function draw(canvas: HTMLCanvasElement, client: GameClient, bot: Bot, map: WorldMap, view: View, detailed: boolean): void {
  const context = canvas.getContext("2d")!;
  const { width, height } = canvas;
  const { zoom } = view;
  const left = width / 2 - (view.x + 0.5) * zoom;
  const top = height / 2 - (view.y + 0.5) * zoom;
  const at = (x: number, y: number) => [left + (x + 0.5) * zoom, top + (y + 0.5) * zoom] as const;
  context.fillStyle = "#0a0f0c";
  context.fillRect(0, 0, width, height);
  context.imageSmoothingEnabled = false;
  context.drawImage(mapPicture(map, client.art), left, top, map.width * zoom, map.height * zoom);

  const dot = (x: number, y: number, color: string, size: number) => {
    context.beginPath();
    context.arc(...at(x, y), size, 0, 2 * Math.PI);
    context.fillStyle = color;
    context.fill();
    context.strokeStyle = "#000c";
    context.lineWidth = 1;
    context.stroke();
  };
  const label = (text: string, x: number, y: number, color: string, above = 7) => {
    const [px, py] = at(x, y);
    context.font = "600 11px system-ui, sans-serif";
    context.textAlign = "center";
    context.lineWidth = 3;
    context.strokeStyle = "#000c";
    context.strokeText(text, px, py - above);
    context.fillStyle = color;
    context.fillText(text, px, py - above);
  };
  const here = <T extends Spot>(spots: T[]) => spots.filter(({ slot }) => slot === view.slot);

  const guide = client.atlas?.guide;
  if (guide) {
    for (const { x, y, tide } of here(guide.links)) {
      if (tide) continue;
      const [px, py] = at(x, y);
      context.fillStyle = COLORS.way;
      context.strokeStyle = "#000c";
      context.fillRect(px - 2.5, py - 2.5, 5, 5);
      context.strokeRect(px - 3, py - 3, 6, 6);
    }
    if (detailed) {
      for (const spawn of here(guide.spawns)) {
        const { name, level, boss } = guide.monsters[spawn.monster];
        context.beginPath();
        context.arc(...at(spawn.x, spawn.y), (spawn.radius + 0.5) * zoom, 0, 2 * Math.PI);
        context.strokeStyle = boss ? "#ff6b5e" : "#ff6b5e80";
        context.lineWidth = boss ? 2 : 1;
        context.stroke();
        label(`${name} ${level}`, spawn.x, spawn.y, boss ? "#ff9d94" : "#ffd0cb", 0);
      }
    }
    for (const { x, y, name } of here(guide.people)) {
      dot(x, y, COLORS.person, detailed ? 3.5 : 2.5);
      if (detailed && zoom >= 4) label(name, x, y, COLORS.person);
    }
  }

  const stops = here(bot.route);
  if (stops.length && (detailed || bot.mode === "route" || bot.recording)) {
    context.beginPath();
    stops.forEach(({ x, y }) => context.lineTo(...at(x, y)));
    context.strokeStyle = COLORS.stop;
    context.lineWidth = 1.5;
    context.stroke();
    // A round often comes back over the same waypoint. Then it has one label with all its numbers, if they fit.
    const numbers = new Map<string, number[]>();
    bot.route.forEach(({ slot, x, y }, i) => slot === view.slot && numbers.set(`${x},${y}`, [...(numbers.get(`${x},${y}`) ?? []), i + 1]));
    for (const { x, y } of stops) dot(x, y, COLORS.stop, 2.5);
    if (detailed) {
      const taken: [number, number, number][] = [];
      for (const [tile, all] of numbers) {
        const [x, y] = tile.split(",").map(Number);
        const [px, py] = at(x, y);
        const text = all.join(" · ");
        const half = text.length * 3.5;
        if (taken.some(([ox, oy, other]) => Math.abs(ox - px) < half + other && Math.abs(oy - py) < 11)) continue;
        taken.push([px, py, half]);
        label(text, x, y, COLORS.stop, 5);
      }
    }
  }

  const me = client.here();
  if (me.slot !== view.slot) return;
  const members = client.party?.members.map(([id]) => id) ?? [];
  for (const { info } of client.others.values()) {
    if (info.servant) continue;
    if (info.npc) {
      const sign = client.marks.get(info.id);
      const { x, y } = client.spotOf(info.x, info.y);
      if (sign) label(sign, x, y, "#ffd84a", 5);
      continue;
    }
    const { x, y } = client.spotOf(info.x, info.y);
    dot(x, y, info.echo ? "#a78bff" : info.strain ? strainColor(info)! : info.monster ? COLORS.monster : members.includes(info.id) ? COLORS.group : COLORS.player, info.boss || info.strain || info.echo ? 4 : 2.5);
  }
  const goal = bot.goal;
  if (goal?.slot === view.slot) {
    const [px, py] = at(goal.x, goal.y);
    context.strokeStyle = "#fff";
    context.lineWidth = 1.5;
    context.beginPath();
    context.moveTo(px - 4, py - 4);
    context.lineTo(px + 4, py + 4);
    context.moveTo(px + 4, py - 4);
    context.lineTo(px - 4, py + 4);
    context.stroke();
  }
  dot(me.x, me.y, COLORS.me, 3.5);
}

const tileAt = (event: { clientX: number; clientY: number }, canvas: HTMLCanvasElement, view: View): Spot => {
  const box = canvas.getBoundingClientRect();
  return {
    slot: view.slot,
    x: Math.floor((event.clientX - box.left - box.width / 2) / view.zoom + view.x + 0.5),
    y: Math.floor((event.clientY - box.top - box.height / 2) / view.zoom + view.y + 0.5),
  };
};

const walk = (bot: Bot, client: GameClient, spot: Spot) => {
  const map = client.atlas?.maps.get(spot.slot);
  if (map && !map.inside(spot.x, spot.y)) return;
  // Whoever clicks on a tree or a wall means the ground next to it.
  void bot.walkTo(spot, map && !map.walkable(spot.x, spot.y) ? 1 : 0);
};

/** Whoever or whatever is at a place on the map, to show when you point at it. */
function nameAt(client: GameClient, { slot, x, y }: Spot, near: number): string {
  const close = (spot: { x: number; y: number }) => Math.max(Math.abs(spot.x - x), Math.abs(spot.y - y)) <= near;
  if (slot === client.here().slot) for (const { info } of client.others.values()) if (close(client.spotOf(info.x, info.y))) return info.name;
  const guide = client.atlas?.guide;
  return guide?.people.find((person) => person.slot === slot && close(person))?.name ?? (guide?.links.some((link) => link.slot === slot && close(link)) ? "A way to another place" : "");
}

/** How long until the water rises or falls, where there is a tide. */
function TideClock({ client }: { client: GameClient }) {
  useClientEvents(client, "map", "ways");
  const { place, ways } = client;
  const seconds = ways.find((way) => way.tide && way.slot === place?.slot)?.tide;
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    if (!seconds) return;
    const timer = setInterval(() => setNow(Date.now() / 1000), 500);
    return () => clearInterval(timer);
  }, [seconds]);
  if (!seconds) return null;
  const left = Math.max(0, Math.ceil(seconds - (now % seconds)));
  return (
    <p className={left <= 15 ? "tide soon" : "tide"}>
      The tide turns in {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
    </p>
  );
}

/** Always in sight, with you in the middle. A click walks there, and the wheel zooms. Only the large map can be moved. */
export function MiniMap({ client, bot, open, onOpen }: { client: GameClient; bot: Bot; open: boolean; onOpen: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [zoom, setZoom] = useState(2);
  const view = useRef<View>({ slot: 0, x: 0, y: 0, zoom: 0 });
  useEffect(() => {
    const paint = () => {
      if (!canvas.current || client.travelling || document.hidden) return;
      view.current = { ...client.here(), zoom: ZOOMS[zoom] };
      draw(canvas.current, client, bot, client.map, view.current, false);
    };
    paint();
    const timer = setInterval(paint, REDRAW_MS);
    return () => clearInterval(timer);
  }, [client, bot, zoom]);
  const closer = (by: number) => setZoom((old) => Math.min(ZOOMS.length - 1, Math.max(0, old + by)));
  // React listens passively, and then the sidebar would scroll.
  useEffect(() => {
    const element = canvas.current!;
    const turn = (event: WheelEvent) => {
      event.preventDefault();
      closer(event.deltaY < 0 ? 1 : -1);
    };
    element.addEventListener("wheel", turn, { passive: false });
    return () => element.removeEventListener("wheel", turn);
  }, []);
  return (
    <>
      <canvas
        ref={canvas}
        width={MINI}
        height={MINI}
        role="img"
        aria-label="Map of what is around you. Click to walk there, turn the wheel to zoom."
        onPointerMove={(event) => {
          event.currentTarget.title = nameAt(client, tileAt(event, event.currentTarget, view.current), Math.ceil(3 / view.current.zoom));
        }}
        onClick={(event) => walk(bot, client, tileAt(event, event.currentTarget, view.current))}
      />
      <div className="tools">
        <button onClick={() => closer(1)} disabled={zoom === ZOOMS.length - 1} title="Closer" aria-label="Show less of the map, but larger">
          +
        </button>
        <button onClick={() => closer(-1)} disabled={!zoom} title="Further away" aria-label="Show more of the map">
          −
        </button>
        <button onClick={onOpen} aria-pressed={open} title={`${open ? "Close" : "Open"} the large map (M)`} aria-label="Large map">
          ⛶
        </button>
      </div>
      <TideClock client={client} />
    </>
  );
}

/** Every map there is, with who lives where. */
export function MapWindow({ client, bot, onClose }: { client: GameClient; bot: Bot; onClose: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [view, setView] = useState<View>(() => ({ ...client.here(), zoom: 6 }));
  const [map, setMap] = useState<WorldMap | null>(null);
  const [marking, setMarking] = useState(false);
  const [problem, setProblem] = useState("");
  const drag = useRef<{ x: number; y: number; moved: boolean; view: View } | null>(null);
  useClientEvents(client, "atlas");

  useEffect(() => {
    client.loadAtlas().catch(() => setProblem("Not everything could be loaded."));
  }, [client]);
  useEffect(() => {
    let gone = false;
    client.mapOf(view.slot)?.then((loaded) => gone || setMap(loaded), () => gone || setProblem("The map could not be loaded.")); // prettier-ignore
    return () => void (gone = true);
  }, [client, view.slot, client.map]);
  useEffect(() => {
    if (!map) return;
    const paint = () => canvas.current && draw(canvas.current, client, bot, map, view, true);
    paint();
    const timer = setInterval(paint, REDRAW_MS * 2);
    return () => clearInterval(timer);
  }, [client, bot, map, view]);
  // React listens passively, and then the page around it would scroll.
  useEffect(() => {
    const element = canvas.current!;
    const zoom = (event: WheelEvent) => {
      event.preventDefault();
      setView((old) => {
        const next = Math.min(20, Math.max(1.5, old.zoom * (event.deltaY < 0 ? 1.25 : 0.8)));
        const box = element.getBoundingClientRect();
        const [dx, dy] = [event.clientX - box.left - box.width / 2, event.clientY - box.top - box.height / 2];
        return { ...old, zoom: next, x: old.x + dx / old.zoom - dx / next, y: old.y + dy / old.zoom - dy / next };
      });
    };
    element.addEventListener("wheel", zoom, { passive: false });
    return () => element.removeEventListener("wheel", zoom);
  }, []);

  const maps = client.atlas?.guide.maps ?? [];
  const show = (slot: number) => {
    const here = client.here();
    const size = client.atlas?.maps.get(slot);
    setView({ slot, zoom: view.zoom, ...(slot === here.slot ? { x: here.x, y: here.y } : { x: (size?.width ?? 0) / 2, y: (size?.height ?? 0) / 2 }) });
  };
  return (
    <Window title="Map" className="map" onClose={onClose}>
      <div className="line">
        <select value={view.slot} onChange={(event) => show(Number(event.target.value))} aria-label="Which map">
          {maps.map(({ slot, name }) => (
            <option key={slot} value={slot}>
              {name}
            </option>
          ))}
        </select>
        <button onClick={() => show(client.here().slot)}>Where I am</button>
        <button aria-pressed={marking} onClick={() => setMarking(!marking)}>
          Set waypoints
        </button>
      </div>
      <canvas
        ref={canvas}
        width={560}
        height={430}
        role="img"
        aria-label="The map. Click to walk there, drag to look around, turn the wheel to zoom."
        onPointerDown={(event) => {
          drag.current = { x: event.clientX, y: event.clientY, moved: false, view };
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          const start = drag.current;
          if (!start) return;
          const [dx, dy] = [event.clientX - start.x, event.clientY - start.y];
          start.moved ||= Math.hypot(dx, dy) > 4;
          if (start.moved) setView({ ...start.view, x: start.view.x - dx / view.zoom, y: start.view.y - dy / view.zoom });
        }}
        onPointerUp={(event) => {
          const start = drag.current;
          drag.current = null;
          if (!start || start.moved) return;
          const spot = tileAt(event, event.currentTarget, view);
          if (!marking) walk(bot, client, spot);
          else if (client.atlas?.maps.get(spot.slot)?.walkable(spot.x, spot.y)) bot.addWaypoint(spot);
        }}
      />
      <small className="muted">
        {problem || (marking ? "Click to add a waypoint for the cavebot." : "Click to walk there. Drag to look around, turn the wheel to zoom.")}
      </small>
    </Window>
  );
}
