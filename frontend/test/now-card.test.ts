import { describe, expect, it } from "vitest";
import { nowCardRows } from "../src/cards";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

describe("now card", () => {
  const paths = { solar_house: 855, grid_house: 398, battery_grid: 0.4 };

  it("shows the panel's seven rows by default", () => {
    const g = nowCardRows(paths, false);
    expect(g.map((x) => x.length)).toEqual([3, 2, 2]);
  });

  it("keeps only the rows where something flows, and drops empty groups", () => {
    const g = nowCardRows(paths, true);
    expect(g.map((x) => x.map((r) => r.key))).toEqual([
      ["solar_house"],
      ["grid_house"],
    ]);
  });

  it("has the editor labels in both languages", () => {
    for (const k of ["hide_zero", "note", "tap"]) {
      expect((nl.card.opt as Record<string, string>)[k]).toBeTruthy();
      expect((en.card.opt as Record<string, string>)[k]).toBeTruthy();
    }
  });
});
