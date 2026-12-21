import { describe, expect, it } from "vitest";
import { clock, dateFormat, localeFor } from "../src/format";

// Dutch times are always 24 hours; English may use AM/PM.
describe("times in Dutch are 24 hours", () => {
  const at = "2026-12-21T13:05:00Z";
  const tz = "Europe/Amsterdam";

  it("follows ZEPHYR's language, not Home Assistant's", () => {
    expect(localeFor("nl", "en")).toBe("nl-NL");
    expect(localeFor("nl", "nl-BE")).toBe("nl-BE");
    expect(localeFor("en", "en-US")).toBe("en-US");
    expect(localeFor("en", "nl")).toBe("en");
    expect(localeFor("nl", undefined)).toBe("nl-NL");
  });

  it("formats a Dutch time without AM/PM, also with weekday and date", () => {
    for (const options of [
      { hour: "2-digit", minute: "2-digit", timeZone: tz },
      { weekday: "short", hour: "2-digit", minute: "2-digit", timeZone: tz },
      {
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: tz,
      },
      { hour: "numeric", timeZone: tz },
    ] as Intl.DateTimeFormatOptions[]) {
      const text = dateFormat(localeFor("nl", "en"), options).format(
        new Date(at),
      );
      expect(text).toMatch(/14/);
      expect(text).not.toMatch(/AM|PM|a\.m\.|p\.m\./i);
    }
    expect(clock(at, localeFor("nl", "en-US"), tz)).toBe("14:05");
  });

  it("leaves English as Home Assistant has it", () => {
    const text = dateFormat("en-US", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: tz,
    }).format(new Date(at));
    expect(text).toMatch(/PM/);
  });
});
