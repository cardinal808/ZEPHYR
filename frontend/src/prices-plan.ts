// Card "Prijzen en plan" (SPEC-ui §4.2, design A, approved 26-11).
import { element } from "./define";
import {
  LitElement,
  css,
  html,
  nothing,
  svg,
  type PropertyValues,
  type TemplateResult,
} from "lit";
import { property, state } from "lit/decorators.js";

import { clock, day, euro, kwh, numberFormat, percent, watts } from "./format";
import { t, type Lang } from "./i18n";
import {
  bandColor,
  bands,
  priceBands,
  forecastDays,
  forecastMode,
  forecastPaths,
  withForecastTail,
  dayKey,
  bar,
  currentIndex,
  dayOf,
  dayOffset,
  forceChargeLine,
  pastSocLines,
  days,
  quartersOf,
  scale,
  socPoints,
  spreadPct,
  cents,
  spreadGain,
  type DaySpread,
  type ForecastSlot,
  sunLane,
  sunTotals,
  stats,
  ticks,
  type Period,
  type PlanView,
  type PriceStats,
  type Quarter,
  negativeAhead,
  runBars,
  type RunInput,
  flexAt,
  flexBars,
  type FlexBlock,
  flexBattery,
  flexVia,
} from "./plan";
import { actionFill } from "./theme";
import { sellLines } from "./price-hours";

const PERIOD_KEY = "zephyr.period";
const SELL_KEY = "zephyr.sell_view";

/** How the export price shows in the price chart (mock 31-12): the lower part of each bar
 * (`split`, default), a light line over the bars (`line`), or not at all. */
export type SellView = "split" | "line" | "off";

export function storedSellView(): SellView {
  try {
    const v = window.localStorage.getItem(SELL_KEY);
    return v === "line" || v === "off" ? v : "split";
  } catch {
    return "split";
  }
}

/** The part of a bar that is the export price: from 0 to the export price, capped at the import
 * price. Null when there is no positive export price under a positive import price to show. */
export function sellPart(
  buy: number | null,
  sell: number | null,
): { value: number; over: boolean } | null {
  if (buy === null || sell === null || buy <= 0 || sell <= 0) return null;
  return { value: Math.min(sell, buy), over: sell >= buy };
}
/** Hours as a short number (1, 1,5). */
const numberText = (v: number, locale: string): string =>
  numberFormat(locale, { maximumFractionDigits: 2 }).format(v);

/** Experimental (*Experimental* in Settings): the 72 hours view with the forecast after the plan. */
export const PLAN72_KEY = "zephyr.exp.plan72";
export function plan72On(): boolean {
  try {
    return window.localStorage.getItem(PLAN72_KEY) === "1";
  } catch {
    return false;
  }
}

const PERIODS: [Period, string][] = [
  ["today", "plan.today"],
  ["tomorrow", "plan.tomorrow"],
  ["both", "plan.both"],
  ["all", "plan.all"],
];

export function storedPeriod(): Period {
  try {
    const value = window.localStorage.getItem(PERIOD_KEY);
    return value === "tomorrow" || value === "both" || value === "all"
      ? value
      : "today";
  } catch {
    return "today";
  }
}

/** Options of the dashboard card (OPDRACHT-ui-prijskaart-opties); missing = as before. */
export interface CardOpts {
  title?: string;
  lane?: boolean;
  /** Buttons today / tomorrow / 48 h under the chart. */
  buttons?: boolean;
  labels?: boolean;
  now_marker?: boolean;
  axis?: boolean;
  soc?: boolean;
  summary?: boolean;
  legend?: boolean;
  colors?: "price" | "action" | "mono";
  compact?: boolean;
  height?: number;
  /** How the export price shows (mock 31-12); missing = `split`. */
  sell?: SellView;
}

/** What the card shows, from its options: `compact` turns labels, axis, summary and legend off,
 * and a very low card (under 80 px) has no labels unless asked. */
export function cardShows(o: CardOpts): {
  labels: boolean;
  now: boolean;
  axis: boolean;
  soc: boolean;
  summary: boolean;
  legend: boolean;
  lane: boolean;
} {
  const bare = o.compact === true;
  // A very low card has no room for labels; the default height (96 px) keeps them.
  const low = (o.height ?? 96) < 80;
  return {
    labels: bare ? false : (o.labels ?? !low),
    now: o.now_marker ?? true,
    axis: bare ? false : (o.axis ?? false),
    soc: bare ? (o.soc ?? false) : (o.soc ?? true),
    summary: bare ? false : (o.summary ?? true),
    legend: bare ? false : (o.legend ?? false),
    lane: o.lane ?? true,
  };
}

/** Labels that would sit on each other (or on *now*) are dropped: the lowest/highest of a day
 * keeps its place, a later one within `gap` % of a kept one goes. */
export function spacedMarks<T extends { i: number }>(
  marks: T[],
  n: number,
  now: number,
  gap = 12,
): T[] {
  const kept: T[] = [];
  const at = (i: number) => ((i + 0.5) / n) * 100;
  for (const m of marks) {
    if (now >= 0 && Math.abs(at(m.i) - at(now)) < gap / 2) continue;
    if (kept.some((k) => Math.abs(at(k.i) - at(m.i)) < gap)) continue;
    kept.push(m);
  }
  return kept;
}

@element("zephyr-prices-plan")
export class ZephyrPricesPlan extends LitElement {
  /** The supplier when the markup on purchase is missing (not published, not filled in); else null. */
  @property({ attribute: false }) missingMarkup: string | null = null;
  /** OPDRACHT-ui-gedeelde-automaat §3: names of the consumers on the sets' breaker. */
  @property() breakerNames = "";
  @property({ attribute: false }) view?: PlanView;
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property() timeZone = "UTC";
  @property({ type: Boolean }) narrow = false;
  /** Planned appliance runs, drawn as bars under the solar lane (B36). */
  @property({ attribute: false }) runs: RunInput[] = [];

  /** Dashboard card (zephyr-prices-card): compact, without the panel's notes and day cells. */
  @property({ type: Boolean }) embedded = false;
  @property({ attribute: false }) opts: CardOpts = {};
  /** Chosen period; the panel keeps it, so the cards below follow it too. */
  @property({ attribute: false }) period: Period = storedPeriod();
  /** The panel's own choice for the export price (the card takes it from its options). */
  @state() private sellView: SellView = storedSellView();
  @state() private sel: number | null = null;
  /** The (i) on the chart: what the bars, the dashed line and the band of the forecast mean. */
  @state() private fcInfo = false;

  private scrolledFor = "";

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  private pick(period: Period): void {
    this.period = period;
    this.dispatchEvent(
      new CustomEvent<Period>("zephyr-period", {
        detail: period,
        bubbles: true,
        composed: true,
      }),
    );
    this.sel = null;
    this.scrolledFor = "";
    try {
      window.localStorage.setItem(PERIOD_KEY, period);
    } catch {
      // Private mode or blocked storage: the choice just is not remembered.
    }
  }

  protected override updated(_changed: PropertyValues<this>): void {
    // On a narrow screen the chart scrolls; start 2 hours before now (SPEC-ui §2).
    const wrap = this.renderRoot.querySelector<HTMLElement>(".scroll");
    const quarters = this.visible();
    const key = `${this.period}|${this.view?.now ?? ""}`;
    if (
      !wrap ||
      wrap.scrollWidth <= wrap.clientWidth ||
      this.scrolledFor === key
    )
      return;
    this.scrolledFor = key;
    const now = currentIndex(quarters);
    if (now > 0)
      wrap.scrollLeft =
        (Math.max(0, now - 8) / quarters.length) * wrap.scrollWidth;
  }

  private visible(): Quarter[] {
    if (!this.view) return [];
    const period = this.shownPeriod();
    return quartersOf(
      period === "all" ? this.allQuarters() : this.view.quarters,
      period,
      this.timeZone,
    );
  }

  /** The forecast quarters to draw: the planned ones, and with 72 hours also the tail after them. */
  private forecastSlots(): ForecastSlot[] {
    const f = this.view?.price_forecast;
    if (!f) return [];
    return plan72On() ? [...f.slots, ...(f.tail ?? [])] : f.slots;
  }

  /** The plan's quarters, and (experimental 72 hours) after them the forecast. */
  private allQuarters(): Quarter[] {
    if (!this.view) return [];
    if (plan72On())
      return withForecastTail(this.view.quarters, this.forecastSlots());
    // Without the experiment: today and tomorrow only, also when the plan sends a third day.
    const two = days(this.view.quarters, this.timeZone).slice(0, 2);
    return this.view.quarters.filter((q) =>
      two.includes(dayKey(q.start, this.timeZone)),
    );
  }

