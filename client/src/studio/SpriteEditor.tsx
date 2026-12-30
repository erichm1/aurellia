// The pixel editor: draws looks for people and monsters, and pictures of items.
import { type PointerEvent as ReactPointer, useCallback, useEffect, useRef, useState } from "react";
import { type Art, type Drawing, FRAME, FRAMES, ITEM_COLUMNS, ITEM_SIZE, picture, recolor, refreshArt } from "../game/art";
import { type ApiError, deleteDrawing, saveDrawing, type Studio, type Versioned } from "../net/api";
import { ItemIcon } from "../ui/items";
import { LookView, useArt } from "../ui/LookView";
import { DEFAULT_COLORS } from "../ui/OutfitPicker";
import { Choice, Section, slug } from "./fields";
import { blank, copy, cut, DIRECTIONS, dab, edges, fill, frameArea, line, measure, mirrorSide, missing, PARTS, pack, palette, paste, place, type Sheet, type Spot, STEPS, shade, swap, unpack } from "./pixels";

const TOOLS = { pencil: ["Pencil", "B"], eraser: ["Eraser", "E"], fill: ["Fill", "G"], pick: ["Pick a colour", "I"] } as const;
type Tool = keyof typeof TOOLS;
const KINDS = { creature: "Monster or pet", outfit: "Outfit for players" };
const MOST_UNDO = 80;
const BASICS = ["#000000", "#ffffff", "#7a7a7a", "#8a5a2b", "#e0b088", "#b3261e", "#e08a1e", "#f2d13c", "#3f8f3a", "#2f6fc4", "#7a4fb0", "#d66ba0"];

interface Draft {
  info: Omit<Drawing, "picture" | "mask" | "height" | "center">;
  sheet: Sheet;
  /** The colour areas, if it has any. */
  mask: Sheet | null;
}
type Drawn = Pick<Draft, "sheet" | "mask">;

const fresh = (item: boolean): Draft => ({
  info: item ? { key: "", name: "New item", kind: "item", group: "Swords" } : { key: "", name: "New creature", kind: "creature" },
  sheet: blank(item),
  mask: null,
});

function canvasOf(sheet: Sheet): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [sheet.width, sheet.height];
  canvas.getContext("2d")!.putImageData(new ImageData(new Uint8ClampedArray(sheet.cells.slice().buffer), sheet.width, sheet.height), 0, 0);
  return canvas;
}
const encode = (sheet: Sheet) => canvasOf(sheet).toDataURL("image/png").split(",")[1];

/** The pixels of a picture, or of a part of it. */
function pixelsOf(source: HTMLImageElement | HTMLCanvasElement, x = 0, y = 0, width = source.width, height = source.height): Sheet {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [width, height];
  const context = canvas.getContext("2d")!;
  context.drawImage(source, x, y, width, height, 0, 0, width, height);
  return { width, height, cells: new Uint32Array(context.getImageData(0, 0, width, height).data.buffer) };
}
const decode = async (data: string) => pixelsOf(await picture(`data:image/png;base64,${data}`));

async function unpackDrawing({ picture: data, mask, height: _height, center: _center, ...info }: Drawing): Promise<Draft> {
  return { info, sheet: await decode(data), mask: mask ? await decode(mask) : null };
}

/** A sprite that the game has, to begin with. */
function taken(art: Art, name: string, item: boolean): Drawn | null {
  if (item) {
    const frame = art.tileset.items[name]?.frame;
    return frame === undefined ? null : { sheet: pixelsOf(art.items, (frame % ITEM_COLUMNS) * ITEM_SIZE, Math.floor(frame / ITEM_COLUMNS) * ITEM_SIZE, ITEM_SIZE, ITEM_SIZE), mask: null };
  }
  const info = art.tileset.looks[name];
  if (!info) return null;
  const row = (sheet: Art["creatures"], index: number) => pixelsOf(sheet, 0, index * FRAME, FRAME * FRAMES, FRAME);
  return { sheet: row(art.creatures, info.row), mask: info.mask === undefined ? null : row(art.masks, info.mask) };
}

