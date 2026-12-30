// What you choose for this computer, for all your characters.

export interface Options {
  /** Draws every pixel of the screen. Without it the picture is softer, and slow computers have less to do. */
  fullHd: boolean;
}

const DEFAULTS: Options = { fullHd: true };
const PLACE = "options";

function load(): Options {
  try {
    const { fullHd } = JSON.parse(localStorage.getItem(PLACE) ?? "{}");
    return { fullHd: typeof fullHd === "boolean" ? fullHd : DEFAULTS.fullHd };
  } catch {
    return DEFAULTS;
  }
}

let options = load();
const listeners = new Set<() => void>();

export const getOptions = (): Options => options;

export function setOptions(change: Partial<Options>): void {
  options = { ...options, ...change };
  try {
    localStorage.setItem(PLACE, JSON.stringify(options));
  } catch {
    // Then it is forgotten next time.
  }
  for (const listener of listeners) listener();
}

export function onOptions(listener: () => void): () => void {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
