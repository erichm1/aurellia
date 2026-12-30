// Draws a map being edited onto a canvas.
import { type Art, FACING, FRAME, paint } from "../game/art";
import { objectFrame, roofFrames } from "../game/worldmap";
import type { MonsterEntry } from "../net/api";
import type { MapSession, Tile } from "./session";

const TILE = 32;
const ZONES = {
  SAFE: ["rgb(120 220 130 / 0.1)", "#8fe08f"],
  JAIL: ["rgb(230 120 90 / 0.2)", "#f0997a"],
  QUEST: ["rgb(200 150 255 / 0.12)", "#d3aeff"],
} as const;

export interface View {
  /** The tile coordinates at the top left of the canvas. */
  x: number;
  y: number;
  zoom: number;
}

export interface Overlay {
  blocked: boolean[] | null;
  grid: boolean;
  roofs: boolean;
  marks: boolean;
  monsters: Map<string, MonsterEntry>;
  spawn: number | null;
  zone: number | null;
  person: number | null;
  link: number | null;
  chest: number | null;
  vein: number | null;
  /** The names of all maps, by key. */
  names: Map<string, string>;
  /** Tiles about to be painted. */
  cursor: Tile[];
}

export function drawGround(context: CanvasRenderingContext2D, art: Art, tile: number, x: number, y: number, size = TILE): void {
  const { columns } = art.tileset;
  const [sx, sy] = [1 + (tile % columns) * 34, 1 + Math.floor(tile / columns) * 34];
  context.drawImage(art.ground, sx, sy, TILE, TILE, x, y, size, size);
}

export function drawObject(context: CanvasRenderingContext2D, art: Art, frame: number, right: number, bottom: number): void {
  const columns = Math.floor(art.objects.width / FRAME);
  const [sx, sy] = [(frame % columns) * FRAME, Math.floor(frame / columns) * FRAME];
  context.drawImage(art.objects, sx, sy, FRAME, FRAME, right - FRAME, bottom - FRAME, FRAME, FRAME);
}

