// What leads to other places, and what lies there.
import { useEffect, useRef, useState } from "react";
import type { Art } from "../game/art";
import { type Chest, type Vein, getMap, type Studio, type Way } from "../net/api";
import { drawMap } from "./drawing";
import { Choice, NumberField, Section } from "./fields";
import { ItemList } from "./ItemList";
import { ItemChoice } from "./pages";
import { MapSession } from "./session";

/** `picture` is the object that is painted for a new one. */
export const WAY_KINDS: Record<Way["kind"], { label: string; picture: string }> = {
  STAIRS: { label: "Stairs", picture: "stairs_down" },
  HOLE: { label: "Hole", picture: "hole" },
  PORTAL: { label: "Portal", picture: "portal" },
  DOOR: { label: "Door", picture: "locked_door" },
  LADDER: { label: "Ladder, to be used", picture: "ladder" },
  ROPE: { label: "Rope spot, to be used", picture: "rope_spot" },
};

const questChoices = (studio: Studio) => ({ "": "None", ...Object.fromEntries(studio.quests.map(({ value }) => [value.key, value.name])) });

interface WayProps {
  way: Way;
  studio: Studio;
  art: Art;
  /** The map being edited, which may differ from the saved one. */
  here: { key: string | null; session: MapSession };
  onChange: (part: Partial<Way>) => void;
  onRemove: () => void;
}

export function WayForm({ way, studio, art, here, onChange, onRemove }: WayProps) {
  const kinds = Object.fromEntries(Object.entries(WAY_KINDS).map(([key, { label }]) => [key, label])) as Record<Way["kind"], string>;
  const items = Object.fromEntries([...studio.items].sort((a, b) => a.value.name.localeCompare(b.value.name)).map(({ value }) => [value.key, value.name]));
  return (
    <Section title="This way" action={<button onClick={onRemove}>Remove</button>}>
      <Choice label="Kind" value={way.kind} options={kinds} onChange={(kind) => onChange({ kind })} />
      <Choice
        label="Leads to"
        value={way.to_map}
        options={Object.fromEntries(studio.maps.map(({ key, name }) => [key, name]))}
        onChange={(to_map) => onChange({ to_map, to_x: 1, to_y: 1 })}
      />
      <SpotPicker key={way.to_map} map={way.to_map} x={way.to_x} y={way.to_y} art={art} studio={studio} here={here} onPick={(to_x, to_y) => onChange({ to_x, to_y })} />
      <div className="grid">
        <NumberField label="Across" value={way.to_x} max={1023} onChange={(to_x) => onChange({ to_x })} />
        <NumberField label="Down" value={way.to_y} max={1023} onChange={(to_y) => onChange({ to_y })} />
      </div>
      <p className="muted">Ways lead in one direction. For the way back, add another one over there.</p>
      <h3>Who may pass</h3>
      <NumberField label="From level" value={way.level ?? 1} min={1} max={10000} onChange={(level) => onChange({ level })} />
      <Choice label="After the quest" value={way.quest ?? ""} options={questChoices(studio)} onChange={(quest) => onChange({ quest })} />
      <Choice label="With the item" value={way.item ?? ""} options={{ "": "None", ...items }} onChange={(item) => onChange({ item, consumes: item ? (way.consumes ?? false) : false })} />
      {way.item && (
        <label className="check">
          <input type="checkbox" checked={way.consumes ?? false} onChange={(event) => onChange({ consumes: event.target.checked })} />
          The item is used up
        </label>
      )}
    </Section>
  );
}

const ZOOM = 0.5;
const TILE = 32 * ZOOM;
const VIEW = [240, 200];

interface PickerProps {
  map: string;
  x: number;
  y: number;
  art: Art;
  studio: Studio;
  here: WayProps["here"];
  onPick: (x: number, y: number) => void;
}

