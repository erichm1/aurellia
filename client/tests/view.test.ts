import { describe, expect, it } from "vitest";
import { enlargement, patchesIn, sharpness } from "../src/game/view";

describe("how large the world is drawn", () => {
  it("uses every pixel of a Full HD screen, also when the page is enlarged", () => {
    expect(sharpness(1920, 1080, 1)).toBe(1);
    expect(1536 * sharpness(1536, 864, 1.25)).toBe(1920);
    expect(1280 * sharpness(1280, 720, 1.5)).toBe(1920);
  });

  it("draws less than half as much without Full HD", () => {
    expect(1920 * sharpness(1920, 1080, 1.5, false)).toBe(1280);
    expect(sharpness(1000, 700, 1.5, false)).toBe(1);
  });

  it("draws no more than is worth it, and never less than the page has", () => {
    expect(1920 * sharpness(1920, 1080, 2)).toBe(2560);
    expect(sharpness(3840, 2160, 1)).toBe(1);
    expect(sharpness(0, 0, 0)).toBe(1);
  });

  it("never shows more than the server sends, and likes whole numbers", () => {
    expect(enlargement(1705, 903)).toBe(2);
    expect(enlargement(1920, 1080)).toBeCloseTo(1920 / (27 * 32));
    for (const [width, height] of [[1920, 1080], [1705, 903], [800, 1000], [2560, 1300], [640, 360]] as const) {
      const zoom = enlargement(width, height);
      expect(width / zoom / 32).toBeLessThanOrEqual(27.0001);
      expect(height / zoom / 32).toBeLessThanOrEqual(17.0001);
    }
  });

  it("finds the squares in view, and those that lean into it", () => {
    expect(patchesIn(0, 0, 255 - 32, 223)).toEqual([0, 0, 0, 0]);
    expect(patchesIn(0, 0, 230, 230)).toEqual([0, 0, 1, 1]);
    expect(patchesIn(-10, 256, 600, 700)).toEqual([-1, 1, 2, 2]);
  });
});
