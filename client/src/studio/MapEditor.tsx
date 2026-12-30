import { type PointerEvent as ReactPointer, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { Art } from "../game/art";
import { blockedTiles, compact, groundAt, objectAt, roofAt } from "../game/worldmap";
import {
  type ApiError,
  type Chest,
  type Vein,
  deleteMap,
  getMap,
  type MapDocument,
  type NpcEntry,
  type Spawn,
  type Studio,
  saveMap,
  type Topic,
  type Versioned,
  type Way,
  type Zone,
} from "../net/api";
import { useArt } from "../ui/LookView";
import { drawGround, drawMap, drawObject, type View } from "./drawing";
import { Choice, NumberField, Section, slug, TextField } from "./fields";
import { ItemList } from "./ItemList";
import { LookEditor } from "./LookEditor";
import { ChestForm, VeinForm, WAY_KINDS, WayForm } from "./WayForms";
import { between, type Layer, MapSession, rectangle, square, type Tile } from "./session";

const TILE = 32;
const ZOOMS = [0.25, 0.5, 1, 1.5, 2, 3];
const ZONE_KINDS = { SAFE: "Safe: no fighting", JAIL: "Jail: staff send people here", QUEST: "Place: quests send people here" };
const MAP_KINDS = { OVERWORLD: "Open country", CAVE: "Cave: dark", DUNGEON: "Dungeon: dark" };

const TOOLS = {
  brush: ["Brush", "b", "Paint with the chosen ground or object."],
  area: ["Rectangle", "r", "Drag to paint a whole area."],
  fill: ["Fill", "f", "Replace all connected ground of the same kind."],
  erase: ["Erase", "e", "Remove objects, or roofs while you paint with them. Ground is replaced, never removed."],
  pick: ["Pick", "i", "Take over what is on a tile."],
  monsters: ["Monsters", "m", "Click free ground to add monsters, or drag a group to move it."],
  people: ["People", "p", "Click free ground to add a merchant or banker, or drag one to move them."],
  zones: ["Zones", "z", "Drag to add a safe zone, or click one to change it or turn it into a jail or a place for quests."],
  ways: ["Ways", "w", "Click free ground to add stairs, a ladder or another way to somewhere else, or drag one to move it."],
  chests: ["Chests", "c", "Click free ground to add a treasure chest, or drag one to move it."],
  veins: ["Ore", "o", "Click free ground to add rock with ore in it, or drag one to move it."],
  town: ["Return point", "t", "Click where players come back to life."],
} as const;
type Tool = keyof typeof TOOLS;

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

const filler = (kind: MapDocument["kind"]) => (kind === "OVERWORLD" ? "grass" : "cave");

function emptyMap(): Versioned<MapDocument> {
  const [width, height] = [48, 48];
  const map = { width, height, palette: ["", filler("CAVE")], ground: Array(width * height).fill(1), objects: Array(width * height).fill(0) };
  const nothing = { towns: [], zones: [], spawns: [], npcs: [], links: [], chests: [], veins: [] };
  return { value: { name: "New Map", kind: "CAVE", dungeon: null, map, ...nothing }, version: null };
}

/** `key` is null for a map that was never saved. */
interface Opened {
  key: string | null;
  document: Versioned<MapDocument>;
}

export function MapEditor(props: Props) {
  const { studio, onStudio, onDirty, leave } = props;
  const art = useArt();
  const [opened, setOpened] = useState<Opened | null>(null);
  const [error, setError] = useState("");
  const wanted = useRef("");

  function open(key: string) {
    wanted.current = key;
    setError("");
    getMap(key).then(
      (document) => {
        if (wanted.current === key) setOpened({ key, document });
      },
      (reason: ApiError) => setError(reason.message),
    );
  }
  useEffect(() => open(studio.maps[0].key), []);

  async function remove() {
    if (!opened?.key || !confirm(`Delete the map ${opened.document.value.name} with everything on it?`)) return;
    try {
      await deleteMap(opened.key);
      const maps = studio.maps.filter(({ key }) => key !== opened.key);
      onStudio({ ...studio, maps });
      onDirty(false);
      open(maps[0].key);
    } catch (reason) {
      setError((reason as ApiError).message);
    }
  }

  const choices = Object.fromEntries(studio.maps.map(({ key, name }) => [key, name]));
  return (
    <>
      <div className="map-bar row">
        <Choice
          label="Map"
          value={opened?.key ?? ""}
          options={opened && !opened.key ? { "": "New map, not saved yet", ...choices } : choices}
          onChange={(key) => key && leave() && open(key)}
        />
        <button
          onClick={() => {
            if (!leave()) return;
            wanted.current = "";
            setOpened({ key: null, document: emptyMap() });
          }}
        >
          New map
        </button>
        {opened?.key && <button onClick={remove}>Delete map</button>}
        {error && (
          <p className="notice bad" role="status">
            {error}
          </p>
        )}
      </div>
      {!art || !opened ? (
        !error && <p className="notice">Loading the map…</p>
      ) : (
        <Editor key={opened.key ?? "new"} {...props} art={art} mapKey={opened.key} loaded={opened.document} onSaved={(key, document) => setOpened({ key, document })} />
      )}
    </>
  );
}

interface EditorProps extends Props {
  art: Art;
  mapKey: string | null;
  loaded: Versioned<MapDocument>;
  /** Only called when a new map has got its key. */
  onSaved: (key: string, document: Versioned<MapDocument>) => void;
}

function Editor({ studio, onStudio, onDirty, art, mapKey, loaded, onSaved }: EditorProps) {
  const session = useState(() => new MapSession(loaded.value, art.tileset))[0];
  const version = useRef(loaded.version);
  const [, refresh] = useState(0);
  const [tool, setTool] = useState<Tool>("brush");
  const [layer, setLayer] = useState<Layer>("ground");
  const [name, setName] = useState("grass");
  const [size, setSize] = useState(1);
  const [density, setDensity] = useState(100);
  const [monster, setMonster] = useState(studio.monsters[0]?.value.key ?? "");
  const [spawn, setSpawn] = useState<number | null>(null);
  const [zone, setZone] = useState<number | null>(null);
  const [person, setPerson] = useState<number | null>(null);
  const [link, setLink] = useState<number | null>(null);
  const [chest, setChest] = useState<number | null>(null);
  const [vein, setVein] = useState<number | null>(null);
  const [show, setShow] = useState({ blocked: false, grid: false, marks: true, roofs: false });
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [hover, setHover] = useState<Tile | null>(null);
  const [from, setFrom] = useState<Tile | null>(null);
  const [view, setView] = useState<View>({ x: 0, y: 0, zoom: 1 });
  const canvas = useRef<HTMLCanvasElement>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const drag = useRef<{ kind: "pan" | "paint" | "area" | "zone" | "spawn" | "person" | "link" | "chest" | "vein"; last: Tile; at: [number, number] } | null>(null);

  const { doc, map, revision } = session;
  const monsters = useMemo(() => new Map(studio.monsters.map(({ value }) => [value.key, value])), [studio]);
  const blocked = useMemo(() => (show.blocked ? blockedTiles(map, art.tileset) : null), [show.blocked, map, revision, art]);
  const maps = useMemo(() => new Map(studio.maps.map(({ key, name }) => [key, name])), [studio]);
  const update = () => refresh((n) => n + 1);
  const dirty = session.dirty || version.current === null;

  useEffect(() => onDirty(dirty));

  // Fit the canvas to its place, and start with the town in the middle.
  useEffect(() => {
    const parent = canvas.current!.parentElement!;
    const measure = () => setBox({ width: parent.clientWidth, height: parent.clientHeight });
    const watcher = new ResizeObserver(measure);
    watcher.observe(parent);
    measure();
    const { x, y } = loaded.value.towns[0] ?? loaded.value.links[0] ?? { x: loaded.value.map.width / 2, y: loaded.value.map.height / 2 };
    setView({ x: x - parent.clientWidth / TILE / 2, y: y - parent.clientHeight / TILE / 2, zoom: 1 });
    return () => watcher.disconnect();
  }, [loaded]);

  const painting = tool === "brush" || tool === "area" || tool === "fill" || tool === "erase";
  const cursor = useMemo<Tile[]>(() => {
    if (!hover) return [];
    if (from) return rectangle(from, hover);
    return tool === "brush" || tool === "erase" ? square(...hover, size) : [hover];
  }, [hover, from, tool, size]);

  useEffect(() => {
    const request = requestAnimationFrame(() => {
      const context = canvas.current?.getContext("2d");
      if (context) drawMap(context, art, session, view, { ...show, blocked, monsters, spawn, zone, person, link, chest, vein, names: maps, cursor });
    });
    return () => cancelAnimationFrame(request);
  });

  // React listens to the wheel passively, but the page must not scroll here.
  useEffect(() => {
    const element = canvas.current!;
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      zoomTo(event.deltaY < 0 ? 1 : -1, event.offsetX, event.offsetY);
    };
    element.addEventListener("wheel", wheel, { passive: false });
    return () => element.removeEventListener("wheel", wheel);
  }, []);

  function zoomTo(change: number, px: number, py: number) {
    setView((old) => {
      const zoom = ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, ZOOMS.indexOf(old.zoom) + change))];
      const shift = 1 / (TILE * old.zoom) - 1 / (TILE * zoom); // keeps the same spot under the mouse
      return { x: old.x + px * shift, y: old.y + py * shift, zoom };
    });
  }

  const chooseTool = (next: Tool) => {
    setTool(next);
    if (next !== "monsters") setSpawn(null);
    if (next !== "zones") setZone(null);
    if (next !== "people") setPerson(null);
    if (next !== "ways") setLink(null);
    if (next !== "chests") setChest(null);
    if (next !== "veins") setVein(null);
    if (next === "fill" && layer !== "ground") {
      setLayer("ground");
      setName(filler(doc.kind));
    }
  };
  const chooseNothing = () => {
    setSpawn(null);
    setZone(null);
    setPerson(null);
    setLink(null);
    setChest(null);
    setVein(null);
  };

  const undo = () => {
    session.undo();
    chooseNothing();
    update();
  };
  const redo = () => {
    session.redo();
    chooseNothing();
    update();
  };

  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if ((event.target as HTMLElement).closest("input:not([type=checkbox]), select, textarea")) return;
      const key = event.key.toLowerCase();
      if (event.ctrlKey || event.metaKey) {
        if (key === "z" && !event.shiftKey) undo();
        else if (key === "y" || key === "z") redo();
        else if (key === "s") void save();
        else return;
        event.preventDefault();
        return;
      }
      const found = (Object.keys(TOOLS) as Tool[]).find((t) => TOOLS[t][1] === key);
      const step = { arrowleft: [-4, 0], arrowright: [4, 0], arrowup: [0, -4], arrowdown: [0, 4] }[key];
      if (found) chooseTool(found);
      else if (step) setView((old) => ({ ...old, x: old.x + step[0], y: old.y + step[1] }));
      else if (key === "delete" && spawn !== null) removeSpawn();
      else if (key === "delete" && person !== null) removePerson();
      else if (key === "delete" && link !== null) removeLink();
      else if (key === "delete" && chest !== null) removeChest();
      else if (key === "delete" && vein !== null) removeVein();
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  });

  const tileAt = (event: ReactPointer): Tile => {
    const { left, top } = canvas.current!.getBoundingClientRect();
    const scale = TILE * view.zoom;
    return [Math.floor(view.x + (event.clientX - left) / scale), Math.floor(view.y + (event.clientY - top) / scale)];
  };
  const inside = ([x, y]: Tile) => x >= 0 && y >= 0 && x < map.width && y < map.height;
  const thin = (tiles: Tile[]) => (density === 100 || layer !== "objects" ? tiles : tiles.filter(() => Math.random() * 100 < density));

  function brush(tiles: Tile[]) {
    const area = tiles.flatMap(([x, y]) => square(x, y, size));
    if (tool === "erase") session.paint(layer === "roofs" ? "roofs" : "objects", "", area);
    else session.paint(layer, name, thin(area));
  }

  function down(event: ReactPointer) {
    const tile = tileAt(event);
    canvas.current!.setPointerCapture(event.pointerId);
    const at: [number, number] = [event.clientX, event.clientY];
    if (event.button !== 0) {
      drag.current = { kind: "pan", last: tile, at };
      return;
    }
    if (!inside(tile)) return;
    const [x, y] = tile;
    if (tool === "brush" || tool === "erase") {
      session.begin();
      brush([tile]);
      drag.current = { kind: "paint", last: tile, at };
    } else if (tool === "area") {
      setFrom(tile);
      drag.current = { kind: "area", last: tile, at };
    } else if (tool === "fill") {
      session.fill(name, x, y);
    } else if (tool === "pick") {
      const roof = show.roofs ? roofAt(map, x, y) : "";
      const object = objectAt(map, x, y);
      setLayer(roof ? "roofs" : object ? "objects" : "ground");
      setName(roof || object || groundAt(map, x, y));
      setTool("brush");
    } else if (tool === "monsters") {
      const found = doc.spawns.findIndex((s) => s.x === x && s.y === y);
      if (found >= 0) {
        setSpawn(found);
        drag.current = { kind: "spawn", last: tile, at };
      } else if (monster) {
        const boss = monsters.get(monster)?.is_boss;
        const added: Spawn = { monster, x, y, radius: boss ? 2 : 4, amount: boss ? 1 : 3, respawn_seconds: boss ? 900 : 60 };
        session.edit({ spawns: [...doc.spawns, added] });
        setSpawn(doc.spawns.length);
      }
    } else if (tool === "people") {
      const found = doc.npcs.findIndex((n) => n.x === x && n.y === y);
      if (found >= 0) {
        setPerson(found);
        drag.current = { kind: "person", last: tile, at };
      } else {
        const taken = new Set([...doc.npcs.map((n) => n.key), ...studio.maps.flatMap((m) => Object.keys(m.people))]);
        let n = 1;
        while (taken.has(`person_${n}`)) n++;
        const added: NpcEntry = {
          key: `person_${n}`, name: "Newcomer", look: { sprite: "hunter" }, x, y, direction: 4, greeting: "Hello, traveller.", bank: false, buys: true, sells: [],
        };
        session.edit({ npcs: [...doc.npcs, added] });
        setPerson(doc.npcs.length);
      }
    } else if (tool === "ways") {
      const found = doc.links.findIndex((way) => way.x === x && way.y === y);
      if (found >= 0) {
        setLink(found);
        drag.current = { kind: "link", last: tile, at };
      } else {
        const to = studio.maps.find(({ key }) => key !== mapKey) ?? studio.maps[0];
        const added: Way = { kind: "STAIRS", x, y, to_map: to.key, to_x: 1, to_y: 1 };
        session.place({ links: [...doc.links, added] }, WAY_KINDS.STAIRS.picture, null, tile);
        setLink(doc.links.length);
      }
    } else if (tool === "chests") {
      const found = doc.chests.findIndex((c) => c.x === x && c.y === y);
      if (found >= 0) {
        setChest(found);
        drag.current = { kind: "chest", last: tile, at };
      } else {
        // Its key says who has opened it, so it must differ from those on all other maps.
        const added: Chest = { key: `chest_${Date.now().toString(36)}`, x, y, gold: 50 };
        session.place({ chests: [...doc.chests, added] }, "treasure_chest", null, tile);
        setChest(doc.chests.length);
      }
    } else if (tool === "veins") {
      const found = doc.veins.findIndex((v) => v.x === x && v.y === y);
      if (found >= 0) {
        setVein(found);
        drag.current = { kind: "vein", last: tile, at };
      } else {
        const item = doc.veins[doc.veins.length - 1]?.item ?? (studio.items.find(({ value }) => value.key === "iron_ore") ?? studio.items[0]).value.key;
        session.place({ veins: [...doc.veins, { x, y, item, least: 1, most: 3, minutes: 5, level: 1 }] }, "ore_rock", null, tile);
        setVein(doc.veins.length);
      }
    } else if (tool === "zones") {
      setFrom(tile);
      drag.current = { kind: "zone", last: tile, at };
    } else if (tool === "town" && doc.towns.length) {
      session.edit({ towns: doc.towns.map((town, i) => (i === 0 ? { ...town, x, y } : town)) });
    }
    update();
  }

  function move(event: ReactPointer) {
    const tile = tileAt(event);
    if (hover?.[0] !== tile[0] || hover[1] !== tile[1]) setHover(tile);
    const active = drag.current;
    if (!active) return;
    if (active.kind === "pan") {
      const scale = TILE * view.zoom;
      const [dx, dy] = [(event.clientX - active.at[0]) / scale, (event.clientY - active.at[1]) / scale];
      active.at = [event.clientX, event.clientY];
      setView({ ...view, x: view.x - dx, y: view.y - dy });
    } else if (active.kind === "paint" && (tile[0] !== active.last[0] || tile[1] !== active.last[1])) {
      brush(between(active.last, tile).slice(1));
      active.last = tile;
      update();
    }
  }

  function up(event: ReactPointer) {
    const active = drag.current;
    const tile = tileAt(event);
    drag.current = null;
    setFrom(null);
    if (!active) return;
    if (active.kind === "paint") session.end();
    else if (active.kind === "area") {
      session.begin();
      session.paint(layer, name, thin(rectangle(active.last, tile)));
      session.end();
    } else if (active.kind === "spawn" && spawn !== null && inside(tile) && (tile[0] !== active.last[0] || tile[1] !== active.last[1])) {
      changeSpawn({ x: tile[0], y: tile[1] });
    } else if (active.kind === "person" && inside(tile) && (tile[0] !== active.last[0] || tile[1] !== active.last[1])) {
      changePerson({ x: tile[0], y: tile[1] });
    } else if (active.kind === "link" && link !== null && inside(tile) && !doc.links.some((l) => l.x === tile[0] && l.y === tile[1])) {
      session.place({ links: doc.links.map((l, i) => (i === link ? { ...l, x: tile[0], y: tile[1] } : l)) }, "", active.last, tile);
    } else if (active.kind === "chest" && chest !== null && inside(tile) && !doc.chests.some((c) => c.x === tile[0] && c.y === tile[1])) {
      session.place({ chests: doc.chests.map((c, i) => (i === chest ? { ...c, x: tile[0], y: tile[1] } : c)) }, "", active.last, tile);
    } else if (active.kind === "vein" && vein !== null && inside(tile) && !doc.veins.some((v) => v.x === tile[0] && v.y === tile[1])) {
      session.place({ veins: doc.veins.map((v, i) => (i === vein ? { ...v, x: tile[0], y: tile[1] } : v)) }, "", active.last, tile);
    } else if (active.kind === "zone") {
      const [x, y] = [Math.max(0, Math.min(map.width - 1, tile[0])), Math.max(0, Math.min(map.height - 1, tile[1]))];
      const [ax, ay] = active.last;
      if (x === ax && y === ay) {
        const found = doc.zones.findLastIndex((z) => x >= z.x1 && x <= z.x2 && y >= z.y1 && y <= z.y2);
        setZone(found >= 0 ? found : null);
      } else {
        let n = 1;
        const elsewhere = studio.maps.flatMap((m) => (m.key === mapKey ? [] : m.places)); // quests know places by their key alone
        while (doc.zones.some((z) => z.key === `zone_${n}`) || elsewhere.includes(`zone_${n}`)) n++;
        const box = { x1: Math.min(ax, x), y1: Math.min(ay, y), x2: Math.max(ax, x), y2: Math.max(ay, y) };
        session.edit({ zones: [...doc.zones, { key: `zone_${n}`, kind: "SAFE", ...box }] });
        setZone(doc.zones.length);
      }
    }
    update();
  }

  const changeSpawn = (part: Partial<Spawn>) => {
    session.edit({ spawns: doc.spawns.map((s, i) => (i === spawn ? { ...s, ...part } : s)) });
    update();
  };
  const removeSpawn = () => {
    session.edit({ spawns: doc.spawns.filter((_, i) => i !== spawn) });
    setSpawn(null);
    update();
  };
  const changePerson = (part: Partial<NpcEntry>) => {
    session.edit({ npcs: doc.npcs.map((n, i) => (i === person ? { ...n, ...part } : n)) });
    update();
  };
  const removePerson = () => {
    session.edit({ npcs: doc.npcs.filter((_, i) => i !== person) });
    setPerson(null);
    update();
  };
  const spot = (thing: Way | Chest | Vein): Tile => [thing.x, thing.y];
  const changeLink = (part: Partial<Way>) => {
    // The view of the other map calls this once it is loaded, so look at the document as it is by then.
    const { doc, map } = session;
    const old = doc.links[link!];
    const links = doc.links.map((l, i) => (i === link ? { ...l, ...part } : l));
    if (part.kind) {
      // Another kind looks different too, unless you painted something of your own.
      const shown = objectAt(map, old.x, old.y);
      const own = shown !== WAY_KINDS[old.kind].picture;
      if (own) session.edit({ links });
      else session.repaint({ links }, WAY_KINDS[part.kind].picture, spot(old));
    } else session.edit({ links });
    update();
  };
  const removeLink = () => {
    session.place({ links: doc.links.filter((_, i) => i !== link) }, "", spot(doc.links[link!]), null);
    setLink(null);
    update();
  };
  const changeChest = (part: Partial<Chest>) => {
    session.edit({ chests: doc.chests.map((c, i) => (i === chest ? { ...c, ...part } : c)) });
    update();
  };
  const removeChest = () => {
    session.place({ chests: doc.chests.filter((_, i) => i !== chest) }, "", spot(doc.chests[chest!]), null);
    setChest(null);
    update();
  };
  const changeVein = (part: Partial<Vein>) => {
    session.edit({ veins: doc.veins.map((v, i) => (i === vein ? { ...v, ...part } : v)) });
    update();
  };
  const removeVein = () => {
    session.place({ veins: doc.veins.filter((_, i) => i !== vein) }, "", spot(doc.veins[vein!]), null);
    setVein(null);
    update();
  };
  const changeZone = (part: Partial<Zone>) => {
    session.edit({ zones: doc.zones.map((z, i) => (i === zone ? { ...z, ...part } : z)) });
    update();
  };

  async function save() {
    if (saving || !dirty) return;
    setSaving(true);
    const sent = session.doc;
    let key = mapKey ?? (slug(sent.name) || "map");
    if (!mapKey) for (let n = 2; maps.has(key); n++) key = `${slug(sent.name).slice(0, 46) || "map"}_${n}`;
    try {
      const result = await saveMap(key, { value: { ...sent, map: compact(sent.map) }, version: version.current });
      version.current = result.version;
      session.markSaved(sent);
      setMessage({ good: true, text: "The map is saved and live." });
      const { name, kind, npcs, zones } = result.value;
      const summary = {
        key,
        name,
        kind,
        people: Object.fromEntries(npcs.map((npc) => [npc.key, npc.name])),
        places: zones.filter((z) => z.kind === "QUEST").map((z) => z.key),
      };
      onStudio({ ...studio, maps: mapKey ? studio.maps.map((m) => (m.key === key ? summary : m)) : [...studio.maps, summary] });
      if (!mapKey) onSaved(key, result);
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  const chosen = spawn === null ? undefined : doc.spawns[spawn];
  const area = zone === null ? undefined : doc.zones[zone];
  const somebody = person === null ? undefined : doc.npcs[person];
  const names = Object.fromEntries(
    [...monsters.values()].sort((a, b) => a.level - b.level).map((m) => [m.key, `${m.name} (${m.level}${m.is_boss ? ", boss" : ""})`]),
  );
  return (
    <div className="map-editor">
      <div className="toolbar">
        <div className="row" role="group" aria-label="Tools">
          {(Object.keys(TOOLS) as Tool[]).map((key) => (
            <button key={key} aria-pressed={tool === key} title={`${TOOLS[key][2]} Key: ${TOOLS[key][1].toUpperCase()}`} onClick={() => chooseTool(key)}>
              {TOOLS[key][0]}
            </button>
          ))}
        </div>
        <div className="row">
          <button disabled={!session.canUndo} title="Ctrl+Z" onClick={undo}>
            Undo
          </button>
          <button disabled={!session.canRedo} title="Ctrl+Y" onClick={redo}>
            Redo
          </button>
          <button className="primary" disabled={!dirty || saving} title="Ctrl+S" onClick={save}>
            Save map
          </button>
        </div>
      </div>
      <aside className="side">
        {painting && tool !== "erase" && (
          <Palette
            art={art}
            groundOnly={tool === "fill"}
            chosen={name}
            onChoose={(nextLayer, next) => {
              setLayer(nextLayer);
              setName(next);
              if (nextLayer === "roofs") setShow({ ...show, roofs: true });
            }}
          />
        )}
        {!painting && <p className="muted">{TOOLS[tool][2]}</p>}
        {tool === "erase" && <p className="muted">{TOOLS.erase[2]}</p>}
        {tool === "monsters" && (
          <>
            <Choice label="Add" value={monster} options={names} onChange={setMonster} />
            {chosen && (
              <Section title="This group" action={<button onClick={removeSpawn}>Remove</button>}>
                <Choice label="Monster" value={chosen.monster} options={names} onChange={(value) => changeSpawn({ monster: value })} />
                <div className="grid" key={spawn}>
                  <NumberField label="How many" value={chosen.amount} min={1} max={50} onChange={(amount) => changeSpawn({ amount })} />
                  <NumberField label="Radius" value={chosen.radius} max={20} onChange={(radius) => changeSpawn({ radius })} />
                  <NumberField label="Back after (s)" value={chosen.respawn_seconds} min={1} max={604800} onChange={(respawn_seconds) => changeSpawn({ respawn_seconds })} />
                </div>
              </Section>
            )}
          </>
        )}
        {tool === "people" && somebody && (
          <PersonForm key={person} npc={somebody} studio={studio} onChange={changePerson} onRemove={removePerson} />
        )}
        {tool === "ways" && link !== null && doc.links[link] && (
          <WayForm key={link} way={doc.links[link]} studio={studio} art={art} here={{ key: mapKey, session }} onChange={changeLink} onRemove={removeLink} />
        )}
        {tool === "chests" && chest !== null && doc.chests[chest] && (
          <ChestForm key={chest} chest={doc.chests[chest]} studio={studio} onChange={changeChest} onRemove={removeChest} />
        )}
        {tool === "veins" && vein !== null && doc.veins[vein] && <VeinForm key={vein} vein={doc.veins[vein]} studio={studio} onChange={changeVein} onRemove={removeVein} />}
        {tool === "zones" && area && (
          <Section
            title="This zone"
            action={
              <button
                onClick={() => {
                  session.edit({ zones: doc.zones.filter((_, i) => i !== zone) });
                  setZone(null);
                  update();
                }}
              >
                Remove
              </button>
            }
          >
            <Choice label="Kind" value={area.kind} options={ZONE_KINDS} onChange={(kind) => changeZone({ kind })} />
            {area.kind === "JAIL" && <p className="muted">Give it walls all around. Nobody can fight here either.</p>}
            {area.kind === "QUEST" && (
              <label>
                Name for quests
                <input
                  key={area.key}
                  defaultValue={area.key}
                  maxLength={50}
                  onBlur={(event) => {
                    const key = slug(event.target.value);
                    if (key && key !== area.key && !doc.zones.some((z) => z.key === key)) changeZone({ key });
                    else event.target.value = area.key;
                  }}
                />
              </label>
            )}
            <div className="grid" key={zone}>
              <NumberField label="Left" value={area.x1} max={area.x2} onChange={(x1) => changeZone({ x1 })} />
              <NumberField label="Right" value={area.x2} min={area.x1} max={map.width - 1} onChange={(x2) => changeZone({ x2 })} />
              <NumberField label="Top" value={area.y1} max={area.y2} onChange={(y1) => changeZone({ y1 })} />
              <NumberField label="Bottom" value={area.y2} min={area.y1} max={map.height - 1} onChange={(y2) => changeZone({ y2 })} />
            </div>
          </Section>
        )}
        {(tool === "brush" || tool === "erase") && (
          <Choice label="Brush size" value={`${size}`} options={{ 1: "1 tile", 2: "2 x 2", 3: "3 x 3", 5: "5 x 5", 9: "9 x 9" }} onChange={(value) => setSize(Number(value))} />
        )}
        {(tool === "brush" || tool === "area") && layer === "objects" && (
          <Choice
            label="Scatter"
            value={`${density}`}
            options={{ 100: "On every tile", 40: "Dense", 15: "Loose", 5: "Sparse" }}
            onChange={(value) => setDensity(Number(value))}
          />
        )}
        <MapSettings
          key={`${map.width}x${map.height}`}
          name={doc.name}
          kind={doc.kind}
          dungeon={doc.dungeon}
          onRules={(part) => {
            session.edit(part);
            update();
          }}
          width={map.width}
          height={map.height}
          onName={(next) => {
            session.edit({ name: next });
            update();
          }}
          onResize={(width, height) => {
            session.resize(width, height, filler(doc.kind));
            chooseNothing();
            update();
          }}
        />
      </aside>
      <div className="canvas">
        <canvas
          ref={canvas}
          width={box.width}
          height={box.height}
          aria-label="The map"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={up}
          onPointerLeave={() => setHover(null)}
          onContextMenu={(event) => event.preventDefault()}
        />
        {message && (
          <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
            {message.text}{" "}
            <button className="link" onClick={() => setMessage(null)}>
              Hide
            </button>
          </p>
        )}
      </div>
      <footer className="row">
        <Check label="Blocked tiles" checked={show.blocked} onChange={(value) => setShow({ ...show, blocked: value })} />
        <Check label="Grid" checked={show.grid} onChange={(value) => setShow({ ...show, grid: value })} />
        <Check label="Roofs" checked={show.roofs} onChange={(value) => setShow({ ...show, roofs: value })} />
        <Check label="Monsters, people, ways and zones" checked={show.marks} onChange={(value) => setShow({ ...show, marks: value })} />
        <button aria-label="Zoom out" onClick={() => zoomTo(-1, box.width / 2, box.height / 2)}>
          −
        </button>
        <span className="number">{view.zoom * 100}%</span>
        <button aria-label="Zoom in" onClick={() => zoomTo(1, box.width / 2, box.height / 2)}>
          +
        </button>
        <small className="number">
          {hover && inside(hover) ? `${hover[0]}, ${hover[1]}: ${describe(art, groundAt(map, ...hover), objectAt(map, ...hover), roofAt(map, ...hover))}` : "Drag with the right mouse button or use the arrow keys to look around."}
        </small>
      </footer>
    </div>
  );
}

function describe(art: Art, ground: string, object: string, roof: string): string {
  const { terrains, objects, roofs } = art.tileset;
  return [terrains[ground]?.label ?? ground, object && (objects[object]?.label ?? object), roof && (roofs[roof]?.label ?? roof)].filter(Boolean).join(", ");
}

const Check = ({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }): ReactNode => (
  <label className="check">
    <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
    {label}
  </label>
);

interface SettingsProps {
  name: string;
  kind: MapDocument["kind"];
  dungeon: MapDocument["dungeon"];
  width: number;
  height: number;
  onName: (name: string) => void;
  onRules: (part: Partial<Pick<MapDocument, "kind" | "dungeon">>) => void;
  onResize: (width: number, height: number) => void;
}

function MapSettings({ name, kind, dungeon, width, height, onName, onRules, onResize }: SettingsProps) {
  const [size, setSize] = useState([width, height]);
  const rule = (label: string, field: keyof NonNullable<MapDocument["dungeon"]>, min: number, max: number, per = 1) => (
    <NumberField label={label} value={dungeon![field]} min={min} max={max} per={per} onChange={(value) => onRules({ dungeon: { ...dungeon!, [field]: value } })} />
  );
  return (
    <details>
      <summary>Name, kind and size</summary>
      <label>
        Name
        <input defaultValue={name} key={name} maxLength={100} onBlur={(event) => event.target.value.trim() && event.target.value !== name && onName(event.target.value.trim())} />
      </label>
      <Choice label="Kind" value={kind} options={MAP_KINDS} onChange={(next) => onRules({ kind: next, dungeon: next === "DUNGEON" ? dungeon : null })} />
      {kind === "DUNGEON" && (
        <label className="check">
          <input
            type="checkbox"
            checked={!!dungeon}
            onChange={(event) => onRules({ dungeon: event.target.checked ? { level: 1, max_players: 5, minutes: 45, lockout_minutes: 1200 } : null })}
          />
          Every group gets its own copy
        </label>
      )}
      {kind === "DUNGEON" && !dungeon && <p className="muted">For this there must first be a way in on another map. Save this map, add the way there, then come back.</p>}
      {dungeon && (
        <div className="grid">
          {rule("From level", "level", 1, 1000)}
          {rule("Most players", "max_players", 1, 5)}
          {rule("Closes after (min)", "minutes", 2, 240)}
          {rule("Again after (h)", "lockout_minutes", 0, 20160, 60)}
        </div>
      )}
      <div className="grid">
        <NumberField label="Width" value={size[0]} min={16} max={512} onChange={(value) => setSize([value, size[1]])} />
        <NumberField label="Height" value={size[1]} min={16} max={512} onChange={(value) => setSize([size[0], value])} />
      </div>
      <p className="muted">The map grows or shrinks at the right and bottom.</p>
      <button disabled={size[0] === width && size[1] === height} onClick={() => onResize(size[0], size[1])}>
        Change size
      </button>
    </details>
  );
}

function Palette({ art, groundOnly, chosen, onChoose }: { art: Art; groundOnly: boolean; chosen: string; onChoose: (layer: Layer, name: string) => void }) {
  const { terrains, objects, roofs } = art.tileset;
  const groups = [...new Set(Object.values(objects).map(({ group }) => group))];
  const [group, setGroup] = useState("Ground");
  const shown = groundOnly ? "Ground" : group;
  return (
    <>
      <Choice
        label="Paint with"
        value={shown}
        options={Object.fromEntries(["Ground", ...(groundOnly ? [] : [...groups, "Roofs"])].map((g) => [g, g]))}
        onChange={setGroup}
      />
      <div className="choices tall tiles" role="group" aria-label={shown}>
        {shown === "Ground"
          ? Object.entries(terrains).map(([key, { label, tiles }]) => (
              <Sample key={key} label={label} pressed={chosen === key} size={32} draw={(context) => drawGround(context, art, tiles[0], 0, 0)} onClick={() => onChoose("ground", key)} />
            ))
          : shown === "Roofs"
          ? Object.entries(roofs).map(([key, { label, frames, on_top }]) => (
              <Sample
                key={key}
                label={label}
                pressed={chosen === key}
                size={64}
                draw={(context) => [frames[2], ...(on_top === undefined ? [] : [on_top])].forEach((frame) => drawObject(context, art, frame, 64, 64))}
                onClick={() => onChoose("roofs", key)}
              />
            ))
          : Object.entries(objects)
              .filter(([, kind]) => kind.group === shown)
              .map(([key, { label, frames }]) => (
                <Sample
                  key={key}
                  label={label}
                  pressed={chosen === key}
                  size={64}
                  draw={(context) => drawObject(context, art, frames[Math.min(1, frames.length - 1)], 64, 64)}
                  onClick={() => onChoose("objects", key)}
                />
              ))}
      </div>
    </>
  );
}

interface SampleProps {
  label: string;
  pressed: boolean;
  size: number;
  draw: (context: CanvasRenderingContext2D) => void;
  onClick: () => void;
}

function Sample({ label, pressed, size, draw, onClick }: SampleProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const context = canvas.current!.getContext("2d")!;
    context.clearRect(0, 0, size, size);
    draw(context);
  }, [size, label]);
  return (
    <button type="button" title={label} aria-label={label} aria-pressed={pressed} onClick={onClick}>
      <canvas ref={canvas} width={size} height={size} />
    </button>
  );
}

