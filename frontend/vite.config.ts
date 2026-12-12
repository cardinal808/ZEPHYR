import { defineConfig } from "vite";

// @ts-expect-error: a plain node script without types
import { buildStamp } from "./scripts/build-stamp.mjs";

// One ES module for Home Assistant's panel_custom; HACS only ships custom_components/.
export default defineConfig({
  // OPDRACHT-ui-paneelversie-controle: the marker of this bundle, found on disk by the backend.
  define: {
    __ZEPHYR_BUILD_MARKER__: JSON.stringify(
      `zephyr-build:${buildStamp() as string}`,
    ),
  },
  build: {
    outDir: "../custom_components/zephyr/frontend",
    emptyOutDir: false,
    target: "es2022",
    minify: true,
    sourcemap: false,
    lib: {
      entry: "src/zephyr-panel.ts",
      formats: ["es"],
      fileName: () => "zephyr-panel.js",
    },
  },
});
