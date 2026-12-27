import { describe, expect, it } from "vitest";
import { solarRestToday } from "../src/cards";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("overview card", () => {
  it("adds the solar the plan still expects today, from now", () => {
    const q = (h: number, m: number, kw: number) => ({
      start: new Date(Date.UTC(2026, 11, 27, h, m)).toISOString(),
      solar: kw,
    });
    const quarters = [q(10, 0, 2), q(10, 15, 2), q(11, 0, 4), q(23, 30, 1)];
    // 10:20 UTC in Amsterdam: the quarter 10:15 still counts, 10:00 is over; 23:30 UTC is tomorrow.
    const now = new Date(Date.UTC(2026, 11, 27, 10, 20));
    expect(solarRestToday(quarters, now, "Europe/Amsterdam")).toBeCloseTo(1.5);
    expect(solarRestToday([], now, "Europe/Amsterdam")).toBeNull();
  });

  it("has a label for every plan action in both languages", () => {
    for (const a of ["charge", "hold", "deliver", "export", "hold_export"]) {
      expect(
        (nl.card as unknown as Record<string, string>)[`ov_act_${a}`],
      ).toBeTruthy();
      expect(
        (en.card as unknown as Record<string, string>)[`ov_act_${a}`],
      ).toBeTruthy();
    }
  });
});
