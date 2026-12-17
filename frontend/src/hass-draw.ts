import type { HomeAssistant } from "./types";

/** At most this often a redraw for a change of HA's states alone (entity pickers). */
export const STATES_REDRAW_MS = 5000;

/**
 * Whether a new `hass` from Home Assistant needs the panel drawn again
 * (OPDRACHT-SPOED-paneel-chrome-cpu-geheugen-loopt-op). HA hands over a new `hass` on every
 * state change of any entity, with many sensors several times a second; ZEPHYR's own data comes
 * through its subscription. `true`: language, theme, user, config or connection changed;
 * `"states"`: only the states, and the last such redraw is `STATES_REDRAW_MS` ago; `false`: skip.
 */
export function hassNeedsDraw(
  before: HomeAssistant | undefined,
  now: HomeAssistant | undefined,
  sinceStatesDraw: number,
): boolean | "states" {
  if (!before || !now) return true;
  const same =
    before.language === now.language &&
    before.locale === now.locale &&
    before.themes === now.themes &&
    before.user === now.user &&
    before.config === now.config &&
    before.connection === now.connection;
  if (!same) return true;
  return sinceStatesDraw >= STATES_REDRAW_MS ? "states" : false;
}