  /** *Alles* only when the plan runs past tomorrow; else it shows as 48 hours. */
  private shownPeriod(): Period {
    return this.period === "all" && !this.hasMoreDays() ? "both" : this.period;
  }

  private hasMoreDays(): boolean {
    return !!this.view && days(this.allQuarters(), this.timeZone).length > 2;
  }

  /** The period buttons, *Alles* only when there is a third day. */
  private sellMode(): SellView {
    return this.embedded ? (this.opts.sell ?? "split") : this.sellView;
  }

  private pickSell(v: SellView): void {
    this.sellView = v;
    try {
      window.localStorage.setItem(SELL_KEY, v);
    } catch {
      // private mode: only for this view
    }
  }

  /** The panel's choice under the legend: the export price as part of the bar, a line, or off. */
  private renderSellChoice(): TemplateResult {
    const opts: [SellView, string][] = [
      ["split", "plan.sell_split"],
      ["line", "plan.sell_line"],
      ["off", "plan.sell_off"],
    ];
    return html`<div
      class="sellpick"
      role="group"
      aria-label=${this.tr("plan.sell_view")}
    >
      <span class="muted">${this.tr("plan.sell_view")}</span>
      ${opts.map(
        ([v, key]) =>
          html`<button
            type="button"
            class=${this.sellView === v ? "on" : ""}
            aria-pressed=${this.sellView === v ? "true" : "false"}
            @click=${() => this.pickSell(v)}
          >
            ${this.tr(key)}
          </button>`,
      )}
    </div>`;
  }

  private periods(): [Period, string][] {
    return PERIODS.filter(([p]) => p !== "all" || this.hasMoreDays()).map(
      ([p, key]): [Period, string] =>
        p === "all" && plan72On() ? [p, "plan.all72"] : [p, key],
    );
  }

  protected override render(): TemplateResult {
    const view = this.view;
    if (!view) {
      return html`<section class="card">
        <div class="skeleton" aria-hidden="true"></div>
      </section>`;
    }
    const quarters = this.visible();
    const todayQs = dayOf(view.quarters, 0, this.timeZone);
    const tomorrowQs = dayOf(view.quarters, 1, this.timeZone);
    const today = stats(todayQs);
    const tomorrow = stats(tomorrowQs);
    const now = currentIndex(view.quarters);
    const nowQ = now >= 0 ? view.quarters[now] : undefined;
    const title =
      this.period === "today"
        ? "plan.title_today"
        : this.period === "tomorrow"
          ? "plan.title_tomorrow"
          : this.shownPeriod() === "all"
            ? plan72On()
              ? "plan.title_all72"
              : "plan.title_all"
            : "plan.title_both";
    if (this.embedded) return this.renderEmbedded(view, quarters);
    return html`<section class="card" aria-label=${this.tr("plan.title")}>
      <div class="head">
        <h2>
          ${this.tr("plan.title")} · ${this.tr(title)}
          ${
            view.price_forecast?.slots.length
              ? html`<button
                  type="button"
                  class=${this.fcInfo ? "info on" : "info"}
                  aria-expanded=${this.fcInfo ? "true" : "false"}
                  aria-label=${this.tr("plan.fc_info_label")}
                  @click=${() => (this.fcInfo = !this.fcInfo)}
                >
                  i
                </button>`
              : nothing
          }
        </h2>
        <div class="tabs" role="group" aria-label=${this.tr("plan.period")}>
          ${this.periods().map(
            ([period, key]) =>
              html`<button
                type="button"
                class=${this.shownPeriod() === period ? "on" : ""}
                aria-pressed=${this.shownPeriod() === period ? "true" : "false"}
                @click=${() => this.pick(period)}
              >
                ${this.tr(key)}
              </button>`,
          )}
        </div>
      </div>
      ${this.fcInfo ? this.forecastInfo(view) : nothing}
      <div class="prices">
        ${
          this.shownPeriod() === "all" && plan72On()
            ? html`${this.statCell(todayQs, today, "plan.today")}
              ${
                !tomorrow && view.price_forecast?.mode === "use"
                  ? (this.thirdDayCell(1, "plan.tomorrow") as TemplateResult)
                  : this.statCell(tomorrowQs, tomorrow, "plan.tomorrow", true)
              }
              ${this.thirdDayCell()}`
            : html`<div class="cell now">
                  <span class="cap"
                    >${this.tr("plan.now", { time: nowQ ? clock(nowQ.start, this.locale, this.timeZone) : "–" })}</span
                  >
                  <span class="value"
                    >${nowQ?.buy != null ? euro(nowQ.buy, this.locale) : "–"}</span
                  >
                  <span class="sub">${this.tr("plan.per_kwh")}</span>
                </div>
                ${this.statCell(todayQs, today, "plan.today")}
                ${
                  !tomorrow && view.price_forecast?.mode === "use"
                    ? (this.thirdDayCell(1, "plan.tomorrow") as TemplateResult)
                    : this.statCell(tomorrowQs, tomorrow, "plan.tomorrow", true)
                }`
        }
      </div>
      ${this.notes(view, tomorrow)}${this.forecastNotes(view, quarters)}
      ${quarters.length ? this.chart(quarters) : html`<p class="empty">${this.tr("plan.no_quarters")}</p>`}
      ${this.legend(quarters)} ${this.renderSellChoice()}
    </section>`;
  }

  /** The dashboard card (mock 04-12): a header with the price now (and optionally the buttons
   * today / tomorrow / 48 h on the right), a low chart without axes, a thin lane. */
  private renderEmbedded(view: PlanView, quarters: Quarter[]): TemplateResult {
    const now = currentIndex(view.quarters);
    const nowQ = now >= 0 ? view.quarters[now] : undefined;
    const today = stats(dayOf(view.quarters, 0, this.timeZone));
    const tomorrow = stats(dayOf(view.quarters, 1, this.timeZone));
    const range = (st: PriceStats | null) =>
      st
        ? `${euro(st.min.buy as number, this.locale)} – ${euro(st.max.buy as number, this.locale)}`
        : null;
    const title = this.opts.title ?? this.tr("card.prices_short");
    const show = cardShows(this.opts);
    const buttons = this.opts.buttons
      ? html`<div
          class="cbuttons"
          role="group"
          aria-label=${this.tr("plan.period")}
        >
          ${this.periods().map(
            ([period, key]) =>
              html`<button
                type="button"
                class=${this.shownPeriod() === period ? "on" : ""}
                aria-pressed=${this.shownPeriod() === period ? "true" : "false"}
                @click=${() => this.pick(period)}
              >
                ${this.tr(key)}
              </button>`,
          )}
        </div>`
      : nothing;
    return html`<section
      class="card embedded compact"
      aria-label=${title || this.tr("card.prices_short")}
    >
      <div class="chead">
        <div class="ctop">
          <span
            >${title ? html`<b class="ctitle">${title}</b>` : nothing}
            <span class="cmuted">${this.tr("card.now_short")}</span>
            <b class="cnow"
              >${nowQ?.buy != null ? euro(nowQ.buy, this.locale) : "–"}</b
            ></span
          >
          ${buttons}
        </div>
        ${
          show.summary
            ? html`<span class="cmuted cranges"
                >${today ? html`${this.tr("card.today_short")} <b>${range(today)}</b>` : nothing}
                ${today ? " · " : ""}${this.tr("card.tomorrow_short")}
                <b>${range(tomorrow) ?? this.tr("card.tomorrow_at")}</b></span
              >`
            : nothing
        }
      </div>
      ${quarters.length ? this.chart(quarters) : html`<p class="empty">${this.tr("plan.no_quarters")}</p>`}
      ${show.legend ? this.legend(quarters) : nothing}
    </section>`;
  }

  private spreadText(s: PriceStats): string {
    const high = s.max.buy as number;
    const pct = spreadPct(s.avg, high);
    // Around zero or below a percentage says nothing: then the difference in euro.
    return pct === null
      ? this.tr("plan.spread", { value: euro(high - s.avg, this.locale) })
      : this.tr("plan.spread", { value: `${pct} %` });
  }

