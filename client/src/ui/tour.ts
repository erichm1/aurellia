// The quick tour: what it says, where its card goes, and whether somebody has seen it. TourCard.tsx shows it.

import type { DockName } from "./layout";

export interface TourStep {
  title: string;
  text: string;
  /** What it points at: the `data-tour` of something on the screen. */
  at?: string;
  /** A panel that has to be open for that. */
  opens?: DockName;
  /** Something that is always there, but may be folded. */
  unfolds?: "health" | "map" | "menu" | "chat";
  /** Only where the server allows bots. */
  bots?: boolean;
}

export const STEPS: TourStep[] = [
  { title: "Welcome to Aurellia", text: "This tour shows you the most important things in about a minute. You can go on playing meanwhile." },
  { title: "Walk", text: "Use WASD or the arrow keys, or click where you want to go. Hold Ctrl with them to turn on the spot. Hold the mouse button and you follow the pointer. Press both mouse buttons at once on somebody or something to look at it." },
  { title: "Health and mana", at: "health", unfolds: "health", text: "Red is your health, blue is your mana for spells, and the last bar is what you need for the next level. Below, you see whether monsters may attack you here." },
  { title: "Fight", at: "battle", opens: "battle", text: "Everything around you is listed here. Click a monster to attack it, or press Space for the next one. In the world, hold Ctrl or Shift and click it." },
  { title: "Spells and potions", at: "actions", text: "Press the key shown on a button, or click it. New spells come by themselves when you gain levels. Click a button with the right mouse button to change it." },
  { title: "Your equipment", at: "inventory", opens: "inventory", text: "What monsters leave goes into your backpack by itself, and better equipment is put on at once. Double-click something to use or wear it, and drag it to move it. Right-click a potion or rune, then left-click whom to use it on." },
  { title: "People and quests", at: "Quests", unfolds: "menu", text: "Go to somebody with a ! above them and press E to talk: they have a quest for you. A ? means that you have something to do there. Merchants buy what you do not need." },
  { title: "Find your way", at: "map", unfolds: "map", text: "Click the small map and you walk there. The mouse wheel zooms, and M opens the large map with every place." },
  { title: "Grow stronger", at: "Tree", unfolds: "menu", text: "Every level gives you a point for the tree. It can also fill itself. Your attributes are under Character." },
  { title: "Let the game hunt", at: "Bots", unfolds: "menu", bots: true, text: "The cavebot finds a cave for your level, fights, picks up loot and sells it, as long as the game is open." },
  { title: "Or hunt with help", at: "Helper", unfolds: "menu", bots: true, text: "With the helper you walk yourself, and it heals you, chooses whom you attack and casts your spells, as you set it." },
  { title: "Talk to others", at: "chat", unfolds: "chat", text: "Press Enter to write. Click a name to message, invite, ignore or report that player." },
  { title: "Have fun!", at: "Tour", unfolds: "menu", text: "That was all. Whenever you want to see this again, press Tour in the menu." },
];

export interface Area {
  left: number;
  top: number;
  width: number;
  height: number;
}

const GAP = 14;

/** Where the card goes: next to what it is about without covering it, and always all of it on the screen. */
export function placeCard(target: Area | null, card: { width: number; height: number }, screen: { width: number; height: number }): { left: number; top: number } {
  const inside = (at: number, size: number, all: number) => Math.max(GAP, Math.min(at, all - size - GAP));
  const middle = { left: inside((screen.width - card.width) / 2, card.width, screen.width), top: inside(screen.height * 0.16, card.height, screen.height) };
  if (!target) return middle;
  const top = inside(target.top + target.height / 2 - card.height / 2, card.height, screen.height);
  const left = inside(target.left + target.width / 2 - card.width / 2, card.width, screen.width);
  if (target.left - card.width - GAP >= GAP) return { left: target.left - card.width - GAP, top };
  if (target.left + target.width + card.width + 2 * GAP <= screen.width) return { left: target.left + target.width + GAP, top };
  if (target.top - card.height - GAP >= GAP) return { left, top: target.top - card.height - GAP };
  if (target.top + target.height + card.height + 2 * GAP <= screen.height) return { left, top: target.top + target.height + GAP };
  return middle;
}

const PLACE = "tour";
const NEWCOMER = 8; // from this level on, somebody knows the game from elsewhere

/** Whether it begins by itself: once in each browser, for somebody new. */
export function isDue(level: number): boolean {
  try {
    return level < NEWCOMER && localStorage.getItem(PLACE) !== "seen";
  } catch {
    return false; // it could not be remembered either, and would come every time
  }
}

export function seen(): void {
  try {
    localStorage.setItem(PLACE, "seen");
  } catch {
    // Then it comes again.
  }
}
