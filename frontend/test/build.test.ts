import { describe, expect, it } from "vitest";

import { PANEL_BUILD, panelStale } from "../src/build";
import { t } from "../src/i18n";

describe("panel build check", () => {
  it("only warns when the backend knows another bundle", () => {
    expect(panelStale(null)).toBe(false);
    expect(panelStale(undefined)).toBe(false);
    expect(PANEL_BUILD).toMatch(/^[0-9a-f]{12}$/);
    expect(panelStale(PANEL_BUILD)).toBe(false);
    expect(panelStale("000000000000")).toBe(true);
  });

  it("shows a field's own name instead of a raw key", () => {
    expect(t("nl", "settings.fields.not_a_field_xyz.label")).toBe(
      "not a field xyz",
    );
    expect(t("nl", "settings.fields.not_a_field_xyz.help")).toBe("");
  });
});