export function drawMap(context: CanvasRenderingContext2D, art: Art, session: MapSession, view: View, overlay: Overlay): void {
  const { map, doc } = session;
  const { width, height } = context.canvas;
  const size = TILE * view.zoom;
  context.setTransform(1, 0, 0, 1, 0, 0);
  context.fillStyle = "#0a0f0c";
  context.fillRect(0, 0, width, height);
  context.imageSmoothingEnabled = view.zoom < 1;
  context.setTransform(view.zoom, 0, 0, view.zoom, Math.round(-view.x * size), Math.round(-view.y * size));
  const left = Math.max(0, Math.floor(view.x));
  const top = Math.max(0, Math.floor(view.y));
  // Objects are up to two tiles wide and tall, and reach up and to the left.
  const right = Math.min(map.width - 1, Math.floor(view.x + width / size) + 1);
  const bottom = Math.min(map.height - 1, Math.floor(view.y + height / size) + 1);

  for (let y = top; y <= bottom; y++) {
    for (let x = left; x <= right; x++) {
      for (const tile of session.groundAt(x, y)) drawGround(context, art, tile, x * TILE, y * TILE);
    }
  }
  for (const flat of [true, false]) {
    for (let y = top; y <= bottom; y++) {
      for (let x = left; x <= right; x++) {
        const index = map.objects[y * map.width + x];
        if (!index || !!art.tileset.objects[map.palette[index]]?.flat !== flat) continue;
        const frame = objectFrame(map, art.tileset, x, y);
        if (frame !== null) drawObject(context, art, frame, (x + 1) * TILE, (y + 1) * TILE);
      }
    }
  }

  if (overlay.roofs && map.roofs) {
    // They lie one tile further to the upper left than the houses they belong to.
    for (let y = top; y <= Math.min(map.height - 1, bottom + 1); y++) {
      for (let x = left; x <= Math.min(map.width - 1, right + 1); x++) {
        for (const frame of roofFrames(map, art.tileset, x, y)) drawObject(context, art, frame, x * TILE, y * TILE);
      }
    }
  }

  const line = 1 / view.zoom;
  context.lineWidth = line;
  if (overlay.blocked) {
    context.fillStyle = "rgb(220 40 40 / 0.4)";
    for (let y = top; y <= bottom; y++) {
      for (let x = left; x <= right; x++) {
        if (overlay.blocked[y * map.width + x]) context.fillRect(x * TILE, y * TILE, TILE, TILE);
      }
    }
  }
  if (overlay.grid && view.zoom >= 0.5) {
    context.strokeStyle = "rgb(0 0 0 / 0.35)";
    context.beginPath();
    for (let x = left; x <= right + 1; x++) {
      context.moveTo(x * TILE, top * TILE);
      context.lineTo(x * TILE, (bottom + 1) * TILE);
    }
    for (let y = top; y <= bottom + 1; y++) {
      context.moveTo(left * TILE, y * TILE);
      context.lineTo((right + 1) * TILE, y * TILE);
    }
    context.stroke();
  }
  if (overlay.marks) {
    doc.zones.forEach((zone, i) => {
      const box = [zone.x1 * TILE, zone.y1 * TILE, (zone.x2 - zone.x1 + 1) * TILE, (zone.y2 - zone.y1 + 1) * TILE] as const;
      const [fill, border] = ZONES[zone.kind];
      context.fillStyle = fill;
      context.fillRect(...box);
      context.strokeStyle = border;
      context.lineWidth = line * (i === overlay.zone ? 4 : 2);
      context.strokeRect(...box);
      if (zone.kind === "QUEST") label(context, zone.key, (zone.x1 + zone.x2) / 2, zone.y1, view.zoom, border);
    });
    doc.spawns.forEach((spawn, i) => {
      const chosen = i === overlay.spawn;
      const span = (spawn.radius * 2 + 1) * TILE;
      context.strokeStyle = chosen ? "#ffd76a" : "rgb(255 140 110 / 0.75)";
      context.lineWidth = line * (chosen ? 3 : 1.5);
      context.strokeRect((spawn.x - spawn.radius) * TILE, (spawn.y - spawn.radius) * TILE, span, span);
      const monster = overlay.monsters.get(spawn.monster);
      if (monster) {
        context.drawImage(paint(art, monster.look), 6 * FRAME, 0, FRAME, FRAME, (spawn.x - 1) * TILE, (spawn.y - 1) * TILE, FRAME, FRAME);
      }
      context.strokeRect(spawn.x * TILE, spawn.y * TILE, TILE, TILE);
      label(context, `${spawn.amount} ${monster?.name ?? spawn.monster}`, spawn.x, spawn.y, view.zoom, "#ffc9b3");
    });
    doc.npcs.forEach((npc, i) => {
      const frame = FACING[npc.direction] * 3 * FRAME;
      context.drawImage(paint(art, npc.look), frame, 0, FRAME, FRAME, (npc.x - 1) * TILE, (npc.y - 1) * TILE, FRAME, FRAME);
      context.strokeStyle = i === overlay.person ? "#ffd76a" : "#9fe0b0";
      context.lineWidth = line * (i === overlay.person ? 3 : 1.5);
      context.strokeRect(npc.x * TILE, npc.y * TILE, TILE, TILE);
      label(context, npc.name, npc.x, npc.y, view.zoom, "#9fe0b0");
    });
    const spot = (x: number, y: number, text: string, color: string, chosen: boolean) => {
      context.strokeStyle = chosen ? "#ffd76a" : color;
      context.lineWidth = line * (chosen ? 4 : 2.5);
      context.strokeRect(x * TILE, y * TILE, TILE, TILE);
      label(context, text, x, y, view.zoom, color);
    };
    doc.links.forEach((way, i) => spot(way.x, way.y, `to ${overlay.names.get(way.to_map) ?? way.to_map}`, "#8fd6ff", i === overlay.link));
    doc.chests.forEach((chest, i) => spot(chest.x, chest.y, chest.key.replaceAll("_", " "), "#ffe28a", i === overlay.chest));
    doc.veins.forEach((vein, i) => spot(vein.x, vein.y, vein.item.replaceAll("_", " "), "#d9b38c", i === overlay.vein));
    for (const town of doc.towns) {
      context.fillStyle = "rgb(110 180 255 / 0.55)";
      context.fillRect(town.x * TILE, town.y * TILE, TILE, TILE);
      label(context, `${town.name}: players return here`, town.x, town.y, view.zoom, "#bcdcff");
    }
  }
  context.strokeStyle = "#ffffff";
  context.lineWidth = line;
  if (overlay.cursor.length) {
    // The outline of the whole area: only the sides that no other tile touches.
    const inside = new Set(overlay.cursor.map(([x, y]) => `${x},${y}`));
    context.beginPath();
    for (const [x, y] of overlay.cursor) {
      const [x1, y1, x2, y2] = [x * TILE, y * TILE, (x + 1) * TILE, (y + 1) * TILE];
      for (const [dx, dy, ax, ay, bx, by] of [
        [0, -1, x1, y1, x2, y1],
        [0, 1, x1, y2, x2, y2],
        [-1, 0, x1, y1, x1, y2],
        [1, 0, x2, y1, x2, y2],
      ]) {
        if (inside.has(`${x + dx},${y + dy}`)) continue;
        context.moveTo(ax, ay);
        context.lineTo(bx, by);
      }
    }
    context.stroke();
  }
}

function label(context: CanvasRenderingContext2D, text: string, x: number, y: number, zoom: number, color: string): void {
  if (zoom < 0.4) return;
  context.font = `600 ${12 / zoom}px system-ui, sans-serif`;
  context.textAlign = "center";
  context.lineWidth = 3 / zoom;
  context.save();
  context.strokeStyle = "#000000";
  context.lineJoin = "round";
  context.strokeText(text, (x + 0.5) * TILE, (y + 1) * TILE + 13 / zoom);
  context.fillStyle = color;
  context.fillText(text, (x + 0.5) * TILE, (y + 1) * TILE + 13 / zoom);
  context.restore();
}
