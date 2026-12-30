// Pictures and descriptions of items, shared by the game's windows and the studio.
import { createContext, type ReactNode, useContext, useEffect, useRef, useState } from "react";
import { ITEM_COLUMNS, ITEM_SIZE, itemFrame } from "../game/art";
import type { GameClient, Owned } from "../game/GameClient";
import type { ItemEntry, ItemKind } from "../net/api";
import { useArt } from "./LookView";
import { type Craft, type Enchanted, enchantEffect, gemEffect, improved, itemLevel, LEECHES, mostTiers, PLAIN, STAGES, STRENGTHS, tierEffect, timeLeft, titled } from "./tiers";
import { amount, capital, type Coin, coinsOf, coinWords } from "./words";

export { amount, capital, coinWords };

export const SLOT_NAMES: Record<string, string> = {
  HEAD: "Head",
  NECK: "Neck",
  BACKPACK: "Backpack",
  MAIN_HAND: "Weapon",
  CHEST: "Body",
  OFF_HAND: "Off hand",
  RING: "Ring",
  LEGS: "Legs",
  AMMO: "Ammunition",
  FEET: "Feet",
};
export const SKILL_NAMES: Record<string, string> = {
  MELEE: "Fist",
  SWORD: "Sword",
  AXE: "Axe",
  CLUB: "Club",
  DISTANCE: "Distance",
  MAGIC: "Magic",
};
const signed = (value: number) => (value > 0 ? `+${value}` : `${value}`);

/** What an item does, one fact per line. */
export function facts(kind: ItemEntry, className = capital): string[] {
  const { use } = kind;
  const lines: (string | false | null | undefined)[] = [
    kind.slot && `${SLOT_NAMES[kind.slot]}${kind.two_handed ? ", two-handed" : ""}`,
    !!kind.attack && `Attack ${kind.attack}${kind.element && kind.element !== "PHYSICAL" ? ` (${capital(kind.element)})` : ""}`,
    kind.slot === "MAIN_HAND" && `${SKILL_NAMES[kind.weapon_skill ?? ""]} skill, range ${kind.attack_range ?? 1}`,
    kind.slot === "MAIN_HAND" && !!kind.ammo && `Shoots ${kind.ammo.toLowerCase()}s`,
    !!kind.armor && `Armor ${kind.armor}`,
    ...Object.entries(kind.bonuses ?? {}).map(([key, value]) => `${capital(key)} ${signed(value)}${LEECHES.includes(key) ? "%" : ""}`),
    ...Object.entries(kind.resist ?? {}).map(([key, value]) => `${capital(key)} damage ${signed(-value!)}%`),
    kind.gem && `In a weapon: ${enchantEffect(kind.gem.weapon, kind.gem.weapon.value)}`,
    kind.gem && `In anything else: ${enchantEffect(kind.gem.armor, kind.gem.armor.value)}`,
    !!kind.room && `Holds ${kind.room} things`,
    use?.effect === "HEAL" && `Restores about ${use.power} health`,
    use?.effect === "MANA" && `Restores about ${use.power} mana`,
    use?.effect === "DAMAGE" &&
      `${capital(use.element ?? "PHYSICAL")} damage, ${use.target === "SINGLE" ? "one target" : use.target === "SPOT" ? "around a tile" : "all around you"}`,
    !!kind.exercise && `Trains ${SKILL_NAMES[kind.exercise] ?? "Shielding"} on an exercise dummy, one charge every 2 seconds`,
    !!use?.magic_required && `Needs magic level ${use.magic_required}`,
    (kind.level_required ?? 1) > 1 && `Needs level ${kind.level_required}`,
    !!kind.vocations?.length && `Only for ${kind.vocations.map(className).join(" and ")}`,
  ];
  return lines.filter((line) => typeof line === "string" && line !== "") as string[];
}

export function ItemIcon({ sprite, zoom = 1 }: { sprite: string; zoom?: number }) {
  const art = useArt();
  const frame = art?.tileset.items[sprite]?.frame;
  return (
    <span
      className="item-icon"
      style={
        frame === undefined
          ? undefined
          : {
              backgroundPosition: `${-(frame % ITEM_COLUMNS) * ITEM_SIZE}px ${-Math.floor(frame / ITEM_COLUMNS) * ITEM_SIZE}px`,
              zoom,
            }
      }
      aria-hidden
    />
  );
}

