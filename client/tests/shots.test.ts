import { describe, expect, it } from "vitest";
import { bursts, flightMs, shotKey } from "../src/game/shots";

describe("what flies", () => {
  it("has a picture for each element, and arrows, bolts and bones of their own", () => {
    expect(shotKey("FIRE")).toBe("FIRE");
    expect(shotKey("FIRE", "ARROW")).toBe("ARROW:FIRE");
    expect(shotKey("PHYSICAL", "BONE")).toBe("BONE:PHYSICAL");
    expect(shotKey("SOMETHING NEW", "something else")).toBe("PHYSICAL");
  });

  it("is seen from close by, and is there soon from far away", () => {
    expect(flightMs(0, 0)).toBe(150);
    expect(flightMs(4, 0)).toBe(300);
    expect(flightMs(-9, 0)).toBe(450);
  });

  it("bursts only if it is magic", () => {
    expect(["FIRE", "ICE", "HOLY"].every(bursts)).toBe(true);
    expect(["PHYSICAL", "ARROW:FIRE", "BOLT:PHYSICAL", "BONE:PHYSICAL"].some(bursts)).toBe(false);
  });
});