  private spreadTitle(sp: DaySpread): string {
    const lines = [
      this.tr("plan.spread2_how", {
        n: sp.n,
        kwh: kwh(sp.kwh, this.locale),
        high: euro(sp.high_avg, this.locale),
        low: euro(sp.low_avg, this.locale),
        diff: cents(sp.diff, this.locale),
      }),
      this.tr("plan.spread2_pays", { be: cents(sp.break_even, this.locale) }),
      this.tr(spreadGain(sp) >= 0 ? "plan.spread2_gain" : "plan.spread2_loss", {
        eur: euro(Math.abs(spreadGain(sp)), this.locale),
        kwh: kwh(sp.kwh, this.locale),
      }),
      this.tr("plan.spread2_later"),
    ];
    if (sp.market_pct != null)
      lines.push(
        this.tr("plan.spread2_market", { pct: Math.round(sp.market_pct) }),
      );
    return lines.join("\n");
  }

  /** 72 hours: the day after tomorrow, from the plan's estimate or the forecast (low – high, mean). */
  private thirdDayCell(
    offset = 2,
    label = "plan.day_after",
  ): TemplateResult | typeof nothing {
    const qs = dayOf(this.allQuarters(), offset, this.timeZone);
    // Every quarter of that day is indicative: take them all (stats() skips indicative ones).
    const st = stats(qs.map((q) => ({ ...q, indicative: false })));
    if (!qs.length || !st) return nothing;
    const name = this.view?.price_forecast?.source?.name ?? "";
    return html`<div class="cell third">
      <span class="cap"
        >${this.tr(label)} ·
        ${day(qs[0].start, this.locale, this.timeZone)}</span
      >
      <span class="value"
        >${euro(st.min.buy as number, this.locale)} –
        ${euro(st.max.buy as number, this.locale)}</span
      >
      <span class="sub"
        >${this.tr("plan.stats", {
          avg: euro(st.avg, this.locale),
          low: clock(st.min.start, this.locale, this.timeZone),
          high: clock(st.max.start, this.locale, this.timeZone),
        })}</span
      >
      <span class="sub">${this.tr("plan.day_after_source", { name })}</span>
    </div>`;
  }

  private statCell(
    quarters: Quarter[],
    s: PriceStats | null,
    label: string,
    tomorrow = false,
  ): TemplateResult {
    const dayLabel = quarters.length
      ? day(quarters[0].start, this.locale, this.timeZone)
      : "";
    if (!s) {
      return html`<div class="cell">
        <span class="cap">${this.tr(label)} · ${dayLabel}</span>
        <span class="value small">${this.tr("plan.unknown")}</span>
        <span class="sub">${tomorrow ? this.tr("plan.expected_at") : ""}</span>
      </div>`;
    }
    const known =
      tomorrow && this.view?.tomorrow_known_at
        ? ` · ${this.tr("plan.known_at", { time: clock(this.view.tomorrow_known_at, this.locale, this.timeZone) })}`
        : "";
    return html`<div class="cell">
      <span class="cap">${this.tr(label)} · ${dayLabel}</span>
      ${(() => {
        const sp = this.view?.spread?.[tomorrow ? "tomorrow" : "today"] ?? null;
        const range = html`${euro(s.min.buy as number, this.locale)} –
        ${euro(s.max.buy as number, this.locale)}`;
        // OPDRACHT-ui-prijsverschil-maat: an amount with the threshold, under the prices.
        if (sp)
          return html`<span class="value">${range}</span>
            <span
              class="spread2 ${sp.pays ? "pays" : ""}"
              title=${this.spreadTitle(sp)}
              >${this.tr("plan.spread2", { diff: cents(sp.diff, this.locale) })}<span
                class="th"
              >
                ·
                ${this.tr("plan.spread2_from", { be: cents(sp.break_even, this.locale) })}</span
              ></span
            >`;
        return html`<span class="value"
          >${range}<span class="spread" title=${this.tr("plan.spread_title")}
            >${this.spreadText(s)}</span
          ></span
        >`;
      })()}
      <span class="sub"
        >${this.tr("plan.stats", {
          avg: euro(s.avg, this.locale),
          low: clock(s.min.start, this.locale, this.timeZone),
          high: clock(s.max.start, this.locale, this.timeZone),
        })}${known}</span
      >
      ${this.sunLine(quarters, tomorrow)}
    </div>`;
  }

  /** Solar of the day: tomorrow expected, today measured so far plus expected, with what is still to come (02-12). */
  private sunLine(
    quarters: Quarter[],
    tomorrow: boolean,
  ): TemplateResult | typeof nothing {
    const sun = sunTotals(quarters);
    if (!sun) return nothing;
    return html`<span class="sub sun"
      ><span class="dot"></span>${this.tr(
        tomorrow ? "plan.sun_day" : "plan.sun_today",
        {
          kwh: kwh(sun.total, this.locale),
        },
      )}${
        !tomorrow && sun.rest > 0.05 && sun.rest < sun.total - 0.05
          ? ` · ${this.tr("plan.sun_rest", { kwh: kwh(sun.rest, this.locale) })}`
          : ""
      }</span
    >`;
  }

  private notes(
    view: PlanView,
    tomorrow: PriceStats | null,
  ): TemplateResult | typeof nothing {
    const notes: TemplateResult[] = [];
    // OPDRACHT-ui-opslag-niet-gepubliceerd: without the markup on purchase the prices are too low.
    if (this.missingMarkup !== null)
      notes.push(
        html`<p class="note warn">
          ${this.tr("plan.markup_missing", { supplier: this.missingMarkup })}
          <button
            type="button"
            class="link"
            @click=${() => this.dispatchEvent(new CustomEvent("zephyr-open-settings", { detail: "tariffs", bubbles: true, composed: true }))}
          >
            ${this.tr("plan.markup_missing_link")}
          </button>
        </p>`,
      );
    const forced = forceChargeLine(view, Date.now(), this.timeZone);
    if (forced && view.force_charge)
      notes.push(
        html`<p
          class="note forced"
          title=${this.tr("plan.force_since", { time: clock(view.force_charge, this.locale, this.timeZone) })}
        >
          ${this.tr(`plan.${forced.key}`, {
            time: clock(
              forced.at ?? view.force_charge,
              this.locale,
              this.timeZone,
            ),
          })}
          <button
            type="button"
            class="link"
            @click=${() => this.dispatchEvent(new CustomEvent("zephyr-force-charge", { detail: false, bubbles: true, composed: true }))}
          >
            ${this.tr("plan.force_stop")}
          </button>
        </p>`,
      );
    if (view.state === "no_prices")
      notes.push(html`<p class="note warn">${this.tr("plan.no_prices")}</p>`);
    if (view.state === "price_reserve")
      notes.push(html`<p class="note">${this.tr("plan.reserve")}</p>`);
    const tail = this.allQuarters().find((q) => q.forecast_only);
    // One note about the day after tomorrow: the plan's own estimate goes first (below).
    const planEstimates =
      !!view.estimate_day &&
      dayOffset(view.estimate_day.from, Date.now(), this.timeZone) >= 2;
    const bothNotes =
      !!tail &&
      !planEstimates &&
      this.shownPeriod() === "all" &&
      !tomorrow &&
      this.period !== "today";
    if (bothNotes)
      notes.push(
        html`<p class="note">
          ${this.tr("plan.forecast_both", {
            date: day(tail.start, this.locale, this.timeZone),
            name: view.price_forecast?.source?.name ?? "jeroen.nl",
          })}
        </p>`,
      );
    else if (tail && !planEstimates && this.shownPeriod() === "all")
      notes.push(
        html`<p class="note">
          ${this.tr("plan.forecast_only", {
            date: day(tail.start, this.locale, this.timeZone),
            name: view.price_forecast?.source?.name ?? "",
          })}
        </p>`,
      );
    const est = view.estimate_day;
    if (
      est &&
      this.shownPeriod() === "all" &&
      dayOffset(est.from, Date.now(), this.timeZone) >= 2
    ) {
      // OPDRACHT-horizon-overmorgen §1: the day after tomorrow is an estimate, not in the totals.
      const date = day(est.from, this.locale, this.timeZone);
      notes.push(
        html`<p class="note">
          ${this.tr(
            est.source === "forecast"
              ? "plan.estimate_forecast"
              : "plan.estimate_pattern",
            {
              date,
              name:
                view.price_forecast?.source?.name ?? est.forecast_source ?? "",
            },
          )}
        </p>`,
      );
    }
    if (!tomorrow && this.period !== "today" && !bothNotes) {
      // With the forecast in use, tomorrow's striped quarters are the forecast, not today's pattern.
      const fc = view.price_forecast;
      const key =
        fc?.mode === "use" && fc.slots.length
          ? "plan.indicative_forecast"
          : "plan.indicative";
      notes.push(
        html`<p class="note">
          ${this.tr(key, { name: fc?.source?.name ?? "jeroen.nl" })}
        </p>`,
      );
    }
    // Negative export prices ahead while nothing is curtailed (B45): one notice with a link to the setting.
    const neg =
      view.curtail_mode === "curtail_off"
        ? negativeAhead(view.quarters, this.timeZone)
        : null;
    if (neg && neg.cost >= 0.01)
      notes.push(
        html`<p class="note warn negnote">
          ${this.tr(`plan.neg_${neg.when}`, { hours: numberText(neg.hours, this.locale), euro: euro(neg.cost, this.locale) })}
          <button
            type="button"
            class="link"
            @click=${() => this.dispatchEvent(new CustomEvent("zephyr-open-settings", { detail: "planner:curtail", bubbles: true, composed: true }))}
          >
            ${this.tr("plan.neg_link")}
          </button>
        </p>`,
      );
    return notes.length ? html`${notes}` : nothing;
  }

