import { describe, expect, it } from "vitest";
import { fileName, isIos } from "../src/download";

describe("download", () => {
  it("knows iOS, also an iPad that reports a Mac", () => {
    expect(
      isIos(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) Home Assistant/2026.12",
        "iPhone",
        5,
      ),
    ).toBe(true);
    expect(
      isIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "MacIntel", 5),
    ).toBe(true);
    expect(
      isIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", "MacIntel", 0),
    ).toBe(false);
    expect(
      isIos(
        "Mozilla/5.0 (Linux; Android 15; Pixel 9) Home Assistant/2026.12",
        "Linux armv8l",
        5,
      ),
    ).toBe(false);
  });
  it("takes the server's file name", () => {
    expect(
      fileName(
        'attachment; filename="zephyr-diagnostics-2026-12-30.zip"',
        "x.zip",
      ),
    ).toBe("zephyr-diagnostics-2026-12-30.zip");
    expect(fileName(null, "zephyr-diagnostics.zip")).toBe(
      "zephyr-diagnostics.zip",
    );
  });
});