const DIRECTIONS = { 0: "Up", 2: "Right", 4: "Down", 6: "Left" };

interface PersonProps {
  npc: NpcEntry;
  studio: Studio;
  onChange: (part: Partial<NpcEntry>) => void;
  onRemove: () => void;
}

/** Text is only passed on when you leave the field, so that undo takes back a sentence and not a letter. */
function PersonForm({ npc, studio, onChange, onRemove }: PersonProps) {
  return (
    <Section title={npc.name} action={<button onClick={onRemove}>Remove</button>}>
      <label>
        Name
        <input
          key={npc.name}
          defaultValue={npc.name}
          maxLength={50}
          onBlur={(event) => {
            const name = event.target.value.trim();
            if (name && name !== npc.name) onChange({ name });
          }}
        />
      </label>
      <TextField label="Says" value={npc.greeting} max={200} lazy onChange={(greeting) => onChange({ greeting })} />
      <Choice label="Looks" value={`${npc.direction}`} options={DIRECTIONS} onChange={(value) => onChange({ direction: Number(value) })} />
      <label className="check">
        <input type="checkbox" checked={npc.bank} onChange={(event) => onChange({ bank: event.target.checked })} />
        Runs the bank
      </label>
      <label className="check">
        <input type="checkbox" checked={npc.buys} onChange={(event) => onChange({ buys: event.target.checked })} />
        Buys anything that has a value
      </label>
      <label className="check">
        <input type="checkbox" checked={npc.trainer ?? false} onChange={(event) => onChange({ trainer: event.target.checked })} />
        Promotes players to a higher class
      </label>
      <label className="check">
        <input type="checkbox" checked={npc.smith ?? false} onChange={(event) => onChange({ smith: event.target.checked })} />
        Raises the tier of equipment
      </label>
      <label className="check">
        <input type="checkbox" checked={npc.enchanter ?? false} onChange={(event) => onChange({ enchanter: event.target.checked })} />
        Enchants equipment
      </label>
      <details>
        <summary>Things to talk about ({npc.topics?.length ?? 0})</summary>
        <Topics topics={npc.topics ?? []} onChange={(topics) => onChange({ topics })} />
      </details>
      <h3>Sells</h3>
      <ItemList
        studio={studio}
        rows={npc.sells}
        onChange={(sells) => onChange({ sells })}
        create={(item) => ({ item: item.key, price: Math.max(2, (item.value ?? 0) * 3) })}
        max={60}
        empty="Nothing."
        once
      >
        {(row, item, change) => <NumberField label="Price" value={row.price} min={Math.max(1, item?.value ?? 1)} max={1e9} onChange={(price) => change({ price })} />}
      </ItemList>
      <details>
        <summary>Look</summary>
        <LookEditor look={npc.look} onChange={(look) => onChange({ look })} />
      </details>
    </Section>
  );
}

