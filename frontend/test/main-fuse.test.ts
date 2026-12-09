import { describe, expect, it } from "vitest";

import { autoMainFuse, type SettingField } from "../src/settings";

const f = (p: Partial<SettingField> = {}) =>
  ({ key: "main_fuse", ...p }) as SettingField;

describe("automatic main fuse (OPDRACHT-ui-hoofdzekering-automatisch)", () => {
  it("follows the phases as shown, not the saved auto_value", () => {
    // Saved: 1 phase (auto_value 35); the form shows 3 phases, not saved yet.
    expect(autoMainFuse(true, f({ auto_value: 35 }))).toBe(25);
    expect(autoMainFuse(false, f({ auto_value: 25 }))).toBe(35);
  });

  it("uses the backend's numbers per phases when given", () => {
    expect(
      autoMainFuse(true, f({ auto_value_by_phases: { "1": 40, "3": 20 } })),
    ).toBe(20);
  });
});
