import { describe, expect, it } from "vitest";

import { ZephyrSettings, draftToSave } from "../src/settings";

/** OPDRACHT-ui-al-all-in-uitzetten-wordt-niet-opgeslagen: a field that only shows because it is on
 * (or changed) hid itself once set back, and the change fell out of the save. */
function element(
  fields: Record<string, unknown>[],
  draft: Record<string, unknown>,
  sources: unknown = null,
): ZephyrSettings {
  const el = Object.create(ZephyrSettings.prototype) as object;
  // Plain values on the object: no Lit element is set up in these tests.
  const own = {
    view: { groups: [{ id: "sources", fields }], supplier: "own" },
    draft,
    sources,
    sets: { sets: [{}] },
  };
  for (const [key, value] of Object.entries(own))
    Object.defineProperty(el, key, {
      value,
      writable: true,
      configurable: true,
    });
  return el as unknown as ZephyrSettings;
}

const save = (el: ZephyrSettings) =>
  draftToSave(
    (el as unknown as { draft: Record<string, unknown> }).draft,
    (k) => (el as unknown as { savable: (k: string) => boolean }).savable(k),
  );
const visible = (el: ZephyrSettings, f: unknown) =>
  (el as unknown as { visible: (f: unknown) => boolean }).visible(f);

const allIn = {
  key: "price_all_in",
  kind: "bool",
  value: true,
  default: false,
  modified: true,
  reload: true,
};
const bare = {
  candidates: [{ entity: "sensor.nordpool", readable: true, status: "bare" }],
  current: "sensor.nordpool",
};

describe("setting a field back is saved", () => {
  it("switches all-in off on a bare source, and keeps the switch in view until saved", () => {
    const el = element([allIn], { price_all_in: false }, bare);
    expect(save(el)).toEqual({ price_all_in: false });
    expect(visible(el, allIn)).toBe(true);
  });

  it("does not show all-in for a bare source when it is off", () => {
    const off = { ...allIn, value: false, modified: false };
    expect(visible(element([off], {}, bare), off)).toBe(false);
  });

  it("resets the smallest power measured for the model", () => {
    const min = {
      key: "min_power_deliver",
      kind: "number",
      value: 120,
      default: 50,
      modified: true,
      auto_source: "model",
      reload: true,
    };
    const el = element([min], { min_power_deliver: 50 });
    expect(save(el)).toEqual({ min_power_deliver: 50 });
    expect(visible(el, min)).toBe(true);
  });

  it("still drops a change of a field hidden by another field's change", () => {
    const pick = {
      key: "p1_source",
      kind: "select",
      value: "single",
      default: "single",
      reload: true,
    };
    const p1 = {
      key: "p1_entity",
      kind: "entity",
      value: "sensor.a",
      reload: true,
      show_if: { key: "p1_source", values: ["single"] },
    };
    const el = element([pick, p1], {
      p1_source: "pair",
      p1_entity: "sensor.b",
    });
    expect(save(el)).toEqual({ p1_source: "pair" });
  });
});
