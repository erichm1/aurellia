// Backpacks and bags: a panel for each one that is open, and the list of all of them with what you can do to them.
import { type DragEvent, useEffect, useRef, useState } from "react";
import type { GameClient, Owned } from "../game/GameClient";
import { type Pack, type Purpose, step } from "../game/packs";
import { BAG, DEPOT, PACK_ROOM, PACKS, WORN } from "../net/protocol";
import { sellsItself } from "./AutoSell";
import { Chosen, offerItem } from "./InventoryWindow";
import { draggedItem, isItemDrag, isPackDrag, ItemSlot, KeyIcon, startItemDrag, thingName } from "./items";
import { type LayoutControl, MAIN, type PackName } from "./layout";

const PURPOSES: Record<Purpose, string> = { "": "Anything", GEAR: "Equipment", SUPPLIES: "Potions, runes, ammunition", GEMS: "Gems", OTHER: "Materials and the rest" };
const SHORT: Record<Purpose, string> = { "": "", GEAR: "equipment", SUPPLIES: "supplies", GEMS: "gems", OTHER: "materials" };
const NAME_LENGTH = 20;

/** The item you clicked last, wherever it is. */
export interface Selection {
  id: number | null;
  /** The same one again lets go of it. */
  select: (id: number | null) => void;
}

export const panelOf = (pack: Pack): PackName => (pack.number ? `pack:${pack.item!.id}` : MAIN);
export const packLabel = (client: GameClient, { name, item, number }: Pack): string => name || (item ? `${thingName(client, item)}${number ? ` ${number}` : ""}` : "Pockets");
export const packOf = (packs: Pack[], item: Owned): Pack | undefined => (item.place === BAG ? packs.find(({ number }) => number === Math.floor(item.slot / PACK_ROOM)) : undefined);
const used = (client: GameClient, { number, room }: Pack) => {
  const bag = client.at(BAG);
  return Array.from({ length: room }, (_, i) => number * PACK_ROOM + i).filter((slot) => bag.has(slot)).length;
};

interface SlotProps {
  client: GameClient;
  layout: LayoutControl;
  selection: Selection;
  place: number;
  index: number;
  label: string;
  item: Owned | undefined;
  empty?: string;
}

/** A slot of yours. What a double click does depends on what else is open; on a backpack it opens it. A right click takes it in hand to use it on something. */
export function OwnSlot({ client, layout, selection, place, index, label, item, empty }: SlotProps) {
  function use(it: Owned, aimed = false) {
    const pack = client.packs().find((other) => other.item?.id === it.id);
    if (pack) layout.toggle(panelOf(pack));
    else if (client.trade && place !== WORN) offerItem(client, it, 0);
    else if (client.depot && place !== WORN) client.moveItem(it.id, DEPOT);
    else if (aimed) client.useWith(it);
    else client.useItem(it);
  }
  function drop(id: number) {
    if (id === item?.id) return;
    const number = place === PACKS ? index : Math.floor(index / PACK_ROOM);
    const pack = client.packs().find((other) => other.number === number);
    if (pack && (place === PACKS || (place === BAG && client.isPack(client.owned.get(id))))) client.putInto(id, pack);
    else client.moveItem(id, place, index);
  }
  return (
    <ItemSlot
      client={client}
      item={item}
      label={label}
      empty={empty}
      selected={item && item.id === selection.id}
      selling={!!item && place === BAG && sellsItself(client, item)}
      onSelect={() => selection.select(item!.id)}
      onUse={() => use(item!)}
      onRightClick={() => use(item!, true)}
      onDropItem={drop}
    />
  );
}