  /** §2.6: what the forecast in the chart means, behind the (i) on the title. */
  private forecastInfo(view: PlanView): TemplateResult {
    const low = view.price_forecast?.value !== "mid";
    return html`<div class="fcinfo" role="note">
      <p>
        <span class="fsw fbar"></span
        >${this.tr(low ? "plan.fc_info_bar_low" : "plan.fc_info_bar_mid")}
      </p>
      <p><span class="fsw fdash"></span>${this.tr("plan.fc_info_line")}</p>
      <p><span class="fsw fband2"></span>${this.tr("plan.fc_info_band")}</p>
      ${low ? html`<p class="muted">${this.tr("plan.fc_info_careful")}</p>` : nothing}
    </div>`;
  }

  /** The jeroen.nl forecast: one small line per day past the chart, with what it does and the source. */
  private forecastNotes(
    view: PlanView,
    shown: Quarter[],
  ): TemplateResult | typeof nothing {
    const f = view.price_forecast;
    if (!f || !f.slots.length) return nothing;
    const modeKey = forecastMode(f);
    const mode = this.tr(`plan.${modeKey}`, {
      action: this.tr(`plan.fc_action_${f.compare?.action_with ?? "H"}`),
    });
    const tail = html` · ${mode} ·
      <span class="src"
        >${this.tr("plan.fc_source", { name: f.source.name })}</span
      >`;
    const days = forecastDays(f.slots, shown, this.timeZone);
    const band = this.bandLine(f);
    if (!days.length)
      return html`<p class="fcline">
          <b>${this.tr("plan.fc_label")}</b>${tail}
        </p>
        ${band}`;
    return html`${days.map(
      (d, i) =>
        html`<p class="fcline">
          <b
            >${this.tr("plan.fc_label")}
            ${day(d.max.start, this.locale, this.timeZone)}</b
          >
          · ${euro(d.min.buy, this.locale)} – ${euro(d.max.buy, this.locale)} ·
          ${this.tr("plan.fc_stats", {
            avg: euro(d.avg, this.locale),
            lowat: clock(d.min.start, this.locale, this.timeZone),
            at: clock(d.max.start, this.locale, this.timeZone),
          })}${i === days.length - 1 ? tail : nothing}
        </p>`,
    )}${band}`;
  }

  /** BEVINDING-prijsverwachting-laag-band-x4: with *Low* the planner takes the bottom of a widened band. */
  private bandLine(
    f: NonNullable<PlanView["price_forecast"]>,
  ): TemplateResult | typeof nothing {
    if (f.value === "mid") return nothing;
    const scales = Object.values(f.band_scales ?? {});
    if (!scales.length) return nothing;
    const x = Math.max(...scales);
    return html`<p class="fcline muted">
      ${this.tr("plan.fc_band_low", {
        x: numberFormat(this.locale, {
          maximumFractionDigits: 1,
        }).format(x),
      })}
      <button
        type="button"
        class="link"
        @click=${() =>
          this.dispatchEvent(
            new CustomEvent("zephyr-open-settings", {
              detail: "sources",
              bubbles: true,
              composed: true,
            }),
          )}
      >
        ${this.tr("plan.fc_band_link")}
      </button>
    </p>`;
  }

