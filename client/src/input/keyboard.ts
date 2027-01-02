const KEYS: Record<string, readonly [dx: number, dy: number]> = {
  // Physical positions, so WASD stays a cluster on non-QWERTY layouts.
  KeyW: [0, -1],
  KeyA: [-1, 0],
  KeyS: [0, 1],
  KeyD: [1, 0],
  ArrowUp: [0, -1],
  ArrowLeft: [-1, 0],
  ArrowDown: [0, 1],
  ArrowRight: [1, 0],
};

// [dy + 1][dx + 1] to direction: clockwise from north, matching the server.
const DIRECTION = [
  [7, 0, 1],
  [6, null, 2],
  [5, 4, 3],
] as const;

/**
 * Browsers close the tab with Ctrl+W, and no page can prevent that. So while Ctrl is down they ask first.
 * Returns a function that stops listening.
 */
export function guardTab(): () => void {
  const stop = new AbortController();
  let held = false;
  const on = (type: string, handler: (event: any) => void) => window.addEventListener(type, handler, { signal: stop.signal, capture: true });
  on("keydown", (event: KeyboardEvent) => (held = event.ctrlKey));
  on("keyup", (event: KeyboardEvent) => (held = event.ctrlKey));
  on("blur", () => (held = false));
  on("beforeunload", (event: BeforeUnloadEvent) => held && event.preventDefault());
  return () => stop.abort();
}

export function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
  );
}

/** Tracks held movement keys. WASD and arrows can be mixed freely. */
export class MovementKeys {
  private held = new Set<string>();
  private tapped: number | null = null;

  /** `turn` is told where to face when one of them is pressed with Ctrl. */
  constructor(private readonly turn: (direction: number) => void = () => undefined) {}

  /** Returns a function that stops listening. */
  attach(): () => void {
    const stop = new AbortController();
    const on = (target: EventTarget, type: string, handler: (event: any) => void) =>
      target.addEventListener(type, handler, { signal: stop.signal });

    on(window, "keydown", (event: KeyboardEvent) => {
      if (!(event.code in KEYS) || isTyping(event.target)) return;
      if (event.altKey || event.metaKey || event.defaultPrevented || (event.ctrlKey && event.shiftKey)) return;
      event.preventDefault(); // arrows would scroll the page
      if (event.ctrlKey) {
        this.clear(); // it has to be pressed again to walk, so letting go of Ctrl first takes no step
        const [dx, dy] = KEYS[event.code];
        if (!event.repeat) this.turn(DIRECTION[dy + 1][dx + 1]!);
        return;
      }
      if (event.repeat && !this.held.has(event.code)) return; // forgotten: it has to be pressed again
      this.held.add(event.code);
      this.tapped = this.combined() ?? this.tapped;
    });
    on(window, "keyup", (event: KeyboardEvent) => this.held.delete(event.code));
    // A key released while a text box or another window has focus never
    // reaches us, so forget everything when focus moves.
    on(window, "blur", () => this.clear());
    on(document, "focusin", (event: FocusEvent) => isTyping(event.target) && this.clear());
    return () => {
      stop.abort();
      this.clear();
    };
  }

  clear(): void {
    this.held.clear();
    this.tapped = null;
  }

  /** The direction to step in now. A tap shorter than one frame still counts once. */
  take(): number | null {
    const direction = this.held.size ? this.combined() : this.tapped;
    this.tapped = null;
    return direction;
  }

  private combined(): number | null {
    let dx = 0;
    let dy = 0;
    for (const code of this.held) {
      dx += KEYS[code][0];
      dy += KEYS[code][1];
    }
    return DIRECTION[Math.sign(dy) + 1][Math.sign(dx) + 1];
  }
}
