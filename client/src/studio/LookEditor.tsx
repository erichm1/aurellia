import { useState } from "react";
import type { Look } from "../game/worldmap";
import { LookView, useArt } from "../ui/LookView";
import { ColorPicker, DEFAULT_COLORS } from "../ui/OutfitPicker";

const MAX_SCALE = 250;

/** Sprite, colours, tint, size and glow, with a preview that walks. */
export function LookEditor({ look, onChange }: { look: Look; onChange: (look: Look) => void }) {
  const art = useArt();
  const [facing, setFacing] = useState(2);
  if (!art) return <p>Loading the sprites…</p>;
  const sprites = Object.entries(art.tileset.looks);
  const info = art.tileset.looks[look.sprite];
  const change = (part: Partial<Look>) => {
    const next = { ...look, ...part };
    for (const key of Object.keys(next) as (keyof Look)[]) if (next[key] === undefined) delete next[key];
    onChange(next);
  };
  const plain = (sprite: string): Look =>
    art.tileset.looks[sprite].mask === undefined ? { sprite } : { sprite, colors: look.colors ?? DEFAULT_COLORS };
  return (
    <div className="look-editor">
      <button type="button" className="stage-view" title="Turn around" aria-label="Turn around" onClick={() => setFacing((facing + 1) % 4)}>
        <LookView look={look} zoom={4} facing={facing} walking fit={Math.max(150, look.scale ?? 100)} />
      </button>
      <div className="look-options">
        <div className="choices tall" role="group" aria-label="Sprite">
          {sprites.map(([sprite, { label, one_view }]) => (
            <button
              key={sprite}
              type="button"
              title={one_view ? `${label} (drawn from one side only)` : label}
              aria-label={label}
              aria-pressed={sprite === look.sprite}
              onClick={() => change({ colors: undefined, ...plain(sprite) })}
            >
              <LookView look={plain(sprite)} />
            </button>
          ))}
        </div>
        {info?.mask !== undefined && <ColorPicker colors={look.colors ?? DEFAULT_COLORS} onChange={(colors) => change({ colors })} />}
        <div className="row">
          <label>
            Size {look.scale ?? 100}%
            <input type="range" min={50} max={MAX_SCALE} step={5} value={look.scale ?? 100} onChange={(e) => change({ scale: Number(e.target.value) })} />
          </label>
          <label>
            Tint {look.tint ? `${look.strength ?? 60}%` : "off"}
            <input
              type="range"
              min={0}
              max={100}
              step={5}
              value={look.tint ? (look.strength ?? 60) : 0}
              onChange={(e) => {
                const strength = Number(e.target.value);
                change(strength ? { tint: look.tint ?? "#7a4fb0", strength } : { tint: undefined, strength: undefined });
              }}
            />
          </label>
          {look.tint && <input type="color" aria-label="Tint colour" value={look.tint} onChange={(e) => change({ tint: e.target.value })} />}
          <label className="check">
            <input type="checkbox" checked={!!look.aura} onChange={(e) => change({ aura: e.target.checked ? "#ffb347" : undefined })} />
            Glow
          </label>
          {look.aura && <input type="color" aria-label="Glow colour" value={look.aura} onChange={(e) => change({ aura: e.target.value })} />}
        </div>
      </div>
    </div>
  );
}
