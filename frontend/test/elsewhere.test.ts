import { describe, expect, it } from "vitest";
import {
  blockerIntegration,
  elsewhereBlocker,
  elsewhereSets,
  elsewhereState,
  elsewhereStatus,
  listFormat,
  type ElsewhereItem,
} from "../src/elsewhere";

const item = (over: Partial<ElsewhereItem> = {}): ElsewhereItem => ({
  integration: "zenmaster",
  title: "ZenMaster",
  sets: [1, 2],
  read_only: false,
  acked: false,
  ...over,
});

describe("another integration with ZEPHYR's sets", () => {
  it("blocks live until confirmed", () => {
    expect(elsewhereState(item())).toBe("blocks");
    expect(elsewhereStatus(item(), "nl")).toBe("blokkeert live");
  });

  it("is confirmed read-only by the user", () => {
    const i = item({ read_only: true, acked: true });
    expect(elsewhereState(i)).toBe("acked");
    expect(elsewhereStatus(i, "nl")).toBe("leest alleen (bevestigd)");
  });

  it("is found read-only by itself (Operation off)", () => {
    const i = item({
      integration: "zendure_ha",
      title: "Zendure",
      sets: [1],
      read_only: true,
    });
    expect(elsewhereState(i)).toBe("auto");
    expect(elsewhereStatus(i, "en")).toBe("only reads (Operation is off)");
  });

  it("names the integration and its sets", () => {
    expect(elsewhereSets(item(), "nl")).toBe("set 1, 2");
    expect(elsewhereBlocker(item(), "nl", "nl")).toBe(
      "Set 1 en 2 staan ook in ZenMaster.",
    );
    expect(elsewhereBlocker(item({ sets: [2] }), "en", "en")).toBe(
      "Set 2 is also in ZenMaster.",
    );
    expect(elsewhereBlocker(item({ title: null }), "nl", "nl")).toBe(
      "Set 1 en 2 staan ook in zenmaster.",
    );
  });

  it("reads the integration from a live blocker", () => {
    expect(blockerIntegration("set 2 is also in zenmaster")).toBe("zenmaster");
    expect(blockerIntegration("set 2 is offline")).toBeNull();
  });
});

describe("list format fallback", () => {
  it("joins with commas when the browser refuses the locale", () => {
    expect(listFormat("en", ["1", "2"])).toBe("1 and 2");
    expect(listFormat("not a locale!!", ["1", "2"])).toBe("1, 2");
    expect(listFormat("", ["1"])).toBe("1");
  });
});
