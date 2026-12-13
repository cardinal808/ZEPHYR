import { describe, expect, it } from "vitest";
import { actionFill } from "../src/theme";

describe("action full", () => {
  it("have their own colour", () => {
    expect(actionFill("empty")).toBe("var(--z-empty)");
    expect(actionFill("full")).toContain("--z-charge");
    expect(actionFill("full")).not.toBe(actionFill("hold"));
  });
});

import en from "../src/locales/en.json";
import nl from "../src/locales/nl.json";

describe("house picture at rest", () => {
  it("has Empty and Full next to Rest", () => {
    expect([nl.house.empty, nl.house.full_l]).toEqual(["Leeg", "(vol)"]);
    expect([en.house.full, en.house.empty_l]).toEqual(["Full", "(empty)"]);
  });
});