  private chart(quarters: Quarter[]): TemplateResult {
    const n = quarters.length;
    // Colour per price, measured per day over all its quarters (also those not shown).
    const priceBand = priceBands(
      plan72On() ? this.allQuarters() : (this.view?.quarters ?? quarters),
      this.timeZone,
    );
    const s = scale(quarters);
    // The forecast band must fit too (it can run above the pattern of today).
    const shownFrom = quarters.length
      ? new Date(quarters[0].start).getTime()
      : 0;
    const shownTo = quarters.length
      ? new Date(quarters[n - 1].start).getTime()
      : 0;
    for (const f of this.forecastSlots()) {
      const t = new Date(f.start).getTime();
      if (t >= shownFrom && t <= shownTo)
        s.hi = Math.max(s.hi, Math.ceil(f.buy_high * 20) / 20);
    }
    const now = currentIndex(quarters);
    const pct = (i: number): string => `${((i / n) * 100).toFixed(3)}%`;
    const dayIdx = days(quarters, this.timeZone);
    // First quarter of the second day, worked out once (inside the search it made the 48-hour view slow).
    const secondDay =
      dayIdx.length > 1
        ? new Date(dayOf(quarters, 1, this.timeZone)[0].start).getTime()
        : null;
    const split =
      secondDay === null
        ? -1
        : quarters.findIndex((q) => new Date(q.start).getTime() >= secondDay);
    // Every day boundary in view (*Alles* can show three days).
    const splits =
      split > 0
        ? dayIdx
            .slice(1)
            .map((_, d) => {
              const first = dayOf(quarters, d + 1, this.timeZone)[0];
              return first ? quarters.indexOf(first) : -1;
            })
            .filter((k) => k > 0)
        : [];
    const marks: { q: Quarter; i: number; kind: string }[] = [];
    for (let d = 0; d < dayIdx.length; d++) {
      const dq = dayOf(quarters, d, this.timeZone);
      const st = stats(dq);
      if (!st) continue;
      marks.push({
        q: st.min,
        i: quarters.indexOf(st.min),
        kind: "plan.lowest",
      });
      marks.push({
        q: st.max,
        i: quarters.indexOf(st.max),
        kind: "plan.highest",
      });
    }
    const compact = this.embedded;
    const sellMode = this.sellMode();
    // The dashboard card's options; the panel shows everything.
    const show = compact
      ? cardShows(this.opts)
      : {
          labels: true,
          now: true,
          axis: true,
          soc: true,
          summary: true,
          legend: true,
          lane: true,
        };
    const colors = compact ? (this.opts.colors ?? "price") : "price";
    const tickIdx = ticks(
      quarters,
      compact
        ? this.period === "both" || this.period === "all"
          ? 12
          : 6
        : this.period === "both"
          ? 6
          : this.period === "all"
            ? 9
            : 3,
      this.timeZone,
    );
    const focus = this.sel !== null && this.sel < n ? this.sel : null;
    const pts = socPoints(quarters, this.view?.soc_now ?? null);
    const pastLines = pastSocLines(quarters, this.view?.soc_now ?? null);
    const zero = s.lo < 0 ? ((0 - s.lo) / (s.hi - s.lo)) * 100 : null;
    return html`<div class="scroll">
      <div
        class="chart ${n > 100 ? "wide" : ""} ${compact ? "compact" : ""} ${compact && show.axis ? "withaxis" : ""}"
      >
        <div class="axis left" aria-hidden="true">
          <span>${euro(s.hi, this.locale)}</span
          ><span>${euro((s.hi + s.lo) / 2, this.locale)}</span
          ><span>${euro(s.lo, this.locale)}</span>
        </div>
        <div class="axis right" aria-hidden="true">
          <span>100 %</span><span>50 %</span><span>0 %</span>
        </div>
        <div
          class="plot"
          tabindex="0"
          role="img"
          aria-label=${this.summary(quarters)}
          @pointermove=${(e: PointerEvent) => this.hover(e, n)}
          @pointerleave=${() => (this.sel = null)}
          @keydown=${(e: KeyboardEvent) => this.key(e, n, now)}
          @blur=${() => (this.sel = null)}
        >
          <div class="grid" style="top:0"></div>
          <div class="grid" style="top:50%"></div>
          ${zero !== null ? html`<div class="zero" style="bottom:${zero}%"></div>` : nothing}
          ${quarters.map((q, i) => {
            if (q.buy === null) return nothing;
            const b = bar(q.buy, s);
            const cls = `bar${q.past ? " past" : ""}${q.indicative ? " ind" : ""}${i === now ? " cur" : ""}${i === focus ? " focus" : ""}`;
            const tint =
              i === now || i === focus
                ? null
                : colors === "action"
                  ? q.action
                    ? actionFill(q.action)
                    : null
                  : colors === "mono"
                    ? null
                    : bandColor(priceBand.get(q.start));
            const neg = q.sell !== null && q.sell < 0 ? bar(q.sell, s) : null;
            const part = sellMode === "split" ? sellPart(q.buy, q.sell) : null;
            const split = part ? bar(part.value, s) : null;
            return html`<div
                class=${cls}
                style="left:${pct(i)};width:${pct(1)};bottom:${b.bottom}%;height:${b.height}%${tint ? `;--bar:${tint}` : ""}"
              ></div>
              ${split ? html`<div class=${`sbar${q.past ? " past" : ""}${part?.over ? " over" : ""}`} style="left:${pct(i)};width:${pct(1)};bottom:${split.bottom}%;height:${split.height}%${tint ? `;--bar:${tint}` : ""}"></div>` : nothing}
              ${neg ? html`<div class=${`neg${q.past ? " past" : ""}`} style="left:${pct(i)};width:${pct(1)};bottom:${neg.bottom}%;height:${neg.height}%"></div>` : nothing}
              ${q.bonus_pct ? html`<span class=${`bonus${q.past ? " past" : ""}`} style="left:${pct(i)};width:${pct(1)}"></span>` : nothing}
              ${(q.curtail_kwh ?? 0) > 0 ? html`<span class="cut" style="left:${pct(i + 0.5)}" title=${this.tr("plan.curtail_mark")}></span>` : nothing}`;
          })}
          <svg
            viewBox="0 0 ${n} 100"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            ${forecastPaths(quarters, this.forecastSlots(), s).map((f) => svg`<polygon class="fband" points=${f.band}></polygon><polyline class="fline" points=${f.line}></polyline>`)}
            ${sellMode === "line" ? sellLines(quarters, s).map((p) => svg`<polyline class="sline" points=${p}></polyline>`) : nothing}
            ${show.soc ? pastLines.map((p) => svg`<polyline class="halo" points=${p}></polyline><polyline class="soc measured" points=${p}></polyline>`) : nothing}
            ${show.soc && pts ? svg`<polyline class="halo" points=${pts}></polyline><polyline class="soc" points=${pts}></polyline>` : nothing}
          </svg>
          ${splits.map(
            (k) =>
              html`<div class="split" style="left:${pct(k)}"></div>
                ${
                  show.labels
                    ? html`<span
                        class="dayname"
                        style="left:calc(${pct(k)} + 6px)"
                        >${day(quarters[k].start, this.locale, this.timeZone)}</span
                      >`
                    : nothing
                }`,
          )}
          ${(show.labels
            ? compact
              ? spacedMarks(marks, n, now)
              : marks
            : []
          ).map(({ q, i }) => {
            const left = Math.min(94, Math.max(6, ((i + 0.5) / n) * 100));
            const b = bar(q.buy as number, s);
            return html`<span
              class="mark"
              style="left:${left}%;bottom:calc(${b.bottom + b.height}% + 6px)"
              >${euro(q.buy as number, this.locale)} ·
              ${clock(q.start, this.locale, this.timeZone)}</span
            >`;
          })}
          ${
            now >= 0 && show.now
              ? html`<div class="nowline" style="left:${pct(now)}"></div>
                  <span class="nowpill" style="left:${pct(now)}"
                    >${this.tr("plan.now_short")}</span
                  >`
              : nothing
          }
          ${focus !== null ? this.tooltip(quarters[focus], focus, n) : nothing}
        </div>
        <div
          class="band"
          aria-hidden="true"
          ?hidden=${this.embedded && this.opts.lane === false}
        >
          ${bands(quarters).map(
            (b) =>
              html`<div
                class=${b.past ? "seg past" : "seg"}
                style="flex:${b.count} 1 0;background:${b.action ? actionFill(b.action) : "transparent"}"
              ></div>`,
          )}
        </div>
        ${this.embedded ? nothing : html`${this.sun(quarters)} ${this.runLane(quarters)} ${this.flexLane(quarters)}`}
        <div class="ticks" aria-hidden="true">
          ${tickIdx.map((i) => html`<span style="left:${pct(i)}">${clock(quarters[i].start, this.locale, this.timeZone)}</span>`)}
        </div>
      </div>
    </div>`;
  }

  /** Planned appliance runs as bars on the time axis (SPEC-ui-planner §1.2); a fixed start has a lock. */
  private runLane(quarters: Quarter[]): TemplateResult | typeof nothing {
    const bars = runBars(quarters, this.runs);
    if (!bars.length) return nothing;
    const n = quarters.length;
    const rows = Math.max(...bars.map((b) => b.row)) + 1;
    return html`<div
      class="runlane"
      style="height:${rows * 20}px"
      aria-label=${this.tr("plan.runs_label")}
    >
      ${bars.map(
        (b) =>
          html`<div
            class="run"
            style="left:${((b.left / n) * 100).toFixed(3)}%;width:${((b.width / n) * 100).toFixed(3)}%;top:${b.row * 20}px"
            title=${b.name}
          >
            ${b.fixed ? "🔒 " : ""}${b.name}
          </div>`,
      )}
    </div>`;
  }

  /** OPDRACHT-externe-laadblokken: fixed blocks (EVCC, automations) as bars in their own colour. */
  private flexLane(quarters: Quarter[]): TemplateResult | typeof nothing {
    const bars = flexBars(
      quarters,
      this.view?.flex ?? [],
      this.view?.planned_loads ?? [],
    );
    if (!bars.length) return nothing;
    const n = quarters.length;
    const rows = Math.max(...bars.map((b) => b.row)) + 1;
    return html`<div
      class="runlane"
      style="height:${rows * 20}px"
      aria-label=${this.tr("plan.flex_label")}
    >
      ${bars.map(
        (b) =>
          html`<div
            class="run flex${b.own ? " own" : b.block.battery !== "free" ? " hold" : ""}"
            style="left:${((b.left / n) * 100).toFixed(3)}%;width:${((b.width / n) * 100).toFixed(3)}%;top:${b.row * 20}px"
            title=${b.own ? this.ownTitle(b.block) : this.flexTitle(b.block)}
          >
            ${b.block.name} ·
            ${numberFormat(this.locale, { maximumFractionDigits: 1 }).format(b.block.kw)}
            kW
          </div>`,
      )}
    </div>`;
  }

  /** OPDRACHT-ui-eigen-geplande-verbruikers: the title of a load ZEPHYR plans itself. */
  private ownTitle(b: FlexBlock): string {
    return this.tr("plan.tip_own", {
      name: b.name,
      kw: numberFormat(this.locale, { maximumFractionDigits: 1 }).format(b.kw),
    });
  }

  /** The tooltip line of a reservation in a quarter, with what the battery may do. */
  private flexTip(b: FlexBlock): string {
    const note = flexBattery(b);
    const args = {
      name: b.name,
      kw: numberFormat(this.locale, { maximumFractionDigits: 1 }).format(b.kw),
      via: flexVia(b) ?? "ZEPHYR",
      w: note
        ? `${numberFormat(this.locale).format(Math.round(note.w))} W`
        : "",
    };
    if (!note) return this.tr("plan.tip_flex", args);
    const key =
      note.key === "waits"
        ? "plan.tip_flex_hold"
        : note.key === "limit_per_set"
          ? "plan.tip_flex_limit_per_set"
          : "plan.tip_flex_limit";
    return this.tr(key, args);
  }

  /** "EVCC laadpaal · 23:15–00:00 · 11 kW · 8,3 kWh · ±€ 2,40 · via evcc". */
  flexTitle(b: FlexBlock): string {
    return this.tr(flexVia(b) ? "plan.flex_line_via" : "plan.flex_line", {
      name: b.name,
      from: clock(b.start, this.locale, this.timeZone),
      to: clock(b.end, this.locale, this.timeZone),
      kw: numberFormat(this.locale, { maximumFractionDigits: 1 }).format(b.kw),
      kwh: kwh(b.kwh, this.locale, 1),
      cost: b.cost != null ? euro(b.cost, this.locale) : "–",
      via: flexVia(b) ?? "",
    });
  }

