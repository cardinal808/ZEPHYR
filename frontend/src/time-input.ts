// A time picker that follows ZEPHYR's language, not the browser's: 24 hours in Dutch, AM/PM in
// English. The native <input type="time"> follows the browser or OS locale, so a Dutch panel in an
// English browser showed AM/PM. The value stays "HH:MM" (24 hours) either way.
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property } from "lit/decorators.js";
import { element } from "./define";
import type { Lang } from "./i18n";

/** Whether a language writes times with AM/PM. */
export function uses12h(lang: Lang): boolean {
  return lang === "en";
}

/** "HH:MM" → hours and minutes; null when it is not a time. */
export function parseTime(
  v: string | null | undefined,
): { h: number; m: number } | null {
  const m = /^(\d{1,2}):(\d{2})/.exec(v ?? "");
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  return h < 24 && min < 60 ? { h, m: min } : null;
}

/** Hours and minutes → "HH:MM". */
export function formatTime(h: number, m: number): string {
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

/** 24-hour hours → 12-hour clock: 0 → 12 AM, 12 → 12 PM, 13 → 1 PM. */
export function to12(h: number): { h12: number; pm: boolean } {
  return { h12: h % 12 === 0 ? 12 : h % 12, pm: h >= 12 };
}

/** 12-hour clock → 24-hour hours. */
export function from12(h12: number, pm: boolean): number {
  return (h12 % 12) + (pm ? 12 : 0);
}

/** The minutes to choose from: every 5, plus the current one when it is not on the step. */
export function minuteOptions(current: number): number[] {
  const out = Array.from({ length: 12 }, (_, i) => i * 5);
  if (!out.includes(current)) out.push(current);
  return out.sort((a, b) => a - b);
}

/** "HH:MM" as the language writes it: "20:00" in Dutch, "8:00 PM" in English. */
export function displayTime(v: string | null | undefined, lang: Lang): string {
  const t = parseTime(v);
  if (!t) return v ?? "";
  if (!uses12h(lang)) return formatTime(t.h, t.m);
  const { h12, pm } = to12(t.h);
  return `${h12}:${String(t.m).padStart(2, "0")} ${pm ? "PM" : "AM"}`;
}

/** Sends `change` with the new "HH:MM" in `detail`. */
@element("zephyr-time")
export class ZephyrTime extends LitElement {
  @property() value = "07:00";
  @property({ attribute: false }) uiLang: Lang = "nl";
  @property({ type: Boolean }) disabled = false;
  @property() label = "";

  private emit(h: number, m: number): void {
    this.value = formatTime(h, m);
    this.dispatchEvent(
      new CustomEvent<string>("change", {
        detail: this.value,
        bubbles: false,
        composed: false,
      }),
    );
  }

  protected override render(): TemplateResult {
    const t = parseTime(this.value) ?? { h: 7, m: 0 };
    const twelve = uses12h(this.uiLang);
    const { h12, pm } = to12(t.h);
    const pad = (n: number) => String(n).padStart(2, "0");
    return html`<span
      class="t"
      role="group"
      aria-label=${this.label || nothing}
    >
      <select
        aria-label=${twelve ? "hour" : "uur"}
        ?disabled=${this.disabled}
        @change=${(e: Event) => {
          const v = Number((e.target as HTMLSelectElement).value);
          this.emit(twelve ? from12(v, pm) : v, t.m);
        }}
      >
        ${(twelve
          ? Array.from({ length: 12 }, (_, i) => i + 1)
          : Array.from({ length: 24 }, (_, i) => i)
        ).map(
          (h) =>
            html`<option value=${h} ?selected=${h === (twelve ? h12 : t.h)}>
              ${twelve ? h : pad(h)}
            </option>`,
        )}
      </select>
      <span aria-hidden="true">:</span>
      <select
        aria-label=${twelve ? "minutes" : "minuten"}
        ?disabled=${this.disabled}
        @change=${(e: Event) =>
          this.emit(t.h, Number((e.target as HTMLSelectElement).value))}
      >
        ${minuteOptions(t.m).map(
          (m) =>
            html`<option value=${m} ?selected=${m === t.m}>${pad(m)}</option>`,
        )}
      </select>
      ${
        twelve
          ? html`<select
              aria-label="AM/PM"
              ?disabled=${this.disabled}
              @change=${(e: Event) =>
                this.emit(
                  from12(h12, (e.target as HTMLSelectElement).value === "pm"),
                  t.m,
                )}
            >
              <option value="am" ?selected=${!pm}>AM</option>
              <option value="pm" ?selected=${pm}>PM</option>
            </select>`
          : nothing
      }
    </span>`;
  }

  static override styles = css`
    :host {
      display: inline-block;
    }
    .t {
      display: inline-flex;
      align-items: center;
      gap: 2px;
      border: 1px solid var(--z-border);
      border-radius: 8px;
      padding: 2px 4px;
    }
    select {
      font: inherit;
      color: var(--z-text);
      background: transparent;
      border: 0;
      padding: 4px 2px;
      font-variant-numeric: tabular-nums;
      cursor: pointer;
    }
    select:disabled {
      cursor: default;
      opacity: 0.7;
    }
    select:focus-visible {
      outline: 2px solid var(--z-text);
      outline-offset: 1px;
      border-radius: 4px;
    }
  `;
}