const MOST_TOPICS = 8;
const DEEPEST_TOPIC = 5;

/** What players can ask, and what they can ask after that. */
function Topics({ topics, depth = 1, onChange }: { topics: Topic[]; depth?: number; onChange: (topics: Topic[]) => void }) {
  const change = (index: number, part: Partial<Topic>) => onChange(topics.map((topic, i) => (i === index ? { ...topic, ...part } : topic)));
  return (
    <div className="topics">
      {topics.map((topic, i) => (
        <div key={i} className="topic" role="group" aria-label={topic.ask}>
          <label>
            Player asks
            <input
              key={topic.ask}
              defaultValue={topic.ask}
              maxLength={80}
              onBlur={(event) => {
                const ask = event.target.value.trim();
                if (ask && ask !== topic.ask) change(i, { ask });
              }}
            />
          </label>
          <TextField label="Answer" value={topic.say} max={500} lazy onChange={(say) => say.trim() && change(i, { say })} />
          {(topic.topics?.length ?? 0) > 0 && <Topics topics={topic.topics!} depth={depth + 1} onChange={(inner) => change(i, { topics: inner })} />}
          <div className="row">
            {depth < DEEPEST_TOPIC && !topic.topics?.length && (
              <button className="quiet" onClick={() => change(i, { topics: [{ ask: "And then?", say: "That is all I know." }] })}>
                Add a follow-up
              </button>
            )}
            <button className="quiet" onClick={() => onChange(topics.filter((_, j) => j !== i))}>
              Remove
            </button>
          </div>
        </div>
      ))}
      {topics.length < MOST_TOPICS && <button onClick={() => onChange([...topics, { ask: "What is new?", say: "Nothing much." }])}>Add a question</button>}
    </div>
  );
}
