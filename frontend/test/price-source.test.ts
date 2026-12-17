import { describe, expect, it } from "vitest";

import {
  allInApplies,
  priceReplaced,
  sourceLabel,
  type SettingField,
} from "../src/settings";

describe("price source (OPDRACHT-prijsbron-all-in-dubbel)", () => {
  it("a supplier's all-in sensor cannot be picked", () => {
    const l = sourceLabel({
      entity: "sensor.tibber_prices",
      name: "Tibber",
      readable: false,
      reason: "supplier_all_in",
    });
    expect(l.pick).toBe(false);
    expect(l.key).toBe("supplier_all_in");
  });
  it("a Nord Pool sensor with VAT is marked and cannot be picked", () => {
    const l = sourceLabel({
      entity: "sensor.np",
      name: "Nord Pool",
      readable: true,
      status: "vat",
    });
    expect([l.key, l.tone, l.pick]).toEqual(["vat", "bad", false]);
  });
  it("the replaced notice comes from the price sensor's status", () => {
    const field = (status: unknown) =>
      ({
        key: "price_entity",
        kind: "entity",
        status,
      }) as unknown as SettingField;
    const view = (f: SettingField) => ({ groups: [{ fields: [f] }] });
    const rep = { from: "sensor.tibber_prices", to: "sensor.nordpool" };
    expect(priceReplaced(view(field({ state: "ok", replaced: rep })))).toEqual(
      rep,
    );
    expect(priceReplaced(view(field({ state: "ok" })))).toBeNull();
    expect(priceReplaced(null)).toBeNull();
  });
});

describe("a source ZEPHYR converts (audit A6)", () => {
  const vat = {
    entity: "sensor.nordpool_kwh_nl_eur_3_10_021",
    name: "Nord Pool",
    readable: true,
    status: "vat",
  };
  it("can be chosen with the chip of the conversion", () => {
    expect(sourceLabel({ ...vat, converts: "vat" })).toEqual({
      key: "converts_vat",
      tone: "good",
      pick: true,
    });
    expect(
      sourceLabel({ ...vat, status: "cents", converts: "cents" }).key,
    ).toBe("converts_cents");
    expect(sourceLabel(vat).pick).toBe(false); // a backend that does not convert
  });
  it("offers 'already all-in' only for a source with a margin", () => {
    expect(allInApplies({ ...vat, converts: "vat" })).toBe(false);
    expect(allInApplies(vat)).toBe(false);
    expect(allInApplies({ ...vat, status: "markup" })).toBe(true);
    expect(allInApplies({ ...vat, status: "bare" })).toBe(false);
    expect(allInApplies(undefined)).toBe(false);
  });
});
