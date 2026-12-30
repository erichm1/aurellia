import { useState } from "react";
import type { Look } from "../game/worldmap";
import { LookView, useArt } from "./LookView";

export const PARTS = ["Head", "Body", "Legs", "Details"];
export const DEFAULT_COLORS = ["#8a5a2b", "#a8322d", "#5b5f66", "#c9ccd2"];
const SWATCHES = [
  "#f2f2f2", "#a9adb3", "#5b5f66", "#26282c", "#e8c79a", "#b98350", "#8a5a2b", "#4d3018",
  "#f0d060", "#e08a2e", "#c9472c", "#8a1f24", "#d9739a", "#8b4fb0", "#4b3a9a", "#2f5fb3",
  "#5fa8d8", "#2f8f8a", "#6fae3d", "#3a6b2c", "#7a7a35", "#a8322d", "#c9ccd2", "#16324f",
];

/** Four parts, one palette, like the outfit window in Tibia. */
export function ColorPicker({ colors, onChange }: { colors: string[]; onChange: (colors: string[]) => void }) {
  const [part, setPart] = useState(1);
  const set = (color: string) => onChange(colors.map((c, i) => (i === part ? color : c)));
  return (
    <div className="colors">
      <div className="tabs four">
        {PARTS.map((name, i) => (
          <button key={name} type="button" aria-pressed={part === i} onClick={() => setPart(i)}>
            <span className="dot" style={{ background: colors[i] }} /> {name}
          </button>
        ))}
      </div>
      <div className="swatches" role="group" aria-label={`Colour of ${PARTS[part].toLowerCase()}`}>
        {SWATCHES.map((color) => (
          <button
            key={color}
            type="button"
            title={color}
            aria-label={color}
            aria-pressed={colors[part] === color}
            style={{ background: color }}
            onClick={() => set(color)}
          />
        ))}
        <input type="color" value={colors[part]} aria-label="Any other colour" onChange={(e) => set(e.target.value)} />
      </div>
    </div>
  );
}

/** Lets a player choose what to wear. `value` is null while dressed like the class. */
export function OutfitPicker({ value, classLook, onChange }: { value: Look | null; classLook: Look; onChange: (outfit: Look) => void }) {
  const art = useArt();
  const [facing, setFacing] = useState(2);
  if (!art) return null;
  const outfits = Object.entries(art.tileset.looks).filter(([, info]) => info.group === "outfit");
  const shown = value ?? classLook;
  const colors = shown.colors ?? DEFAULT_COLORS;
  const paintable = art.tileset.looks[shown.sprite]?.mask !== undefined;
  const wear = (sprite: string, with_colors = colors) =>
    onChange(art.tileset.looks[sprite].mask === undefined ? { sprite } : { sprite, colors: with_colors });
  return (
    <div className="outfit">
      <button type="button" className="stage-view" title="Turn around" aria-label="Turn around" onClick={() => setFacing((facing + 1) % 4)}>
        <LookView look={shown} zoom={3} facing={facing} walking fine />
      </button>
      <div className="choices" role="group" aria-label="Outfit">
        {outfits.map(([sprite, info]) => (
          <button key={sprite} type="button" title={info.label} aria-label={info.label} aria-pressed={sprite === shown.sprite} onClick={() => wear(sprite)}>
            <LookView look={info.mask === undefined ? { sprite } : { sprite, colors }} />
          </button>
        ))}
      </div>
      {paintable ? (
        <ColorPicker colors={colors} onChange={(next) => wear(shown.sprite, next)} />
      ) : (
        <p className="muted">This outfit has fixed colours.</p>
      )}
    </div>
  );
}
