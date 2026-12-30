// The same rules as server/game/movement.py and tilemap.py, used to predict
// our own steps. The server still decides.

export const DIRECTIONS = [
  [0, -1],
  [1, -1],
  [1, 0],
  [1, 1],
  [0, 1],
  [-1, 1],
  [-1, 0],
  [-1, -1],
] as const;
const DIAGONAL_FACTOR = 1.4142;

export const stepDuration = (direction: number, stepMs: number) =>
  direction % 2 ? Math.round(stepMs * DIAGONAL_FACTOR) : stepMs;

export class CollisionMap {
  constructor(
    readonly width: number,
    readonly height: number,
    private readonly blocked: boolean[],
    /** Where on the plane its top left corner is. */
    readonly left = 0,
    readonly top = 0,
  ) {}

  inside(x: number, y: number): boolean {
    return x >= this.left && x < this.left + this.width && y >= this.top && y < this.top + this.height;
  }

  walkable(x: number, y: number): boolean {
    return this.inside(x, y) && !this.blocked[(y - this.top) * this.width + x - this.left];
  }

  /** Where a step leads, or null if something is in the way. Staff can walk through walls: `free`. */
  step(x: number, y: number, direction: number, free = false): [number, number] | null {
    const [dx, dy] = DIRECTIONS[direction];
    if (free) return this.inside(x + dx, y + dy) ? [x + dx, y + dy] : null;
    if (!this.walkable(x + dx, y + dy)) return null;
    if (dx && dy && !(this.walkable(x + dx, y) && this.walkable(x, y + dy))) return null;
    return [x + dx, y + dy];
  }
}

/** While a map is loading there is nowhere to go. */
export const NOWHERE = new CollisionMap(0, 0, []);

export interface Move {
  seq: number;
  direction: number;
}

/** Applies our own moves at once, then checks them against the server's answers. */
export class Predictor {
  /** Nothing stops you but the edge of the map. */
  free = false;
  private seq = 0;
  private pending: Move[] = [];

  constructor(
    public map: CollisionMap,
    public x: number,
    public y: number,
    /** Monsters in the way, as far as we know. */
    private readonly occupied: (x: number, y: number) => boolean = () => false,
  ) {}

  /** Tries to step. A blocked diagonal slides along whichever side is open. */
  move(wanted: number): Move | null {
    const options = wanted % 2 ? [wanted, (wanted + 7) % 8, (wanted + 1) % 8] : [wanted];
    for (const direction of options) {
      const target = this.map.step(this.x, this.y, direction, this.free);
      if (!target || (!this.free && this.occupied(...target))) continue;
      [this.x, this.y] = target;
      const move = { seq: ++this.seq, direction };
      this.pending.push(move);
      return move;
    }
    return null;
  }

  /** Returns true if the server disagreed and the position was corrected. */
  acknowledge(seq: number, x: number, y: number): boolean {
    this.pending = this.pending.filter((move) => move.seq > seq);
    // Moves still on their way will be applied from where the server has us.
    for (const move of this.pending) [x, y] = this.map.step(x, y, move.direction, this.free) ?? [x, y];
    if (x === this.x && y === this.y) return false;
    this.x = x;
    this.y = y;
    return true;
  }
}

interface Step {
  x: number;
  y: number;
  direction: number;
  ms: number;
}

/** Turns tile-by-tile steps into smooth motion. `x` and `y` are fractional tiles. */
export class Glide {
  private from: { x: number; y: number };
  private steps: Step[] = [];
  private elapsed = 0;
  /** How many steps it has finished: which leg is next. */
  private walked = 0;

  constructor(
    public x: number,
    public y: number,
    public direction: number,
    /** Trail this many ms behind, so that a next step which arrives a little late still joins on without a stop. */
    private readonly slack = 0,
  ) {
    this.from = { x, y };
  }

  get moving(): boolean {
    return this.steps.length > 0;
  }

  /** 0 to 1 through the current step. */
  get progress(): number {
    return this.moving ? Math.max(0, this.elapsed) / this.steps[0].ms : 0;
  }

  /** Where the feet are: together at 0, the left one in front up to 1, and the right one down to -1. Each step moves one of them there and back. */
  get stride(): number {
    return this.moving ? Math.sin(this.progress * Math.PI) * (this.walked % 2 ? -1 : 1) : 0;
  }

  push(step: Step): void {
    if (!this.moving) this.elapsed = -this.slack;
    this.steps.push(step);
    if (this.steps.length > 5) this.snap(step.x, step.y, step.direction); // e.g. the tab was in the background
  }

  snap(x: number, y: number, direction = this.direction): void {
    this.steps = [];
    this.elapsed = 0;
    this.from = { x, y };
    this.x = x;
    this.y = y;
    this.direction = direction;
  }

  /** Advances by `dt` ms and returns the time left over once every step is done. */
  advance(dt: number): number {
    // Catch up gently when steps bunch up after a network hiccup. What is left before the last step is how late we are.
    const late = this.steps.slice(0, -1).reduce((ms, step) => ms + step.ms, -this.elapsed);
    if (this.steps.length > 1 && late > this.slack * 1.5) dt *= 1 + 0.25 * (this.steps.length - 1);
    while (this.steps.length) {
      const step = this.steps[0];
      this.direction = step.direction;
      this.elapsed += dt;
      if (this.elapsed < step.ms) {
        const t = Math.max(0, this.elapsed) / step.ms;
        this.x = this.from.x + (step.x - this.from.x) * t;
        this.y = this.from.y + (step.y - this.from.y) * t;
        return 0;
      }
      dt = this.elapsed - step.ms;
      this.elapsed = 0;
      this.steps.shift();
      this.walked++;
      this.x = step.x;
      this.y = step.y;
      this.from = { x: step.x, y: step.y };
    }
    return dt;
  }
}

/** Where a pet is on its way behind its owner. */
export interface Follower {
  x: number;
  y: number;
  direction: number;
  /** Tiles it has come so far, for its steps. */
  walked: number;
  moving: boolean;
}

/** Further away than this it is taken along at once, for example through a portal. */
const LOST = 4;

/** It never falls more than a tile behind, as if on a leash, and stands still while its owner is close. */
export function follow(old: Follower | null, owner: { x: number; y: number; direction: number }): Follower {
  const [dx, dy] = old ? [owner.x - old.x, owner.y - old.y] : [Number.POSITIVE_INFINITY, 0];
  const distance = Math.hypot(dx, dy);
  if (!old || distance > LOST) {
    const [ahead, down] = DIRECTIONS[owner.direction];
    return { x: owner.x - ahead, y: owner.y - down, direction: owner.direction, walked: 0, moving: false };
  }
  const step = distance - 1;
  if (step <= 0.001) return old.moving ? { ...old, moving: false } : old;
  const direction = Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 2 : 6) : dy > 0 ? 4 : 0;
  return { x: old.x + (dx / distance) * step, y: old.y + (dy / distance) * step, direction, walked: old.walked + step, moving: true };
}
