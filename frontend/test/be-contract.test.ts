import { describe, expect, it } from "vitest";
import {
  BE_CONTRACT_KEYS,
  tariffFieldShown,
  tariffTextKey,
} from "../src/settings";
import nl from "../src/locales/nl.json";
import en from "../src/locales/en.json";

const get = (o: unknown, key: string): unknown =>
  key
    .split(".")
    .reduce<unknown>(
      (a, k) => (a as Record<string, unknown> | undefined)?.[k],
      o,
    );

describe("Belgian own contract", () => {
  it("hides the use factor with a fixed price, and the Dutch-only fields in Belgium", () => {
    expect(tariffFieldShown("tariff_factor", true, false)).toBe(true);
    expect(tariffFieldShown("tariff_factor", true, true)).toBe(false);
    expect(tariffFieldShown("tariff_markup_export_in_saldo", true, false)).toBe(
      false,
    );
    expect(tariffFieldShown("tariff_fixed_month", true, false)).toBe(false);
    // The Netherlands: as before.
    expect(tariffFieldShown("tariff_factor", false, true)).toBe(true);
    expect(tariffFieldShown("tariff_fixed_month", false, false)).toBe(true);
  });

  it("names the import margin the energy price with a fixed price, and the export margin injection", () => {
    expect(tariffTextKey("tariff_markup_import", "label", true, true)).toBe(
      "settings.be.energy_price.label",
    );
    expect(tariffTextKey("tariff_markup_import", "label", true, false)).toBe(
      "settings.fields.tariff_markup_import.label",
    );
    expect(tariffTextKey("tariff_markup_export", "more", true, false)).toBe(
      "settings.be.injection_margin.more",
    );
    expect(tariffTextKey("tariff_markup_export", "label", false, false)).toBe(
      "settings.fields.tariff_markup_export.label",
    );
  });

  it("has every text it can pick in both languages", () => {
    for (const fixed of [false, true])
      for (const key of BE_CONTRACT_KEYS)
        for (const part of ["label", "help", "more"] as const) {
          const k = tariffTextKey(key, part, true, fixed);
          expect(get(nl, k), `nl ${k}`).toBeTruthy();
          expect(get(en, k), `en ${k}`).toBeTruthy();
        }
    expect(get(nl, "settings.be.contract")).toBe("Eigen contract (België)");
    expect(get(en, "settings.be.contract_sub")).toBeTruthy();
  });
});
