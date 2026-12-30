import { describe, expect, it } from "vitest";
import { STEADY_HOLD_MS, Steady } from "../src/steady";

describe("room for a swinging value", () => {
  it("grows at once and keeps the room while the value swings", () => {
    const s = new Steady();
    expect(s.widest("w", "980 W", 0)).toBe("000 W");
    expect(s.widest("w", "1.012 W", 5_000)).toBe("0.000 W");
    expect(s.widest("w", "975 W", 10_000)).toBe("0.000 W");
    // Wide again: the delay starts over.
    s.widest("w", "1.100 W", 100_000);
    expect(s.widest("w", "975 W", 100_000 + STEADY_HOLD_MS - 1)).toBe(
      "0.000 W",
    );
    expect(s.widest("w", "12.000 W", 300_000)).toBe("00.000 W");
  });

  it("goes back after the delay, to the widest text still recent", () => {
    const s = new Steady();
    s.widest("w", "10.500 W", 0);
    s.widest("w", "1.012 W", 60_000);
    s.widest("w", "90 W", 61_000);
    expect(s.widest("w", "90 W", STEADY_HOLD_MS)).toBe("0.000 W");
    expect(s.widest("w", "90 W", 60_000 + STEADY_HOLD_MS)).toBe("00 W");
  });

  it("keeps the slots apart", () => {
    const s = new Steady();
    s.widest("a", "1.012 W", 0);
    expect(s.widest("b", "90 W", 0)).toBe("00 W");
  });
});