  /** Lane under the action band: solar per quarter as a small bar (design A, 26-11); a green top = solar to spare. */
  private sun(quarters: Quarter[]): TemplateResult | typeof nothing {
    const lane = sunLane(quarters);
    if (!lane) return nothing;
    return html`<div class="sunlane" aria-hidden="true">
      ${lane.map(
        (q) =>
          html`<div class="sq">
            ${q.height > 0 ? html`<i class=${`${q.past ? "" : "fut"}${q.over ? " over" : ""}`} style="height:${q.height}%"></i>` : nothing}
          </div>`,
      )}
    </div>`;
  }

  private hover(e: PointerEvent, n: number): void {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const i = Math.floor(((e.clientX - rect.left) / rect.width) * n);
    this.sel = Math.max(0, Math.min(n - 1, i));
  }

  private key(e: KeyboardEvent, n: number, now: number): void {
    const step = e.shiftKey ? 4 : 1;
    if (e.key === "ArrowRight")
      this.sel = Math.min(n - 1, (this.sel ?? Math.max(now, 0)) + step);
    else if (e.key === "ArrowLeft")
      this.sel = Math.max(0, (this.sel ?? Math.max(now, 0)) - step);
    else if (e.key === "Escape") this.sel = null;
    else return;
    e.preventDefault();
  }

  /** IDEE-laadstartkosten: a quarter in a stretch not charged apart for the start cost. */
  private skippedForStart(q: Quarter): boolean {
    if (q.past) return false;
    const at = new Date(q.start).getTime();
    return (this.view?.why_notes ?? []).some(
      (n) =>
        n.code === "skip_start_cost" &&
        at >= new Date(n.from).getTime() &&
        at < new Date(n.to).getTime(),
    );
  }

  private tooltip(q: Quarter, i: number, n: number): TemplateResult {
    const left = ((i + 0.5) / n) * 100;
    const side = left > 60 ? "right" : "left";
    const pos =
      side === "left"
        ? `left:calc(${left}% + 10px)`
        : `right:calc(${100 - left}% + 10px)`;
    const action = q.action
      ? (q.empty && !q.past
          ? this.tr("plan.tip_empty")
          : this.tr(`action.${q.action}`)) +
        (q.past
          ? ` (${this.tr("plan.actual")})`
          : q.indicative
            ? ` (${this.tr("plan.indicative_short")})`
            : "")
      : q.past
        ? this.tr("plan.no_record")
        : null;
    return html`<div class="tip" role="status" style=${pos}>
      <strong
        >${day(q.start, this.locale, this.timeZone)}
        ${clock(q.start, this.locale, this.timeZone)}</strong
      >
      ${
        q.buy !== null
          ? html`<span
                >${this.tr("plan.tip_buy", { price: euro(q.buy, this.locale) })}</span
              >
              <span class=${q.sell !== null && q.sell < 0 ? "negtext" : ""}
                >${this.tr(q.bonus_pct ? "plan.tip_sell_bonus" : "plan.tip_sell", { price: euro(q.sell as number, this.locale), pct: q.bonus_pct ?? 0 })}</span
              >
              ${
                q.sell !== null
                  ? html`<span class="muted"
                      >${this.tr("plan.tip_spread", { price: euro(q.buy - q.sell, this.locale) })}</span
                    >`
                  : nothing
              }
              ${
                (q.curtail_kwh ?? 0) > 0
                  ? html`<span
                      >${this.tr("plan.tip_curtail", { price: euro(q.sell as number, this.locale), kwh: kwh(q.curtail_kwh ?? 0, this.locale, 1) })}</span
                    >`
                  : (q.export_cost ?? 0) > 0
                    ? html`<span
                        >${this.tr("plan.tip_export_cost", { euro: euro(q.export_cost ?? 0, this.locale) })}</span
                      >`
                    : nothing
              }`
          : html`<span>${this.tr("plan.unknown")}</span>`
      }
      ${action ? html`<span>${action}</span>` : nothing}
      ${q.soc !== null ? html`<span>${this.tr(q.past ? "plan.tip_soc_past" : "plan.tip_soc", { soc: percent(q.soc, this.locale) })}</span>` : nothing}
      ${
        q.solar !== null && q.load !== null
          ? html`<span
              >${this.tr(q.past ? "plan.tip_energy_past" : "plan.tip_energy", { solar: kwh(q.solar, this.locale, 2), load: kwh(q.load, this.locale, 2) })}</span
            >`
          : nothing
      }
      ${this.skippedForStart(q) ? html`<span>${this.tr("plan.tip_skip_start_cost")}</span>` : nothing}
      ${q.excluded ? html`<span>${this.tr("plan.tip_airco", { kwh: kwh(q.excluded, this.locale, 2) })}</span>` : nothing}
      ${q.appliances ? html`<span>${this.tr("plan.tip_appliances", { kwh: kwh(q.appliances, this.locale, 2) })}</span>` : nothing}
      ${flexAt(q, this.view?.flex ?? []).map(
        (b) => html`<span>${this.flexTip(b)}</span>`,
      )}
      ${(q.planned_loads ?? []).map((p) => {
        const b = (this.view?.planned_loads ?? []).find((x) => x.key === p.key);
        return html`<span
          >${this.tr("plan.tip_own", {
            name: b?.name ?? p.key,
            kw: numberFormat(this.locale, { maximumFractionDigits: 1 }).format(
              p.kw,
            ),
          })}</span
        >`;
      })}
      ${
        q.breaker_charge_cap_w != null && !q.past
          ? html`<span
              >${this.tr(
                this.breakerNames
                  ? "plan.tip_breaker"
                  : "plan.tip_breaker_plain",
                {
                  kw: watts(q.breaker_charge_cap_w, this.locale),
                  names: this.breakerNames,
                },
              )}</span
            >`
          : nothing
      }
    </div>`;
  }

  private summary(quarters: Quarter[]): string {
    const s = stats(quarters);
    if (!s) return this.tr("plan.title");
    return this.tr("plan.aria", {
      low: euro(s.min.buy as number, this.locale),
      low_time: clock(s.min.start, this.locale, this.timeZone),
      high: euro(s.max.buy as number, this.locale),
      high_time: clock(s.max.start, this.locale, this.timeZone),
    });
  }

  private legend(quarters: Quarter[] = []): TemplateResult {
    const negative = quarters.some((q) => q.sell !== null && q.sell < 0);
    const item = (fill: string, key: string, cls = "sw"): TemplateResult =>
      html`<span class="li"
        ><span class=${cls} style="background:${fill}"></span
        >${this.tr(key)}</span
      >`;
    return html`<div class="legend">
      <span class="li"
        ><span
          class="sw"
          style="background:${bandColor({ band: "cheap", k: 0.6 })}"
        ></span
        ><span class="sw" style="background:var(--z-bar)"></span
        ><span
          class="sw"
          style="background:${bandColor({ band: "dear", k: 0.6 })}"
        ></span
        >${this.tr("plan.legend_price_bands")}</span
      >
      ${item(actionFill("charge"), "action.charge")}
      ${item(actionFill("deliver"), "action.deliver")}
      ${item(actionFill("hold"), "action.hold")}
      ${item(actionFill("export"), "action.export")}
      ${quarters.some((q) => q.action === "hold_export") ? item(actionFill("hold_export"), "action.hold_export") : nothing}
      ${quarters.some((q) => q.empty && !q.past) ? item(actionFill("empty"), "plan.legend_empty") : nothing}
      ${this.embedded ? nothing : item("var(--z-solar)", "plan.legend_solar")}
      ${this.embedded ? nothing : item("var(--z-solar-over)", "plan.legend_solar_over")}
      ${this.sellMode() === "split" ? item("color-mix(in srgb, var(--z-bar) 50%, #000)", "plan.legend_sell_part") : nothing}
      ${this.sellMode() === "line" ? item("var(--z-text)", "plan.legend_sell", "sw thin") : nothing}
      ${negative ? item("var(--z-red, #d64545)", "plan.legend_negative") : nothing}
      ${quarters.some((q) => q.bonus_pct) ? item("var(--z-bonus)", "plan.legend_bonus", "sw thin") : nothing}
      ${(this.view?.flex ?? []).length ? item("var(--z-flex)", "plan.legend_flex") : nothing}
      ${(this.view?.planned_loads ?? []).length ? item("var(--z-own)", "plan.legend_own") : nothing}
      ${
        this.embedded && !cardShows(this.opts).soc
          ? nothing
          : html`<span class="li"
                ><span class="line solid"></span
                >${this.tr("plan.legend_soc_past")}</span
              >
              <span class="li"
                ><span class="line"></span>${this.tr("plan.legend_soc")}</span
              >`
      }
    </div>`;
  }

