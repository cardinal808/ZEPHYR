// OPDRACHT-ui-grens-set-verhogen (mock 30-12): a set that came from HEMS or another controller keeps
// its own charge limit, and ZEPHYR never charges above it. This button raises it in the set itself
// to the model's maximum, after a confirmation, one set at a time (`zephyr/sets/charge_max`).
import { element } from "./define";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";
import { watts } from "./format";
import { t, type Lang } from "./i18n";
import { setLabel, type SetInfo } from "./sets";
import { wsErrorText } from "./ws-error";

/** A set whose own charge limit is below its model's maximum. */
export interface Raisable {
  id: string;
  label: string;
  from: number;
  to: number;
}

/** The online sets whose own charge limit (`reported`, above 0) is below the model's maximum. A set
 * at 0 W is blocked on purpose by someone else, not a leftover limit: it is left alone. */
export function raisableSets(sets: SetInfo[], lang: Lang): Raisable[] {
  const out: Raisable[] = [];
  for (const s of sets) {
    const l = s.power_limits?.charge;
    if (!s.online || !l || l.reported === null || l.model === null) continue;
    if (l.reported > 0 && l.reported < l.model)
      out.push({
        id: s.id,
        label: setLabel(s, lang),
        from: l.reported,
        to: l.model,
      });
  }
  return out;
}

@element("zephyr-raise-limit")
export class ZephyrRaiseLimit extends LitElement {
  @property({ attribute: false }) sets: Raisable[] = [];
  @property({ attribute: false }) uiLang: Lang = "nl";
  @property() locale = "nl";
  /** Shadow mode: ZEPHYR writes nothing, so no button. */
  @property({ type: Boolean }) shadow = false;
  /** The button reads "Verhogen" (set card) instead of the full sentence (settings). */
  @property({ type: Boolean }) short = false;
  @property({ attribute: false }) raise?: (setId: string) => Promise<void>;
  @state() private busy = false;
  @state() private result: { ok: boolean; text: string } | null = null;

  private tr(key: string, p: Record<string, string | number> = {}): string {
    return t(this.uiLang, key, p);
  }

  private w(v: number): string {
    return watts(v, this.locale);
  }

  private label(): string {
    if (this.short) return this.tr("sets.raise.short");
    const one = this.sets.length === 1 ? this.sets[0] : null;
    return one
      ? this.tr("sets.raise.button_one", { set: one.label, w: this.w(one.to) })
      : this.tr("sets.raise.button_many");
  }

  private dialog(): HTMLDialogElement | null {
    return this.renderRoot.querySelector("dialog");
  }

  private async go(): Promise<void> {
    if (!this.raise) return;
    this.busy = true;
    const done: string[] = [];
    try {
      for (const s of this.sets) {
        try {
          await this.raise(s.id);
          done.push(s.label);
        } catch (err) {
          this.result = {
            ok: false,
            text: this.tr("sets.raise.failed", {
              set: s.label,
              why: wsErrorText(err, this.uiLang),
            }),
          };
          return;
        }
      }
      this.result = {
        ok: true,
        text: this.tr("sets.raise.done", { sets: done.join(", ") }),
      };
    } finally {
      this.busy = false;
      this.dialog()?.close();
    }
  }

  protected override render(): TemplateResult | typeof nothing {
    if (this.shadow)
      return this.sets.length
        ? html`<p class="muted">${this.tr("sets.raise.shadow")}</p>`
        : nothing;
    const res = this.result
      ? html`<p class=${this.result.ok ? "res ok" : "res bad"} role="status">
          ${this.result.text}
        </p>`
      : nothing;
    if (!this.sets.length) return res;
    const top = Math.max(...this.sets.map((s) => s.to));
    return html`<button
        type="button"
        class="raise"
        ?disabled=${this.busy || !this.raise}
        @click=${() => {
          this.result = null;
          this.dialog()?.showModal();
        }}
      >
        ${this.label()}
      </button>
      ${res}
      <dialog
        aria-labelledby="rl-h"
        @click=${(e: Event) => {
          if (e.target === e.currentTarget) this.dialog()?.close();
        }}
      >
        <div class="in">
          <h3 id="rl-h">${this.tr("sets.raise.title")}</h3>
          <p>
            ${this.tr(
              this.sets.length === 1
                ? "sets.raise.confirm"
                : "sets.raise.confirm_many",
              { w: this.w(top) },
            )}
          </p>
          <ul>
            ${this.sets.map(
              (s) =>
                html`<li>${s.label}: ${this.w(s.from)} → ${this.w(s.to)}</li>`,
            )}
          </ul>
          <div class="btns">
            <button
              type="button"
              class="ghost"
              @click=${() => this.dialog()?.close()}
            >
              ${this.tr("sets.raise.cancel")}
            </button>
            <button
              type="button"
              class="pri"
              ?disabled=${this.busy}
              @click=${() => void this.go()}
            >
              ${this.tr("sets.raise.go")}
            </button>
          </div>
        </div>
      </dialog>`;
  }

  static override styles = css`
    :host {
      display: block;
    }
    .raise {
      margin-top: 6px;
      min-height: 32px;
      padding: 4px 12px;
      border-radius: 999px;
      border: 1px solid var(--z-warn, #e0a040);
      background: transparent;
      color: var(--z-text);
      font: inherit;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .raise[disabled] {
      opacity: 0.5;
      cursor: default;
    }
    .muted {
      margin: 6px 0 0;
      font-size: 12px;
      color: var(--z-muted);
    }
    .res {
      margin: 6px 0 0;
      font-size: 13px;
    }
    .res.ok {
      color: var(--z-export);
    }
    .res.bad {
      color: var(--z-warn-text);
    }
    dialog {
      padding: 0;
      border: 1px solid var(--z-border);
      border-radius: 14px;
      background: var(--z-card, Canvas);
      color: var(--z-text, CanvasText);
      font-family: var(--z-font, inherit);
      width: min(440px, calc(100vw - 24px));
    }
    dialog::backdrop {
      background: rgba(0, 0, 0, 0.5);
    }
    .in {
      padding: 16px 18px;
    }
    h3 {
      margin: 0 0 6px;
      font-size: 16px;
    }
    p {
      margin: 0;
    }
    ul {
      margin: 8px 0;
      padding-left: 18px;
      font-variant-numeric: tabular-nums;
    }
    .btns {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 10px;
    }
    .btns button {
      min-height: 36px;
      padding: 6px 14px;
      border-radius: 999px;
      font: inherit;
      font-weight: 600;
      cursor: pointer;
    }
    .ghost {
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-text);
    }
    .pri {
      border: 0;
      background: var(--z-text);
      color: var(--z-card);
    }
  `;
}
