import { beforeEach, describe, expect, it, vi } from "vitest";

describe("options", () => {
  let stored: Record<string, string>;
  beforeEach(() => {
    stored = {};
    vi.resetModules();
    vi.stubGlobal("localStorage", { getItem: (key: string) => stored[key] ?? null, setItem: (key: string, value: string) => (stored[key] = value) });
  });

  it("starts with Full HD, tells whoever listens and remembers", async () => {
    const options = await import("../src/game/options");
    expect(options.getOptions().fullHd).toBe(true);
    const told = vi.fn();
    const stop = options.onOptions(told);
    options.setOptions({ fullHd: false });
    stop();
    options.setOptions({ fullHd: false });
    expect(told).toHaveBeenCalledTimes(1);
    vi.resetModules();
    expect((await import("../src/game/options")).getOptions().fullHd).toBe(false);
  });

  it("does without what it cannot read", async () => {
    stored.options = "null";
    expect((await import("../src/game/options")).getOptions().fullHd).toBe(true);
  });
});
