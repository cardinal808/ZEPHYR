import { describe, expect, it } from "vitest";
import { actionFill } from "../src/theme";

describe("action full", () => {
  it("have their own colour", () => {
    expect(actionFill("empty")).toBe("var(--z-empty)");
    expect(actionFill("full")).toContain("--z-charge");
    expect(actionFill("full")).not.toBe(actionFill("hold"));
  });
});
