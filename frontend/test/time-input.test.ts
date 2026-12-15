import { describe, expect, it } from "vitest";
import {
  displayTime,
  formatTime,
  from12,
  minuteOptions,
  parseTime,
  to12,
  uses12h,
} from "../src/time-input";

describe("time picker", () => {
  it("uses 24 hours in Dutch and AM/PM in English", () => {
    expect(uses12h("nl")).toBe(false);
    expect(uses12h("en")).toBe(true);
  });

  it("parses and formats HH:MM", () => {
    expect(parseTime("07:05")).toEqual({ h: 7, m: 5 });
    expect(parseTime("24:00")).toBeNull();
    expect(parseTime("")).toBeNull();
    expect(formatTime(20, 0)).toBe("20:00");
  });

  it("converts to and from the 12-hour clock", () => {
    expect(to12(0)).toEqual({ h12: 12, pm: false });
    expect(to12(12)).toEqual({ h12: 12, pm: true });
    expect(to12(20)).toEqual({ h12: 8, pm: true });
    expect(from12(12, false)).toBe(0);
    expect(from12(12, true)).toBe(12);
    expect(from12(8, true)).toBe(20);
  });

  it("writes times the way the language does", () => {
    expect(displayTime("20:00", "nl")).toBe("20:00");
    expect(displayTime("20:00", "en")).toBe("8:00 PM");
    expect(displayTime("00:30", "en")).toBe("12:30 AM");
  });

  it("offers every 5 minutes and keeps an odd current minute", () => {
    expect(minuteOptions(0)).toHaveLength(12);
    expect(minuteOptions(7)).toContain(7);
  });
});
