// How large the world is drawn.

const TILE = 32;
// Never draw more than this, whatever the window size: the server sends
// nothing further away, and a bigger screen should not be an advantage.
const MAX_TILES_X = 27;
const MAX_TILES_Y = 17;
/** Pixels on the longer side. More of them only cost time: a tile has no more than 32 of its own. */
const MOST_PIXELS = 2560;
/** The same without Full HD, for computers that are too slow for it: less than half the work. */
const FEW_PIXELS = 1280;

/** Pixels to draw for each one of the page. Screens that enlarge everything, such as to 125%, have more than the page says. */
export const sharpness = (width: number, height: number, screen: number, fullHd = true): number => {
  const longer = Math.max(width, height, 1);
  return fullHd ? Math.max(1, Math.min(screen || 1, MOST_PIXELS / longer)) : Math.min(1, FEW_PIXELS / longer);
};

/** How many times larger than drawn. A whole number shows every pixel at the same size, so it is taken if it is close. */
export function enlargement(width: number, height: number): number {
  const least = Math.max(width / (MAX_TILES_X * TILE), height / (MAX_TILES_Y * TILE));
  const whole = Math.ceil(least);
  return whole <= least * 1.06 ? whole : least;
}

/** Things that stand on the map are drawn by squares of this many tiles, as far as you see. */
export const PATCH = 8;

/** Which squares of the map those are: left, top, right and bottom, for the part of the world in view, in pixels. */
export function patchesIn(left: number, top: number, right: number, bottom: number): [number, number, number, number] {
  const patch = (pixels: number) => Math.floor(pixels / TILE / PATCH);
  return [patch(left), patch(top), patch(right + TILE), patch(bottom + TILE)]; // what stands on the next tile leans into view
}
