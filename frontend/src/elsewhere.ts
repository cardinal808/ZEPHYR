import { css, html, LitElement, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";
import { element } from "./define";
import { t, type Lang } from "./i18n";

/** One other integration that knows ZEPHYR's sets (`zephyr/elsewhere`). */
export interface ElsewhereItem {
  integration: string;
  title?: string | null;
  sets: number[];
  read_only: boolean;
  acked: boolean;
}

export interface ElsewhereView {
  integrations: ElsewhereItem[];
}

export type ElsewhereState = "blocks" | "acked" | "auto";

/** Blocks live, read-only confirmed by the user, or found read-only (Zendure with Operation Off). */
export function elsewhereState(i: ElsewhereItem): ElsewhereState {
  if (!i.read_only) return "blocks";
  return i.acked ? "acked" : "auto";
}

/** The name of the integration; its domain when there is none. */
export function elsewhereName(i: ElsewhereItem): string {
  return i.title || i.integration;
}

/** "set 1, 2" (short list, for a row). */
export function elsewhereSets(i: ElsewhereItem, lang: Lang): string {
  return t(lang, i.sets.length === 1 ? "elsewhere.set_1" : "elsewhere.set_n", {
    sets: i.sets.join(", "),
  });
}

/** "1 en 2"; an old browser without ``Intl.ListFormat`` (or a locale it refuses) gets "1, 2"
 * instead of an error in the render (SPOED-paneel-loopt-vast). */
export function listFormat(locale: string, items: string[]): string {
  try {
    return new Intl.ListFormat(locale || "en", { type: "conjunction" }).format(
      items,
    );
  } catch {
    return items.join(", ");
  }
}

/** "Set 1 en 2" (in a sentence). */
export function elsewhereSetsSentence(
  i: ElsewhereItem,
  lang: Lang,
  locale: string,
): string {
  const list = listFormat(locale, i.sets.map(String));
  return t(lang, i.sets.length === 1 ? "elsewhere.Set_1" : "elsewhere.Set_n", {
    sets: list,
  });
}

/** "staat" / "staan" for the sentence. */
export function elsewhereVerb(i: ElsewhereItem, lang: Lang): string {
  return t(lang, i.sets.length === 1 ? "elsewhere.verb_1" : "elsewhere.verb_n");
}

/** "Set 1 en 2 staan ook in ZenMaster." (a live blocker per integration). */
export function elsewhereBlocker(
  i: ElsewhereItem,
  lang: Lang,
  locale: string,
): string {
  return t(lang, "elsewhere.blocker", {
    sets: elsewhereSetsSentence(i, lang, locale),
    verb: elsewhereVerb(i, lang),
    name: elsewhereName(i),
  });
}

/** The integration from a live blocker "set 2 is also in zenmaster", if it is one. */
export function blockerIntegration(blocker: string): string | null {
  return /^set \d+ is also in (\S+)$/.exec(blocker)?.[1] ?? null;
}

/** The status text of a row: "blokkeert live", "leest alleen (bevestigd)", …. */
export function elsewhereStatus(i: ElsewhereItem, lang: Lang): string {
  return t(lang, `elsewhere.state.${elsewhereState(i)}`);
}

/** Block *Ook in andere integraties* (Instellingen → Accu en grenzen); text only in Diagnose. */
@element("zephyr-elsewhere")
export class ZephyrElsewhere extends LitElement {
  @property({ attribute: false }) view?: ElsewhereView;
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  /** Without it (Diagnose, or not an admin): text only. */
  @property({ attribute: false }) ack?: (
    integration: string,
    readOnly: boolean,
  ) => Promise<void>;
  @property({ type: Boolean }) compact = false;
  /** ZEPHYR is live: withdrawing sends it to shadow mode; say so. */
  @property({ type: Boolean }) live = false;
  @state() private note: string | null = null;
  @state() private asking: ElsewhereItem | null = null;
  @state() private busy = false;

  private tr(key: string, vars?: Record<string, string | number>): string {
    return t(this.uiLang, key, vars);
  }

  private async send(i: ElsewhereItem, readOnly: boolean): Promise<void> {
    if (!this.ack) return;
    this.busy = true;
    const wasLive = this.live;
    try {
      await this.ack(i.integration, readOnly);
      this.note =
        !readOnly && wasLive
          ? this.tr("elsewhere.withdrawn_live", { name: elsewhereName(i) })
          : null;
    } finally {
      this.busy = false;
      this.asking = null;
    }
  }

  protected override render(): TemplateResult | typeof nothing {
    const items = this.view?.integrations ?? [];
    if (!items.length) return nothing;
    if (this.compact)
      return html`<div class="txt">
        <b>${this.tr("elsewhere.title")}</b>
        ${items.map(
          (i) =>
            html`<div>
              ${elsewhereName(i)} · ${elsewhereSets(i, this.uiLang)} —
              <span class=${elsewhereState(i)}
                >${elsewhereStatus(i, this.uiLang)}</span
              >
            </div>`,
        )}
      </div>`;
    return html`<section aria-labelledby="ew-title">
        <b id="ew-title">${this.tr("elsewhere.title")}</b>
        <p class="sub">${this.tr("elsewhere.sub")}</p>
        <ul>
          ${items.map((i) => {
            const st = elsewhereState(i);
            return html`<li>
              <span class="nm">${elsewhereName(i)}</span>
              <span class="sets">${elsewhereSets(i, this.uiLang)}</span>
              <span class="st ${st}"
                ><i class="dot"></i>${elsewhereStatus(i, this.uiLang)}</span
              >
              ${
                this.ack && st === "blocks"
                  ? html`<button
                      type="button"
                      class="sec"
                      ?disabled=${this.busy}
                      @click=${() => (this.asking = i)}
                    >
                      ${this.tr("elsewhere.confirm", { name: elsewhereName(i) })}
                    </button>`
                  : this.ack && st === "acked"
                    ? html`<button
                        type="button"
                        class="link"
                        ?disabled=${this.busy}
                        @click=${() => void this.send(i, false)}
                      >
                        ${this.tr("elsewhere.withdraw")}
                      </button>`
                    : nothing
              }
            </li>`;
          })}
        </ul>
        ${this.note ? html`<p class="note" role="status">${this.note}</p>` : nothing}
      </section>
      ${
        this.asking
          ? html`<zephyr-elsewhere-ask
              .item=${this.asking}
              .uiLang=${this.uiLang}
              .locale=${this.locale}
              ?busy=${this.busy}
              @cancel=${() => (this.asking = null)}
              @confirm=${() => void this.send(this.asking!, true)}
            ></zephyr-elsewhere-ask>`
          : nothing
      }`;
  }

  static override styles = css`
    :host {
      display: block;
      margin-top: 4px;
    }
    .sub {
      margin: 4px 0 10px;
      color: var(--z-muted);
      font-size: 13px;
    }
    ul {
      list-style: none;
      margin: 0;
      padding: 0;
      border: 1px solid var(--z-border);
      border-radius: 12px;
    }
    li {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px 14px;
      padding: 10px 14px;
    }
    li + li {
      border-top: 1px solid var(--z-border);
    }
    .nm {
      font-weight: 600;
      min-width: 100px;
    }
    .sets {
      color: var(--z-muted);
      min-width: 70px;
    }
    .st {
      flex: 1;
      min-width: 140px;
    }
    .dot {
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      margin-right: 8px;
      background: currentColor;
    }
    .blocks {
      color: var(--z-warn-text);
    }
    .acked,
    .auto {
      color: var(--z-good-text, #8fd19e);
    }
    button {
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }
    .sec {
      border-radius: 999px;
      padding: 6px 14px;
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-text);
    }
    .link {
      border: 0;
      background: none;
      padding: 0;
      color: var(--z-charge);
    }
    .note {
      margin: 10px 0 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: var(--z-info-bg);
      font-size: 13px;
    }
    .txt {
      font-size: 14px;
      line-height: 1.7;
    }
  `;
}

/** Dialog: "ZenMaster leest alleen?" with Cancel / Yes. Fires `cancel` and `confirm`. */
@element("zephyr-elsewhere-ask")
export class ZephyrElsewhereAsk extends LitElement {
  @property({ attribute: false }) item?: ElsewhereItem;
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property({ type: Boolean }) busy = false;

  private fire(name: "cancel" | "confirm"): void {
    this.dispatchEvent(
      new CustomEvent(name, { bubbles: true, composed: true }),
    );
  }

  /** A native modal dialog: in the browser's top layer, above all of Home Assistant (a fixed
   * backdrop in the panel could end up over HA's own buttons without the dialog on top: on a
   * phone nothing reacted any more, SPOED-paneel-loopt-vast). Escape / Back closes it. */
  protected override updated(): void {
    const dlg = this.renderRoot.querySelector("dialog");
    if (dlg && !dlg.open) {
      try {
        dlg.showModal();
      } catch {
        dlg.setAttribute("open", ""); // an old browser: shown in place
      }
    }
  }

  protected override render(): TemplateResult | typeof nothing {
    const i = this.item;
    if (!i) return nothing;
    const name = elsewhereName(i);
    const tr = (k: string) =>
      t(this.uiLang, k, {
        name,
        sets: elsewhereSetsSentence(i, this.uiLang, this.locale),
        verb: elsewhereVerb(i, this.uiLang),
      });
    return html`<dialog
      class="dlg"
      aria-labelledby="ea-t"
      @cancel=${(e: Event) => {
        e.preventDefault();
        this.fire("cancel");
      }}
      @click=${(e: Event) => {
        // A click on the backdrop (the dialog element itself, outside its content) cancels.
        if (e.target === e.currentTarget) this.fire("cancel");
      }}
    >
      <div class="body">
        <h3 id="ea-t">${tr("elsewhere.ask_title")}</h3>
        <p>${tr("elsewhere.ask_text")}</p>
        <p>${tr("elsewhere.ask_watch")}</p>
        <div class="row">
          <button
            type="button"
            class="ghost"
            @click=${() => this.fire("cancel")}
          >
            ${tr("elsewhere.cancel")}
          </button>
          <button
            type="button"
            class="primary"
            ?disabled=${this.busy}
            @click=${() => this.fire("confirm")}
          >
            ${tr("elsewhere.ask_yes")}
          </button>
        </div>
      </div>
    </dialog>`;
  }

  static override styles = css`
    .dlg {
      width: min(470px, 92vw);
      box-sizing: border-box;
      padding: 0;
      border-radius: 16px;
      background: var(--z-card);
      border: 1px solid var(--z-border);
      color: var(--z-text);
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
      font-size: 14px;
      text-align: left;
    }
    .dlg::backdrop {
      background: rgba(0, 0, 0, 0.45);
    }
    .body {
      padding: 20px 22px;
    }
    h3 {
      margin: 0 0 10px;
      font-size: 17px;
    }
    p {
      margin: 0 0 10px;
      color: var(--z-muted);
      line-height: 1.5;
    }
    .row {
      display: flex;
      justify-content: flex-end;
      flex-wrap: wrap;
      gap: 10px;
    }
    button {
      font: inherit;
      border-radius: 999px;
      padding: 7px 16px;
      cursor: pointer;
    }
    .ghost {
      border: 0;
      background: none;
      color: var(--z-text);
    }
    .primary {
      border: 0;
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
  `;
}
