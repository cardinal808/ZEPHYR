/** OPDRACHT-ui-paneelversie-controle: the marker of this bundle (set by vite), found on disk by the backend. */
declare const __ZEPHYR_BUILD_MARKER__: string;

export const BUILD_MARKER: string =
  typeof __ZEPHYR_BUILD_MARKER__ === "string"
    ? __ZEPHYR_BUILD_MARKER__
    : "zephyr-build:dev";

export const PANEL_BUILD = BUILD_MARKER.slice("zephyr-build:".length);

/** True when the backend knows another bundle than the one this browser runs. */
export function panelStale(diskBuild: string | null | undefined): boolean {
  return !!diskBuild && PANEL_BUILD !== "dev" && diskBuild !== PANEL_BUILD;
}
