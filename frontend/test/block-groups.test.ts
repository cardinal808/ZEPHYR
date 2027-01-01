import { describe, expect, it } from "vitest";
import { blockGroups, daysLater } from "../src/plan";

const TZ = "Europe/Amsterdam";
const NOW = Date.parse("2027-01-10T14:00:00+01:00");
const b = (start: string, end: string) => ({ start, end });

describe("blockGroups (#936)", () => {
  it("groups blocks by the day they start on", () => {
    const blocks = [
      b("2027-01-10T15:00:00+01:00", "2027-01-10T17:00:00+01:00"),
      b("2027-01-10T23:45:00+01:00", "2027-01-11T06:15:00+01:00"),
      b("2027-01-11T06:15:00+01:00", "2027-01-11T08:00:00+01:00"),
      b("2027-01-12T01:00:00+01:00", "2027-01-12T05:00:00+01:00"),
    ];
    const groups = blockGroups(blocks, NOW, TZ);
    expect(groups.map((g) => [g.offset, g.blocks.length])).toEqual([
      [0, 2],
      [1, 1],
      [2, 1],
    ]);
  });

  it("returns nothing for no blocks", () => {
    expect(blockGroups([], NOW, TZ)).toEqual([]);
  });
});

describe("daysLater (#936)", () => {
  it("is 0 within one day and for a block ending exactly at midnight", () => {
    expect(
      daysLater("2027-01-10T15:00:00+01:00", "2027-01-10T17:00:00+01:00", TZ),
    ).toBe(0);
    expect(
      daysLater("2027-01-10T22:00:00+01:00", "2027-01-11T00:00:00+01:00", TZ),
    ).toBe(0);
  });

  it("counts the days a block runs past midnight", () => {
    expect(
      daysLater("2027-01-10T23:45:00+01:00", "2027-01-11T06:15:00+01:00", TZ),
    ).toBe(1);
    expect(
      daysLater("2027-01-10T23:00:00+01:00", "2027-01-12T01:00:00+01:00", TZ),
    ).toBe(2);
  });

  it("uses the local day, not UTC", () => {
    // 00:30 local is still the previous day in UTC.
    expect(
      daysLater("2027-01-10T23:30:00+01:00", "2027-01-11T00:45:00+01:00", TZ),
    ).toBe(1);
  });
});
