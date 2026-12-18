/// <reference types="vite/client" />
import { describe, expect, it } from "vitest";

// SPOED 18-12: Chrome got stuck in a garbage collection on the Plan tab. Every Intl formatter is an
// ICU object outside the JavaScript heap; a new one per value per render keeps the garbage
// collector busy. All formatters come from the cache in format.ts.
const sources = import.meta.glob<string>("../src/*.ts", {
  query: "?raw",
  import: "default",
  eager: true,
});

describe("formatters come from the cache", () => {
  it("no new Intl formatter and no toLocale…() outside format.ts", () => {
    const bad: string[] = [];
    for (const [file, text] of Object.entries(sources)) {
      if (file.endsWith("/format.ts")) continue;
      text.split("\n").forEach((line, i) => {
        if (
          /new Intl\.(NumberFormat|DateTimeFormat)\(|\.toLocale(String|DateString|TimeString)\(/.test(
            line,
          )
        )
          bad.push(`${file}:${i + 1}: ${line.trim()}`);
      });
    }
    expect(Object.keys(sources).length).toBeGreaterThan(20);
    expect(bad).toEqual([]);
  });
});
