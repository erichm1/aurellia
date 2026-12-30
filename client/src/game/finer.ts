// The fine pictures of looks: made one after the other in a worker, and kept for a while.
import { type Art, FRAME, FRAMES, lookKey, paint } from "./art";
import { FINE_FRAMES, type Fine } from "./fine";
import type { Look } from "./worldmap";

/** A sheet with a row for each way to face. Every picture in it is `width` by `height`, and belongs at `left`, `top` of an enlarged frame. */
export interface Sheet extends Omit<Fine, "pixels"> {
  picture: HTMLCanvasElement;
}

interface Job {
  art: Art;
  look: Look;
  calls: Set<(sheet: Sheet) => void>;
}

const finished = new Map<string, Sheet>();
const MOST = 64; // about 2 MB each; the oldest are made again if needed
const jobs = new Map<string, Job>();
let worker: Worker | null = null;
let current: string | null = null;

function next(): void {
  if (current !== null) return;
  for (const [key, { art, look, calls }] of jobs) {
    if (!calls.size) {
      jobs.delete(key); // nobody needs it any more
      continue;
    }
    if (!worker) {
      worker = new Worker(new URL("./refiner.ts", import.meta.url), { type: "module" });
      worker.onmessage = ({ data }: MessageEvent<Fine>) => arrived(data);
      worker.onerror = () => arrived(null); // then this one stays as it was drawn
    }
    current = key;
    const strip = paint(art, look).getContext("2d")!.getImageData(0, 0, FRAME * FRAMES, FRAME).data;
    worker.postMessage({ strip, size: FRAME }, [strip.buffer]);
    return;
  }
}

function arrived(made: Fine | null): void {
  const key = current!;
  const calls = jobs.get(key)?.calls;
  jobs.delete(key);
  current = null;
  if (made) {
    const { pixels, ...place } = made;
    const picture = document.createElement("canvas");
    picture.width = place.width * FINE_FRAMES;
    picture.height = place.height * 4;
    picture.getContext("2d", { willReadFrequently: true })!.putImageData(new ImageData(pixels, picture.width, picture.height), 0, 0);
    const sheet = { picture, ...place };
    if (finished.size >= MOST) finished.delete(finished.keys().next().value!);
    finished.set(key, sheet);
    for (const call of calls ?? []) call(sheet);
  }
  next();
}

/** Calls back with the fine pictures of a look, at once if there are any. Returns what to call if they are not needed any more. */
export function finer(art: Art, look: Look, call: (sheet: Sheet) => void): () => void {
  const key = `${art.version}:${lookKey(look)}`;
  const known = finished.get(key);
  if (known) {
    finished.delete(key); // to the end, as the one used last
    finished.set(key, known);
    call(known);
    return () => undefined;
  }
  const job = jobs.get(key) ?? { art, look, calls: new Set() };
  job.calls.add(call);
  jobs.set(key, job);
  next();
  return () => void job.calls.delete(call);
}
