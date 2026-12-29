import { describe, expect, it } from "vitest";
import { percentText, xpBonus } from "../src/game/bonus";

const sheet = (xp: number, boosts = {}) => ({ rates: [xp, 1, 1, 1] as [number, number, number, number], boosts });

describe("the experience bonus", () => {
  it("is nothing at the usual rate", () => {
    expect(xpBonus(sheet(1), null, 0)).toEqual({ percent: 0, parts: [["Server rate", "1×"]] });
    expect([percentText(0), percentText(1_999_900), percentText(-50)]).toEqual(["0%", "+1,999,900%", "-50%"]);
  });

  it("tells the server rate from what was bought, which is in the same number", () => {
    const bought = xpBonus(sheet(30, { XP: [50, 5400] }), null, 0);
    expect(bought).toEqual({ percent: 2900, parts: [["Server rate", "20×"], ["Store boost, 1 h 30 min", "+50%"]] }); // prettier-ignore
    expect(xpBonus(sheet(20, { XP: [50, 5400] }), null, 5400).parts).toEqual([["Server rate", "20×"]]); // over
  });

  it("counts the group only while it really shares", () => {
    const party = { shared: true, problem: "", bonus: 35 };
    expect(xpBonus(sheet(2), party, 0)).toEqual({ percent: 170, parts: [["Server rate", "2×"], ["Shared in group", "+35%"]] }); // prettier-ignore
    expect(xpBonus(sheet(2), { ...party, problem: "Too far away" }, 0).percent).toBe(100);
    expect(xpBonus(sheet(2), { ...party, shared: false }, 0).percent).toBe(100);
  });
});
