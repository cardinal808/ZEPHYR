import { describe, expect, it } from "vitest";
import { dayUnsure, type SavingsDay } from "../src/savings";

const day = (p: Partial<SavingsDay>): SavingsDay => ({
  day: "2026-12-01",
  savings_battery: 0.5,
  incomplete: false,
  ...p,
});

describe("dayUnsure", () => {
  it("needs an hour or more estimated or missing", () => {
    expect(dayUnsure(day({ estimated: true, estimated_quarters: 2 }))).toBe(
      false,
    );
    expect(dayUnsure(day({ estimated_quarters: 3, missing_quarters: 1 }))).toBe(
      true,
    );
    expect(dayUnsure(day({ missing_quarters: 8, incomplete: true }))).toBe(
      true,
    );
  });

  it("without counts only an incomplete day gets a dot", () => {
    expect(dayUnsure(day({ estimated: true }))).toBe(false);
    expect(dayUnsure(day({ incomplete: true }))).toBe(true);
  });

  it("a day without data gets no dot", () => {
    expect(dayUnsure(day({ savings_battery: null, incomplete: true }))).toBe(
      false,
    );
  });
});