/** A small view of the other map. The tile you click becomes the middle, so that you can walk across it. */
function SpotPicker({ map, x, y, art, studio, here, onPick }: PickerProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [other, setOther] = useState<MapSession | null>(null);
  const [failed, setFailed] = useState(false);
  const session = map === here.key ? here.session : other;
  useEffect(() => {
    if (map === here.key) return;
    let gone = false;
    getMap(map).then(
      (document) => {
        if (gone) return;
        const loaded = new MapSession(document.value, art.tileset);
        setOther(loaded);
        // A new way starts where the other map already has one.
        const arrival = document.value.links[0] ?? document.value.towns[0];
        if (x === 1 && y === 1 && arrival) onPick(arrival.x, Math.min(arrival.y + 1, document.value.map.height - 1));
      },
      () => !gone && setFailed(true),
    );
    return () => {
      gone = true;
    };
  }, [map]);

  const [left, top] = [x + 0.5 - VIEW[0] / TILE / 2, y + 0.5 - VIEW[1] / TILE / 2];
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context || !session) return;
    drawMap(context, art, session, { x: left, y: top, zoom: ZOOM }, {
      blocked: null,
      grid: false,
      marks: true,
      roofs: false,
      monsters: new Map(studio.monsters.map(({ value }) => [value.key, value])),
      names: new Map(studio.maps.map(({ key, name }) => [key, name])),
      spawn: null,
      zone: null,
      person: null,
      link: null,
      chest: null,
      vein: null,
      cursor: [[x, y]],
    });
  });
  if (failed) return <p className="notice bad">The other map could not be loaded.</p>;
  return (
    <div className="spot-picker">
      <canvas
        ref={canvas}
        width={VIEW[0]}
        height={VIEW[1]}
        aria-label="Where it ends"
        onClick={(event) => {
          if (!session) return;
          const box = event.currentTarget.getBoundingClientRect();
          const [px, py] = [((event.clientX - box.left) / box.width) * VIEW[0], ((event.clientY - box.top) / box.height) * VIEW[1]];
          const { width, height } = session.map;
          onPick(Math.max(0, Math.min(width - 1, Math.floor(left + px / TILE))), Math.max(0, Math.min(height - 1, Math.floor(top + py / TILE))));
        }}
      />
      <small>Click where it ends. The marked tile is where players arrive.</small>
    </div>
  );
}

interface ChestProps {
  chest: Chest;
  studio: Studio;
  onChange: (part: Partial<Chest>) => void;
  onRemove: () => void;
}

export function ChestForm({ chest, studio, onChange, onRemove }: ChestProps) {
  return (
    <Section title="This chest" action={<button onClick={onRemove}>Remove</button>}>
      <NumberField label="Gold" value={chest.gold ?? 0} max={1e9} onChange={(gold) => onChange({ gold })} />
      <ItemList studio={studio} rows={chest.items ?? []} onChange={(items) => onChange({ items })} create={(item) => ({ item: item.key, quantity: 1 })} max={8} empty="No items." once>
        {(row, _, change) => <NumberField label="How many" value={row.quantity} min={1} max={1000} onChange={(quantity) => change({ quantity })} />}
      </ItemList>
      <h3>Who may open it</h3>
      <NumberField label="From level" value={chest.level ?? 1} min={1} max={10000} onChange={(level) => onChange({ level })} />
      <Choice label="After the quest" value={chest.quest ?? ""} options={questChoices(studio)} onChange={(quest) => onChange({ quest })} />
      <NumberField label="Again after (hours)" value={chest.hours ?? 0} max={8760} onChange={(hours) => onChange({ hours })} />
      <p className="muted">Everybody finds their own treasure in it. With 0 hours they find it only once.</p>
    </Section>
  );
}

interface VeinProps {
  vein: Vein;
  studio: Studio;
  onChange: (part: Partial<Vein>) => void;
  onRemove: () => void;
}

export function VeinForm({ vein, studio, onChange, onRemove }: VeinProps) {
  const least = vein.least ?? 1;
  return (
    <Section title="This rock" action={<button onClick={onRemove}>Remove</button>}>
      <ItemChoice studio={studio} label="Ore" value={vein.item} fits={(item) => item.kind === "GOODS"} onChange={(item) => onChange({ item })} />
      <div className="grid">
        <NumberField label="At least" value={least} min={1} max={vein.most ?? least} onChange={(value) => onChange({ least: value })} />
        <NumberField label="At most" value={vein.most ?? least} min={least} max={100} onChange={(most) => onChange({ most })} />
        <NumberField label="Again after (min)" value={vein.minutes ?? 5} min={1} max={10_080} onChange={(minutes) => onChange({ minutes })} />
        <NumberField label="From level" value={vein.level ?? 1} min={1} max={10000} onChange={(level) => onChange({ level })} />
      </div>
      <p className="muted">Whoever digs empties it for everybody, until it has ore again.</p>
    </Section>
  );
}