const COIN_SPRITES: Record<Coin, string> = { purple: "purple_coins", crystal: "crystal_coins", platinum: "silver_coins", gold: "coins" };

/** An amount of gold as coins: 100 gold are 1 platinum, 100 platinum 1 crystal and 100 crystal 1 purple. */
export function Coins({ gold }: { gold: number }) {
  return (
    <span className="coins" role="img" aria-label={coinWords(gold)} title={`${coinWords(gold)} (${amount(gold)} gold in all)`}>
      {coinsOf(gold).map(([coin, many]) => (
        <span key={coin} className={coin}>
          <ItemIcon sprite={COIN_SPRITES[coin]} />
          {amount(many)}
        </span>
      ))}
    </span>
  );
}

/** The picture for a key the game sent, including gold, or any picture. */
export function KeyIcon({ client, itemKey = "", sprite }: { client: GameClient; itemKey?: string; sprite?: string }) {
  const frame = (sprite && client.art.tileset.items[sprite]?.frame) || itemFrame(client.art, client.kinds, itemKey);
  const position = `${-(frame % ITEM_COLUMNS) * ITEM_SIZE}px ${-Math.floor(frame / ITEM_COLUMNS) * ITEM_SIZE}px`;
  return <span className="item-icon" style={{ backgroundPosition: position }} aria-hidden />;
}

export const itemName = (client: GameClient, key: string) => (key === "gold" ? "Gold" : (client.kinds.get(key)?.name ?? key));

/** The full name of a particular item, in the colour of its rarity. */
export function ThingName({ client, thing }: { client: GameClient; thing: Thing }) {
  return <span className={`rarity-${thing.craft?.[1] ?? 0}`}>{thingName(client, thing)}</span>;
}
export const thingName = (client: GameClient, { key, tier, craft }: Thing) => titled(itemName(client, key), tier, craft);

/** What you read when you look at one of your things. */
export function seenItem(client: GameClient, item: Owned): string {
  const kind = client.kinds.get(item.key);
  const name = thingName(client, item);
  const what = item.quantity > 1 ? `${amount(item.quantity)}x ${name}` : `${/^[aeiou]/i.test(name) ? "an" : "a"} ${name}`;
  const about = kind ? facts(improved(kind, client.workshop, item.tier, item.craft)) : [];
  return `You see ${what}${about.length ? `. ${about.join(". ")}` : ""}.`;
}

/** Why you cannot use it, or null. */
export function unusable(client: GameClient, kind: ItemKind | undefined): string | null {
  if (!kind) return null;
  if ((client.sheet?.level ?? 1) < kind.level_required) return `Needs level ${kind.level_required}`;
  return kind.vocations.length && !kind.vocations.some((key) => client.line.includes(key)) ? "Not for your class" : null;
}

// ------------------------------------------------------------------- tooltip

/** An item as the tooltip needs it. */
export interface Thing {
  key: string;
  test?: boolean;
  tier?: number;
  enchants?: Enchanted[];
  craft?: Craft;
}

interface Tip extends Thing {
  box: DOMRect;
}
const ShowTip = createContext<(tip: Tip | null) => void>(() => undefined);

