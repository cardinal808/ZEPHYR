import { describe, expect, it } from "vitest";

import {
  bonusNoExportWindow,
  bonusUse,
  minutesRange,
  type SettingsView,
  supplierLabel,
} from "../src/settings";

const view = (battery: boolean) =>
  ({
    groups: [
      {
        key: "tariffs",
        fields: [
          {
            key: "tariff_supplier",
            choices: [{ value: "budget_thuis", label: "Budget Thuis" }],
          },
          {
            key: "tariff_contract_start",
            bonus: {
              kwh_year: 5000,
              battery,
              hours: Array.from({ length: 12 }, () => [480, 1020]),
            },
          },
        ],
      },
    ],
  }) as unknown as SettingsView;

describe("solar bonus without battery export", () => {
  it("formats minutes", () => {
    expect(minutesRange(300, 1320)).toBe("05:00–22:00");
  });

  it("gives the window only when the bonus is not for the battery", () => {
    expect(bonusNoExportWindow(view(false), 11)).toBe("08:00–17:00");
    expect(bonusNoExportWindow(view(true), 11)).toBeNull();
    expect(bonusNoExportWindow(null, 11)).toBeNull();
  });

  it("names the supplier", () => {
    expect(supplierLabel(view(false), "budget_thuis")).toBe("Budget Thuis");
    expect(supplierLabel(view(false), "other")).toBe("other");
    expect(supplierLabel(view(false), null)).toBe("");
  });
});

describe("bonus use", () => {
  it("counts kWh or euros, and stops at the cap", () => {
    expect(bonusUse({ kwh_year: 5000, used_kwh: 1240 })).toEqual({
      unit: "kwh",
      used: 1240,
      cap: 5000,
      full: false,
    });
    expect(bonusUse({ kwh_year: null, eur_year: 75, used_eur: 80 })?.full).toBe(
      true,
    );
    expect(
      bonusUse({ kwh_year: 5000, household_battery_excluded: true }),
    ).toBeNull();
    expect(bonusUse(null)).toBeNull();
  });

  it("drops the no-export window once the cap is reached", () => {
    const full = {
      groups: [
        {
          fields: [
            {
              key: "tariff_contract_start",
              bonus: {
                kwh_year: 5000,
                used_kwh: 5000,
                battery: false,
                hours: [[480, 1020]],
              },
            },
          ],
        },
      ],
    } as unknown as SettingsView;
    expect(bonusNoExportWindow(full, 0)).toBeNull();
  });
});
