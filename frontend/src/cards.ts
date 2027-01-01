// Dashboard cards (mock 04-12): prices and plan, and the sets. Loaded on demand by
// zephyr-cards.js (the small loader that HA loads on every page); this module is the real work.
import {
  clock,
  dateFormat,
  day,
  euroKwh,
  localeFor,
  numberFormat,
} from "./format";
import { cardShows, type CardOpts, type SellView } from "./prices-plan";
import { priceHours, priceUntil, type PriceHour } from "./price-hours";
import { LitElement, css, html, nothing, svg, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";
import { element } from "./define";
import { language, t, type Lang } from "./i18n";
import "./prices-plan";
import {
  currentIndex,
  dayOf,
  dayOffset,
  pastSocLines,
  socPoints,
  stats,
  ticks,
  type Period,
  type PlanView,
} from "./plan";
import {
  setEffCounts,
  setNames,
  type BatteryDaysView,
  type SetInfo,
  type SetsView,
} from "./sets";
import {
  NOW_ROW_MIN_W,
  batteryEta,
  nowBattery,
  nowFlows,
  nowNote,
  nowRows,
  p1Display,
  type NowRow,
  type NowSource,
} from "./now";
import { aircoLine } from "./airco";
import { Steady, steadyStyles } from "./steady";
import { actionFill } from "./theme";
import type { Now, SubscribeEvent } from "./types";
import { isDark, theme, THEME_EVENT } from "./theme";
import type { HomeAssistant } from "./types";

export interface PricesCardConfig {
  type: string;
  title?: string;
  period?: Period;
  /** Buttons today / tomorrow / 48 h under the chart. */
  buttons?: boolean;
  lane?: boolean;
  height?: number;
  /** OPDRACHT-ui-prijskaart-opties: missing = as before. */
  labels?: boolean;
  now_marker?: boolean;
  axis?: boolean;
  soc?: boolean;
  summary?: boolean;
  legend?: boolean;
  colors?: "price" | "action" | "mono";
  compact?: boolean;
  /** What a click on the card does (mock 28-12); missing = expand. */
  tap?: TapAction;
  /** The export price in the chart (mock 31-12); missing = part of each bar. */
  sell?: SellView;
}

/** A click on the card: a larger view over the dashboard, the ZEPHYR panel, or nothing. */
export type TapAction = "expand" | "panel" | "none";

export interface NowCardConfig {
  type: string;
  title?: string;
  /** Hide the rows where nothing flows (default off: the seven rows as in the panel). */
  hide_zero?: boolean;
  /** The line at the bottom: an airco not from the battery, or why ZEPHYR does what it does (default on). */
  note?: boolean;
  /** Missing = the ZEPHYR panel; this card has no larger view. */
  tap?: Exclude<TapAction, "expand">;
}

export interface OverviewCardConfig {
  type: string;
  title?: string;
  /** The next step of the plan at the bottom (default on). */
  next?: boolean;
}

/** The solar the plan still expects today from now (kWh); null without a plan. */
export function solarRestToday(
  quarters: { start: string; solar: number | null }[],
  now: Date,
  timeZone: string,
): number | null {
  if (!quarters.length) return null;
  const fmt = dateFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  const day = (d: Date) => fmt.format(d);
  const today = day(now);
  return quarters
    .filter(
      (q) =>
        day(new Date(q.start)) === today &&
        new Date(q.start).getTime() + 15 * 60_000 > now.getTime(),
    )
    .reduce((t, q) => t + Math.max(0, q.solar ?? 0) * 0.25, 0);
}

export interface SetsCardConfig {
  type: string;
  title?: string;
  packs?: boolean;
  tap?: TapAction;
}

const REFRESH_MS = 60_000;
const SETS_REFRESH_MS = 10_000;

/** Language, number locale and time zone of the user, as in the panel. */
abstract class ZephyrCardBase extends LitElement {
  @property({ attribute: false }) hass?: HomeAssistant;
  @state() protected error: string | null = null;
  private timer: number | undefined;
  private loadedOnce = false;

  protected get uiLang(): Lang {
    return language(this.hass?.locale?.language ?? this.hass?.language);
  }
  protected get locale(): string {
    return localeFor(
      this.uiLang,
      this.hass?.locale?.language ?? this.hass?.language,
    );
  }
  protected get timeZone(): string {
    return (
      this.hass?.config.time_zone ??
      Intl.DateTimeFormat().resolvedOptions().timeZone
    );
  }
  protected tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  protected abstract load(): Promise<void>;
  protected abstract get every(): number;

  /** The larger view is open (a modal dialog in the top layer, so no card layout clips it). */
  @state() protected expanded = false;

  protected openPanel(): void {
    history.pushState(null, "", "/zephyr");
    window.dispatchEvent(new CustomEvent("location-changed"));
  }

  /** A click on the card, by its `tap` option. */
  protected tapCard(mode: TapAction | undefined): void {
    if (mode === "none") return;
    if (mode === "panel") return this.openPanel();
    this.expanded = true;
    void this.updateComplete.then(() => {
      const d = this.renderRoot.querySelector<HTMLDialogElement>("dialog.zx");
      if (d && !d.open) d.showModal();
      void this.onExpand();
    });
  }

  /** Data only the larger view needs, fetched when it opens. */
  protected async onExpand(): Promise<void> {}

  protected closeExpanded(): void {
    this.renderRoot.querySelector<HTMLDialogElement>("dialog.zx")?.close();
  }

  /** The frame of the larger view: title, close button, body and a footer with the panel button. */
  protected renderExpanded(
    title: string,
    sub: string,
    body: TemplateResult,
    note: string,
    button: string,
  ): TemplateResult {
    return html`<dialog
      class="zx"
      aria-label=${title}
      @close=${() => (this.expanded = false)}
      @click=${(e: Event) => {
        if (e.target === e.currentTarget) this.closeExpanded();
      }}
    >
      <div class="zxin">
        <div class="zxhead">
          <h2>
            ${title}${sub ? html`<span class="zxsub">${sub}</span>` : nothing}
          </h2>
          <button
            type="button"
            class="zxclose"
            aria-label=${this.tr("card.x_close")}
            @click=${() => this.closeExpanded()}
          >
            ✕
          </button>
        </div>
        ${body}
        <div class="zxfoot">
          <span class="muted">${note}</span>
          <button
            type="button"
            class="zxopen"
            @click=${() => {
              this.closeExpanded();
              this.openPanel();
            }}
          >
            ${button}
          </button>
        </div>
      </div>
    </dialog>`;
  }

  /** A figure at the top of the larger view. */
  protected stat(
    cap: string,
    value: string,
    sub: string,
    cls = "",
  ): TemplateResult {
    return html`<div class="zxstat">
      <span class="muted">${cap}</span>
      <b class=${cls}>${value}</b>
      <span class="muted">${sub}</span>
    </div>`;
  }

  private readonly applyTheme = (): void => {
    this.toggleAttribute("dark", isDark(this, this.hass?.themes?.darkMode));
  };

  override connectedCallback(): void {
    super.connectedCallback();
    window.addEventListener(THEME_EVENT, this.applyTheme);
    this.timer = window.setInterval(() => void this.safeLoad(), this.every);
    if (this.hass) void this.safeLoad();
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    window.removeEventListener(THEME_EVENT, this.applyTheme);
    window.clearInterval(this.timer);
  }

  protected override updated(): void {
    this.applyTheme();
    if (this.hass && !this.loadedOnce) {
      this.loadedOnce = true;
      void this.safeLoad();
    }
  }

  private async safeLoad(): Promise<void> {
    if (!this.hass || document.hidden) return;
    try {
      await this.load();
      this.error = null;
    } catch {
      this.error = this.tr("card.not_loaded");
    }
  }

  static override styles = [
    theme,
    css`
      :host {
        display: block;
        container-type: inline-size;
      }
      ha-card {
        display: block;
        padding: 16px 18px;
        color: var(--z-text);
        font-family: var(--z-font);
        background: var(
          --ha-card-background,
          var(--card-background-color, var(--z-card))
        );
      }
      h2 {
        margin: 0;
        font-family: var(--z-font-head);
        font-size: 18px;
      }
      .muted {
        color: var(--z-muted);
      }
      .err {
        margin: 0;
        font-size: 13px;
        color: var(--z-muted);
      }
      ha-card.tap {
        cursor: pointer;
      }
      dialog.zx {
        padding: 0;
        border: 1px solid var(--z-border);
        border-radius: 16px;
        background: var(--z-card);
        color: var(--z-text);
        font-family: var(--z-font);
        width: min(920px, calc(100vw - 24px));
        max-height: calc(100vh - 24px);
        box-shadow: 0 20px 60px rgba(0, 0, 0, 0.45);
      }
      dialog.zx::backdrop {
        background: rgba(0, 0, 0, 0.5);
      }
      .zxin {
        padding: 18px 22px;
      }
      .zxhead {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        margin-bottom: 14px;
      }
      .zxsub {
        margin-left: 10px;
        font-family: var(--z-font);
        font-size: 13px;
        font-weight: 400;
        color: var(--z-muted);
      }
      .zxclose {
        flex: none;
        width: 36px;
        height: 36px;
        min-height: 36px;
        border-radius: 50%;
        border: 1px solid var(--z-border);
        background: transparent;
        color: var(--z-text);
        font-size: 15px;
        cursor: pointer;
      }
      .zxstats {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
        gap: 12px 16px;
      }
      .zxstat {
        display: flex;
        flex-direction: column;
        gap: 1px;
        font-size: 12px;
      }
      .zxstat b {
        font-family: var(--z-font-head);
        font-size: 22px;
        font-variant-numeric: tabular-nums;
      }
      .zxsep {
        border-top: 1px solid var(--z-border);
        margin: 14px 0 12px;
      }
      .zxh3 {
        margin: 0 0 8px;
        font-size: 13px;
        font-weight: 600;
        color: var(--z-muted);
      }
      .zxcols {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
        gap: 16px 20px;
      }
      .zxkv {
        display: grid;
        grid-template-columns: 1fr auto;
        gap: 3px 10px;
        font-size: 13px;
        font-variant-numeric: tabular-nums;
      }
      .zxkv > :nth-child(even) {
        text-align: right;
      }
      .zxfoot {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 10px;
        margin-top: 16px;
        font-size: 13px;
      }
      .zxopen {
        border: 0;
        border-radius: 10px;
        padding: 8px 14px;
        min-height: 36px;
        background: var(--z-text);
        color: var(--z-card);
        font: inherit;
        font-weight: 600;
        cursor: pointer;
      }
      .lo {
        color: #238b57;
      }
      .hi {
        color: #c74747;
      }
    `,
  ];
}

@element("zephyr-prices-card-body")
export class ZephyrPricesCardBody extends ZephyrCardBase {
  @property({ attribute: false }) config: PricesCardConfig = { type: "" };
  @state() private view?: PlanView;
  @state() private period?: Period;
  @state() private bigPeriod: Period = "both";

  protected get every(): number {
    return REFRESH_MS;
  }

  protected async load(): Promise<void> {
    this.view = await this.hass!.callWS<PlanView>({ type: "zephyr/plan" });
  }

  /** A click on the card, but not on its period buttons. */
  private onCardClick(e: Event): void {
    const own = e
      .composedPath()
      .some(
        (el) =>
          el instanceof HTMLButtonElement || el instanceof HTMLDialogElement,
      );
    if (!own) this.tapCard(this.config.tap);
  }

  protected override render(): TemplateResult {
    const c = this.config;
    const height = Math.min(480, Math.max(60, Number(c.height) || 96));
    return html`<ha-card
      class=${c.tap === "none" ? "" : "tap"}
      @click=${(e: Event) => this.onCardClick(e)}
    >
      ${this.error && !this.view ? html`<p class="err">${this.error}</p>` : nothing}
      <zephyr-prices-plan
        embedded
        style=${`--z-plot-h:${height}px`}
        .view=${this.view}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        .period=${this.period ?? c.period ?? "today"}
        .opts=${{
          title: c.title,
          lane: c.lane,
          buttons: c.buttons,
          labels: c.labels,
          now_marker: c.now_marker,
          axis: c.axis,
          soc: c.soc,
          summary: c.summary,
          legend: c.legend,
          colors: c.colors,
          compact: c.compact,
          sell: c.sell,
          height,
        }}
        @zephyr-period=${(e: CustomEvent<Period>) => {
          e.stopPropagation();
          this.period = e.detail;
        }}
      ></zephyr-prices-plan>
      ${this.expanded && this.view ? this.renderBig(this.view) : nothing}
    </ha-card>`;
  }

  private eur(v: number): string {
    // Everything in the larger prices view is a price per kWh (1-1-2027: three decimals).
    return euroKwh(v, this.locale);
  }

  /** "vandaag", "morgen" or the weekday, before a time that is not today. */
  private dayWord(iso: string): string {
    const off = dayOffset(iso, Date.now(), this.timeZone);
    if (off === 0) return this.tr("card.today_short");
    if (off === 1) return this.tr("card.tomorrow_short");
    return dateFormat(this.locale, {
      weekday: "short",
      timeZone: this.timeZone,
    }).format(new Date(iso));
  }

  private span(from: string, to: string): string {
    const c = (iso: string) => clock(iso, this.locale, this.timeZone);
    return `${this.dayWord(from)} ${c(from)}–${c(to)}`;
  }

  /** The larger view (mock 28-12): the day's figures, the chart with the export price, and lists. */
  private renderBig(v: PlanView): TemplateResult {
    const qs = v.quarters;
    const now = qs.length ? currentIndex(qs) : -1;
    const nowQ = now >= 0 ? qs[now] : undefined;
    const until = priceUntil(qs, now);
    const today = stats(dayOf(qs, 0, this.timeZone));
    const tomorrow = stats(dayOf(qs, 1, this.timeZone));
    const spread = v.spread?.today ?? null;
    const nowMs = Date.now();
    const c = (iso: string) => clock(iso, this.locale, this.timeZone);
    const hourRow = (h: PriceHour) =>
      html`<span
          >${this.span(h.start, h.end)}${h.indicative ? html` <span class="muted">${this.tr("card.x_est")}</span>` : nothing}</span
        ><span>${this.eur(h.price)}</span>`;
    const blocks = v.blocks
      .filter((b) => Date.parse(b.end) > nowMs)
      .slice(0, 3);
    const body = html`<div class="zxstats">
        ${this.stat(
          this.tr("card.now"),
          nowQ?.buy != null ? this.eur(nowQ.buy) : "–",
          until ? this.tr("card.x_until", { time: c(until) }) : "",
        )}
        ${today ? this.stat(this.tr("card.x_low_today"), this.eur(today.min.buy as number), this.tr("card.x_at", { time: c(today.min.start) }), "lo") : nothing}
        ${today ? this.stat(this.tr("card.x_high_today"), this.eur(today.max.buy as number), this.tr("card.x_at", { time: c(today.max.start) }), "hi") : nothing}
        ${
          today
            ? this.stat(
                this.tr("card.x_avg_today"),
                this.eur(today.avg),
                tomorrow
                  ? this.tr("card.x_avg_tomorrow", {
                      price: this.eur(tomorrow.avg),
                    })
                  : this.tr("card.x_tomorrow_at"),
              )
            : nothing
        }
        ${spread ? this.stat(this.tr("card.x_spread"), this.eur(spread.diff), this.tr("card.x_pays_from", { price: this.eur(spread.break_even) })) : nothing}
      </div>
      <div class="zxsep"></div>
      <zephyr-prices-plan
        embedded
        style="--z-plot-h:220px"
        .view=${v}
        .uiLang=${this.uiLang}
        .locale=${this.locale}
        .timeZone=${this.timeZone}
        .period=${this.bigPeriod}
        .opts=${BIG_PRICES_OPTS[this.config.sell ?? "split"]}
        @zephyr-period=${(e: CustomEvent<Period>) => {
          e.stopPropagation();
          this.bigPeriod = e.detail;
        }}
      ></zephyr-prices-plan>
      <div class="zxsep"></div>
      <div class="zxcols">
        <div>
          <p class="zxh3">${this.tr("card.x_cheapest")}</p>
          <div class="zxkv">${priceHours(qs, nowMs, "low").map(hourRow)}</div>
        </div>
        <div>
          <p class="zxh3">${this.tr("card.x_dearest")}</p>
          <div class="zxkv">${priceHours(qs, nowMs, "high").map(hourRow)}</div>
        </div>
        <div>
          <p class="zxh3">${this.tr("card.x_battery_does")}</p>
          <div class="zxkv">
            ${
              blocks.length
                ? blocks.map(
                    (b) =>
                      html`<span>${this.tr(`action.${b.action}`)}</span
                        ><span>${this.span(b.start, b.end)}</span>`,
                  )
                : html`<span class="muted">${this.tr("card.x_no_blocks")}</span
                    ><span></span>`
            }
          </div>
        </div>
      </div>`;
    return this.renderExpanded(
      this.tr("card.x_prices_title"),
      "",
      body,
      v.tomorrow_known_at
        ? this.tr("card.x_prices_note_known", {
            time: c(v.tomorrow_known_at),
          })
        : this.tr("card.x_prices_note"),
      this.tr("card.x_open_plan"),
    );
  }
}

/** The chart in the larger prices view: everything on, with the export price, a fixed object so
 * the chart does not redraw on every state change. */
const BIG_BASE: CardOpts = {
  title: "",
  buttons: true,
  lane: true,
  labels: true,
  now_marker: true,
  axis: true,
  soc: false,
  summary: false,
  legend: true,
  height: 220,
};
const BIG_PRICES_OPTS: Record<SellView, CardOpts> = {
  split: { ...BIG_BASE, sell: "split" },
  line: { ...BIG_BASE, sell: "line" },
  off: { ...BIG_BASE, sell: "off" },
};

/** The fill of the power bar: charging to the left (blue), delivering to the right (orange). */
export function powerBar(
  powerW: number | null,
  maxW: number,
): { left: number; width: number; dir: "charge" | "deliver" | null } {
  if (powerW === null || Math.abs(powerW) < 5 || maxW <= 0)
    return { left: 50, width: 0, dir: null };
  const w = Math.min(50, (Math.abs(powerW) / maxW) * 50);
  // In ZEPHYR's sets view, power_w is positive while charging and negative while delivering.
  return powerW < 0
    ? { left: 50, width: w, dir: "deliver" }
    : { left: 50 - w, width: w, dir: "charge" };
}

/** The header of the sets card: total power, capacity, batteries, SoC weighted by capacity, cycles per set. */
export function setsSummary(sets: SetInfo[]): {
  total: number;
  cap: number;
  packs: number;
  soc: number | null;
  cycles: number[];
} {
  const weighted = sets.filter(
    (s) => s.soc != null && (s.capacity_kwh ?? 0) > 0,
  );
  const wCap = weighted.reduce((a, s) => a + (s.capacity_kwh as number), 0);
  return {
    total: sets.reduce((a, s) => a + (s.power_w ?? 0), 0),
    cap: sets.reduce((a, s) => a + (s.capacity_kwh ?? 0), 0),
    packs: sets.reduce((a, s) => a + s.packs.length, 0),
    soc: wCap
      ? weighted.reduce(
          (a, s) => a + (s.soc as number) * (s.capacity_kwh as number),
          0,
        ) / wCap
      : null,
    cycles: sets.map((s) => s.cycles).filter((x): x is number => x != null),
  };
}

/** "Battery 1", "Battery 2", … in the order of the set (pack.number repeats for a built-in battery). */
export function packNumbers(count: number): number[] {
  return Array.from({ length: count }, (_, i) => i + 1);
}

function setMax(s: SetInfo): number {
  const p = s.power_limits;
  const c = p?.charge?.model ?? p?.charge?.reported ?? null;
  const d = p?.deliver?.model ?? p?.deliver?.reported ?? null;
  return Math.max(c ?? 0, d ?? 0) || 800;
}

@element("zephyr-sets-card-body")
export class ZephyrSetsCardBody extends ZephyrCardBase {
  @property({ attribute: false }) config: SetsCardConfig = { type: "" };
  @state() private view?: SetsView;
  /** Only for the larger view: the charge over today and tomorrow, and the efficiency per set. */
  @state() private plan?: PlanView;
  @state() private days?: BatteryDaysView;

  protected get every(): number {
    return SETS_REFRESH_MS;
  }

  protected async load(): Promise<void> {
    this.view = await this.hass!.callWS<SetsView>({ type: "zephyr/sets" });
  }

  protected override async onExpand(): Promise<void> {
    const [plan, days] = await Promise.allSettled([
      this.hass!.callWS<PlanView>({ type: "zephyr/plan" }),
      this.hass!.callWS<BatteryDaysView>({ type: "zephyr/battery_days" }),
    ]);
    if (plan.status === "fulfilled") this.plan = plan.value;
    if (days.status === "fulfilled") this.days = days.value;
  }

  private w(v: number): string {
    return `${numberFormat(this.locale, { maximumFractionDigits: 0 }).format(Math.abs(Math.round(v)))} W`;
  }

  private n(v: number, d = 1): string {
    return numberFormat(this.locale, {
      minimumFractionDigits: d,
      maximumFractionDigits: d,
    }).format(v);
  }

  protected override render(): TemplateResult {
    const v = this.view;
    if (!v)
      return html`<ha-card class="compact"
        >${this.error ? html`<p class="err">${this.error}</p>` : html`<div class="skel"></div>`}</ha-card
      >`;
    const sets = v.sets;
    const own = setNames(v);
    const label = (s: SetInfo) =>
      own[s.number] ?? this.tr("sets.set", { n: s.number });
    const { total, cap, packs, soc, cycles } = setsSummary(sets);
    const dirClass = (p: number | null) =>
      p === null || Math.abs(p) < 5 ? "idle" : p < 0 ? "del" : "chg";
    return this.renderCompact(
      sets,
      label,
      total,
      soc,
      cap,
      packs,
      cycles,
      dirClass,
    );
  }

  /** Compact (mock 04-12): header with SoC and power, per set one line, the batteries as chips. */
  private renderCompact(
    sets: SetInfo[],
    label: (s: SetInfo) => string,
    total: number,
    soc: number | null,
    cap: number,
    packs: number,
    cycles: number[],
    dirClass: (p: number | null) => string,
  ): TemplateResult {
    const c = this.config;
    const temps = sets
      .map((s) => s.enclosure_temp)
      .filter((x): x is number => x != null);
    const sub = [
      cycles.length
        ? this.tr("card.cycles_n", {
            n: this.n(cycles.reduce((a, x) => a + x, 0)),
          })
        : "",
      temps.length ? `${Math.round(Math.max(...temps))} °C` : "",
    ]
      .filter(Boolean)
      .join(" · ");
    const state = (p: number) =>
      Math.abs(p) >= 5
        ? this.tr(p < 0 ? "card.delivering" : "card.charging")
        : this.tr("card.idle");
    const socColor = (v: number) =>
      v < 20
        ? "var(--z-soc-low,#e06c6c)"
        : v < 50
          ? "var(--z-soc-mid,#e3c45a)"
          : "var(--z-soc-good,#5fb37f)";
    return html`<ha-card
      class=${c.tap === "none" ? "compact" : "compact tap"}
      @click=${(e: Event) => {
        if (!e.composedPath().some((el) => el instanceof HTMLDialogElement))
          this.tapCard(c.tap);
      }}
    >
      <div class="crow">
        <b class="ctitle">${c.title ?? this.tr("card.sets_title")}</b>
        <span class="muted small"
          >${soc !== null ? html`SoC <b class="csoc">${this.n(soc, 0)} %</b> · ` : nothing}<b
            class=${dirClass(total)}
            >${this.w(total)}</b
          >
          ${state(total)}</span
        >
      </div>
      <div class="crow muted small">
        <span
          >${this.tr(sets.length === 1 ? "card.sets_sub_1" : "card.sets_sub", { sets: sets.length, packs, kwh: this.n(cap) })}</span
        >
        <span>${sub}</span>
      </div>
      ${sets.map((s) => {
        const bar = powerBar(s.power_w, setMax(s));
        const dir = dirClass(s.power_w);
        return html`<button type="button" class="cset">
          <span class="cname"
            >${label(s)}
            <span class="muted small"
              >·
              ${s.online ? this.tr(`card.state_${dir}`).toLowerCase() : this.tr("card.offline")}</span
            ></span
          >
          <span class="cpw ${dir}"
            >${s.power_w === null ? "–" : this.w(s.power_w)}</span
          >
          <span class="pbar thin" aria-hidden="true">
            <span class="mid"></span>
            ${bar.dir ? html`<span class="f ${bar.dir}" style=${`left:${bar.left}%;width:${bar.width}%`}></span>` : nothing}
          </span>
          ${
            c.packs !== false && s.packs.length
              ? html`<span class="chips">
                  ${s.packs.map(
                    (p, i) =>
                      html`<span class="chip"
                        ><i style=${`background:${socColor(p.soc)}`}></i
                        >${this.tr("card.pack", { n: packNumbers(s.packs.length)[i] })}
                        <b>${Math.round(p.soc)} %</b></span
                      >`,
                  )}
                </span>`
              : nothing
          }
        </button>`;
      })}
      ${this.expanded ? this.renderBig(sets, label, total, soc, cap, packs) : nothing}
    </ha-card>`;
  }

  /** The SoC limits of all sets together, weighted by capacity (the chart's dashed lines and the ETA). */
  private limits(sets: SetInfo[]): { min: number; max: number } {
    let w = 0;
    let min = 0;
    let max = 0;
    for (const s of sets) {
      const cap = s.capacity_kwh ?? 0;
      if (cap <= 0) continue;
      w += cap;
      min += (s.limits?.min ?? 10) * cap;
      max += (s.limits?.max ?? 100) * cap;
    }
    return w ? { min: min / w, max: max / w } : { min: 10, max: 100 };
  }

  private when(iso: string): string {
    const off = dayOffset(iso, Date.now(), this.timeZone);
    const time = clock(iso, this.locale, this.timeZone);
    if (off === 0) return `${this.tr("card.today_short")} ${time}`;
    if (off === -1) return `${this.tr("card.x_yesterday")} ${time}`;
    return `${day(iso, this.locale, this.timeZone)} ${time}`;
  }

  private pctText(v: number): string {
    return `${this.n(v, 0)} %`;
  }

  /** The larger view (mock 28-12): totals, the charge today and tomorrow, and per set its details. */
  private renderBig(
    sets: SetInfo[],
    label: (s: SetInfo) => string,
    total: number,
    soc: number | null,
    cap: number,
    packs: number,
  ): TemplateResult {
    const lim = this.limits(sets);
    const eta = batteryEta({
      soc,
      battery_w: total,
      capacity_kwh: cap,
      min_soc: lim.min,
      max_soc: lim.max,
    });
    const energy = sets.reduce((a, s) => a + (s.energy_kwh ?? 0), 0);
    const week = this.days?.week;
    const eff =
      week?.efficiency_meter ??
      week?.efficiency_sets ??
      week?.efficiency ??
      null;
    const effSub =
      week?.efficiency_meter != null
        ? this.tr("card.x_eff_meter")
        : this.tr("card.x_eff_week");
    const cycles = sets.map((s) => s.cycles);
    const cycleSum = cycles.reduce<number>((a, x) => a + (x ?? 0), 0);
    const daySets = this.days?.sets ?? [];
    const dir = (p: number | null) =>
      p === null || Math.abs(p) < 5 ? "idle" : p < 0 ? "del" : "chg";
    const etaAt = eta
      ? clock(
          new Date(Date.now() + eta.minutes * 60_000).toISOString(),
          this.locale,
          this.timeZone,
        )
      : null;
    const body = html`<div class="zxstats">
        ${this.stat(this.tr("card.x_charge"), soc !== null ? this.pctText(soc) : "–", `${this.n(energy)} kWh`)}
        ${this.stat(this.tr("card.x_power"), this.w(total), this.tr(dir(total) === "del" ? "card.delivering" : dir(total) === "chg" ? "card.charging" : "card.idle"), dir(total))}
        ${eta && etaAt ? this.stat(this.tr(eta.kind === "empty" ? "card.x_empty" : "card.x_full"), `± ${etaAt}`, this.tr("card.x_at_this_power")) : nothing}
        ${eff !== null ? this.stat(this.tr("card.x_eff"), this.pctText(eff), effSub) : nothing}
        ${
          cycleSum
            ? this.stat(
                this.tr("card.cycles"),
                this.n(cycleSum, 0),
                sets.length > 1
                  ? sets
                      .filter((s) => s.cycles != null)
                      .map(
                        (s) => `${label(s)} ${this.n(s.cycles as number, 0)}`,
                      )
                      .join(" · ")
                  : "",
              )
            : nothing
        }
      </div>
      ${
        this.plan?.quarters.length
          ? html`<div class="zxsep"></div>
              ${this.socChart(this.plan, lim)}`
          : nothing
      }
      <div class="zxsep"></div>
      <div class="zxsets">
        ${sets.map((s) => {
          const d = daySets.find((x) => x.number === s.number);
          const se = d ? (d.efficiency_meter ?? d.efficiency) : null;
          const counts = d ? setEffCounts(d) : true;
          const pl = s.power_limits;
          const chg = pl?.charge?.reported ?? pl?.charge?.model ?? null;
          const del = pl?.deliver?.reported ?? pl?.deliver?.model ?? null;
          const pd = dir(s.power_w);
          return html`<div class="zxset">
            <div class="zxst">
              <b>${label(s)} · ${s.model}</b>
              <span class="zxpill ${pd}"
                >${
                  !s.online
                    ? this.tr("card.offline")
                    : pd === "idle"
                      ? this.tr("card.idle")
                      : `${this.tr(pd === "del" ? "card.delivering" : "card.charging")} ${this.w(s.power_w as number)}`
                }</span
              >
            </div>
            <div class="obar">
              <i style="width:${Math.max(0, Math.min(100, s.soc ?? 0))}%"></i>
            </div>
            <div class="zxkv">
              <span class="muted">${this.tr("card.x_charge")}</span
              ><span
                >${s.soc != null ? this.pctText(s.soc) : "–"}${
                  s.energy_kwh != null && s.capacity_kwh != null
                    ? ` · ${this.tr("card.x_kwh_of", { kwh: this.n(s.energy_kwh), cap: this.n(s.capacity_kwh) })}`
                    : ""
                }</span
              >
              ${
                chg !== null || del !== null
                  ? html`<span class="muted">${this.tr("card.x_limits")}</span
                      ><span
                        >${this.tr("card.x_limits_w", { charge: chg !== null ? this.w(chg) : "–", deliver: del !== null ? this.w(del) : "–" })}</span
                      >`
                  : nothing
              }
              ${
                se != null
                  ? html`<span class="muted">${this.tr("card.x_eff")}</span
                      ><span class=${counts ? "" : "muted"}
                        >${this.pctText(se)}${
                          !counts && d?.efficiency_days != null
                            ? ` ${this.tr("card.x_days_of", { n: d.efficiency_days })}`
                            : ""
                        }</span
                      >`
                  : nothing
              }
              ${s.last_full ? html`<span class="muted">${this.tr("card.x_last_full")}</span><span>${this.when(s.last_full)}</span>` : nothing}
              ${s.enclosure_temp != null ? html`<span class="muted">${this.tr("card.x_temp")}</span><span>${this.n(s.enclosure_temp, 0)} °C</span>` : nothing}
            </div>
            ${
              s.packs.length
                ? html`<div class="zxpacks">
                    ${s.packs.map(
                      (p, i) =>
                        html`<span class="zxpk"
                          ><span class="muted"
                            >${this.tr("card.pack", { n: packNumbers(s.packs.length)[i] })}</span
                          ><b
                            >${this.pctText(p.soc)}${p.temp != null ? ` · ${this.n(p.temp, 0)} °C` : ""}</b
                          ></span
                        >`,
                    )}
                  </div>`
                : nothing
            }
          </div>`;
        })}
      </div>`;
    const anyGrey = sets.some((s) => {
      const d = daySets.find((x) => x.number === s.number);
      return (
        d && (d.efficiency_meter ?? d.efficiency) != null && !setEffCounts(d)
      );
    });
    return this.renderExpanded(
      this.config.title ?? this.tr("card.sets_title"),
      this.tr(sets.length === 1 ? "card.sets_sub_1" : "card.sets_sub", {
        sets: sets.length,
        packs,
        kwh: this.n(cap),
      }),
      body,
      anyGrey ? this.tr("card.x_eff_grey") : "",
      this.tr("card.x_open_sets"),
    );
  }

  /** The charge of today and tomorrow: measured (solid) and planned (dashed), with the limits. */
  private socChart(
    plan: PlanView,
    lim: { min: number; max: number },
  ): TemplateResult {
    const qs = plan.quarters;
    const n = qs.length;
    const now = currentIndex(qs);
    const past = pastSocLines(qs, plan.soc_now);
    const ahead = socPoints(qs, plan.soc_now);
    const tickIdx = ticks(qs, 6, this.timeZone);
    const at = (i: number) => `${(i / n) * 100}%`;
    return html`<p class="zxh3">${this.tr("card.x_soc_title")}</p>
      <div class="zxsoc">
        <div class="zxyax" aria-hidden="true">
          <span>100 %</span><span>50 %</span><span>0 %</span>
        </div>
        <div class="zxplot">
          <div class="zxlim" style="top:${100 - lim.max}%">
            <span
              >${this.tr("card.x_max", { pct: this.pctText(lim.max) })}</span
            >
          </div>
          <div class="zxlim" style="top:${100 - lim.min}%">
            <span
              >${this.tr("card.x_min", { pct: this.pctText(lim.min) })}</span
            >
          </div>
          <svg
            viewBox="0 0 ${n} 100"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            ${past.map((p) => svg`<polyline class="m" points=${p}></polyline>`)}
            ${ahead ? svg`<polyline class="p" points=${ahead}></polyline>` : nothing}
          </svg>
          ${now >= 0 ? html`<div class="zxnow" style="left:${at(now)}"></div>` : nothing}
        </div>
        <div class="zxticks" aria-hidden="true">
          ${tickIdx.map((i) => html`<span style="left:${at(i)}">${clock(qs[i].start, this.locale, this.timeZone)}</span>`)}
        </div>
      </div>
      <div class="zxlegend muted">
        <span><i class="ln"></i>${this.tr("card.x_measured")}</span>
        <span><i class="ln dash"></i>${this.tr("card.x_planned")}</span>
      </div>`;
  }

  static override styles = [
    ...ZephyrCardBase.styles,
    css`
      ha-card.compact {
        padding: 12px 14px;
      }
      .crow {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: 4px 12px;
        flex-wrap: wrap;
      }
      .ctitle {
        font-size: 14px;
      }
      .csoc {
        font-family: var(--z-font-head);
        font-size: 16px;
        color: var(--z-text);
      }
      .cset {
        all: unset;
        cursor: pointer;
        display: grid;
        grid-template-columns: 1fr auto;
        gap: 4px 10px;
        align-items: center;
        padding: 8px 0 2px;
        margin-top: 6px;
        border-top: 1px solid var(--z-border);
        width: 100%;
      }
      .cset:focus-visible {
        outline: 2px solid var(--z-charge);
      }
      .cname {
        font-weight: 600;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
      .cname .muted {
        font-weight: 400;
      }
      .cpw {
        font-family: var(--z-font-head);
        font-size: 16px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
      }
      .pbar.thin {
        grid-column: 1 / -1;
        display: block;
        height: 5px;
        margin: 0;
      }
      .chips {
        grid-column: 1 / -1;
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        margin-top: 2px;
      }
      .chip {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-size: 12px;
        padding: 3px 8px;
        border-radius: 999px;
        background: var(--z-track);
      }
      .chip i {
        width: 8px;
        height: 8px;
        border-radius: 2px;
      }
      .small {
        font-size: 13px;
      }
      .del {
        color: var(--z-deliver);
      }
      .chg {
        color: var(--z-charge);
      }
      .idle {
        color: var(--z-muted);
      }
      .pbar {
        position: relative;
        background: var(--z-track);
        border-radius: 999px;
      }
      .pbar .mid {
        position: absolute;
        left: 50%;
        top: -2px;
        bottom: -2px;
        width: 2px;
        background: var(--z-muted);
        opacity: 0.6;
      }
      .pbar .f {
        position: absolute;
        top: 0;
        bottom: 0;
        border-radius: 999px;
      }
      .pbar .f.deliver {
        background: var(--z-deliver);
      }
      .pbar .f.charge {
        background: var(--z-charge);
      }
      .skel {
        height: 180px;
        border-radius: 12px;
        background: var(--z-track);
      }
      .zxsets {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
        gap: 14px;
      }
      .zxset {
        border: 1px solid var(--z-border);
        border-radius: 12px;
        padding: 12px 14px;
      }
      .zxst {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        flex-wrap: wrap;
        gap: 4px 10px;
      }
      .zxpill {
        font-size: 12px;
        border-radius: 999px;
        padding: 1px 8px;
        background: var(--z-track);
      }
      .obar {
        position: relative;
        height: 8px;
        border-radius: 999px;
        background: var(--z-track);
        overflow: hidden;
        margin: 8px 0 10px;
      }
      .obar i {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 999px;
        background: var(--z-soc-good, #5fb37f);
      }
      .zxpacks {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
        gap: 6px;
        margin-top: 10px;
      }
      .zxpk {
        display: flex;
        justify-content: space-between;
        gap: 6px;
        border: 1px solid var(--z-border);
        border-radius: 8px;
        padding: 4px 8px;
        font-size: 12px;
        white-space: nowrap;
      }
      .zxsoc {
        position: relative;
        padding-left: 40px;
      }
      .zxyax {
        position: absolute;
        left: 0;
        top: 0;
        height: 120px;
        width: 36px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        text-align: right;
        font-size: 11px;
        color: var(--z-muted);
      }
      .zxplot {
        position: relative;
        height: 120px;
        border-bottom: 1px solid var(--z-border);
      }
      .zxplot svg {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
      }
      .zxplot polyline {
        fill: none;
        stroke: var(--z-soc-good, #5fb37f);
        stroke-width: 2px;
        vector-effect: non-scaling-stroke;
      }
      .zxplot polyline.p {
        stroke-dasharray: 5 4;
      }
      .zxlim {
        position: absolute;
        left: 0;
        right: 0;
        border-top: 1px dashed var(--z-border);
      }
      .zxlim span {
        position: absolute;
        right: 2px;
        bottom: 1px;
        font-size: 11px;
        color: var(--z-muted);
      }
      .zxnow {
        position: absolute;
        top: -4px;
        bottom: 0;
        width: 2px;
        background: var(--z-text);
      }
      .zxticks {
        position: relative;
        height: 18px;
        font-size: 11px;
        color: var(--z-muted);
      }
      .zxticks span {
        position: absolute;
        top: 3px;
        transform: translateX(-50%);
        white-space: nowrap;
      }
      .zxlegend {
        display: flex;
        gap: 16px;
        font-size: 12px;
        margin-top: 4px;
      }
      .zxlegend .ln {
        display: inline-block;
        width: 14px;
        border-top: 2px solid var(--z-soc-good, #5fb37f);
        vertical-align: 3px;
        margin-right: 6px;
      }
      .zxlegend .ln.dash {
        border-top-style: dashed;
      }
    `,
  ];
}

// --- editors: plain HA form (ha-form) so the card editor looks like any other card ---

type SchemaItem =
  | { name: string; selector: Record<string, unknown> }
  | { name: string; type: "expandable"; flatten: true; schema: SchemaItem[] };
type Schema = SchemaItem[];

/** The editor's choice what a click on the card does (expand, the panel, nothing). */
function tapItem(
  lang: Lang,
  values: readonly TapAction[] = ["expand", "panel", "none"],
): SchemaItem {
  return {
    name: "tap",
    selector: {
      select: {
        mode: "dropdown",
        options: values.map((value) => ({
          value,
          label: t(lang, `card.opt.tap_${value}`),
        })),
      },
    },
  };
}

abstract class ZephyrEditorBase<C extends { type: string }> extends LitElement {
  @property({ attribute: false }) hass?: HomeAssistant;
  @property({ attribute: false }) config?: C;
  protected abstract schema(): Schema;
  protected abstract label(name: string): string;
  /** What the form shows; the prices card fills in its defaults so the switches match the card. */
  protected data(config: C): C {
    return config;
  }
  /** What is saved; the prices card leaves out what equals its default. */
  protected clean(config: C): C {
    return config;
  }

  protected get uiLang(): Lang {
    return language(this.hass?.locale?.language ?? this.hass?.language);
  }

  protected override render(): TemplateResult {
    if (!this.hass || !this.config) return html``;
    return html`<ha-form
      .hass=${this.hass}
      .data=${this.data(this.config)}
      .schema=${this.schema()}
      .computeLabel=${(s: { name: string }) => this.label(s.name)}
      @value-changed=${(e: CustomEvent<{ value: C }>) =>
        this.dispatchEvent(
          new CustomEvent("config-changed", {
            detail: { config: this.clean(e.detail.value) },
            bubbles: true,
            composed: true,
          }),
        )}
    ></ha-form>`;
  }
}

@element("zephyr-prices-card-editor-body")
export class ZephyrPricesCardEditorBody extends ZephyrEditorBase<PricesCardConfig> {
  /** The switches show what the card does, also for options not set yet. */
  protected override data(c: PricesCardConfig): PricesCardConfig {
    const show = cardShows({ ...c, height: c.height });
    return {
      ...c,
      buttons: c.buttons ?? false,
      lane: show.lane,
      soc: show.soc,
      compact: c.compact ?? false,
      labels: show.labels,
      now_marker: show.now,
      axis: show.axis,
      summary: show.summary,
      legend: show.legend,
      colors: c.colors ?? "price",
      height: c.height ?? 96,
      tap: c.tap ?? "expand",
      sell: c.sell ?? "split",
    };
  }

  /** Only what differs from the default goes into the card's YAML. */
  protected override clean(c: PricesCardConfig): PricesCardConfig {
    const out: Record<string, unknown> = { ...c };
    const base = this.data({
      type: c.type,
      compact: c.compact,
      height: c.height,
    });
    for (const key of Object.keys(base) as (keyof PricesCardConfig)[])
      if (key !== "type" && out[key] === base[key]) delete out[key];
    if (c.compact) {
      for (const key of ["labels", "axis", "summary", "legend", "soc"])
        delete out[key];
      out.compact = true;
    }
    return out as unknown as PricesCardConfig;
  }

  protected schema(): Schema {
    const L = (k: string) => t(this.uiLang, k);
    // Compact turns these off: then their switches would do nothing, so they go.
    const bare = this.config?.compact === true;
    const unless = <T>(item: T): T[] => (bare ? [] : [item]);
    return [
      { name: "title", selector: { text: {} } },
      {
        name: "period",
        selector: {
          select: {
            mode: "dropdown",
            options: [
              { value: "today", label: L("plan.today") },
              { value: "tomorrow", label: L("plan.tomorrow") },
              { value: "both", label: L("plan.both") },
            ],
          },
        },
      },
      tapItem(this.uiLang),
      {
        name: "group_content",
        type: "expandable",
        flatten: true,
        schema: [
          { name: "buttons", selector: { boolean: {} } },
          { name: "lane", selector: { boolean: {} } },
          ...unless({ name: "soc", selector: { boolean: {} } }),
        ],
      },
      {
        name: "group_look",
        type: "expandable",
        flatten: true,
        schema: [
          { name: "compact", selector: { boolean: {} } },
          ...unless({ name: "labels", selector: { boolean: {} } }),
          { name: "now_marker", selector: { boolean: {} } },
          ...unless({ name: "axis", selector: { boolean: {} } }),
          ...unless({ name: "summary", selector: { boolean: {} } }),
          ...unless({ name: "legend", selector: { boolean: {} } }),
          {
            name: "colors",
            selector: {
              select: {
                mode: "dropdown",
                options: [
                  { value: "price", label: L("card.opt.colors_price") },
                  { value: "action", label: L("card.opt.colors_action") },
                  { value: "mono", label: L("card.opt.colors_mono") },
                ],
              },
            },
          },
          {
            name: "sell",
            selector: {
              select: {
                mode: "dropdown",
                options: [
                  { value: "split", label: L("card.opt.sell_split") },
                  { value: "line", label: L("card.opt.sell_line") },
                  { value: "off", label: L("card.opt.sell_off") },
                ],
              },
            },
          },
          {
            name: "height",
            selector: {
              number: {
                min: 60,
                max: 480,
                step: 10,
                unit_of_measurement: "px",
              },
            },
          },
        ],
      },
    ];
  }
  protected label(name: string): string {
    return t(this.uiLang, `card.opt.${name}`);
  }
}

@element("zephyr-sets-card-editor-body")
export class ZephyrSetsCardEditorBody extends ZephyrEditorBase<SetsCardConfig> {
  protected override data(c: SetsCardConfig): SetsCardConfig {
    return { ...c, tap: c.tap ?? "expand" };
  }
  protected override clean(c: SetsCardConfig): SetsCardConfig {
    const out = { ...c };
    if (out.tap === "expand") delete out.tap;
    return out;
  }
  protected schema(): Schema {
    return [
      { name: "title", selector: { text: {} } },
      { name: "packs", selector: { boolean: {} } },
      tapItem(this.uiLang),
    ];
  }
  protected label(name: string): string {
    return t(this.uiLang, `card.opt.${name}`);
  }
}

/** OPDRACHT (idea 27-12, mock B approved): one card with use, sun, battery and grid now, the battery
 * bar with the batteries or the sets, and the next step of the plan. */
@element("zephyr-overview-card-body")
export class ZephyrOverviewCardBody extends ZephyrCardBase {
  @property({ attribute: false }) config: OverviewCardConfig = { type: "" };
  @state() private now?: Now;
  @state() private sets?: SetsView;
  @state() private plan?: PlanView;
  private unsub?: () => Promise<void> | void;
  private subscribing = false;
  private planAt = 0;

  protected get every(): number {
    return SETS_REFRESH_MS;
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    const u = this.unsub;
    this.unsub = undefined;
    void u?.();
  }

  private async subscribe(): Promise<void> {
    if (this.unsub || this.subscribing || !this.hass) return;
    this.subscribing = true;
    try {
      this.unsub = await this.hass.connection.subscribeMessage<SubscribeEvent>(
        (e) => {
          if (e.type === "now") this.now = e.data;
          else this.unsub = undefined;
        },
        { type: "zephyr/subscribe" },
      );
    } finally {
      this.subscribing = false;
    }
  }

  protected async load(): Promise<void> {
    await this.subscribe();
    this.sets = await this.hass!.callWS<SetsView>({ type: "zephyr/sets" });
    if (Date.now() - this.planAt > REFRESH_MS) {
      this.planAt = Date.now();
      this.plan = await this.hass!.callWS<PlanView>({ type: "zephyr/plan" });
    }
  }

  private w(v: number): string {
    return `${numberFormat(this.locale, { maximumFractionDigits: 0 }).format(Math.abs(Math.round(v)))} W`;
  }

  private k(v: number): string {
    return `${numberFormat(this.locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(v)} kWh`;
  }

  private clock(iso: string): string {
    return dateFormat(this.locale, {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: this.timeZone,
    }).format(new Date(iso));
  }

  protected override render(): TemplateResult {
    const n = this.now;
    if (!n)
      return html`<ha-card
        >${this.error ? html`<p class="err">${this.error}</p>` : html`<div class="skel"></div>`}</ha-card
      >`;
    const p = nowFlows(n, "computed").paths;
    const house =
      (p.solar_house ?? 0) + (p.battery_house ?? 0) + (p.grid_house ?? 0);
    const bat = n.battery_w ?? 0;
    const grid = n.grid_w ?? 0;
    const rest = this.plan
      ? solarRestToday(this.plan.quarters ?? [], new Date(), this.timeZone)
      : null;
    const eta = batteryEta(n);
    const sets = this.sets?.sets ?? [];
    const own = this.sets ? setNames(this.sets) : {};
    const next = n.plan?.next;
    const price = n.plan?.price_now?.import;
    const showNext = this.config.next !== false && next;
    const dir = (v: number, a: string, b: string) =>
      Math.abs(v) < 5 ? "" : v > 0 ? a : b;
    const pct = (v: number) => `${Math.round(v)} %`;
    return html`<ha-card>
      ${this.config.title ? html`<h2>${this.config.title}</h2>` : nothing}
      <div class="ogrid">
        <div>
          <span class="k">${this.tr("card.ov_use")}</span>
          <span class="v use">${this.w(house)}</span>
        </div>
        <div>
          <span class="k">${this.tr("card.ov_sun")}</span>
          <span class="v sun">${this.w(n.solar_w ?? 0)}</span>
          ${rest != null && rest >= 0.05 ? html`<span class="s">${this.tr("card.ov_sun_rest", { kwh: this.k(rest) })}</span>` : nothing}
        </div>
        <div>
          <span class="k">${this.tr("card.ov_battery")}</span>
          <span class="v ${dir(bat, "chg", "del")}">${this.w(bat)}</span>
          <span class="s"
            >${Math.abs(bat) < 5 ? this.tr("card.idle") : this.tr(bat > 0 ? "card.charging" : "card.delivering")}</span
          >
        </div>
        <div>
          <span class="k">${this.tr("card.ov_grid")}</span>
          <span class="v ${dir(grid, "imp", "exp")}">${this.w(grid)}</span>
          <span class="s"
            >${Math.abs(grid) < 5 ? "" : this.tr(grid > 0 ? "card.ov_import" : "card.ov_export")}</span
          >
        </div>
      </div>
      <div class="osep"></div>
      <div class="orow">
        <span
          >${this.tr("card.ov_battery")} ·
          ${sets.length > 1 ? html`${this.tr("card.ov_sets", { n: sets.length })} · ` : nothing}${n.capacity_kwh != null ? this.k(n.capacity_kwh) : ""}</span
        >
        <span
          >${n.soc != null ? html`<b class="soc">${pct(n.soc)}</b>` : "–"}${
            eta
              ? html` ·
                ${this.tr(eta.kind === "empty" ? "card.ov_empty_at" : "card.ov_full_at", { time: this.clock(new Date(Date.now() + eta.minutes * 60_000).toISOString()) })}`
              : nothing
          }</span
        >
      </div>
      <div class="obar">
        <i style="width:${Math.max(0, Math.min(100, n.soc ?? 0))}%"></i>
        <span class="omin" style="left:${n.min_soc}%"></span>
      </div>
      ${
        sets.length > 1
          ? sets.map(
              (s) =>
                html`<div class="oset">
                  <span
                    >${own[s.number] ?? this.tr("sets.set", { n: s.number })}</span
                  >
                  <span
                    >${s.soc != null ? pct(s.soc) : "–"}${
                      s.power_w != null && Math.abs(s.power_w) >= 5
                        ? html` ·
                            <span class=${s.power_w > 0 ? "chg" : "del"}
                              >${this.w(s.power_w)}</span
                            >`
                        : nothing
                    }</span
                  >
                  <div class="obar thin">
                    <i
                      style="width:${Math.max(0, Math.min(100, s.soc ?? 0))}%"
                    ></i>
                  </div>
                </div>`,
            )
          : sets.length === 1 && sets[0].packs.length > 1
            ? html`<div class="ochips">
                ${sets[0].packs.map((pk) => html`<span class="ochip">A${pk.number} <b>${pct(pk.soc)}</b></span>`)}
              </div>`
            : nothing
      }
      ${
        showNext
          ? html`<div class="onext">
              <span class="muted">${this.tr("card.ov_next")}</span>
              <span
                ><b
                  >${this.clock(next.start)} ·
                  ${this.tr(`card.ov_act_${next.action}`)}</b
                >${
                  price != null
                    ? html`<span class="muted">
                        ·
                        ${this.tr("card.ov_price_now", { price: numberFormat(this.locale, { style: "currency", currency: "EUR" }).format(price) })}</span
                      >`
                    : nothing
                }</span
              >
            </div>`
          : nothing
      }
    </ha-card>`;
  }

  static override styles = [
    ...ZephyrCardBase.styles,
    css`
      .ogrid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 12px 16px;
      }
      .ogrid div {
        display: flex;
        flex-direction: column;
        min-width: 0;
      }
      .k {
        color: var(--z-muted);
        font-size: 13px;
      }
      .v {
        font-family: var(--z-font-head);
        font-size: 22px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
        line-height: 1.15;
      }
      .s {
        color: var(--z-muted);
        font-size: 12px;
      }
      .use {
        color: var(--z-charge);
      }
      .sun {
        color: var(--z-solar);
      }
      .chg {
        color: var(--z-charge);
      }
      .del {
        color: var(--z-deliver);
      }
      .imp {
        color: var(--z-import);
      }
      .exp {
        color: var(--z-export);
      }
      .soc {
        color: var(--z-export);
      }
      .osep {
        border-top: 1px solid var(--z-border);
        margin: 14px 0 10px;
      }
      .orow,
      .oset,
      .onext {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: 10px;
        font-variant-numeric: tabular-nums;
      }
      .oset {
        flex-wrap: wrap;
        margin-top: 6px;
        font-size: 14px;
      }
      .obar {
        position: relative;
        height: 8px;
        border-radius: 5px;
        background: var(--z-track);
        margin: 8px 0 10px;
        overflow: hidden;
        flex-basis: 100%;
      }
      .obar.thin {
        height: 6px;
        margin: 3px 0 0;
      }
      .obar i {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 5px;
        background: var(--z-export);
      }
      .omin {
        position: absolute;
        top: 0;
        bottom: 0;
        width: 2px;
        background: var(--z-muted);
      }
      .ochips {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(64px, 1fr));
        gap: 6px;
      }
      .ochip {
        border: 1px solid var(--z-border);
        border-radius: 8px;
        padding: 3px 0;
        text-align: center;
        font-size: 12px;
        color: var(--z-muted);
      }
      .ochip b {
        color: var(--z-text);
        font-weight: 600;
      }
      .onext {
        margin-top: 10px;
        font-size: 13px;
        white-space: nowrap;
      }
      .skel {
        height: 180px;
      }
    `,
  ];
}

@element("zephyr-overview-card-editor-body")
export class ZephyrOverviewCardEditorBody extends ZephyrEditorBase<OverviewCardConfig> {
  protected schema(): Schema {
    return [
      { name: "title", selector: { text: {} } },
      { name: "next", selector: { boolean: {} } },
    ];
  }
  protected override data(config: OverviewCardConfig): OverviewCardConfig {
    return { ...config, next: config.next !== false };
  }
  protected label(name: string): string {
    return t(this.uiLang, `card.opt.${name}`);
  }
}

/** The rows of the card *ZEPHYR nu*: the panel's seven, or only those where something flows
 * (groups left empty drop out). */
export function nowCardRows(
  paths: Record<string, number>,
  hideZero: boolean,
): NowRow[][] {
  const groups = nowRows(paths);
  if (!hideZero) return groups;
  return groups
    .map((g) => g.filter((r) => r.w >= NOW_ROW_MIN_W))
    .filter((g) => g.length);
}

/** Mock 28-12: the card *Nu* of the panel on a dashboard, optionally without the 0 W rows. */
@element("zephyr-now-card-body")
export class ZephyrNowCardBody extends ZephyrCardBase {
  @property({ attribute: false }) config: NowCardConfig = { type: "" };
  @state() private now?: Now;
  /** Room for the widest recent values. */
  private readonly steady = new Steady();
  private unsub?: () => Promise<void> | void;
  private subscribing = false;

  protected get every(): number {
    return SETS_REFRESH_MS;
  }

  override disconnectedCallback(): void {
    super.disconnectedCallback();
    const u = this.unsub;
    this.unsub = undefined;
    void u?.();
  }

  /** Live from the subscription; the timer only renews it when HA dropped it. */
  protected async load(): Promise<void> {
    if (this.unsub || this.subscribing || !this.hass) return;
    this.subscribing = true;
    try {
      this.unsub = await this.hass.connection.subscribeMessage<SubscribeEvent>(
        (e) => {
          if (e.type === "now") this.now = e.data;
          else this.unsub = undefined;
        },
        { type: "zephyr/subscribe" },
      );
    } finally {
      this.subscribing = false;
    }
  }

  private w(v: number): string {
    return `${numberFormat(this.locale, { maximumFractionDigits: 0 }).format(Math.round(v))} W`;
  }

  protected override render(): TemplateResult {
    const n = this.now;
    const c = this.config;
    const tap = c.tap === "none" ? "none" : "panel";
    if (!n)
      return html`<ha-card
        >${this.error ? html`<p class="err">${this.error}</p>` : html`<div class="skel"></div>`}</ha-card
      >`;
    const action = n.action ?? "standby";
    const battery = nowBattery(n);
    const power =
      battery !== null && Math.abs(battery) >= 10
        ? this.w(Math.abs(battery)).replace(" ", "\u00a0")
        : "";
    const title = n.action
      ? this.tr(`action.${action}`)
      : this.tr("now.waiting");
    const showPower = Boolean(n.action && power);
    const powerRoom = showPower ? this.steady.widest("power", power) : "";
    const titleRoom = this.steady.widest(
      "title",
      showPower ? `${title} · ${power}` : title,
    );
    const groups =
      n.grid_w !== null
        ? nowCardRows(nowFlows(n, "computed").paths, c.hide_zero === true)
        : [];
    const p1 = n.grid_w !== null ? p1Display(n.grid_w, this.locale) : null;
    const p1Label = p1 ? this.tr(`now.p1_${p1.kind}`) : "";
    const showNote = c.note !== false;
    const airco = showNote
      ? aircoLine(n.excluded, this.uiLang, this.locale)
      : null;
    const note = showNote ? nowNote(n.reason_code) : "hide";
    return html`<ha-card
      class=${tap === "none" ? "" : "tap"}
      @click=${(e: Event) => {
        if (!e.composedPath().some((el) => el instanceof HTMLDialogElement))
          this.tapCard(tap);
      }}
    >
      <div class="nlabel">
        <span class="dot" style="background:${actionFill(action)}"></span
        >${c.title ?? this.tr("now.title")}
      </div>
      <div class="ntop">
        <b class="nbig steady-title" data-room=${titleRoom}
          ><span
            >${title}${showPower ? html` · <span class="steady" data-room=${powerRoom}>${power}</span>` : nothing}</span
          ></b
        >
        ${
          p1
            ? html`<div class="p1 ${p1.kind}">
                <strong
                  class="steady"
                  data-room=${this.steady.widest("p1", p1.text)}
                  >${p1.text}</strong
                >
                <span
                  class="steady"
                  data-room=${this.steady.widest("p1_label", p1Label)}
                  >${p1Label}</span
                >
              </div>`
            : nothing
        }
      </div>
      ${
        groups.length
          ? html`<table class="nowrows">
              ${groups.map(
                (g, i) =>
                  html`<tbody class=${i ? "out" : ""}>
                    ${g.map((r) => this.row(r))}
                  </tbody>`,
              )}
            </table>`
          : nothing
      }
      ${
        airco
          ? html`<p class=${airco.allowed ? "airco allowed" : "airco"}>
              ${airco.text}${airco.detail ? html`<span class="adetail">${airco.detail}</span>` : nothing}
            </p>`
          : nothing
      }
      ${
        note !== "hide" && n.reason
          ? html`<p class=${note === "warn" ? "nownote warn" : "nownote"}>
              ${n.reason[this.uiLang]}
            </p>`
          : nothing
      }
    </ha-card>`;
  }

  private row(r: NowRow): TemplateResult {
    return html`<tr class=${r.w >= NOW_ROW_MIN_W ? "" : "zero"}>
      <th scope="row">
        <span class="sw" style="background:${NOW_COLOUR[r.from]}"></span
        >${this.tr(`house.src_${r.from}`)} → ${this.tr(`house.dst_${r.to}`)}
      </th>
      <td>${this.w(r.w)}</td>
    </tr>`;
  }

  static override styles = [
    ...ZephyrCardBase.styles,
    steadyStyles,
    css`
      ha-card {
        padding: 14px 16px;
      }
      .nlabel {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: var(--z-muted);
      }
      .dot {
        width: 9px;
        height: 9px;
        border-radius: 50%;
        flex: none;
      }
      .ntop {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        gap: 12px;
        margin: 6px 0 10px;
      }
      .nbig {
        font-family: var(--z-font-head);
        font-size: 24px;
        line-height: 1.2;
      }
      .p1 {
        flex: none;
        text-align: right;
        line-height: 1.15;
        white-space: nowrap;
      }
      .p1 strong {
        display: grid;
        font-family: var(--z-font-head);
        font-size: 20px;
        font-variant-numeric: tabular-nums;
      }
      .p1 span {
        font-size: 12px;
        color: var(--z-muted);
      }
      .p1.import strong {
        color: var(--z-import);
      }
      .p1.export strong {
        color: var(--z-export);
      }
      .nowrows {
        width: 100%;
        border-collapse: collapse;
        font-variant-numeric: tabular-nums;
        font-size: 14px;
      }
      .nowrows th {
        text-align: left;
        font-weight: 400;
        padding: 2px 0;
        white-space: nowrap;
      }
      .nowrows td {
        text-align: right;
        padding: 2px 0;
        white-space: nowrap;
      }
      .nowrows tbody.out tr:first-child th,
      .nowrows tbody.out tr:first-child td {
        border-top: 1px solid var(--z-border);
        padding-top: 6px;
      }
      .nowrows tbody:not(.out) tr:last-child th,
      .nowrows tbody:not(.out) tr:last-child td {
        padding-bottom: 6px;
      }
      .nowrows tr.zero {
        color: var(--z-muted);
        opacity: 0.75;
      }
      .nowrows .sw {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 2px;
        margin-right: 8px;
      }
      .airco {
        margin: 10px 0 0;
        font-size: 14px;
        font-weight: 600;
        line-height: 1.5;
      }
      .airco.allowed {
        font-weight: 400;
        color: var(--z-muted);
      }
      .airco .adetail {
        display: block;
        font-size: 13px;
        font-weight: 400;
        color: var(--z-muted);
      }
      .nownote {
        margin: 10px 0 0;
        font-size: 13px;
        color: var(--z-muted);
      }
      .nownote.warn {
        color: var(--z-warn-text);
      }
      .skel {
        height: 220px;
        border-radius: 12px;
        background: var(--z-track);
      }
    `,
  ];
}

/** The colour of the source, so each group of rows has one colour (as in the panel). */
const NOW_COLOUR: Record<NowSource, string> = {
  sun: "var(--z-solar)",
  grid: "var(--z-import)",
  batt: "var(--z-deliver)",
};

@element("zephyr-now-card-editor-body")
export class ZephyrNowCardEditorBody extends ZephyrEditorBase<NowCardConfig> {
  protected schema(): Schema {
    return [
      { name: "title", selector: { text: {} } },
      { name: "hide_zero", selector: { boolean: {} } },
      { name: "note", selector: { boolean: {} } },
      // No larger view: the card already shows everything (mock 28-12).
      tapItem(this.uiLang, ["panel", "none"]),
    ];
  }
  protected override data(c: NowCardConfig): NowCardConfig {
    return {
      ...c,
      hide_zero: c.hide_zero === true,
      note: c.note !== false,
      tap: c.tap ?? "panel",
    };
  }
  protected override clean(c: NowCardConfig): NowCardConfig {
    const out = { ...c };
    if (!out.hide_zero) delete out.hide_zero;
    if (out.note !== false) delete out.note;
    if (out.tap === "panel") delete out.tap;
    return out;
  }
  protected label(name: string): string {
    return t(this.uiLang, `card.opt.${name}`);
  }
}