/** What is in one of them: those that lie inside it first, then its slots. */
export function PackPanel({ client, layout, selection, pack, free }: { client: GameClient; layout: LayoutControl; selection: Selection; pack: Pack; free: boolean }) {
  const bag = client.at(BAG);
  const packs = client.packs();
  const label = packLabel(client, pack);
  const within = packs.filter((other) => other.inside?.number === pack.number);
  const chosen = client.owned.get(selection.id ?? 0);
  const name = panelOf(pack);
  const shared = { client, layout, selection };
  return (
    <div className="pack">
      <div className="bar">
        {pack.inside ? (
          <button className="link" onClick={() => layout.toggle(panelOf(pack.inside!), true)} title={`It lies in ${packLabel(client, pack.inside)}`}>
            ↑ {packLabel(client, pack.inside)}
          </button>
        ) : (
          <small>{SHORT[pack.holds] && `For ${SHORT[pack.holds]}`}</small>
        )}
        <small>
          {used(client, pack)} of {pack.room}
        </small>
        <button onClick={() => client.sortPack(pack.number)} title="Completes stacks and puts equal things together">
          Sort
        </button>
      </div>
      <Holder free={free} height={layout.heights[name]} onHeight={(height) => layout.setHeight(name, height)}>
        <div className="item-grid">
          {within.map((other) => (
            <OwnSlot key={`in${other.number}`} {...shared} place={PACKS} index={other.number} label={packLabel(client, other)} item={other.item} />
          ))}
          {Array.from({ length: pack.room }, (_, i) => {
            const slot = pack.number * PACK_ROOM + i;
            return <OwnSlot key={i} {...shared} place={BAG} index={slot} label={`${label}, slot ${i + 1}`} item={bag.get(slot)} />;
          })}
        </div>
      </Holder>
      {chosen && packOf(packs, chosen)?.number === pack.number && <Chosen key={chosen.id} client={client} item={chosen} />}
    </div>
  );
}

