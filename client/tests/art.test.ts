import { describe, expect, it } from "vitest";
import { lookKey, outline, recolor } from "../src/game/art";

const pixel = (r: number, g: number, b: number, a = 255) => new Uint8ClampedArray([r, g, b, a]);

describe("painting a look", () => {
  it("colours each part of an outfit by its mask", () => {
    const colors = ["#ff0000", "#00ff00", "#0000ff", "#ffffff"];
    const parts = [pixel(255, 255, 0), pixel(255, 0, 0), pixel(0, 255, 0), pixel(0, 0, 255)];
    const strongest = parts.map((mask) => {
      const pixels = pixel(140, 140, 140);
      recolor(pixels, { sprite: "x", colors }, mask);
      return [...pixels.slice(0, 3)].map((v) => v > 128);
    });
    expect(strongest).toEqual([[true, false, false], [false, true, false], [false, false, true], [true, true, true]]);
  });

  it("leaves skin and empty pixels alone", () => {
    const skin = pixel(200, 150, 120);
    recolor(skin, { sprite: "x", colors: Array(4).fill("#0000ff") }, pixel(0, 0, 0, 0));
    expect([...skin]).toEqual([200, 150, 120, 255]);
    const empty = pixel(0, 0, 0, 0);
    recolor(empty, { sprite: "x", tint: "#ffffff" });
    expect([...empty]).toEqual([0, 0, 0, 0]);
  });

  it("tints only as strongly as asked", () => {
    const weak = pixel(100, 100, 100);
    const strong = pixel(100, 100, 100);
    recolor(weak, { sprite: "x", tint: "#ff0000", strength: 10 });
    recolor(strong, { sprite: "x", tint: "#ff0000", strength: 100 });
    expect(strong[1]).toBeLessThan(weak[1]);
    expect(weak[1]).toBeGreaterThan(80);
  });

  it("keeps the glow inside its own frame", () => {
    const pixels = new Uint8ClampedArray(128 * 4);
    pixels.set([9, 9, 9, 255], 63 * 4); // the last pixel of the first frame
    outline(pixels, 128, 1, "#ff0000");
    expect([pixels[62 * 4 + 3], pixels[61 * 4 + 3], pixels[60 * 4 + 3], pixels[64 * 4 + 3]]).toEqual([210, 90, 0, 0]);
  });

  it("does not paint again for another size", () => {
    expect(lookKey({ sprite: "x", scale: 200 })).toBe(lookKey({ sprite: "x" }));
    expect(lookKey({ sprite: "x", tint: "#ffffff" })).not.toBe(lookKey({ sprite: "x" }));
  });
});
