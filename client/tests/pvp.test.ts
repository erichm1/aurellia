import { beforeEach, describe, expect, it, vi } from "vitest";
import { canFight, loadSecure, mayAttack, PEACE, type Pvp, pvpFrom, storeSecure } from "../src/game/pvp";

const somebody = (more = {}) => ({ id: 7, level: 50, monster: false, ...more });
const world = (more: Partial<Pvp> = {}): Pvp => ({ ...PEACE, world: "HARDCORE", level: 20, secure: false, ...more });

describe("fights between players", () => {
  it("knows whom you can attack", () => {
    expect(mayAttack(world(), 50, somebody(), [])).toBe(true);
    expect(mayAttack(world({ world: "OFF" }), 50, somebody(), [])).toBe(false);
    expect(mayAttack(world(), 19, somebody(), [])).toBe(false);
    expect(mayAttack(world(), 50, somebody({ level: 19 }), [])).toBe(false);
    expect(mayAttack(world(), 50, somebody(), [1, 7])).toBe(false);
    for (const other of [{ monster: true }, { npc: true }, { echo: true }, { servant: 3 }]) expect(mayAttack(world(), 50, somebody(other), [])).toBe(false);
  });

  it("only hits back in secure mode, or those with a skull", () => {
    const secure = world({ secure: true });
    expect(canFight(secure, 50, somebody(), [])).toBe(true); // so there is a button to switch it off
    expect(mayAttack(secure, 50, somebody(), [])).toBe(false);
    expect(mayAttack({ ...secure, foes: new Set([7]) }, 50, somebody(), [])).toBe(true);
    expect(mayAttack(secure, 50, somebody({ skull: "white" }), [])).toBe(true);
  });

  it("leaves those with a black skull only their foes", () => {
    const outlaw = world({ skull: "black" });
    expect(canFight(outlaw, 50, somebody(), [])).toBe(false);
    expect(mayAttack({ ...outlaw, foes: new Set([7]) }, 50, somebody(), [])).toBe(true);
  });

  it("understands the server", () => {
    expect(pvpFrom(["OPEN", 20, "red", 30_000, 4, [7], false], 1000)).toEqual({ world: "OPEN", level: 20, skull: "red", lockedUntil: 31_000, kills: 4, foes: new Set([7]), secure: false });
    expect(pvpFrom(["OPEN", 20, "", 0, 0, [], true], 1000).lockedUntil).toBe(0);
  });
});

describe("secure mode", () => {
  beforeEach(() => {
    const stored = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (key: string) => stored.get(key) ?? null, setItem: (key: string, value: string) => void stored.set(key, value) });
  });

  it("is on until you switch it off", () => {
    expect(loadSecure()).toBe(true);
    storeSecure(false);
    expect(loadSecure()).toBe(false);
  });
});
