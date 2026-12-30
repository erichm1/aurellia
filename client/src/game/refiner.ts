/// <reference lib="webworker" />
// Makes pictures finer, beside the game, because one takes longer than there is between two frames.
import { enlargeTiles, refine } from "./fine";

/** The twelve pictures of a figure, or a sheet of icons. */
export type Order = { strip: Uint8ClampedArray; size: number } | { sheet: Uint8ClampedArray; width: number; height: number; tile: number };

const answer = postMessage as (message: unknown, transfer: Transferable[]) => void;

onmessage = ({ data }: MessageEvent<Order>) => {
  if ("sheet" in data) {
    const made = enlargeTiles(data.sheet, data.width, data.height, data.tile);
    answer(made, [made.buffer]);
  } else {
    const made = refine(data.strip, data.size);
    answer(made, [made.pixels.buffer]);
  }
};