  // Colours come from the panel (CSS custom properties inherit into this shadow root).
  static override styles = [
    css`
      :host {
        display: block;
      }
      h2 .info {
        margin-left: 6px;
        width: 20px;
        height: 20px;
        border-radius: 50%;
        border: 1px solid var(--z-accent, #7fa7dc);
        background: transparent;
        color: var(--z-accent, #7fa7dc);
        font: italic 600 12px/1 serif;
        cursor: pointer;
        vertical-align: 2px;
      }
      h2 .info.on {
        background: var(--z-accent-soft, rgba(127, 167, 220, 0.2));
      }
      .fcinfo {
        background: var(--z-accent-soft, rgba(127, 167, 220, 0.12));
        border-radius: 8px;
        padding: 8px 12px;
        margin: 0 0 10px;
        font-size: 12.5px;
      }
      .fcinfo p {
        margin: 3px 0;
        display: flex;
        align-items: center;
        gap: 8px;
      }
      .fcinfo .muted {
        color: var(--z-muted);
      }
      .fcinfo .fsw {
        flex: none;
        width: 18px;
        height: 10px;
        border-radius: 2px;
      }
      .fcinfo .fsw.fbar {
        background: var(--z-bar);
        opacity: 0.55;
      }
      .fcinfo .fsw.fdash {
        height: 0;
        border-top: 2px dashed var(--z-text);
        border-radius: 0;
      }
      .fcinfo .fsw.fband2 {
        background: var(--z-accent, #7fa7dc);
        opacity: 0.3;
      }
      .card {
        background: var(--z-card);
        border: 1px solid var(--z-border);
        border-radius: 16px;
        padding: 20px 24px 18px;
        display: flex;
        flex-direction: column;
        gap: 16px;
        color: var(--z-text);
        font-family: var(--z-font);
      }
      .sun .dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 2px;
        background: var(--z-sun, #f2c94c);
        margin-right: 6px;
        vertical-align: 0;
      }
      .spread2 {
        display: inline-block;
        margin: 4px 0 2px;
        padding: 2px 10px;
        border-radius: 999px;
        background: var(--z-chip-bg, rgba(127, 127, 127, 0.14));
        font-size: 12px;
        font-weight: 600;
        white-space: nowrap;
        align-self: flex-start;
      }
      .spread2.pays {
        background: rgba(95, 192, 139, 0.16);
        color: #5fc08b;
      }
      .spread2 .th {
        font-weight: 400;
        opacity: 0.8;
      }
      .spread {
        margin-left: 10px;
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-info-bg);
        font-family: var(--z-font);
        font-size: 12px;
        font-weight: 600;
        vertical-align: middle;
        white-space: nowrap;
      }
      .chart.compact {
        padding: 20px 0 0 0;
      }
      .chart.compact .axis,
      .chart.compact .nowpill {
        display: none;
      }
      /* OPDRACHT-ui-prijskaart-opties: the prices on the left, on request. */
      .chart.compact.withaxis {
        padding-left: 44px;
      }
      .chart.compact.withaxis .axis.left {
        display: flex;
        top: 20px;
        width: 38px;
        font-size: 10px;
      }
      .chart.compact .band {
        height: 5px;
        margin-top: 4px;
      }
      .chart.compact .ticks span {
        font-size: 10px;
      }
      /* Period buttons in the header, right of the price now (mock A, 04-12). */
      .ctop {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 6px 8px;
        flex-wrap: wrap;
      }
      .cbuttons {
        display: inline-flex;
        padding: 2px;
        border-radius: 999px;
        background: var(--z-track);
      }
      .cbuttons button {
        min-height: 26px;
        padding: 0 10px;
        border: 0;
        border-radius: 999px;
        background: none;
        color: var(--z-muted);
        font: inherit;
        font-size: 12px;
        cursor: pointer;
      }
      .cbuttons button.on {
        background: var(--z-text);
        color: var(--z-on-text, #111);
        font-weight: 600;
      }
      .chead {
        display: flex;
        flex-direction: column;
        gap: 2px;
      }
      .ctitle {
        font-size: 14px;
        margin-right: 6px;
      }
      .cmuted {
        color: var(--z-muted);
        font-size: 12px;
      }
      .cmuted b {
        color: var(--z-text);
      }
      .cnow {
        font-family: var(--z-font-head);
        font-size: 20px;
        font-variant-numeric: tabular-nums;
      }
      .card.embedded {
        background: none;
        border: 0;
        border-radius: 0;
        padding: 0;
        gap: 10px;
      }
      .band[hidden] {
        display: none;
      }
      .skeleton {
        height: 320px;
        border-radius: 12px;
        background: var(--z-track);
      }
      .head {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }
      h2 {
        margin: 0;
        font-family: var(--z-font-head);
        font-size: 20px;
      }
      .tabs {
        display: flex;
        gap: 4px;
        padding: 4px;
        border-radius: 999px;
        background: var(--z-bg);
        border: 1px solid var(--z-border);
      }
      .tabs button {
        min-height: 36px;
        padding: 0 16px;
        border: 0;
        border-radius: 999px;
        background: transparent;
        color: var(--z-text);
        font: inherit;
        font-size: 14px;
        cursor: pointer;
      }
      .tabs button.on {
        background: var(--z-text);
        color: var(--z-on-text);
        font-weight: 600;
      }
      .tabs button:focus-visible,
      .plot:focus-visible {
        outline: 2px solid var(--z-charge);
        outline-offset: 2px;
      }
      .prices {
        display: flex;
        flex-wrap: wrap;
        border: 1px solid var(--z-border);
        border-radius: 12px;
        overflow: hidden;
      }
      .cell {
        flex: 1 1 220px;
        padding: 12px 16px;
        display: flex;
        flex-direction: column;
        gap: 2px;
        border-left: 1px solid var(--z-border);
        margin-left: -1px;
      }
      .cell.now {
        flex: 1 1 150px;
        background: var(--z-bg);
      }
      .cap {
        font-size: 12px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--z-muted);
      }
      .value {
        font-family: var(--z-font-head);
        font-size: 22px;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
      }
      .value.small {
        font-size: 18px;
      }
      .sub {
        font-size: 13px;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .note {
        margin: 0;
        padding: 10px 14px;
        border-radius: 10px;
        background: var(--z-info-bg);
        font-size: 14px;
        line-height: 1.5;
      }
      .note.forced {
        border-color: color-mix(in srgb, var(--z-charge) 50%, transparent);
      }
      .note.warn {
        background: var(--z-warn-bg);
        color: var(--z-warn-text);
      }
      .empty {
        margin: 0;
        color: var(--z-muted);
      }
      .scroll {
        overflow-x: auto;
        overflow-y: visible;
      }
      .chart {
        position: relative;
        padding: 26px 44px 0 52px;
      }
      .axis {
        position: absolute;
        top: 26px;
        height: var(--z-plot-h, 220px);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        font-size: 12px;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .axis.left {
        left: 0;
        width: 46px;
        text-align: right;
      }
      .axis.right {
        right: 0;
        width: 40px;
        white-space: nowrap;
      }
      .plot {
        position: relative;
        height: var(--z-plot-h, 220px);
        border-bottom: 1px solid var(--z-border);
        touch-action: pan-x;
      }
      .grid {
        position: absolute;
        left: 0;
        right: 0;
        border-top: 1px dashed var(--z-border);
      }
      .zero {
        position: absolute;
        left: 0;
        right: 0;
        border-top: 1px solid var(--z-muted);
      }
      .bar {
        position: absolute;
        box-sizing: border-box;
        border-left: 0.5px solid var(--z-card);
        background: var(--bar, var(--z-bar));
      }
      .bar.past {
        opacity: 0.4;
      }
      .sbar {
        position: absolute;
        box-sizing: border-box;
        border-left: 0.5px solid var(--z-card);
        /* The same colour as its bar, darker: one bar, two parts. Not the export action colour,
           which the legend already uses for *Terugleveren*. */
        background: color-mix(in srgb, var(--bar, var(--z-bar)) 50%, #000);
        pointer-events: none;
      }
      .sellpick {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 4px;
        margin-top: 8px;
        font-size: 12px;
      }
      .sellpick .muted {
        margin-right: 4px;
      }
      .sellpick button {
        min-height: 28px;
        padding: 2px 10px;
        border-radius: 999px;
        border: 1px solid var(--z-border);
        background: transparent;
        color: var(--z-muted);
        font: inherit;
        cursor: pointer;
      }
      .sellpick button.on {
        background: var(--z-text);
        color: var(--z-card);
        border-color: var(--z-text);
      }
      .sbar.past {
        opacity: 0.45;
      }
      .sline {
        fill: none;
        stroke: var(--z-text);
        stroke-width: 2px;
        vector-effect: non-scaling-stroke;
      }
      .fline {
        fill: none;
        stroke: var(--z-text);
        stroke-width: 1.5px;
        stroke-dasharray: 4 3;
        vector-effect: non-scaling-stroke;
      }
      .fband {
        fill: var(--z-text);
        opacity: 0.08;
        stroke: none;
      }
      .fcline {
        margin: -4px 2px 0;
        font-size: 12px;
        line-height: 1.5;
        color: var(--z-muted);
        font-variant-numeric: tabular-nums;
      }
      .fcline b {
        color: var(--z-text);
        font-weight: 600;
      }
      .fcline .src {
        font-size: 9px;
        opacity: 0.8;
      }
      .bar.ind {
        /* Forecast quarters: the same colour, fainter (no stripes; the dashed line shows the forecast). */
        opacity: 0.45;
      }
      .bar.cur {
        background: var(--z-text);
        opacity: 1;
      }
      .bar.focus {
        background: var(--z-charge);
        opacity: 1;
      }
      svg {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        overflow: visible;
        pointer-events: none;
      }
      .halo,
      .soc {
        fill: none;
        stroke-linejoin: round;
        vector-effect: non-scaling-stroke;
      }
      .halo {
        stroke: var(--z-card);
        stroke-width: 7;
      }
      .soc {
        stroke: var(--z-text);
        stroke-width: 3;
        stroke-dasharray: 6 5;
      }
      .soc.measured {
        stroke-dasharray: none;
        opacity: 0.7;
      }
      .split {
        position: absolute;
        top: -20px;
        bottom: 0;
        border-left: 1px solid var(--z-border);
      }
      .dayname {
        position: absolute;
        top: -22px;
        font-size: 12px;
        font-weight: 600;
        color: var(--z-muted);
        white-space: nowrap;
      }
      .mark {
        position: absolute;
        transform: translateX(-50%);
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-card);
        border: 1px solid var(--z-border);
        font-size: 11px;
        font-weight: 600;
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
        pointer-events: none;
      }
      .nowline {
        position: absolute;
        top: -8px;
        bottom: 0;
        border-left: 2px solid var(--z-text);
        pointer-events: none;
      }
      .nowpill {
        position: absolute;
        top: -26px;
        transform: translateX(-50%);
        padding: 2px 8px;
        border-radius: 999px;
        background: var(--z-text);
        color: var(--z-on-text);
        font-size: 11px;
        font-weight: 600;
        pointer-events: none;
      }
      .tip {
        position: absolute;
        top: 8px;
        z-index: 2;
        min-width: 170px;
        padding: 10px 12px;
        border-radius: 10px;
        background: var(--z-card);
        border: 1px solid var(--z-border);
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
        display: flex;
        flex-direction: column;
        gap: 2px;
        font-size: 13px;
        font-variant-numeric: tabular-nums;
        pointer-events: none;
      }
      .band {
        display: flex;
        height: 14px;
        margin-top: 6px;
        border-radius: 4px;
        overflow: hidden;
        background: var(--z-track);
      }
      .seg + .seg {
        /* A subtle edge between the blocks instead of patterns. */
        box-shadow: inset 1px 0 0 var(--z-card);
      }
      .seg.past {
        opacity: 0.4;
      }
      .neg {
        position: absolute;
        background: var(--z-red, #d64545);
        opacity: 0.8;
        border-radius: 0 0 2px 2px;
      }
      .neg.past {
        opacity: 0.35;
      }
      /* OPDRACHT-horizon-overmorgen §2: a thin yellow stripe under each quarter with a solar bonus on export. */
      .bonus {
        position: absolute;
        bottom: 0;
        height: 3px;
        background: var(--z-bonus);
        pointer-events: none;
      }
      .bonus.past {
        opacity: 0.45;
      }
      .legend .sw.thin {
        height: 3px;
        align-self: center;
      }
      .cut {
        position: absolute;
        bottom: 2px;
        width: 10px;
        height: 10px;
        margin-left: -5px;
        border-radius: 2px;
        background:
          linear-gradient(
            135deg,
            transparent 42%,
            var(--z-red, #d64545) 42% 58%,
            transparent 58%
          ),
          var(--z-solar);
        opacity: 0.9;
      }
      .negtext {
        color: var(--z-red, #d64545);
        font-weight: 600;
      }
      .negnote {
        display: flex;
        flex-wrap: wrap;
        gap: 6px 12px;
        align-items: center;
      }
      button.link {
        border: 0;
        background: none;
        padding: 0;
        font: inherit;
        font-weight: 700;
        color: inherit;
        text-decoration: underline;
        cursor: pointer;
      }
      .runlane {
        position: relative;
        margin-top: 4px;
      }
      .run {
        position: absolute;
        height: 16px;
        border-radius: 5px;
        background: color-mix(in srgb, var(--z-charge) 22%, transparent);
        border: 1px solid color-mix(in srgb, var(--z-charge) 60%, transparent);
        color: var(--z-text);
        font-size: 10.5px;
        line-height: 14px;
        padding: 0 4px;
        overflow: hidden;
        white-space: nowrap;
        text-overflow: ellipsis;
        box-sizing: border-box;
      }
      /* OPDRACHT-externe-laadblokken: a fixed block in its own colour; a dashed edge when the battery waits. */
      .run.flex {
        background: color-mix(in srgb, var(--z-flex) 28%, transparent);
        border-color: color-mix(in srgb, var(--z-flex) 70%, transparent);
      }
      .run.flex.hold {
        border-style: dashed;
      }
      /* OPDRACHT-ui-eigen-geplande-verbruikers: planned by ZEPHYR itself, not a fixed block. */
      .run.flex.own {
        background: color-mix(in srgb, var(--z-own) 28%, transparent);
        border-color: color-mix(in srgb, var(--z-own) 70%, transparent);
      }
      /* A short block (45 min in 48 h) keeps its label readable next to the bar. */
      .run.flex {
        overflow: visible;
        text-overflow: clip;
      }
      .sunlane {
        display: flex;
        align-items: flex-end;
        height: 18px;
        margin-top: 2px;
        border-radius: 3px;
        overflow: hidden;
        background: var(--z-track);
      }
      .sq {
        flex: 1 1 0;
        height: 100%;
        display: flex;
        align-items: flex-end;
      }
      .sq i {
        display: block;
        width: 100%;
        background: var(--z-solar);
      }
      .sq i.fut {
        opacity: 0.55;
      }
      .sq i.over {
        background: var(--z-solar-over);
      }
      .ticks {
        position: relative;
        height: 22px;
      }
      .ticks span {
        position: absolute;
        top: 5px;
        transform: translateX(-50%);
        font-size: 11px;
        color: var(--z-muted);
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
      }
      .ticks span:first-child {
        transform: none;
      }
      .legend {
        display: flex;
        flex-wrap: wrap;
        gap: 8px 16px;
        font-size: 13px;
        color: var(--z-muted);
      }
      .li {
        display: inline-flex;
        align-items: center;
        gap: 6px;
      }
      .sw {
        width: 14px;
        height: 14px;
        border-radius: 3px;
        display: inline-block;
      }
      .line {
        width: 18px;
        border-top: 3px dashed var(--z-text);
        display: inline-block;
      }
      .line.solid {
        border-top-style: solid;
        opacity: 0.7;
      }
      @media (max-width: 700px) {
        .card {
          padding: 16px;
        }
        /* Scroll sideways; the chart starts 2 hours before now (see updated()). */
        .chart {
          min-width: 680px;
        }
        .chart.wide {
          min-width: 1300px;
        }
        /* A dashboard card fits its column: no scrolling. */
        .card.embedded .chart,
        .card.embedded .chart.wide {
          min-width: 0;
        }
      }
    `,
  ];
}

declare global {
  interface HTMLElementTagNameMap {
    "zephyr-prices-plan": ZephyrPricesPlan;
  }
}
