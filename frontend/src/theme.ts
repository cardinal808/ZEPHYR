// Colour tokens in one place (UI-ontwerpbrief §8: provisional colours), light and dark.
import { css } from "lit";

export const theme = css`
  :host {
    color-scheme: light;
    --z-bg: #f4f5f2;
    --z-card: #ffffff;
    --z-border: #e1e4de;
    --z-text: #1a1e1c;
    --z-muted: #565d59;
    --z-track: #e8ebe6;
    --z-on-text: #ffffff;
    --z-charge: #1f5fc4;
    --z-deliver: #f0a04b;
    --z-hold-a: #aeb8c8;
    --z-hold-b: #eef1f6;
    --z-hold: #a7b0b8;
    --z-empty: #c9ced2;
    --z-solar-over: #b5ac5a;
    --z-export: #16917a;
    --z-import: #c62828;
    --z-solar: #f2c230;
    --z-bonus: #e6b800;
    --z-flex: #8e5fc7;
    --z-own: #c0407f;
    --z-warn-bg: #fdebd5;
    --z-warn-text: #5c3300;
    --z-info-bg: #eef3fb;
    --z-bar: #8c9792;
    --z-good-bg: #ddf2ec;
    --z-good-text: #0b5a4b;
    --z-bad-bg: #fbdcdc;
    --z-bad-text: #7a1414;
    /* House picture on Stroom: flow lines, boxes and labels (light: the ontwerpchat mock). */
    --h-sun: #f2a900;
    --h-batt: #1fb866;
    --h-grid: #e5484d;
    --h-house: #2f8cff;
    --h-ev: #8b5cf6;
    --h-exp: #e5484d;
    --h-box: #ffffff;
    --h-pill: #ffffff;
    --z-font: Inter, system-ui, -apple-system, "Segoe UI", sans-serif;
    --z-font-head: "Space Grotesk", Inter, system-ui, sans-serif;
  }
  :host([dark]) {
    color-scheme: dark;
    --z-bg: #0f1211;
    --z-card: #191d1b;
    --z-border: #2b312e;
    --z-text: #ecefec;
    --z-muted: #a4aca7;
    --z-track: #2b312e;
    --z-on-text: #0f1211;
    /* Plan colours (kleurstijl, 02-12): muted, solid; the prices stay dominant. */
    --z-charge: #668eb8;
    --z-deliver: #c18d60;
    --z-hold-a: #56607a;
    --z-hold-b: #232833;
    --z-hold: #78838c;
    --z-empty: #41494f;
    --z-export: #65a69a;
    --z-import: #ff7a7a;
    --z-solar: #c5ab59;
    --z-bonus: #ffd43b;
    --z-flex: #b18ae6;
    --z-own: #e07fae;
    --z-solar-over: #a9a16b;
    --z-warn-bg: #3a2a14;
    --z-warn-text: #f7d4a8;
    --z-info-bg: #1b2433;
    --z-bar: #858b89;
    --z-good-bg: #163b33;
    --z-good-text: #9fe3cf;
    --z-bad-bg: #3d1a1a;
    --z-bad-text: #f5b4b4;
    --h-sun: #ffcf1f;
    --h-batt: #22d3b5;
    --h-grid: #ff4d4d;
    --h-house: #2f8cff;
    --h-ev: #a86bff;
    --h-exp: #ff3b3b;
    --h-box: #202523;
    --h-pill: #191d1b;
  }
`;

/** Fill of an action swatch: solid colours, no stripes (kleurstijl, 02-12). */
export function actionFill(action: string | null | undefined): string {
  switch (action) {
    case "charge":
      return "var(--z-charge)";
    case "deliver":
      return "var(--z-deliver)";
    case "export":
      return "var(--z-export)";
    case "hold":
      return "var(--z-hold)";
    case "hold_export":
      // Hold with the solar going out: hold, with a thin export edge on top.
      return "linear-gradient(var(--z-export) 0 30%, var(--z-hold) 30% 100%)";
    case "empty":
      return "var(--z-empty)";
    case "full":
      // Full: the charge colour, toned down (nothing is flowing).
      return "color-mix(in srgb, var(--z-charge) 45%, var(--z-hold))";
    default:
      return "var(--z-muted)";
  }
}

/** The theme chosen in ZEPHYR itself, per browser: auto follows Home Assistant. */
export type ThemeChoice = "auto" | "light" | "dark";
export const THEME_KEY = "zephyr.theme";
/** Sent on window when the choice changes, so open panels and cards follow at once. */
export const THEME_EVENT = "zephyr-theme";

export function themeChoice(): ThemeChoice {
  try {
    const v = window.localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "auto";
  } catch {
    return "auto";
  }
}

export function setThemeChoice(choice: ThemeChoice): void {
  try {
    if (choice === "auto") window.localStorage.removeItem(THEME_KEY);
    else window.localStorage.setItem(THEME_KEY, choice);
  } catch {
    // No storage (private mode): the choice lasts until the page reloads.
  }
  window.dispatchEvent(new Event(THEME_EVENT));
}

/** Relative luminance (0 black – 1 white) of a CSS colour in #rgb, #rrggbb or rgb(a)(); null otherwise. */
export function luminance(color: string): number | null {
  const c = color.trim();
  let rgb: number[] | null = null;
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(c);
  if (hex) {
    const h =
      hex[1].length === 3
        ? hex[1]
            .split("")
            .map((x) => x + x)
            .join("")
        : hex[1];
    rgb = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  } else {
    const m = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)/i.exec(c);
    if (m) rgb = [m[1], m[2], m[3]].map(Number);
  }
  if (!rgb || rgb.some((v) => Number.isNaN(v))) return null;
  const lin = rgb.map((v) => {
    const x = Math.min(255, Math.max(0, v)) / 255;
    return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
}

/** Below this luminance HA's background counts as dark (also for a dark theme without `modes`). */
export const DARK_BELOW = 0.35;

/** Dark or not: ZEPHYR's own choice first, then HA's dark mode, then HA's background colour. */
export function pickDark(
  choice: ThemeChoice,
  darkMode: boolean | undefined,
  background: string,
): boolean {
  if (choice !== "auto") return choice === "dark";
  if (darkMode) return true;
  const l = luminance(background);
  return l !== null && l < DARK_BELOW;
}

/** Whether an element inside HA should draw dark. */
export function isDark(
  el: HTMLElement,
  darkMode: boolean | undefined,
): boolean {
  const bg = getComputedStyle(el).getPropertyValue(
    "--primary-background-color",
  );
  return pickDark(themeChoice(), darkMode, bg);
}