/** Shows what an item does while the mouse or keyboard focus is on it. */
export function TipArea({ client, children }: { client: GameClient; children: ReactNode }) {
  const [tip, setTip] = useState<Tip | null>(null);
  const kind = tip && client.kinds.get(tip.key);
  const better = kind && improved(kind, client.workshop, tip.tier ?? 0, tip.craft);
  const problem = better && unusable(client, better);
  const forge = client.workshop?.forge ?? null;
  const tier = tip?.tier ?? 0;
  const enchants = tip?.enchants ?? [];
  const effect = kind && tierEffect(kind, tier, forge);
  const [, rarity, , affixes, gems] = tip?.craft ?? PLAIN;
  const limits = kind && [kind.most_plus && `refined to +${kind.most_plus}`, kind.most_stage && `evolved to ${STAGES[kind.most_stage]}`].filter(Boolean).join(", ");
  return (
    <ShowTip.Provider value={setTip}>
      {children}
      {tip && kind && better && (
        <div
          className="tip"
          role="tooltip"
          style={{
            top: Math.min(tip.box.top, window.innerHeight - 330),
            ...(tip.box.left > 260 ? { right: window.innerWidth - tip.box.left + 8 } : { left: tip.box.right + 8 }),
          }}
        >
          <strong className={`rarity-${rarity}`}>{titled(kind.name, tier, tip.craft)}</strong>
          {rarity > 0 && <span className="item-level">Item level {itemLevel(kind, tip.craft)}</span>}
          {facts(better).map((line) => (
            <span key={line}>{line}</span>
          ))}
          {effect && <span className="bonus">{effect}</span>}
          {affixes.map(([key, value]) => {
            const affix = client.workshop?.rarities.affixes.find((a) => a.key === key);
            return (
              affix && (
                <span key={key} className="bonus">
                  {enchantEffect(affix, value)} <small>{affix.name}</small>
                </span>
              )
            );
          })}
          {gems.map((key, i) => {
            const gem = client.kinds.get(key);
            const does = gem?.gem && gemEffect(gem, kind.slot);
            return (
              <span key={i} className="bonus">
                {gem?.name ?? "Unknown gem"}
                {does && `: ${enchantEffect(does, does.value)}`}
              </span>
            );
          })}
          {kind.sockets > gems.length && <span className="muted">Free sockets: {kind.sockets - gems.length}</span>}
          {enchants.map(([key, level, left]) => {
            const enchant = client.workshop?.enchants.find((e) => e.key === key);
            const step = enchant?.levels[level - 1];
            return (
              <span key={key} className="bonus">
                {STRENGTHS[level - 1]} {enchant?.name ?? "Faded enchantment"}
                {enchant && step && `: ${enchantEffect(enchant, step.value)}`} ({timeLeft(left)})
              </span>
            );
          })}
          {forge && !!kind.tier_class && (
            <small>
              Class {kind.tier_class}, up to tier {mostTiers(kind, forge)}
              {!!kind.enchant_slots && `, ${kind.enchant_slots} enchantment${kind.enchant_slots > 1 ? "s" : ""}`}
            </small>
          )}
          {limits && <small>Can be {limits}</small>}
          {kind.description && <em>{kind.description}</em>}
          {tip.test && <span className="bad">A test item: it cannot be sold or traded, and vanishes when you drop it.</span>}
          {!!kind.value && !tip.test && <small>Merchants pay {coinWords(kind.value)}</small>}
          {problem && <span className="bad">{problem}</span>}
        </div>
      )}
    </ShowTip.Provider>
  );
}

/** Whether it has become more than what merchants pay for. It is never sold without asking. */
export const precious = ({ tier, craft }: Thing) => !!tier || (!!craft && (!!craft[0] || craft[1] > 1 || !!craft[2] || !!craft[4].length));

/** Handlers for anything that should show the tooltip of an item. */
export function useTip(thing: Thing | undefined) {
  const show = useContext(ShowTip);
  const shown = useRef(false);
  const open = (event: { currentTarget: Element }) => {
    if (!thing) return;
    shown.current = true;
    show({ key: thing.key, test: thing.test, tier: thing.tier, enchants: thing.enchants, craft: thing.craft, box: event.currentTarget.getBoundingClientRect() });
  };
  const close = () => {
    shown.current = false;
    show(null);
  };
  // A window can close under the mouse, and then nothing ever leaves.
  useEffect(() => () => void (shown.current && show(null)), [show]);
  return { onMouseEnter: open, onMouseLeave: close, onFocus: open, onBlur: close };
}

/** An icon with its tooltip, for lists. */
export function ThingIcon({ client, thing }: { client: GameClient; thing: Thing }) {
  const tip = useTip(thing);
  return (
    <span className="tip-icon" {...tip}>
      <KeyIcon client={client} itemKey={thing.key} />
      <Badge thing={thing} />
    </span>
  );
}

export const TipIcon = ({ client, itemKey }: { client: GameClient; itemKey: string }) => <ThingIcon client={client} thing={{ key: itemKey }} />;

