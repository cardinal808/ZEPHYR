import { describe, expect, it } from "vitest";

import en from "../src/locales/en.json";
import nl from "../src/locales/nl.json";
import { wsErrorText } from "../src/ws-error";

describe("wsErrorText", () => {
  it("shows a known key in the panel's language, with its placeholders", () => {
    const err = {
      code: "invalid",
      message: "Name of appliance a1: name_taken",
      translation_key: "appliance_name_taken",
      translation_placeholders: { appliance: "a1", name: "Wasmachine" },
    };
    expect(wsErrorText(err, "nl")).toBe("De naam Wasmachine is al in gebruik.");
    expect(wsErrorText(err, "en")).toBe(
      "The name Wasmachine is already in use.",
    );
  });

  it("keeps the message without a key, or with a key the panel does not know", () => {
    expect(wsErrorText({ message: "ZEPHYR is not loaded" }, "nl")).toBe(
      "ZEPHYR is not loaded",
    );
    expect(
      wsErrorText({ message: "x", translation_key: "something_new" }, "nl"),
    ).toBe("x");
    expect(wsErrorText("boom", "en")).toBe("boom");
  });

  it("has every text in both languages, for the keys the backend sends", () => {
    const keys = [
      "set_min_above_general",
      "set_max_range",
      "set_one_in_use",
      "appliance_name_empty",
      "appliance_name_long",
      "appliance_name_taken",
      "offgrid_shadow",
      "offgrid_not_supported",
      "offgrid_flash_limit",
      "offgrid_not_sent",
      // OPDRACHT-ui-grens-set-verhogen
      "charge_max_shadow",
      "charge_max_not_supported",
      "charge_max_too_high",
      "charge_max_flash_limit",
      "charge_max_not_sent",
    ];
    expect(Object.keys(nl.ws_errors).sort()).toEqual([...keys].sort());
    expect(Object.keys(en.ws_errors).sort()).toEqual([...keys].sort());
  });
});
