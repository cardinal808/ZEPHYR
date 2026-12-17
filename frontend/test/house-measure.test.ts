import { describe, expect, it, vi } from "vitest";

import { MeasureGuard } from "../src/house";

// OPDRACHT-SPOED-paneel-chrome-cpu-geheugen-loopt-op: the house picture must never keep the
// browser busy with measuring.
describe("MeasureGuard", () => {
  it("lets positions that settle through", () => {
    const g = new MeasureGuard();
    expect(g.allow("a", 0)).toBe(true);
    expect(g.allow("b", 200)).toBe(true);
    expect(g.allow("c", 400)).toBe(true);
  });

  it("stops two positions that keep swapping", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const g = new MeasureGuard();
    expect(g.allow("a", 0)).toBe(true);
    expect(g.allow("b", 1)).toBe(true);
    expect(g.allow("a", 2)).toBe(false);
    expect(g.allow("b", 3)).toBe(false);
    expect(warn).toHaveBeenCalledTimes(1);
    // Quiet for a while: measuring again.
    expect(g.allow("c", 6000)).toBe(true);
    warn.mockRestore();
  });

  it("stops more than ten positions a second", () => {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    const g = new MeasureGuard();
    const allowed = Array.from({ length: 30 }, (_, i) =>
      g.allow(`p${i}`, i * 10),
    ).filter(Boolean);
    expect(allowed.length).toBe(10);
  });
});
