// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";
import actions from "../src/ui/ActionBar.tsx?raw";
import chat from "../src/ui/Chat.tsx?raw";
import game from "../src/ui/GameScreen.tsx?raw";
import sides from "../src/ui/Sidebar.tsx?raw";
import { DOCKS } from "../src/ui/layout";
import { isDue, placeCard, seen, STEPS } from "../src/ui/tour";

const card = { width: 336, height: 190 };
const screen = { width: 1366, height: 768 };

describe("the quick tour", () => {
  it("puts its card next to what it is about, and never over the edge", () => {
    const targets = [
      { left: 1150, top: 200, width: 210, height: 120 }, // at the right side, as most
      { left: 1150, top: 740, width: 60, height: 24 },
      { left: 4, top: 4, width: 210, height: 300 },
      { left: 300, top: 690, width: 760, height: 60 }, // the action bar
      { left: 0, top: 0, width: 1366, height: 60 },
    ];
    for (const target of targets) {
      const { left, top } = placeCard(target, card, screen);
      expect(left >= 0 && top >= 0 && left + card.width <= screen.width && top + card.height <= screen.height).toBe(true);
      const over = left < target.left + target.width && left + card.width > target.left && top < target.top + target.height && top + card.height > target.top;
      expect(over).toBe(false);
    }
    expect(placeCard(null, card, screen).left).toBe((screen.width - card.width) / 2);
    const small = placeCard({ left: 0, top: 0, width: 400, height: 300 }, card, { width: 400, height: 300 });
    expect(small.left).toBeGreaterThan(0);
  });

  it("points only at things that exist", () => {
    const source = actions + chat + game + sides;
    for (const { at, opens } of STEPS) {
      if (at && !(DOCKS as string[]).includes(at)) expect(source).toMatch(new RegExp(`(data-tour=|name=|label: |, )"${at}"`));
      if (opens) expect(DOCKS).toContain(opens);
    }
  });

  it("has a picture for every button of the menu", () => {
    const [, icons] = /MENU_ICONS = \[([^\]]*)\]/.exec(sides)!;
    const [, menu] = /const MENU:.*? = \[\n([\s\S]*?)\n\];/.exec(game)!;
    const labels = [...menu.matchAll(/", "(\w+)"\]/g), ...game.matchAll(/\{ label: "(\w+)"/g)].map(([, label]) => label);
    expect(labels.length).toBeGreaterThan(20);
    expect([...icons.matchAll(/"(\w+)"/g)].map(([, label]) => label)).toEqual(labels);
  });

  it("comes by itself once, and only for somebody new", () => {
    localStorage.clear();
    expect([isDue(1), isDue(7), isDue(8), isDue(3542)]).toEqual([true, true, false, false]);
    seen();
    expect(isDue(1)).toBe(false);
  });
});