interface Props {
  studio: Studio;
  onStudio: (studio: Studio) => void;
  onDirty: (dirty: boolean) => void;
  leave: () => boolean;
}

export function SpriteEditor({ studio, onStudio, onDirty, leave }: Props) {
  const art = useArt();
  const [saved, setSaved] = useState<Versioned<Drawing> | null>(null);
  const [draft, setDraft] = useState<Draft>(() => fresh(false));
  const [dirty, setDirty] = useState(false);
  const [message, setMessage] = useState<{ good: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [frame, setFrame] = useState(6);
  const [tool, setTool] = useState<Tool>("pencil");
  const [size, setSize] = useState(1);
  const [color, setColor] = useState("#b3261e");
  const [part, setPart] = useState("#ff0000");
  const [coloring, setColoring] = useState(false);
  const [mirror, setMirror] = useState(false);
  const [middle, setMiddle] = useState(FRAME * 0.75); // of the tile
  const [grid, setGrid] = useState(true);
  const [ghost, setGhost] = useState(false);
  const [zoom, setZoom] = useState(9);
  const [clip, setClip] = useState<Uint32Array | null>(null);
  const history = useRef<{ back: Drawn[]; on: Drawn[] }>({ back: [], on: [] });
  /** Goes up whenever pixels changed, which happens in place. */
  const [revision, setRevision] = useState(0);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);

  const { info, sheet, mask } = draft;
  const item = info.kind === "item";
  const layer = coloring && mask ? mask : sheet;
  const area = frameArea(sheet, frame);
  const axis = mirror ? middle : 0;
  const { stop, hints } = missing(sheet);

  const show = useCallback((next: Draft, entry: Versioned<Drawing> | null, changed = false) => {
    history.current = { back: [], on: [] };
    setDraft(next);
    setSaved(entry);
    setDirty(changed);
    setColoring(false);
    setFrame(next.info.kind === "item" ? 0 : 6);
    setZoom(next.info.kind === "item" ? 16 : 9);
    setMiddle(next.info.kind === "item" ? ITEM_SIZE / 2 : FRAME * 0.75);
    setClip(null);
    setMessage(null);
    setRevision((n) => n + 1);
  }, []);

  /** Before anything is changed, so that it can be taken back. */
  const remember = useCallback(() => {
    const { back } = history.current;
    back.push({ sheet: copy(sheet), mask: mask && copy(mask) });
    if (back.length > MOST_UNDO) back.shift();
    history.current.on = [];
  }, [sheet, mask]);
  const changed = useCallback(() => {
    setDirty(true);
    setRevision((n) => n + 1);
  }, []);
  function change(act: () => void) {
    remember();
    act();
    changed();
  }
  const step = useCallback(
    (from: "back" | "on") => {
      const next = history.current[from].pop();
      if (!next) return;
      history.current[from === "back" ? "on" : "back"].push({ sheet, mask });
      setDraft((old) => ({ ...old, ...next }));
      if (!next.mask) setColoring(false);
      changed();
    },
    [sheet, mask, changed],
  );

  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLElement && event.target.closest("input, select, textarea")) return;
      const key = event.key.toLowerCase();
      if (event.ctrlKey || event.metaKey) {
        if (key === "z" || key === "y") {
          event.preventDefault();
          step(key === "y" || event.shiftKey ? "on" : "back");
        }
        return;
      }
      const found = (Object.keys(TOOLS) as Tool[]).find((name) => TOOLS[name][1].toLowerCase() === key);
      if (found) setTool(found);
      if (key === "+" || key === "-") setSize((old) => Math.min(8, Math.max(1, old + (key === "+" ? 1 : -1))));
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, [step]);

  // ------------------------------------------------------------- the picture
  const board = useRef<HTMLCanvasElement>(null);
  // biome-ignore lint: `revision` stands for the pixels, which change in place
  useEffect(() => {
    const context = board.current?.getContext("2d");
    if (!context) return;
    const [width, height] = [area.width * zoom, area.height * zoom];
    context.imageSmoothingEnabled = false;
    for (let y = 0; y < area.height / 4; y++) {
      for (let x = 0; x < area.width / 4; x++) {
        context.fillStyle = (x + y) % 2 ? "#3a4540" : "#313b36";
        context.fillRect(x * 4 * zoom, y * 4 * zoom, 4 * zoom, 4 * zoom);
      }
    }
    const put = (source: HTMLCanvasElement, from: number, alpha: number) => {
      context.globalAlpha = alpha;
      context.drawImage(source, from, 0, area.width, area.height, 0, 0, width, height);
      context.globalAlpha = 1;
    };
    const drawn = canvasOf(sheet);
    if (ghost && !item) put(drawn, (frame - (frame % 3) + ((frame + 2) % 3)) * FRAME, 0.35);
    put(drawn, area.x, 1);
    if (coloring && mask) put(canvasOf(mask), area.x, 0.65);
    if (grid && zoom >= 6) {
      context.fillStyle = "#ffffff1c";
      for (let x = 1; x < area.width; x++) context.fillRect(x * zoom, 0, 1, height);
      for (let y = 1; y < area.height; y++) context.fillRect(0, y * zoom, width, 1);
    }
    if (!item) {
      context.strokeStyle = "#ffd87799"; // the tile it stands on
      context.setLineDash([6, 4]);
      context.strokeRect(width / 2 + 0.5, height / 2 + 0.5, width / 2 - 1, height / 2 - 1);
      context.setLineDash([]);
    }
    if (axis) {
      context.fillStyle = "#ffd877aa";
      context.fillRect(axis * zoom - 0.5, 0, 1, height);
    }
  }, [revision, sheet, mask, coloring, frame, zoom, grid, ghost, axis, item]);

  const last = useRef<Spot | null>(null);
  const erasing = useRef(false);
  const spot = (event: ReactPointer<HTMLCanvasElement>): Spot => {
    const box = event.currentTarget.getBoundingClientRect();
    return [Math.floor(((event.clientX - box.left) / box.width) * area.width), Math.floor(((event.clientY - box.top) / box.height) * area.height)];
  };
  const pick = ([x, y]: Spot) => {
    const cell = layer.cells[(area.y + y) * layer.width + area.x + x];
    if (cell >>> 24) (layer === mask ? setPart : setColor)(unpack(cell));
  };
  function down(event: ReactPointer<HTMLCanvasElement>) {
    if (event.button > 2 || event.button === 1) return;
    const at = spot(event);
    if (tool === "pick" || event.altKey) return pick(at);
    erasing.current = tool === "eraser" || event.button === 2;
    const cell = erasing.current ? 0 : pack(layer === mask ? part : color);
    remember();
    if (tool === "fill") {
      fill(layer, area, at, cell);
    } else {
      event.currentTarget.setPointerCapture(event.pointerId);
      if (event.shiftKey && last.current) line(layer, area, last.current, at, size, cell, axis);
      else dab(layer, area, at, size, cell, axis);
      last.current = at;
    }
    changed();
  }
  function move(event: ReactPointer<HTMLCanvasElement>) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId) || !last.current) return;
    const at = spot(event);
    if (at[0] === last.current[0] && at[1] === last.current[1]) return;
    line(layer, area, last.current, at, size, erasing.current ? 0 : pack(layer === mask ? part : color), axis);
    last.current = at;
    changed();
  }

  // ------------------------------------------------------- open, save, delete
  async function open(entry: Versioned<Drawing>) {
    try {
      show(await unpackDrawing(entry.value), entry);
    } catch {
      setMessage({ good: false, text: `The picture of ${entry.value.name} could not be read.` });
    }
  }

  function begin(name: string) {
    const found = art && taken(art, name, item);
    if (!found) return;
    remember();
    setDraft((old) => ({ ...old, ...found, info: item ? { ...old.info, group: art.tileset.items[name].group } : { ...old.info, flies: art.tileset.looks[name].flies } }));
    if (!found.mask) setColoring(false);
    changed();
  }

  async function read(file: File | undefined) {
    if (!file) return;
    const address = URL.createObjectURL(file);
    try {
      const image = await picture(address);
      if (image.width > 4096 || image.height > 4096) throw new Error();
      const found = pixelsOf(image);
      const trial = copy(layer);
      const problem = place(trial, frame, found);
      if (problem) setMessage({ good: false, text: problem });
      else change(() => layer.cells.set(trial.cells));
    } catch {
      setMessage({ good: false, text: "That file could not be read as a picture." });
    }
    URL.revokeObjectURL(address);
  }

  function download() {
    const link = document.createElement("a");
    link.href = canvasOf(layer).toDataURL("image/png");
    link.download = `${slug(info.name) || "sprite"}${layer === mask ? "_colours" : ""}.png`;
    link.click();
  }

  function freeKey(): string {
    const base = `own_${slug(info.name).slice(0, 22) || "sprite"}`;
    const known = new Set(studio.drawn.map(({ value }) => value.key));
    let key = base;
    for (let n = 2; known.has(key); n++) key = `${base}_${n}`;
    return key;
  }

  async function save() {
    setSaving(true);
    try {
      const { flies, group, ...rest } = info;
      const value: Drawing = {
        ...rest,
        key: saved ? info.key : freeKey(),
        name: info.name.trim(),
        picture: encode(sheet),
        ...(item ? { group } : { ...measure(sheet), ...(flies && { flies }), ...(mask && edgesOf(mask) && { mask: encode(mask) }) }),
      };
      const result = await saveDrawing({ value, version: saved?.version ?? null });
      onStudio({ ...studio, drawn: saved ? studio.drawn.map((it) => (it.value.key === result.value.key ? result : it)) : [...studio.drawn, result] });
      setSaved(result);
      setDraft((old) => ({ ...old, info: { ...old.info, key: result.value.key, name: result.value.name } }));
      setDirty(false);
      await refreshArt().catch(() => undefined);
      const where = { item: "Choose it as the picture of an item, under Items.", creature: "Choose it as the look of a monster, a boss or a pet.", outfit: "Players can choose it now as their outfit." };
      setMessage({ good: true, text: `${result.value.name} is saved. ${where[info.kind]}` });
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
    setSaving(false);
  }

  async function remove() {
    if (!saved || !confirm(`Delete ${saved.value.name}?`)) return;
    try {
      await deleteDrawing(saved.value.key);
      onStudio({ ...studio, drawn: studio.drawn.filter(({ value }) => value.key !== saved.value.key) });
      show(fresh(item), null);
      void refreshArt().catch(() => undefined);
    } catch (error) {
      setMessage({ good: false, text: (error as ApiError).message });
    }
  }

  const facing = Math.floor(frame / 3);
  const shift = (dx: number, dy: number) =>
    change(() => {
      for (const one of mask ? [sheet, mask] : [sheet]) paste(one, area, cut(one, area), { dx, dy });
    });
  const looks = Object.entries(art?.tileset.looks ?? {});
  const pictures = Object.entries(art?.tileset.items ?? {});
  const groups = [...new Set(pictures.map(([, { group }]) => group))];
  return (
    <div className="split">
      <nav className="side" aria-label="Sprites">
        <button onClick={() => leave() && show(fresh(false), null)}>New creature or outfit</button>
        <button onClick={() => leave() && show(fresh(true), null)}>New item picture</button>
        {([["Creatures and outfits", false], ["Items", true]] as const).map(([title, items]) => {
          const list = studio.drawn.filter(({ value }) => (value.kind === "item") === items);
          return (
            list.length > 0 && (
              <section key={title}>
                <h3>{title}</h3>
                <ul>
                  {list.map((entry) => (
                    <li key={entry.value.key}>
                      <button aria-current={entry.value.key === saved?.value.key} onClick={() => entry.value.key !== saved?.value.key && leave() && void open(entry)}>
                        {items ? <ItemIcon sprite={entry.value.key} /> : <LookView look={{ sprite: entry.value.key }} />}
                        <span>{entry.value.name}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )
          );
        })}
        {!studio.drawn.length && <p className="muted">What you draw appears here. Start with an empty picture, or with one of the game's own and change it.</p>}
      </nav>
      <main className="form sprite-form">
        <div className="bar-top">
          <div>
            <h2>{info.name || "No name"}</h2>
            {!saved && <small>Not saved yet</small>}
          </div>
          <div className="actions">
            {saved && (
              <>
                <button onClick={() => leave() && show({ info: { ...info, key: "", name: `${info.name} copy`.slice(0, 40) }, sheet: copy(sheet), mask: mask && copy(mask) }, null, true)}>Duplicate</button>
                <button onClick={remove}>Delete</button>
              </>
            )}
            <button className="primary" disabled={!dirty || saving || stop.length > 0 || !info.name.trim()} onClick={save}>
              Save sprite
            </button>
          </div>
        </div>
        {message && (
          <p className={`notice ${message.good ? "good" : "bad"}`} role="status">
            {message.text}
          </p>
        )}

        <div className="grid">
          <label className="wide">
            Name
            <input value={info.name} maxLength={40} onChange={(event) => (setDraft({ ...draft, info: { ...info, name: event.target.value } }), setDirty(true))} />
          </label>
          {item ? (
            <Choice label="Shows" value={info.group ?? groups[0] ?? "Goods"} options={Object.fromEntries(groups.map((g) => [g, g]))} onChange={(group) => (setDraft({ ...draft, info: { ...info, group } }), setDirty(true))} />
          ) : (
            <Choice label="For" value={info.kind as keyof typeof KINDS} options={KINDS} onChange={(kind) => (setDraft({ ...draft, info: { ...info, kind } }), setDirty(true))} />
          )}
          <label>
            Start from
            <select value="" onChange={(event) => begin(event.target.value)}>
              <option value="">Choose a sprite…</option>
              {item
                ? groups.map((group) => (
                    <optgroup key={group} label={group}>
                      {pictures.filter(([, it]) => it.group === group).map(([key, it]) => <option key={key} value={key}>{it.label}</option>)}
                    </optgroup>
                  ))
                : [["Outfits", "outfit"], ["Creatures", "creature"]].map(([label, group]) => (
                    <optgroup key={group} label={label}>
                      {looks.filter(([, it]) => it.group === group).map(([key, it]) => <option key={key} value={key}>{it.label}</option>)}
                    </optgroup>
                  ))}
            </select>
          </label>
          {!item && (
            <label className="check" title="Then its pictures change all the time, also when it stays in place">
              <input type="checkbox" checked={!!info.flies} onChange={(event) => (setDraft({ ...draft, info: { ...info, flies: event.target.checked || undefined } }), setDirty(true))} />
              It flies
            </label>
          )}
        </div>

        <div className="pixel-editor">
          <div className="pixel-tools">
            <div className="row" role="group" aria-label="Tools">
              {(Object.keys(TOOLS) as Tool[]).map((name) => (
                <button key={name} type="button" title={`${TOOLS[name][0]} (${TOOLS[name][1]})`} aria-pressed={tool === name} onClick={() => setTool(name)}>
                  {TOOLS[name][0]}
                </button>
              ))}
            </div>
            <label>
              Brush {size}
              <input type="range" min={1} max={8} value={size} onChange={(event) => setSize(Number(event.target.value))} />
            </label>
            {coloring && mask ? (
              <div className="row" role="group" aria-label="Part of the body">
                {Object.entries(PARTS).map(([hex, label]) => (
                  <button key={hex} type="button" aria-pressed={part === hex} onClick={() => setPart(hex)}>
                    <span className="swatch" style={{ background: hex }} /> {label}
                  </button>
                ))}
              </div>
            ) : (
              <>
                <div className="row">
                  <input type="color" aria-label="Colour" value={color} onChange={(event) => setColor(event.target.value)} />
                  <button type="button" onClick={() => setColor(shade(color, 0.8))}>Darker</button>
                  <button type="button" onClick={() => setColor(shade(color, 1.2))}>Lighter</button>
                </div>
                <div className="swatches" role="group" aria-label="Colours">
                  {[...new Set([...BASICS, ...palette(sheet)])].map((hex) => (
                    <button key={hex} type="button" title={hex} aria-label={hex} aria-pressed={hex === color} style={{ background: hex }} onClick={() => setColor(hex)} onDoubleClick={() => setColor(hex)} />
                  ))}
                </div>
                <label title="Every pixel of one colour gets the chosen one, in all pictures">
                  Replace a colour with this one
                  <select value="" onChange={(event) => change(() => swap(sheet, pack(event.target.value), pack(color)))}>
                    <option value="">Which one…</option>
                    {palette(sheet).map((hex) => <option key={hex} value={hex} style={{ background: hex }}>{hex}</option>)}
                  </select>
                </label>
              </>
            )}
            <div className="row">
              <button type="button" disabled={!history.current.back.length} onClick={() => step("back")} title="Ctrl+Z">Undo</button>
              <button type="button" disabled={!history.current.on.length} onClick={() => step("on")} title="Ctrl+Y">Redo</button>
            </div>
            <div className="row" role="group" aria-label="Move the picture">
              {([["←", -1, 0, "left"], ["→", 1, 0, "right"], ["↑", 0, -1, "up"], ["↓", 0, 1, "down"]] as const).map(([sign, dx, dy, way]) => (
                <button key={way} type="button" aria-label={`Move the picture ${way}`} title={`Move the picture ${way}`} onClick={() => shift(dx, dy)}>{sign}</button>
              ))}
              <button type="button" onClick={() => change(() => paste(layer, area, cut(layer, area), { flip: true }))}>Flip</button>
              <button type="button" onClick={() => change(() => paste(layer, area, new Uint32Array(area.width * area.height)))}>Clear</button>
            </div>
            <label className="check"><input type="checkbox" checked={mirror} onChange={(event) => setMirror(event.target.checked)} /> Draw both halves at once</label>
            {mirror && (
              <label>
                Middle
                <input type="range" min={4} max={area.width - 4} step={0.5} value={middle} onChange={(event) => setMiddle(Number(event.target.value))} />
              </label>
            )}
            <label className="check"><input type="checkbox" checked={grid} onChange={(event) => setGrid(event.target.checked)} /> Grid</label>
            {!item && <label className="check"><input type="checkbox" checked={ghost} onChange={(event) => setGhost(event.target.checked)} /> Show the step before</label>}
            <label>
              Zoom
              <input type="range" min={3} max={20} value={zoom} onChange={(event) => setZoom(Number(event.target.value))} />
            </label>
            {!item && (
              <label className="check" title="Players choose colours for these parts of an outfit">
                <input
                  type="checkbox"
                  checked={coloring}
                  onChange={(event) => {
                    if (event.target.checked && !mask) {
                      remember();
                      setDraft({ ...draft, mask: blank(false) });
                    }
                    setColoring(event.target.checked);
                  }}
                />
                Paint which parts can be coloured
              </label>
            )}
            <div className="row">
              <label className="file button">
                Open a PNG
                <input type="file" accept="image/png" onChange={(event) => (void read(event.target.files?.[0]), (event.target.value = ""))} />
              </label>
              <button type="button" onClick={download}>Download as PNG</button>
            </div>
          </div>
          <div className="pixel-board">
            <canvas
              ref={board}
              width={area.width * zoom}
              height={area.height * zoom}
              aria-label={item ? "The picture" : `The picture: ${DIRECTIONS[facing]}, ${STEPS[frame % 3].toLowerCase()}`}
              onPointerDown={down}
              onPointerMove={move}
              onContextMenu={(event) => event.preventDefault()}
            />
            <small className="muted">
              Right mouse button erases, Alt picks a colour, Shift draws a line from the last spot.
              {!item && " The dashed square is the tile it stands on; larger ones reach over it to the left and up."}
            </small>
          </div>
          <Preview sheet={sheet} mask={mask} revision={revision} item={item} />
        </div>

        {!item && (
          <Section
            title="All pictures"
            action={
              <span className="row">
                <button type="button" onClick={() => setClip(cut(layer, area))}>Copy</button>
                <button type="button" disabled={!clip} onClick={() => clip && change(() => paste(layer, area, clip))}>Paste</button>
                <button type="button" title="The walking pictures of this direction become the same as the standing one, to change only the legs" onClick={() => change(() => { for (const one of mask ? [sheet, mask] : [sheet]) for (const n of [1, 2]) paste(one, frameArea(one, facing * 3 + n), cut(one, frameArea(one, facing * 3))); })}>
                  Standing to both steps
                </button>
                {facing % 2 === 1 && (
                  <button type="button" onClick={() => change(() => { for (const one of mask ? [sheet, mask] : [sheet]) mirrorSide(one, facing, 4 - facing); })}>
                    Mirror to the {facing === 1 ? "left" : "right"} side
                  </button>
                )}
              </span>
            }
          >
            <Frames sheet={layer} revision={revision} chosen={frame} onChoose={setFrame} />
          </Section>
        )}
        {[...stop, ...hints].map((text) => <p key={text} className="muted">{text}</p>)}
      </main>
    </div>
  );
}

const edgesOf = (sheet: Sheet) => edges(sheet, { x: 0, y: 0, width: sheet.width, height: sheet.height });

/** The twelve pictures of a look: a row for each direction. */
function Frames({ sheet, revision, chosen, onChoose }: { sheet: Sheet; revision: number; chosen: number; onChoose: (frame: number) => void }) {
  const canvases = useRef<(HTMLCanvasElement | null)[]>([]);
  // biome-ignore lint: `revision` stands for the pixels, which change in place
  useEffect(() => {
    const all = canvasOf(sheet);
    canvases.current.forEach((canvas, n) => {
      const context = canvas?.getContext("2d");
      context?.clearRect(0, 0, FRAME, FRAME);
      context?.drawImage(all, -n * FRAME, 0);
    });
  }, [sheet, revision]);
  return (
    <div className="pixel-frames">
      {DIRECTIONS.map((direction, d) => (
        <div key={direction} role="group" aria-label={direction}>
          <span>{direction}</span>
          {STEPS.map((step, s) => (
            <button key={step} type="button" title={`${direction}, ${step.toLowerCase()}`} aria-label={`${direction}, ${step.toLowerCase()}`} aria-pressed={chosen === d * 3 + s} onClick={() => onChoose(d * 3 + s)}>
              <canvas ref={(canvas) => void (canvases.current[d * 3 + s] = canvas)} width={FRAME} height={FRAME} />
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

/** As it is in the game: walking in all four directions, or as an icon. */
function Preview({ sheet, mask, revision, item }: { sheet: Sheet; mask: Sheet | null; revision: number; item: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const ready = useRef<HTMLCanvasElement | null>(null);
  // biome-ignore lint: `revision` stands for the pixels, which change in place
  useEffect(() => {
    ready.current = canvasOf(sheet);
    if (!mask) return;
    const context = ready.current.getContext("2d")!;
    const image = context.getImageData(0, 0, sheet.width, sheet.height);
    recolor(image.data, { sprite: "", colors: DEFAULT_COLORS }, new Uint8ClampedArray(mask.cells.slice().buffer));
    context.putImageData(image, 0, 0);
  }, [sheet, mask, revision]);
  useEffect(() => {
    let step = 0;
    const draw = () => {
      const context = canvas.current?.getContext("2d");
      if (!context || !ready.current) return;
      const { width, height } = context.canvas;
      context.imageSmoothingEnabled = false;
      context.fillStyle = "#4c6b3c";
      context.fillRect(0, 0, width, height);
      if (item) {
        context.drawImage(ready.current, 16, 16);
        context.drawImage(ready.current, 0, 0, ITEM_SIZE, ITEM_SIZE, 64, 0, 64, 64);
      } else {
        for (let d = 0; d < 4; d++) context.drawImage(ready.current, (d * 3 + [0, 1, 0, 2][step % 4]) * FRAME, 0, FRAME, FRAME, (d % 2) * FRAME, Math.floor(d / 2) * FRAME, FRAME, FRAME);
      }
      step++;
    };
    draw();
    const timer = setInterval(draw, 220);
    return () => clearInterval(timer);
  }, [item]);
  return (
    <figure className="pixel-preview">
      <canvas ref={canvas} width={FRAME * 2} height={item ? FRAME : FRAME * 2} />
      <figcaption>In the game</figcaption>
    </figure>
  );
}