/** Shows on the picture of an item that it is better than others. */
function Badge({ thing }: { thing: Thing }) {
  return (
    <>
      {!!thing.craft?.[1] && <span className={`frame rarity-${thing.craft[1]}`} aria-hidden />}
      {!!thing.tier && <span className="tier">{thing.tier}</span>}
      {!!thing.craft?.[0] && <span className="plus">+{thing.craft[0]}</span>}
      {!!thing.enchants?.length && <span className="glow" aria-hidden />}
    </>
  );
}

// --------------------------------------------------------------------- slots

const DRAGGED = "application/x-item";
export const draggedItem = (event: React.DragEvent) => Number(event.dataTransfer.getData(DRAGGED)) || null;
const PACK = "application/x-pack"; // besides the other one, because only the types can be seen while something is dragged
export const isPackDrag = (event: React.DragEvent) => event.dataTransfer.types.includes(PACK);
export function startItemDrag(event: React.DragEvent, item: Owned, pack: boolean): void {
  event.dataTransfer.setData(DRAGGED, String(item.id));
  if (pack) event.dataTransfer.setData(PACK, "1");
  event.dataTransfer.effectAllowed = "move";
}
export const isItemDrag = (event: React.DragEvent) => event.dataTransfer.types.includes(DRAGGED);

interface SlotProps {
  client: GameClient;
  item?: Owned;
  label: string;
  /** Shown faintly while it is empty. */
  empty?: string;
  selected?: boolean;
  onSelect?: () => void;
  /** It is about to be sold by itself. */
  selling?: boolean;
  /** Double click, and right click as well unless that does something else. */
  onUse?: () => void;
  onRightClick?: () => void;
  /** Something was dropped here. */
  onDropItem?: (id: number) => void;
}

export function ItemSlot({ client, item, label, empty, selected, selling, onSelect, onUse, onRightClick = onUse, onDropItem }: SlotProps) {
  const looked = useRef(false); // both buttons: letting go of them is not a click then
  const [over, setOver] = useState(false);
  const kind = item && client.kinds.get(item.key);
  const tip = useTip(item);
  const name = item ? `${thingName(client, item)}${item.quantity > 1 ? `, ${item.quantity}` : ""}${item.test ? ", test item" : ""}${client.isLocked(item) ? ", locked" : ""}${item.enchants.length ? ", enchanted" : ""}` : "empty";
  return (
    <button
      className={`item-slot ${unusable(client, kind && item ? improved(kind, client.workshop, item.tier, item.craft) : kind) ? "forbidden" : ""} ${over ? "over" : ""} ${item?.test ? "test" : ""} ${selling ? "selling" : ""}`}
      aria-label={`${label}: ${name}`}
      aria-pressed={selected}
      {...tip}
      draggable={!!item}
      onDragStart={(event) => {
        startItemDrag(event, item!, client.isPack(item));
        tip.onMouseLeave();
      }}
      onDragOver={(event) => {
        if (!onDropItem || !isItemDrag(event)) return;
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        setOver(false);
        const id = draggedItem(event);
        if (!id || !onDropItem) return;
        event.preventDefault();
        event.stopPropagation();
        onDropItem(id);
      }}
      onDragEnd={(event) => event.currentTarget.blur()}
      onMouseDown={(event) => {
        looked.current = event.buttons === 3;
        if (looked.current && item) client.see(seenItem(client, item));
      }}
      onClick={(event) => {
        if (event.detail) event.currentTarget.blur(); // by mouse, not by keyboard
        if (item && !looked.current) onSelect?.();
      }}
      onDoubleClick={item && onUse}
      onContextMenu={(event) => {
        event.preventDefault();
        if (item && !looked.current) onRightClick?.();
      }}
    >
      {item ? <KeyIcon client={client} itemKey={item.key} /> : empty && <span className="empty">{empty}</span>}
      {item && <Badge thing={item} />}
      {item && item.quantity > 1 && <span className="quantity">{item.quantity}</span>}
      {item && client.isLocked(item) && (
        <svg className="lock" viewBox="0 0 10 12" aria-hidden="true">
          <path d="M2.7 5.5V3.6a2.3 2.3 0 0 1 4.6 0v1.9" />
          <rect x="1" y="5.2" width="8" height="6" rx="1" />
        </svg>
      )}
    </button>
  );
}