/** Can be pulled to another height at its lower edge. In a free panel it is as large as that. */
function Holder({ free, height, onHeight, children }: { free: boolean; height: number | undefined; onHeight: (height: number) => void; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const report = useRef(onHeight);
  report.current = onHeight;
  useEffect(() => {
    if (free) return;
    let timer = 0;
    const watcher = new ResizeObserver(() => {
      clearTimeout(timer);
      timer = window.setTimeout(() => {
        const pulled = Math.round(parseFloat(box.current?.style.height ?? ""));
        if (pulled && pulled !== height) report.current(pulled);
      }, 200);
    });
    watcher.observe(box.current!);
    return () => (clearTimeout(timer), watcher.disconnect());
  }, [free, height]);
  return (
    <div ref={box} className={free ? "" : "holder"} style={{ height: free ? undefined : height }}>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------- list

type Aim = "before" | "into" | "after";

/** All of them, each one under the one it lies in. A click opens one; drag them to change the order, or into each other. */
export function PackList({ client, layout, selection }: { client: GameClient; layout: LayoutControl; selection: Selection }) {
  const packs = client.packs();
  const [over, setOver] = useState<{ number: number; aim: Aim } | null>(null);
  const chosen = packs.find(({ item }) => item && item.id === selection.id);
  const shut = (pack: Pack) => layout.folded.includes(`group:${pack.item?.id}`);
  const hidden = (pack: Pack): boolean => !!pack.inside && (shut(pack.inside) || hidden(pack.inside));

  /** Other things always go into it. A backpack can also go in front of it or after it. */
  function aimAt(event: DragEvent, pack: Pack): Aim {
    if (!isPackDrag(event)) return "into";
    const { top, height } = event.currentTarget.getBoundingClientRect();
    const part = (event.clientY - top) / height;
    if (!pack.number) return part > 0.7 && !packs.some(({ inside }) => inside === pack) ? "after" : "into";
    return part < 0.3 ? "before" : part > 0.7 ? "after" : "into";
  }
  function drop(event: DragEvent, pack: Pack) {
    const id = draggedItem(event);
    const aim = aimAt(event, pack);
    if (!id || id === pack.item?.id) return;
    if (aim === "into") return client.putInto(id, pack);
    if (aim === "before") return client.placePack(id, pack.inside?.item?.id ?? 0, pack.item!.id);
    const row = packs.filter((other) => other.inside === pack.inside && other.number && other.item!.id !== id);
    client.placePack(id, pack.inside?.item?.id ?? 0, row[row.indexOf(pack) + 1]?.item!.id ?? 0);
  }

  return (
    <section className="pack-list" aria-label="Backpacks">
      <div className="bar">
        <button onClick={() => client.organise()} title="Puts everything into the backpacks that are for it, completes stacks and sorts them all">
          Organise
        </button>
        <button onClick={() => layout.closePacks()} disabled={!layout.packs.length}>
          Close all
        </button>
      </div>
      <ul>
        {packs
          .filter((pack) => !hidden(pack))
          .map((pack) => {
            const { number, item, room, depth, holds } = pack;
            const name = panelOf(pack);
            const open = layout.packs.includes(name);
            const label = packLabel(client, pack);
            const full = used(client, pack);
            const group = !!item && packs.some(({ inside }) => inside === pack);
            return (
              <li key={number} style={{ paddingLeft: `${Math.min(depth, 6) * 0.7}rem` }} className={over?.number === number ? `over ${over.aim}` : ""}>
                {group && (
                  <button className="turn" onClick={() => layout.fold(`group:${item.id}`)} aria-expanded={!shut(pack)} aria-label={`What lies in ${label}`}>
                    {shut(pack) ? "▸" : "▾"}
                  </button>
                )}
                <button
                  className="row"
                  aria-pressed={open}
                  title={`${label}: ${full} of ${room}. ${open ? "Click to close" : "Click to open"}`}
                  draggable={!!item}
                  onDragStart={(event) => startItemDrag(event, item!, true)}
                  onDragOver={(event) => {
                    if (!isItemDrag(event)) return;
                    event.preventDefault();
                    const aim = aimAt(event, pack);
                    if (over?.number !== number || over.aim !== aim) setOver({ number, aim });
                  }}
                  onDragLeave={() => setOver(null)}
                  onDrop={(event) => {
                    setOver(null);
                    event.preventDefault();
                    event.stopPropagation();
                    drop(event, pack);
                  }}
                  onClick={(event) => {
                    if (event.detail) event.currentTarget.blur(); // by mouse, not by keyboard
                    layout.toggle(name);
                    if (item && (selection.id === item.id) === open) selection.select(item.id);
                  }}
                  onContextMenu={(event) => {
                    event.preventDefault();
                    if (item) selection.select(item.id);
                  }}
                >
                  {item && <KeyIcon client={client} itemKey={item.key} />}
                  <span className="name">{label}</span>
                  {holds && !pack.name && <small>{SHORT[holds]}</small>}
                  <small className={full >= room ? "full" : ""}>
                    {full}/{room}
                  </small>
                </button>
              </li>
            );
          })}
      </ul>
      {chosen && <PackOptions key={chosen.item!.id} client={client} layout={layout} packs={packs} pack={chosen} />}
    </section>
  );
}

function PackOptions({ client, layout, packs, pack }: { client: GameClient; layout: LayoutControl; packs: Pack[]; pack: Pack }) {
  const item = pack.item!;
  const [name, setName] = useState(pack.name);
  useEffect(() => setName(pack.name), [pack.name]);
  const save = () => name.trim() !== pack.name && client.namePack(item.id, name.trim());
  const isIn = (other: Pack | null): boolean => !!other && (other === pack || isIn(other.inside));
  const up = step(packs, pack, -1);
  const down = step(packs, pack, 1);
  const around = pack.inside?.item?.id ?? 0;
  const empty = !used(client, pack);
  return (
    <div className="chosen">
      <strong>{packLabel(client, pack)}</strong>
      <label className="amount">
        Name
        <input
          value={name}
          maxLength={NAME_LENGTH}
          placeholder={thingName(client, item)}
          onChange={(event) => setName(event.target.value)}
          onBlur={save}
          onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
        />
      </label>
      <label className="amount">
        For
        <select value={pack.holds} onChange={(event) => client.dedicatePack(item.id, event.target.value as Purpose)}>
          {Object.entries(PURPOSES).map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      </label>
      {pack.number > 0 && (
        <label className="amount">
          Inside
          <select value={around} onChange={(event) => client.placePack(item.id, Number(event.target.value))}>
            <option value={0}>Nothing</option>
            {packs
              .filter((other) => other.item && !isIn(other))
              .map((other) => (
                <option key={other.number} value={other.item!.id}>
                  {packLabel(client, other)}
                </option>
              ))}
          </select>
        </label>
      )}
      <div className="buttons">
        {pack.number > 0 && (
          <>
            <button disabled={up === null} onClick={() => client.placePack(item.id, around, up!)}>
              Up
            </button>
            <button disabled={down === null} onClick={() => client.placePack(item.id, around, down!)}>
              Down
            </button>
          </>
        )}
        <button onClick={() => layout.toggle(panelOf(pack))}>{layout.packs.includes(panelOf(pack)) ? "Close" : "Open"}</button>
        <button onClick={() => client.useItem(item)}>{pack.number ? "Wear" : "Take off"}</button>
        {pack.number > 0 && empty && (
          <>
            {client.trade && <button onClick={() => offerItem(client, item, 0)}>Offer</button>}
            {client.depot && <button onClick={() => client.moveItem(item.id, DEPOT)}>Store</button>}
            <button onClick={() => client.dropItem(item.id)}>Drop</button>
          </>
        )}
      </div>
    </div>
  );
}
