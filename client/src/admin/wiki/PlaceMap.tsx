import { useEffect, useRef, useState } from "react";
import type { WorldMap } from "../../game/worldmap";
import { useArt } from "../../ui/LookView";
import { mapPicture } from "../../ui/mapPicture";
import { type Place } from "./book";
import { addressOf, useBook } from "./parts";

const ZOOMS = [3, 5, 8, 12];

/** The map of a place, with who lives where. Everything on it leads to its page. */
export function PlaceMap({ place }: { place: Place }) {
  const book = useBook();
  const art = useArt();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [map, setMap] = useState<WorldMap | null>(null);
  const [failed, setFailed] = useState(false);
  const [level, setLevel] = useState(2);
  useEffect(() => {
    let gone = false;
    fetch(`/${place.file}`)
      .then((response) => (response.ok ? response.json() : Promise.reject()))
      .then((loaded) => gone || setMap(loaded), () => gone || setFailed(true)); // prettier-ignore
    return () => void (gone = true);
  }, [place.file]);
  const zoom = ZOOMS[level];
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context || !map || !art) return;
    context.imageSmoothingEnabled = false;
    context.drawImage(mapPicture(map, art), 0, 0, map.width * zoom, map.height * zoom);
    for (const { x, y, radius, monster } of place.spawns) {
      context.beginPath();
      context.arc((x + 0.5) * zoom, (y + 0.5) * zoom, (radius + 0.5) * zoom, 0, 2 * Math.PI);
      context.strokeStyle = book.monsters.get(monster)?.is_boss ? "#ff6b5e" : "#ff6b5e80";
      context.stroke();
    }
  }, [map, art, zoom, place, book]);
  if (failed) return <p>The map could not be loaded.</p>;
  if (!map) return <p>Loading the map…</p>;
  const at = ({ x, y }: { x: number; y: number }) => ({ left: (x + 0.5) * zoom, top: (y + 0.5) * zoom });
  // The same monster is named again only where the names have room.
  const named: Place["spawns"] = [];
  const once = (spawn: Place["spawns"][number]) =>
    !named.some((it) => it.monster === spawn.monster && Math.abs(it.x - spawn.x) * zoom < 150 && Math.abs(it.y - spawn.y) * zoom < 60) && named.push(spawn);
  return (
    <>
      <div className="buttons">
        <button className="btn btn-sm btn-outline-secondary" disabled={!level} onClick={() => setLevel(level - 1)}>
          Smaller
        </button>
        <button className="btn btn-sm btn-outline-secondary" disabled={level === ZOOMS.length - 1} onClick={() => setLevel(level + 1)}>
          Larger
        </button>
        <small className="text-body-secondary">
          {map.width} × {map.height} tiles
        </small>
      </div>
      <div className="wiki-map">
        <div style={{ width: map.width * zoom, height: map.height * zoom }}>
          <canvas ref={canvas} width={map.width * zoom} height={map.height * zoom} role="img" aria-label={`Map of ${place.name}`} />
          {place.spawns
            .filter(once)
            .map((spawn, i) => {
              const it = book.monsters.get(spawn.monster);
              return (
                it && (
                  <a key={i} className={it.is_boss ? "boss" : ""} style={at(spawn)} href={addressOf({ topic: "monster", key: it.key })}>
                    {it.name} {it.level}
                  </a>
                )
              );
            })}
          {place.links.map((way, i) => (
            <a key={i} className="way" style={at(way)} href={addressOf({ topic: "place", key: way.to_map })}>
              → {book.places.get(way.to_map)?.name}
            </a>
          ))}
          {place.npcs.map((npc) => (
            <a key={npc.key} className="person" style={at(npc)} href={addressOf({ topic: "person", key: npc.key })}>
              {npc.name}
            </a>
          ))}
        </div>
      </div>
    </>
  );
}
