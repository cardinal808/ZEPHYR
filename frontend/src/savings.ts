// Screen "Besparing" (SPEC-ui §1, M6 part 2): what the battery saved, from the cost log (B38).
import { element } from "./define";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";

import {
  batteryWorth,
  belowAdvance,
  billShares,
  billState,
  roundEuro,
  type Bill,
} from "./bill";
import { consumerName } from "./airco";
import { euro, euroKwh, kwh, number, numberFormat, dateFormat } from "./format";
import { t, type Lang } from "./i18n";
import {
  choiceLabel,
  entityChoices,
  resolveEntity,
  type EntityChoice,
} from "./settings-edit";

export type SavingsPeriod = "today" | "yesterday" | "week" | "month" | "year";

export interface SavingsSummary {
  /** What was paid (energy incl. VAT, without fixed costs). */
  cost: number | null;
  /** What it would have been without the battery, same house and solar. */
  cost_no_battery: number | null;
  savings_battery: number | null;
  /** Part of the battery's savings from storing solar and using it later. */
  savings_solar_via_battery: number | null;
  /** Part from charging cheap and delivering dear. */
  savings_trade: number | null;
  charge_kwh: number;
  discharge_kwh: number;
  days: number;
  quarters: number;
  /** Quarters that could not be filled or have no price: only then the amounts are too low. */
  incomplete_quarters: number;
  missing_quarters?: number;
  /** Filled quarters (HA was off, the set or P1 was away, the price was guessed). */
  estimated_quarters?: number;
  price_interpolated_quarters?: number;
  // OPDRACHT-besparing-zon: null without a solar counter.
  includes_solar?: boolean;
  /** Priced quarters without a solar value; the solar savings are over the others. */
  solar_quarters_missing?: number;
  cost_no_solar?: number | null;
  savings_solar?: number | null;
  savings_total?: number | null;
  solar_direct_value?: number | null;
  solar_export_value?: number | null;
  solar_bonus_value?: number | null;
  solar_kwh?: number | null;
  /** OPDRACHT-zon-van-sets: where the solar comes from: "sets", "counter+sets" or null. */
  solar_basis?: "sets" | "counter+sets" | null;
  solar_direct_kwh?: number | null;
  export_kwh?: number | null;
  self_consumption?: number | null;
}

export interface SavingsDay {
  day: string;
  savings_battery: number | null;
  savings_solar?: number | null;
  /** Some quarters were filled (estimated). */
  estimated?: boolean;
  /** Quarters missing or without a price: the day is not complete. */
  incomplete: boolean;
  /** How many quarters were estimated / are missing or without a price (newer backends). */
  estimated_quarters?: number;
  missing_quarters?: number;
  /** Worked out afterwards from hourly statistics (before the cost log). */
  hourly?: boolean;
}

export interface BackfillRequest {
  first: string;
  charge_entity: string;
  discharge_entity: string;
  solar_entity: string | null;
  price_entity: string | null;
  /** Battery SOC statistic: caps the pools on the battery's content (optional). */
  soc_entity?: string | null;
}

export interface BackfillResult {
  ok: boolean;
  error?: string;
  entities?: string[];
  days?: number;
  hours?: number;
  skipped?: number;
  priced_hours?: number;
  /** Days EnergyZero gave no prices for. */
  price_failed_days?: number;
  first?: string | null;
  last?: string | null;
  removed?: number;
  /** ``pv_in_battery_counters``: the counters belong to another Zendure integration. */
  warnings?: string[];
  capped_by_soc?: boolean;
}

/** The basis line of the payback card: with "without net metering" only when the forecast is
 * computed so and net metering exists here (NL, ``saldering_until`` known). */
export function paybackBasisKey(
  p: { basis: "measured" | "export"; no_net_metering?: boolean },
  salderingUntil: string | null,
): string {
  if (p.basis === "export") return "savings.pb_basis_export";
  return p.no_net_metering && salderingUntil
    ? "savings.pb_basis_measured_nnm"
    : "savings.pb_basis_measured";
}

/** The years in the payback months (``YYYY-MM``), oldest first. */
export function paybackYears(months: { month: number | string }[]): number[] {
  return [
    ...new Set(
      months
        .filter((x) => typeof x.month === "string")
        .map((x) => Number(String(x.month).slice(0, 4))),
    ),
  ].sort((a, b) => a - b);
}

/** The year shown first: this year, or next year from November on (this year is nearly over). */
export function paybackDefaultYear(
  years: number[],
  thisYear: number,
  thisMonth: number,
): number {
  const want = thisMonth >= 11 ? thisYear + 1 : thisYear;
  if (years.includes(want)) return want;
  if (years.includes(thisYear)) return thisYear;
  return years[years.length - 1] ?? thisYear;
}

/** OPDRACHT-terugverdientijd-accu-experimenteel (#827): the payback time of the battery; only
 * with the experimental switch on and a purchase price. */
export interface Payback {
  purchase_eur: number;
  saved_total_eur: number;
  since: string;
  /** null at the very first view, before the export statistics are fetched. */
  per_year_eur: number | null;
  years: number | null;
  ready_month: string | null;
  days_measured?: number;
  /** #837: the forecast is computed without net metering (basis ``measured`` only). */
  no_net_metering?: boolean;
  basis: "measured" | "export";
  /** basis export: battery not counted long enough, forecast from earlier export. */
  forecast?: { kwh: number; efficiency: number; export_kwh_year: number };
  /** A month number 1–12 (the calendar year), or ``YYYY-MM`` for the coming 12 months. */
  months: { month: number | string; eur: number | null; expected: boolean }[];
}

export interface SavingsView {
  payback?: Payback | null;
  /** ``yesterday`` is null before the first full day (OPDRACHT-besparing-gisteren). */
  periods: Record<Exclude<SavingsPeriod, "yesterday">, SavingsSummary> & {
    yesterday?: (SavingsSummary & { short?: boolean }) | null;
  };
  days: SavingsDay[];
  saldering_until: string | null;
  /** First day with data (worked-out days included). */
  since: string | null;
  /** First day the cost log measured itself. */
  measured_since?: string | null;
  /** Interpolated prices stay: EnergyZero did not answer (OPDRACHT-voorlopige-prijzen). */
  prices_final?: boolean;
  backfilled_days?: number;
  /** Grid counters are set: days before the cost log can be worked out. */
  can_backfill?: boolean;
  defaults?: { solar_entity: string | null; price_entity: string | null };
  /** Expected bill of the month and the year so far (0.8.133). */
  bill?: Bill;
  /** Days whose solar cannot be right (a counter jump; OPDRACHT-teller-dag-corrigeren). */
  suspect_solar_days?: SuspectDay[];
  /** Use and cost per consumer per period (OPDRACHT-verbruik-per-apparaat; absent: no card). */
  consumers?: ConsumerUse;
}

export interface ConsumerUseRow {
  id: string;
  /** #677: the own name, or null (named by its kind, as in *Verbruikers*). */
  name: string | null;
  kind: string;
  kwh: number;
  /** Per quarter kWh × that quarter's buy price, also for power from the battery or the sun. */
  cost: number;
  /** Part of the kWh that came from the battery. */
  battery_kwh?: number | null;
  /** The meter missed part of the period. */
  partial?: boolean;
  /** Days of the period worked out afterwards from the hourly statistics. */
  hourly_days?: number;
}

export interface ConsumerUse {
  periods: Partial<
    Record<
      SavingsPeriod,
      { rows: ConsumerUseRow[]; rest: { kwh: number; cost: number } | null }
    >
  >;
}

/** The rows by cost, the biggest first, with each one's share of the total (rest included). */
export function useRows(p: {
  rows: ConsumerUseRow[];
  rest: { kwh: number; cost: number } | null;
}): {
  rows: (ConsumerUseRow & { share: number })[];
  total: { kwh: number; cost: number };
} {
  const kwh = p.rows.reduce((t, r) => t + r.kwh, 0) + (p.rest?.kwh ?? 0);
  const cost = p.rows.reduce((t, r) => t + r.cost, 0) + (p.rest?.cost ?? 0);
  const max = Math.max(0.0001, ...p.rows.map((r) => r.cost));
  return {
    rows: [...p.rows]
      .sort((a, b) => b.cost - a.cost || b.kwh - a.kwh)
      .map((r) => ({ ...r, share: r.cost / max })),
    total: { kwh, cost },
  };
}

export interface SuspectDay {
  date: string;
  kwh: number;
  highest_before_kwh: number;
}

export type RepairCounters = "solar" | "grid" | "all";
export type RepairMode = "statistics" | "estimate";

export interface RepairRequest {
  date: string;
  counters: RepairCounters;
  mode: RepairMode;
}

export interface RepairResult {
  ok: boolean;
  error?: string;
  date?: string;
  before_kwh?: Record<string, number>;
  after_kwh?: Record<string, number>;
  jumps?: number;
}

type States = Record<string, { attributes?: Record<string, unknown> }>;

const roundUp = (v: number) => (v <= 0 ? 0 : Math.ceil(v * 2) / 2);

/**
 * Euro axis for the day bars. One test day with a large loss (or a large gain) would flatten the rest:
 * a value above twice the typical day is cut at the axis and drawn with an arrow and its amount.
 */
/** A day only gets a dot when at least an hour of it is estimated or missing. */
export const UNSURE_QUARTERS = 4;

/** Estimated and missing quarters of a day; null when the backend only sends the flags. */
export function dayGaps(d: SavingsDay): { est: number; miss: number } | null {
  if (d.estimated_quarters == null && d.missing_quarters == null) return null;
  return { est: d.estimated_quarters ?? 0, miss: d.missing_quarters ?? 0 };
}

/** Worth a dot under the bar: an hour or more estimated or missing (without counts: missing only). */
export function dayUnsure(d: SavingsDay): boolean {
  if (d.savings_battery === null) return false;
  const g = dayGaps(d);
  return g ? g.est + g.miss >= UNSURE_QUARTERS : d.incomplete;
}

export function dayScale(
  days: SavingsDay[],
  withSolar = false,
): { top: number; bottom: number } {
  // Stacked (with solar): solar and a positive battery part go up, a negative battery part down.
  const ups = days.map((d) =>
    withSolar
      ? Math.max(d.savings_solar ?? 0, 0) + Math.max(d.savings_battery ?? 0, 0)
      : (d.savings_battery ?? 0),
  );
  const downs = days.map((d) =>
    withSolar ? Math.min(d.savings_battery ?? 0, 0) : (d.savings_battery ?? 0),
  );
  const values = [...ups, ...downs];
  const sizes = values
    .map(Math.abs)
    .filter((v) => v > 0)
    .sort((a, b) => a - b);
  const typical = sizes.length ? sizes[Math.floor(sizes.length * 0.75)] : 0.5;
  const cap = Math.max(0.5, typical * 2);
  const max = Math.min(cap, Math.max(0, ...values));
  const min = Math.max(-cap, Math.min(0, ...values));
  return { top: Math.max(0.5, roundUp(max)), bottom: -roundUp(-min) };
}

@element("zephyr-savings")
export class ZephyrSavings extends LitElement {
  @property({ attribute: false }) view?: SavingsView;
  /** OPDRACHT-zon-van-sets: no solar counter chosen, the sets count the solar (settings view). */
  @property({ attribute: false }) solarFromSets = false;
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property() timeZone = "UTC";
  @property({ type: Boolean }) admin = false;
  @property({ attribute: false }) states?: States;
  @property({ attribute: false }) backfill?: (
    req: BackfillRequest | null,
  ) => Promise<BackfillResult>;

  /** OPDRACHT-teller-dag-corrigeren: *Klopt, niet meer melden*. */
  @property({ attribute: false }) confirmDay?: (
    date: string,
  ) => Promise<boolean>;
  @property({ attribute: false }) repair?: (
    req: RepairRequest,
  ) => Promise<RepairResult>;

  @state() private period: SavingsPeriod = "today";
  /** The year the payback months show; null = the default year (paybackDefaultYear). */
  @state() private pbYear: number | null = null;
  @state() private usePeriod: SavingsPeriod = "today";
  @state() private repairForm: RepairRequest = {
    date: "",
    counters: "solar",
    mode: "statistics",
  };
  /** *Another date…* chosen: a date field under the list. */
  @state() private repairOther = false;
  /** The repair waits for a second click (it changes the stored log). */
  @state() private repairAsk = false;
  @state() private repairBusy = false;
  @state() private repairResult: RepairResult | null = null;
  /** The last choice is kept in this browser, so a second run needs no picking again. */
  @state() private form: Partial<BackfillRequest> = ZephyrSavings.storedForm();
  @state() private busy = false;
  @state() private result: BackfillResult | null = null;
  /** Day bars: solar + battery (default when solar is known) or the battery alone. */
  @state() private batteryOnly = false;
  @state() private dayPick: number | null = null;
  /** Card Energierekening: month (expected) or year (so far). */
  @state() private billYear = false;

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  protected override render(): TemplateResult {
    const view = this.view;
    if (!view) return html`<div class="skeleton"></div>`;
    // Yesterday chosen but not there (yet): fall back to today.
    const s =
      (this.period === "yesterday"
        ? view.periods.yesterday
        : view.periods[this.period]) ?? view.periods.today;
    const suspect = this.admin && (view.suspect_solar_days ?? []).length > 0;
    return html`<div class="layout">
      ${suspect ? this.renderRepair(view) : nothing}
      ${view.bill ? this.renderBill(view.bill) : nothing}
      ${view.payback ? this.renderPayback(view.payback) : nothing}
      <section class="card hero" aria-labelledby="sv-title">
        <div class="head">
          <h2 id="sv-title">
            ${this.tr(s.includes_solar ? "savings.title_solar" : "savings.title")}
          </h2>
          <div
            class="tabs"
            role="group"
            aria-label=${this.tr("savings.period")}
          >
            ${(["yesterday", "today", "week", "month", "year"] as const).map(
              (p) =>
                html`<button
                  type="button"
                  class=${p === this.period ? "on" : ""}
                  aria-pressed=${p === this.period ? "true" : "false"}
                  ?disabled=${p === "yesterday" && !view.periods.yesterday}
                  title=${p === "yesterday" && !view.periods.yesterday ? this.tr("savings.no_yesterday") : ""}
                  @click=${() => (this.period = p)}
                >
                  <span class="long">${this.tr(`savings.p_${p}`)}</span
                  ><span class="short">${this.tr(`savings.ps_${p}`)}</span>
                </button>`,
            )}
          </div>
        </div>
        ${this.renderHero(s)}
      </section>
      <section class="card split" aria-labelledby="sv-split">
        <h2 id="sv-split">
          ${this.tr("savings.split_title", { period: this.tr(`savings.p_${this.period}`).toLowerCase() })}
        </h2>
        ${this.renderSplit(s)}
      </section>
      <section class="card days" aria-labelledby="sv-days">
        <h2 id="sv-days">${this.tr("savings.days_title")}</h2>
        ${this.renderDays(view.days)}
      </section>
      ${view.consumers ? this.renderUse(view.consumers) : nothing}
      <div class="foot">
        <details class="card fold notes">
          <summary>
            <span class="t" id="sv-notes"
              >${this.tr("savings.notes_title")}</span
            >
            <span class="muted">${this.tr("savings.notes_sub")}</span>
          </summary>
          <ul>
            <li>${this.tr("savings.note_compare")}</li>
            <li>${this.tr("savings.note_fixed")}</li>
            ${s.includes_solar ? html`<li>${this.tr("savings.note_solar")}</li>` : nothing}
            ${view.saldering_until ? html`<li>${this.tr("savings.note_saldering", { date: this.date(view.saldering_until) })}</li>` : nothing}
            ${
              view.backfilled_days && view.measured_since
                ? html`<li>
                    ${this.tr("savings.note_hourly", { date: this.date(view.measured_since) })}
                  </li>`
                : nothing
            }
            ${view.since ? html`<li>${this.tr("savings.note_since", { date: this.date(view.since) })}</li>` : nothing}
          </ul>
        </details>
        ${
          this.admin && (view.can_backfill || (this.repair && !suspect))
            ? html`<details class="card fold tools">
                <summary>
                  <span class="t">${this.tr("savings.tools")}</span>
                  <span class="muted">${this.tr("savings.tools_sub")}</span>
                </summary>
                ${view.can_backfill ? this.renderBackfill(view) : nothing}
                ${this.repair && !suspect ? this.renderRepair(view) : nothing}
              </details>`
            : nothing
        }
      </div>
    </div>`;
  }

  /** The payback time: measured, or forecast from earlier export while measured < 60 days. */
  private renderPayback(p: Payback): TemplateResult {
    const share = Math.min(1, p.saved_total_eur / p.purchase_eur);
    const years = p.years;
    let y = years == null ? 0 : Math.floor(years);
    let m = years == null ? 0 : Math.round((years - y) * 12);
    if (m === 12) {
      y += 1;
      m = 0;
    }
    const ready = p.ready_month
      ? dateFormat(this.locale, {
          month: "long",
          year: "numeric",
          timeZone: "UTC",
        }).format(new Date(`${p.ready_month}-15T00:00:00Z`))
      : "";
    const max = Math.max(...p.months.map((x) => x.eur ?? 0), 0.01);
    const short = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];
    const now = new Date().getMonth() + 1;
    const ahead = p.months.some((x) => typeof x.month === "string");
    return html`<section class="card payback" aria-labelledby="sv-pb">
      <div class="head">
        <h2 id="sv-pb">${this.tr("savings.pb_title")}</h2>
        <span class="muted"
          >${this.tr(paybackBasisKey(p, this.view?.saldering_until ?? null))}</span
        >
      </div>
      <div class="pbgrid">
        <div class="pbleft">
          <div class="big win">
            <span class="amount"
              >${
                years == null
                  ? "–"
                  : html`${numberFormat(this.locale, { maximumFractionDigits: 1 }).format(years)}
                    ${this.tr("savings.pb_years")}`
              }</span
            >
          </div>
          <span class="muted"
            >${years == null ? this.tr("savings.pb_pending") : this.tr(ready ? "savings.pb_sub" : "savings.pb_sub_nodate", { y, m, ready })}</span
          >
          <div class="pbprog">
            <span class="name">${this.tr("savings.pb_done")}</span>
            <span class="pbbar"><i style="width:${share * 100}%"></i></span>
            <span class="val"
              >${this.tr("savings.pb_of", { done: this.eur0(p.saved_total_eur), total: this.eur0(p.purchase_eur) })}</span
            >
          </div>
          <div class="pbstats">
            <div>
              <span class="slabel">${this.tr("savings.pb_per_year")}</span
              ><b class="win"
                >${p.per_year_eur == null ? "–" : this.eur0(p.per_year_eur)}</b
              >
            </div>
            <div>
              <span class="slabel">${this.tr("savings.pb_purchase")}</span
              ><b>${this.eur0(p.purchase_eur)}</b>
            </div>
            <div>
              <span class="slabel">${this.tr("savings.pb_left")}</span
              ><b
                >${this.eur0(Math.max(0, p.purchase_eur - p.saved_total_eur))}</b
              >
            </div>
          </div>
        </div>
        ${ahead ? this.renderPaybackAhead(p) : this.renderPaybackYear(p, max, short, now)}
      </div>
      <p class="muted">
        ${
          p.basis === "export" && p.forecast
            ? this.tr("savings.pb_note_export", {
                kwh: numberFormat(this.locale, {
                  maximumFractionDigits: 1,
                }).format(p.forecast.kwh),
                eff: Math.round(p.forecast.efficiency * 100),
                export: numberFormat(this.locale, {
                  maximumFractionDigits: 0,
                }).format(p.forecast.export_kwh_year),
              })
            : this.tr("savings.pb_note_measured", { since: this.date(p.since) })
        }
      </p>
    </section>`;
  }

  /** The calendar year, measured and expected (#827). */
  private renderPaybackYear(
    p: Payback,
    max: number,
    short: string[],
    now: number,
  ): TemplateResult {
    return html`<div class="pbright">
      <span class="muted">${this.tr("savings.pb_months")}</span>
      <div class="pbcols">
        ${p.months.map(
          (x) =>
            html`<i
              class=${x.expected ? "exp" : x.month === now ? "now" : ""}
              style="height:${((x.eur ?? 0) / max) * 100}%"
              title=${x.eur == null ? "–" : euro(x.eur, this.locale)}
            ></i>`,
        )}
      </div>
      <div class="pbaxis">
        ${short.map((l, i) => html`<span class=${i + 1 === now ? "now" : ""}>${l}</span>`)}
      </div>
      <span class="legend"
        ><i class="sw"></i>${this.tr("savings.pb_measured")}
        <i class="sw exp"></i>${this.tr("savings.pb_expected")}</span
      >
    </div>`;
  }

  /** Months per calendar year, measured and expected, with arrows to earlier and later years.
   * ``months`` runs from the first month with data to December of next year, as ``YYYY-MM``. */
  private renderPaybackAhead(p: Payback): TemplateResult {
    const byMonth = new Map(p.months.map((x) => [String(x.month), x]));
    const years = [
      ...new Set(p.months.map((x) => Number(String(x.month).slice(0, 4)))),
    ].sort();
    const thisYear = new Date().getFullYear();
    const thisMonth = new Date().getMonth() + 1;
    // Default: this year, or next year from November on (this year is nearly over).
    const fallback =
      thisMonth >= 11 && years.includes(thisYear + 1) ? thisYear + 1 : thisYear;
    const year =
      this.pbYear ??
      (years.includes(fallback) ? fallback : years[years.length - 1]);
    const i = years.indexOf(year);
    const months = Array.from({ length: 12 }, (_, m) => {
      const key = `${year}-${String(m + 1).padStart(2, "0")}`;
      return { key, x: byMonth.get(key) };
    });
    const max = Math.max(...p.months.map((x) => x.eur ?? 0), 0.01);
    const measured = months.reduce(
      (t, m) => t + (m.x && !m.x.expected ? (m.x.eur ?? 0) : 0),
      0,
    );
    const expected = months.reduce(
      (t, m) => t + (m.x?.expected ? (m.x.eur ?? 0) : 0),
      0,
    );
    const label = (ym: string) =>
      dateFormat(this.locale, { month: "narrow", timeZone: "UTC" }).format(
        new Date(`${ym}-15T00:00:00Z`),
      );
    const nowKey = `${thisYear}-${String(thisMonth).padStart(2, "0")}`;
    return html`<div class="pbright">
      <div class="pbnav">
        <span class="muted">${this.tr("savings.pb_months")}</span>
        <span class="pbyear">
          <button
            type="button"
            ?disabled=${i <= 0}
            aria-label=${this.tr("savings.pb_prev")}
            @click=${() => (this.pbYear = years[i - 1])}
          >
            ‹
          </button>
          <b>${year}</b>
          <button
            type="button"
            ?disabled=${i >= years.length - 1}
            aria-label=${this.tr("savings.pb_next")}
            @click=${() => (this.pbYear = years[i + 1])}
          >
            ›
          </button>
        </span>
      </div>
      <div class="pbcols ahead">
        ${months.map(
          ({ key, x }) =>
            html`<span
              class="pbcol"
              title=${x?.eur == null ? "–" : euro(x.eur, this.locale)}
              ><small>${x?.eur == null ? "" : this.eur0(x.eur)}</small
              ><i
                class="${x?.expected ? "exp" : "meas"}${key === nowKey ? " now" : ""}"
                style="height:${((x?.eur ?? 0) / max) * 85}%"
              ></i
            ></span>`,
        )}
      </div>
      <div class="pbaxis">
        ${months.map(({ key }) => html`<span class=${key === nowKey ? "now" : ""}>${label(key)}</span>`)}
      </div>
      <span class="legend"
        >${
          measured > 0
            ? html`<i class="sw"></i
                >${this.tr("savings.pb_measured_sum", { eur: this.eur0(measured) })}`
            : nothing
        }
        ${
          expected > 0
            ? html`<i class="sw exp"></i
                >${this.tr("savings.pb_expected_sum", { eur: this.eur0(expected) })}`
            : nothing
        }</span
      >
    </div>`;
  }

  private eur0(v: number): string {
    return euro(Math.round(v), this.locale).replace(/[,.]00(?=\D*$)/, "");
  }

  /** Use and cost per consumer, with its own period tabs. */
  private renderUse(use: ConsumerUse): TemplateResult {
    const periods = (
      ["yesterday", "today", "week", "month", "year"] as const
    ).filter((p) => use.periods[p]);
    const p = use.periods[this.usePeriod] ?? use.periods.today;
    if (!p) return html``;
    const u = useRows(p);
    const kwhText = (v: number) => kwh(v, this.locale);
    return html`<section class="card use" aria-labelledby="sv-use">
      <div class="head">
        <h2 id="sv-use">${this.tr("savings.use_title")}</h2>
        <div class="tabs" role="group" aria-label=${this.tr("savings.period")}>
          ${periods.map(
            (x) =>
              html`<button
                type="button"
                class=${x === this.usePeriod ? "on" : ""}
                aria-pressed=${x === this.usePeriod ? "true" : "false"}
                @click=${() => (this.usePeriod = x)}
              >
                <span class="long">${this.tr(`savings.p_${x}`)}</span
                ><span class="short">${this.tr(`savings.ps_${x}`)}</span>
              </button>`,
          )}
        </div>
      </div>
      <table class="usetable">
        <thead>
          <tr>
            <th>${this.tr("savings.use_consumer")}</th>
            <th class="num">kWh</th>
            <th class="num">${this.tr("savings.use_cost")}</th>
            <th class="ubar"></th>
          </tr>
        </thead>
        <tbody>
          ${u.rows.map(
            (r, i) =>
              html`<tr>
                <td>
                  ${consumerName(u.rows, i, this.uiLang)}${r.partial ? html` <span class="muted" title=${this.tr("savings.use_partial")}>*</span>` : nothing}
                  ${
                    r.battery_kwh
                      ? html`<small class="muted"
                          >${this.tr("savings.use_battery", { kwh: kwhText(r.battery_kwh) })}</small
                        >`
                      : nothing
                  }
                  ${
                    r.hourly_days
                      ? html`<small class="muted"
                          >${this.tr(
                            r.hourly_days === 1
                              ? "savings.use_hourly_one"
                              : "savings.use_hourly",
                            { n: r.hourly_days },
                          )}</small
                        >`
                      : nothing
                  }
                </td>
                <td class="num">${kwhText(r.kwh)}</td>
                <td class="num">${euro(r.cost, this.locale)}</td>
                <td class="ubar">
                  <span style="width:${Math.round(r.share * 100)}%"></span>
                </td>
              </tr>`,
          )}
          ${
            p.rest
              ? html`<tr class="urest">
                  <td>${this.tr("savings.use_rest")}</td>
                  <td class="num">${kwhText(p.rest.kwh)}</td>
                  <td class="num">${euro(p.rest.cost, this.locale)}</td>
                  <td class="ubar"></td>
                </tr>`
              : nothing
          }
        </tbody>
        <tfoot>
          <tr>
            <td>${this.tr("savings.use_total")}</td>
            <td class="num">${kwhText(u.total.kwh)}</td>
            <td class="num">${euro(u.total.cost, this.locale)}</td>
            <td></td>
          </tr>
        </tfoot>
      </table>
      <p class="muted small">${this.tr("savings.use_note")}</p>
    </section>`;
  }

  /** "≈ € 142" for estimates, "€ 56,90" for amounts so far. */
  private approx(v: number): string {
    return `≈ ${euro(roundEuro(v), this.locale).replace(/[,.]00(?=\D*$)/, "")}`;
  }

  private openTariffs(): void {
    this.openGroup("tariffs");
  }

  private openGroup(group: string): void {
    this.dispatchEvent(
      new CustomEvent("zephyr-open-settings", {
        detail: group,
        bubbles: true,
        composed: true,
      }),
    );
  }

  /** Card *Energierekening* (OPDRACHT-energierekening, mock 30-11). */
  private renderBill(b: Bill): TemplateResult {
    const monthName = dateFormat(this.locale, {
      month: "long",
      timeZone: "UTC",
    }).format(new Date(`${b.month}-15T00:00:00Z`));
    const year = b.month.slice(0, 4);
    return html`<section class="card bill" aria-labelledby="sv-bill">
      <div class="head">
        <div>
          <h2 id="sv-bill">
            ${this.tr("bill.title", { period: this.billYear ? year : monthName })}
          </h2>
          <p class="muted">
            ${
              this.billYear
                ? this.tr("bill.sub_year", {
                    date: b.year.since ? this.date(b.year.since) : "–",
                  })
                : this.tr("bill.sub_month")
            }
          </p>
        </div>
        <div class="tabs" role="group" aria-label=${this.tr("bill.period")}>
          ${[false, true].map(
            (y) =>
              html`<button
                type="button"
                class=${this.billYear === y ? "on" : ""}
                aria-pressed=${this.billYear === y ? "true" : "false"}
                @click=${() => (this.billYear = y)}
              >
                ${this.tr(y ? "bill.year" : "bill.month")}
              </button>`,
          )}
        </div>
      </div>
      ${this.billYear ? this.renderBillYear(b) : this.renderBillMonth(b, monthName)}
    </section>`;
  }

  private renderBillMonth(b: Bill, monthName: string): TemplateResult {
    const state = billState(b);
    const shares = billShares(b);
    const worth = batteryWorth(b);
    const below = belowAdvance(b);
    const e = (v: number | null) => (v === null ? "–" : euro(v, this.locale));
    const left = html`<div class="bleft">
      ${
        state === "no_fixed"
          ? html`<div class="bask" role="status">
              <p>${this.tr("bill.ask_fixed")}</p>
              ${
                this.admin
                  ? html`<button
                      type="button"
                      class="ghost"
                      @click=${() => this.openTariffs()}
                    >
                      ${this.tr("bill.to_tariffs")}
                    </button>`
                  : nothing
              }
            </div>`
          : html`<div class="bbig">
              ${state === "full" && b.expected !== null ? this.approx(b.expected) : "–"}
              <small
                >${
                  state === "full"
                    ? this.tr("bill.expected", { month: monthName })
                    : this.tr("bill.follows")
                }</small
              >
            </div>`
      }
      ${
        shares
          ? html`<div class="bbar" aria-hidden="true">
                <i
                  class="sofar"
                  style=${`width:${(shares.soFar * 100).toFixed(1)}%`}
                ></i
                ><i
                  class="rest"
                  style=${`width:${(shares.rest * 100).toFixed(1)}%`}
                ></i
                ><i
                  class="fixed"
                  style=${`width:${(shares.fixed * 100).toFixed(1)}%`}
                ></i>
              </div>
              <div class="blg">
                <span
                  ><b class="sofar"></b
                  >${this.tr("bill.leg_sofar", { v: e(b.cost_so_far) })}</span
                >
                <span
                  ><b class="rest"></b
                  >${this.tr("bill.leg_rest", { v: b.rest === null ? "–" : this.approx(b.rest) })}</span
                >
                <span
                  ><b class="fixed"></b
                  >${this.tr("bill.leg_fixed", { v: e(b.fixed_month) })}</span
                >
              </div>`
          : state === "no_fixed"
            ? html`<p class="bcmp">
                ${this.tr("bill.sofar_rest", {
                  sofar: e(b.cost_so_far),
                  rest: b.rest === null ? "–" : this.approx(b.rest),
                })}
              </p>`
            : nothing
      }
      ${
        state === "full"
          ? html`<p class="bcmp">
              ${
                b.expected_no_battery !== null
                  ? html`${this.tr("bill.without_battery")}
                      <b>${this.approx(b.expected_no_battery)}</b>`
                  : nothing
              }${
                b.expected_no_solar !== null
                  ? html` · ${this.tr("bill.without_both")}
                      <b>${this.approx(b.expected_no_solar)}</b>`
                  : nothing
              }
              ${
                worth !== null && Math.abs(worth) >= 0.5
                  ? html`<br />${this.tr(worth >= 0 ? "bill.worth" : "bill.worth_neg")}
                      <span class=${worth >= 0 ? "good" : ""}
                        >${this.approx(Math.abs(worth))}</span
                      >.`
                  : nothing
              }
            </p>`
          : nothing
      }
      ${
        b.advance_month === null
          ? html`<p class="bterm">
              ${this.tr("bill.ask_advance")}
              ${
                this.admin
                  ? html`<button
                      type="button"
                      class="linkb"
                      @click=${() => this.openTariffs()}
                    >
                      ${this.tr("bill.to_tariffs")}
                    </button>`
                  : nothing
              }
            </p>`
          : below !== null
            ? html`<p class="bterm">
                ${this.tr(
                  Math.round(below) >= 0
                    ? "bill.advance_lower"
                    : "bill.advance_higher",
                  {
                    advance: euro(b.advance_month, this.locale).replace(
                      /[,.]00(?=\D*$)/,
                      "",
                    ),
                    diff: euro(Math.abs(roundEuro(below)), this.locale).replace(
                      /[,.]00(?=\D*$)/,
                      "",
                    ),
                  },
                )}
              </p>`
            : html`<p class="bterm">
                ${this.tr("bill.advance_only", { advance: euro(b.advance_month, this.locale) })}
              </p>`
      }
    </div>`;
    const first = b.month + "-01";
    const until = dateFormat(this.locale, {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    });
    const lastDay = new Date(`${first}T00:00:00Z`);
    lastDay.setUTCDate(Math.max(b.days_passed, 1));
    const rows = html`<div class="brows">
      <div class="br">
        <span
          >${this.tr("bill.row_sofar")}<small
            >${
              b.days_passed
                ? this.tr("bill.row_sofar_sub", {
                    from: until.format(new Date(`${first}T00:00:00Z`)),
                    to: until.format(lastDay),
                  })
                : this.tr("bill.row_sofar_today")
            }</small
          ></span
        ><b>${e(b.cost_so_far)}</b>
      </div>
      <div class="br">
        <span
          >${this.tr("bill.row_rest")}<small
            >${
              b.mean_day_cost === null
                ? this.tr("bill.row_rest_none")
                : this.tr("bill.row_rest_sub", {
                    n: b.days_left,
                    mean: euro(b.mean_day_cost, this.locale),
                    days: b.mean_days,
                  })
            }</small
          ></span
        ><b>${b.rest === null ? "–" : this.approx(b.rest)}</b>
      </div>
      <div class="br">
        <span
          >${this.tr("bill.row_fixed")}<small
            >${this.tr("bill.row_fixed_sub")}</small
          ></span
        >
        ${
          b.fixed_month === null
            ? html`<b class="missing">${this.tr("bill.not_filled")}</b>`
            : html`<b>${e(b.fixed_month)}</b>`
        }
      </div>
      ${
        b.capacity_month != null
          ? html`<div class="br">
              <span
                >${this.tr("bill.row_capacity")}<small
                  >${this.tr("bill.row_capacity_sub", {
                    kw: number(b.capacity_avg_kw ?? 2.5, this.locale, 2),
                  })}</small
                ></span
              ><b>${e(b.capacity_month)}</b>
            </div>`
          : nothing
      }
      <div class="br tot">
        <span>${this.tr("bill.expected_cap", { month: monthName })}</span>
        <b>${b.expected === null ? "–" : this.approx(b.expected)}</b>
      </div>
      <div class="br">
        <span
          >${this.tr("bill.row_kwh")}<small
            >${this.tr("bill.row_kwh_sub")}</small
          ></span
        >
        <b class="plain"
          >${b.import_kwh === null ? "–" : `${number(b.import_kwh, this.locale, 0)} kWh`}
          /
          ${b.export_kwh === null ? "–" : `${number(b.export_kwh, this.locale, 0)} kWh`}</b
        >
      </div>
    </div>`;
    return html`<div class="bgrid">${left}${rows}</div>`;
  }

  private renderBillYear(b: Bill): TemplateResult {
    const y = b.year;
    const e = (v: number | null) => (v === null ? "–" : euro(v, this.locale));
    const whole = (v: number) =>
      euro(Math.round(v), this.locale).replace(/[,.]00(?=\D*$)/, "");
    return html`<div class="bgrid">
      <div class="bleft">
        ${
          y.total === null
            ? html`<div class="bask" role="status">
                <p>${this.tr("bill.ask_fixed")}</p>
                ${
                  this.admin
                    ? html`<button
                        type="button"
                        class="ghost"
                        @click=${() => this.openTariffs()}
                      >
                        ${this.tr("bill.to_tariffs")}
                      </button>`
                    : nothing
                }
              </div>`
            : html`<div class="bbig">
                  ${whole(y.total)}<small>${this.tr("bill.year_incl")}</small>
                </div>
                <p class="bcmp">
                  ${
                    y.total_no_battery !== null
                      ? html`${this.tr("bill.without_battery")}
                          <b>${this.approx(y.total_no_battery)}</b>`
                      : nothing
                  }${
                    y.total_no_solar !== null
                      ? html` · ${this.tr("bill.without_both")}
                          <b>${this.approx(y.total_no_solar)}</b>`
                      : nothing
                  }
                </p>`
        }
        <p class="muted small">${this.tr("bill.no_year_expect")}</p>
      </div>
      <div class="brows">
        <div class="br">
          <span>${this.tr("bill.row_energy")}</span><b>${e(y.cost)}</b>
        </div>
        <div class="br">
          <span
            >${this.tr("bill.row_fixed")}<small
              >${this.tr("bill.row_fixed_year")}</small
            ></span
          ><b>${e(y.fixed)}</b>
        </div>
        <div class="br tot">
          <span>${this.tr("bill.total")}</span><b>${e(y.total)}</b>
        </div>
      </div>
    </div>`;
  }

  private choices(
    deviceClass: string | null,
    domain = "sensor",
  ): EntityChoice[] {
    return entityChoices(this.states, domain, deviceClass);
  }

  private picker(
    key: keyof BackfillRequest,
    label: string,
    choices: EntityChoice[],
    value: string | null | undefined,
    optional: boolean,
  ): TemplateResult {
    const id = `bf-${key}`;
    const current = value
      ? (choices.find((c) => c.id === value) ?? { id: value, name: value })
      : null;
    return html`<label class="field" for=${id}>
      <span
        >${label}${optional ? html` <em>(${this.tr("savings.optional")})</em>` : nothing}</span
      >
      <input
        id=${id}
        type="text"
        list=${`${id}-list`}
        autocomplete="off"
        placeholder=${this.tr("savings.choose_entity")}
        .value=${current ? choiceLabel(current) : ""}
        @change=${(e: Event) => {
          const raw = (e.target as HTMLInputElement).value;
          this.form = {
            ...this.form,
            [key]:
              resolveEntity(raw, choices) ?? (raw.trim() ? raw.trim() : null),
          };
        }}
      />
      <datalist id=${`${id}-list`}>
        ${choices.map((c) => html`<option value=${choiceLabel(c)}></option>`)}
      </datalist>
    </label>`;
  }

  private defaultFirst(view: SavingsView): string {
    const end = view.measured_since ?? new Date().toISOString().slice(0, 10);
    const d = new Date(`${end}T12:00:00Z`);
    d.setUTCDate(d.getUTCDate() - 30);
    return d.toISOString().slice(0, 10);
  }

  private static storedForm(): Partial<BackfillRequest> {
    try {
      const raw = window.localStorage.getItem("zephyr.backfill");
      const data = raw ? (JSON.parse(raw) as Partial<BackfillRequest>) : {};
      return {
        charge_entity: data.charge_entity,
        discharge_entity: data.discharge_entity,
        price_entity: data.price_entity,
        soc_entity: data.soc_entity,
      };
    } catch {
      return {};
    }
  }

  private async run(req: BackfillRequest | null): Promise<void> {
    if (!this.backfill || this.busy) return;
    if (req) {
      try {
        window.localStorage.setItem("zephyr.backfill", JSON.stringify(req));
      } catch {
        // Storage not available: nothing to keep.
      }
    }
    this.busy = true;
    this.result = null;
    try {
      this.result = await this.backfill(req);
    } catch (err) {
      this.result = {
        ok: false,
        error: (err as { message?: string })?.message ?? String(err),
      };
    } finally {
      this.busy = false;
    }
  }

  private renderBackfill(view: SavingsView): TemplateResult {
    const energy = this.choices("energy");
    const f = {
      first: this.form.first ?? this.defaultFirst(view),
      charge_entity: this.form.charge_entity ?? "",
      discharge_entity: this.form.discharge_entity ?? "",
      solar_entity:
        this.form.solar_entity === undefined
          ? (view.defaults?.solar_entity ?? null)
          : this.form.solar_entity,
      price_entity:
        this.form.price_entity === undefined
          ? (view.defaults?.price_entity ?? null)
          : this.form.price_entity,
      soc_entity: this.form.soc_entity ?? null,
    };
    const ready = Boolean(f.first && f.charge_entity && f.discharge_entity);
    const r = this.result;
    return html`<section class="card backfill" aria-labelledby="sv-bf">
      <h2 id="sv-bf">${this.tr("savings.bf_title")}</h2>
      <p class="muted">
        ${this.tr("savings.bf_intro", { date: view.measured_since ? this.date(view.measured_since) : "–" })}
      </p>
      <div class="form">
        <label class="field" for="bf-first">
          <span>${this.tr("savings.bf_first")}</span>
          <input
            id="bf-first"
            type="date"
            .value=${f.first}
            max=${view.measured_since ?? ""}
            @change=${(e: Event) => (this.form = { ...this.form, first: (e.target as HTMLInputElement).value })}
          />
        </label>
        ${this.picker("charge_entity", this.tr("savings.bf_charge"), energy, f.charge_entity, false)}
        ${this.picker("discharge_entity", this.tr("savings.bf_discharge"), energy, f.discharge_entity, false)}
        ${this.picker("solar_entity", this.tr("savings.bf_solar"), energy, f.solar_entity, true)}
        ${this.picker("soc_entity", this.tr("savings.bf_soc"), this.choices("battery"), f.soc_entity, true)}
        <fieldset class="field price">
          <legend>${this.tr("savings.bf_price")}</legend>
          <label class="radio">
            <input
              type="radio"
              name="bf-price"
              .checked=${f.price_entity === "energyzero"}
              @change=${() => (this.form = { ...this.form, price_entity: "energyzero" })}
            />
            ${this.tr("savings.bf_price_ez")}
          </label>
          <label class="radio">
            <input
              type="radio"
              name="bf-price"
              .checked=${f.price_entity !== "energyzero"}
              @change=${() => (this.form = { ...this.form, price_entity: view.defaults?.price_entity !== "energyzero" ? (view.defaults?.price_entity ?? null) : null })}
            />
            ${this.tr("savings.bf_price_sensor")}
          </label>
          ${f.price_entity !== "energyzero" ? this.picker("price_entity", this.tr("savings.bf_price_pick"), this.choices(null), f.price_entity, false) : nothing}
        </fieldset>
      </div>
      <p class="muted small">${this.tr("savings.bf_help")}</p>
      <div class="buttons">
        <button
          type="button"
          class="primary"
          ?disabled=${!ready || this.busy}
          @click=${() => void this.run(f as BackfillRequest)}
        >
          ${this.tr(this.busy ? "savings.bf_busy" : "savings.bf_run")}
        </button>
        ${
          view.backfilled_days
            ? html`<button
                type="button"
                class="ghost"
                ?disabled=${this.busy}
                @click=${() => void this.run(null)}
              >
                ${this.tr("savings.bf_clear", { n: view.backfilled_days })}
              </button>`
            : nothing
        }
      </div>
      ${
        r
          ? html`<p class=${r.ok ? "result" : "result bad"} role="status">
              ${
                r.ok
                  ? r.removed !== undefined
                    ? this.tr("savings.bf_removed", { n: r.removed })
                    : r.days
                      ? this.tr("savings.bf_done", {
                          n: r.days,
                          first: this.date(r.first as string),
                          last: this.date(r.last as string),
                          skipped: r.skipped ?? 0,
                          unpriced: (r.hours ?? 0) - (r.priced_hours ?? 0),
                        }) +
                        (r.price_failed_days
                          ? ` ${this.tr("savings.bf_ez_failed", { n: r.price_failed_days })}`
                          : "") +
                        (r.warnings?.includes("pv_in_battery_counters")
                          ? ` ${this.tr("savings.bf_warn_pv")}`
                          : "")
                      : this.tr("savings.bf_nothing")
                  : this.tr(`savings.bf_err_${r.error}`, {
                      entities: (r.entities ?? []).join(", "),
                    })
              }
            </p>`
          : nothing
      }
    </section>`;
  }

  private async runRepair(): Promise<void> {
    if (!this.repair || this.repairBusy) return;
    this.repairBusy = true;
    this.repairResult = null;
    try {
      this.repairResult = await this.repair(this.repairForm);
    } catch (err) {
      this.repairResult = {
        ok: false,
        error: (err as { message?: string })?.message ?? String(err),
      };
    } finally {
      this.repairBusy = false;
      this.repairAsk = false;
    }
  }

  private askRepair(date: string): void {
    this.repairForm = { ...this.repairForm, date };
    this.repairResult = null;
    this.repairAsk = true;
  }

  private repairTotals(r: RepairResult): string {
    const names: Record<string, string> = {
      solar_ext_kwh: this.tr("savings.rp_c_solar"),
      import_kwh: this.tr("savings.rp_import"),
      export_kwh: this.tr("savings.rp_export"),
    };
    return Object.keys(r.after_kwh ?? {})
      .map(
        (k) =>
          `${names[k] ?? k} ${number(r.before_kwh?.[k] ?? 0, this.locale, 1)} → ${number(r.after_kwh?.[k] ?? 0, this.locale, 1)} kWh`,
      )
      .join(", ");
  }

  /** OPDRACHT-teller-dag-corrigeren: a day with an impossible counter rebuilt, after a confirmation. */
  /** The days to pick from: yesterday back to 30 days ago (newest first), as local dates. */
  private repairDays(): string[] {
    const out: string[] = [];
    const now = new Date();
    for (let i = 0; i <= 30; i++) {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
      out.push(
        `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`,
      );
    }
    return out;
  }

  private renderRepair(view: SavingsView): TemplateResult {
    const f = this.repairForm;
    const r = this.repairResult;
    const suspect = view.suspect_solar_days ?? [];
    const ready =
      Boolean(f.date) && !(f.mode === "estimate" && f.counters !== "solar");
    return html`<section class="card repair" aria-labelledby="sv-rp">
      <h2 id="sv-rp">${this.tr("savings.rp_title")}</h2>
      ${suspect.map(
        (d) =>
          html`<p class="warn">
            ${this.tr("savings.rp_suspect", { date: this.date(`${d.date}T12:00:00Z`), kwh: number(d.kwh, this.locale, 1), highest: number(d.highest_before_kwh, this.locale, 1) })}
            <button
              type="button"
              class="ghost"
              ?disabled=${this.repairBusy}
              @click=${() => this.askRepair(d.date)}
            >
              ${this.tr("savings.rp_button")}
            </button>
            ${
              this.confirmDay
                ? html`<button
                    type="button"
                    class="ghost"
                    ?disabled=${this.repairBusy}
                    @click=${async () => {
                      this.repairBusy = true;
                      try {
                        await this.confirmDay?.(d.date);
                      } finally {
                        this.repairBusy = false;
                      }
                    }}
                  >
                    ${this.tr("savings.rp_confirm")}
                  </button>`
                : nothing
            }
          </p>`,
      )}
      <p class="muted">${this.tr("savings.rp_intro")}</p>
      <div class="form">
        <label class="field" for="rp-date">
          <span>${this.tr("savings.rp_date")}</span>
          <select
            id="rp-date"
            @change=${(e: Event) => {
              const v = (e.target as HTMLSelectElement).value;
              this.repairOther = v === "other";
              this.repairForm = { ...f, date: v === "other" ? "" : v };
              this.repairAsk = false;
            }}
          >
            <option value="" ?selected=${!f.date && !this.repairOther}>
              ${this.tr("savings.rp_pick")}
            </option>
            ${this.repairDays().map(
              (d) =>
                html`<option
                  value=${d}
                  ?selected=${d === f.date && !this.repairOther}
                >
                  ${this.date(`${d}T12:00:00Z`)}
                </option>`,
            )}
            <option value="other" ?selected=${this.repairOther}>
              ${this.tr("savings.rp_other")}
            </option>
          </select>
          ${
            this.repairOther
              ? html`<input
                  type="date"
                  lang=${this.locale}
                  aria-label=${this.tr("savings.rp_date")}
                  .value=${f.date}
                  @change=${(e: Event) => {
                    this.repairForm = {
                      ...f,
                      date: (e.target as HTMLInputElement).value,
                    };
                    this.repairAsk = false;
                  }}
                />`
              : nothing
          }
        </label>
        <label class="field" for="rp-counters">
          <span>${this.tr("savings.rp_counters")}</span>
          <select
            id="rp-counters"
            .value=${f.counters}
            @change=${(e: Event) => {
              const counters = (e.target as HTMLSelectElement)
                .value as RepairCounters;
              this.repairForm = {
                ...f,
                counters,
                mode: counters === "solar" ? f.mode : "statistics",
              };
              this.repairAsk = false;
            }}
          >
            ${(["solar", "grid", "all"] as const).map(
              (c) =>
                html`<option value=${c} ?selected=${c === f.counters}>
                  ${this.tr(`savings.rp_c_${c}`)}
                </option>`,
            )}
          </select>
        </label>
        <label class="field" for="rp-mode">
          <span>${this.tr("savings.rp_mode")}</span>
          <select
            id="rp-mode"
            .value=${f.mode}
            @change=${(e: Event) => {
              this.repairForm = {
                ...f,
                mode: (e.target as HTMLSelectElement).value as RepairMode,
              };
              this.repairAsk = false;
            }}
          >
            <option value="statistics" ?selected=${f.mode === "statistics"}>
              ${this.tr("savings.rp_m_statistics")}
            </option>
            <option
              value="estimate"
              ?selected=${f.mode === "estimate"}
              ?disabled=${f.counters !== "solar"}
            >
              ${this.tr("savings.rp_m_estimate")}
            </option>
          </select>
        </label>
      </div>
      ${
        this.repairAsk && f.date
          ? html`<p class="warn" role="alert">
                ${this.tr(`savings.rp_confirm_${f.mode}`, { date: this.date(`${f.date}T12:00:00Z`) })}
              </p>
              <div class="buttons">
                <button
                  type="button"
                  class="primary"
                  ?disabled=${this.repairBusy}
                  @click=${() => void this.runRepair()}
                >
                  ${this.tr(this.repairBusy ? "savings.rp_busy" : "savings.rp_yes")}
                </button>
                <button
                  type="button"
                  class="ghost"
                  ?disabled=${this.repairBusy}
                  @click=${() => (this.repairAsk = false)}
                >
                  ${this.tr("savings.rp_cancel")}
                </button>
              </div>`
          : html`<div class="buttons">
              <button
                type="button"
                class="primary"
                ?disabled=${!ready || this.repairBusy}
                @click=${() => this.askRepair(f.date)}
              >
                ${this.tr("savings.rp_button")}
              </button>
            </div>`
      }
      ${
        r
          ? html`<p class=${r.ok ? "result" : "result bad"} role="status">
              ${
                r.ok
                  ? this.tr("savings.rp_done", {
                      date: this.date(`${r.date}T12:00:00Z`),
                      totals: this.repairTotals(r),
                    })
                  : this.tr(`savings.rp_err_${r.error}`)
              }
            </p>`
          : nothing
      }
    </section>`;
  }

  private date(iso: string): string {
    return dateFormat(this.locale, {
      day: "numeric",
      month: "long",
      year: "numeric",
      timeZone: this.timeZone,
    }).format(new Date(iso));
  }

  private renderHero(s: SavingsSummary): TemplateResult {
    if (
      s.cost === null ||
      s.cost_no_battery === null ||
      s.savings_battery === null
    )
      return html`<p class="muted">${this.tr("savings.no_data")}</p>`;
    const solar =
      s.includes_solar && s.savings_total != null && s.cost_no_solar != null;
    const saved = solar ? (s.savings_total as number) : s.savings_battery;
    const loss = saved < 0;
    const max = Math.max(
      s.cost,
      s.cost_no_battery,
      solar ? (s.cost_no_solar as number) : 0,
      0.01,
    );
    return html`<div class="big ${loss ? "loss" : "win"}">
        <span class="amount"
          >${loss ? "−" : ""}${euro(Math.abs(saved), this.locale)}</span
        >
        <span class="label"
          >${this.tr(loss ? "savings.lost" : "savings.saved")}</span
        >
      </div>
      <div class="compare">
        ${
          solar
            ? html`<div class="row">
                <span class="name">${this.tr("savings.without_both")}</span>
                <span class="ubar"
                  ><i
                    class="ns"
                    style="width:${(Math.max(0, s.cost_no_solar as number) / max) * 100}%"
                  ></i
                ></span>
                <span class="val"
                  >${euro(s.cost_no_solar as number, this.locale)}</span
                >
              </div>`
            : nothing
        }
        <div class="row">
          <span class="name">${this.tr("savings.without")}</span>
          <span class="ubar"
            ><i
              class="nb"
              style="width:${(Math.max(0, s.cost_no_battery) / max) * 100}%"
            ></i
          ></span>
          <span class="val">${euro(s.cost_no_battery, this.locale)}</span>
        </div>
        <div class="row">
          <span class="name">${this.tr(`savings.cost_${this.period}`)}</span>
          <span class="ubar"
            ><i
              class="paid"
              style="width:${(Math.max(0, s.cost) / max) * 100}%"
            ></i
          ></span>
          <span class="val">${euro(s.cost, this.locale)}</span>
        </div>
      </div>
      ${
        s.incomplete_quarters
          ? html`<p class="warn">
              ${this.tr("savings.incomplete", { n: s.incomplete_quarters, total: s.quarters })}
            </p>`
          : (s as { short?: boolean }).short
            ? html`<p class="warn">
                ${this.tr("savings.yesterday_short", { n: s.quarters })}
              </p>`
            : nothing
      }
      ${
        s.includes_solar && s.solar_quarters_missing
          ? html`<p class="info">
              ${this.tr("savings.solar_partial", {
                n: s.quarters - s.solar_quarters_missing,
                total: s.quarters,
              })}
            </p>`
          : nothing
      }`;
  }

  private renderDays(days: SavingsDay[]): TemplateResult {
    if (!days.length)
      return html`<p class="muted">${this.tr("savings.no_data")}</p>`;
    const withSolar =
      !this.batteryOnly && days.some((d) => d.savings_solar != null);
    const { top, bottom } = dayScale(days, withSolar);
    const span = top - bottom;
    const zero = (top / span) * 100;
    const fmtDay = (d: string) =>
      dateFormat(this.locale, {
        weekday: "short",
        day: "numeric",
        month: "short",
        timeZone: "UTC",
      }).format(new Date(`${d}T12:00:00Z`));
    const total = days.reduce(
      (a, d) =>
        a + (d.savings_battery ?? 0) + (withSolar ? (d.savings_solar ?? 0) : 0),
      0,
    );
    const toggle = days.some((d) => d.savings_solar != null)
      ? html`<label class="only">
          <input
            type="checkbox"
            .checked=${this.batteryOnly}
            @change=${(e: Event) => (this.batteryOnly = (e.target as HTMLInputElement).checked)}
          />
          ${this.tr("savings.battery_only")}
        </label>`
      : nothing;
    const pick = this.dayPick != null ? days[this.dayPick] : undefined;
    const unsure = dayUnsure;
    const hourlyIdx = days.flatMap((d, i) => (d.hourly ? [i] : []));
    const pct = (i: number) => (i / days.length) * 100;
    const readout = pick
      ? (() => {
          const bat = pick.savings_battery;
          const sun = withSolar ? (pick.savings_solar ?? 0) : 0;
          const g = dayGaps(pick);
          const notes = [
            g
              ? g.est
                ? this.tr("savings.day_est_q", { t: this.quarterTime(g.est) })
                : ""
              : pick.estimated
                ? this.tr("savings.day_estimated")
                : "",
            g
              ? g.miss
                ? this.tr("savings.day_miss_q", { t: this.quarterTime(g.miss) })
                : ""
              : pick.incomplete
                ? this.tr("savings.day_incomplete")
                : "",
            pick.hourly ? this.tr("savings.day_hourly") : "",
          ].filter(Boolean);
          return html`<strong>${fmtDay(pick.day)}</strong>
            ${bat === null ? this.tr("savings.unknown") : html`<strong>${euro(bat + sun, this.locale)}</strong>`}
            ${
              withSolar && pick.savings_solar != null && bat !== null
                ? html`<span class="muted"
                    >·
                    ${this.tr("savings.day_split", { sun: euro(pick.savings_solar, this.locale), bat: euro(bat, this.locale) })}</span
                  >`
                : nothing
            }
            ${notes.length ? html`<span class="muted">· ${notes.join(", ")}</span>` : nothing}`;
        })()
      : html`<span class="muted"
          >${this.tr("savings.days_total", { n: days.length, amount: euro(total, this.locale) })}</span
        >`;
    return html`<div class="dhead">
        <p class="readout" aria-live="polite">${readout}</p>
        ${toggle}
      </div>
      <div class="dchart" @mouseleave=${() => (this.dayPick = null)}>
        <div class="daxis" aria-hidden="true">
          <span style="top:0">${euro(top, this.locale)}</span>
          <span style="top:${zero}%">€ 0</span>
          ${bottom < 0 ? html`<span style="top:100%">−${euro(-bottom, this.locale)}</span>` : nothing}
        </div>
        <div class="grid" style="top:0"></div>
        <div class="grid" style="top:${zero / 2}%"></div>
        <div class="dbars">
          <div class="zero" style="top:${zero}%"></div>
          ${days.map((d, idx) => {
            const bat = d.savings_battery ?? 0;
            const sun = withSolar ? Math.max(d.savings_solar ?? 0, 0) : 0;
            const v = bat + sun;
            const shown = Math.max(bottom, Math.min(top, v));
            const cut = shown !== v;
            const h = (Math.abs(shown) / span) * 100;
            const style =
              v >= 0
                ? `top:${zero - h}%;height:${h}%`
                : `top:${zero}%;height:${h}%`;
            const label = `${fmtDay(d.day)}: ${d.savings_battery === null ? this.tr("savings.unknown") : euro(v, this.locale)}`;
            // Stacked: the solar part from zero, the battery on top of it (or below zero when negative).
            const sunH =
              withSolar && sun > 0 ? (Math.min(sun, top) / span) * 100 : 0;
            const batShown =
              bat >= 0
                ? Math.min(bat, Math.max(top - sun, 0))
                : Math.max(bat, bottom);
            const batH = (Math.abs(batShown) / span) * 100;
            const batStyle =
              bat >= 0
                ? `top:${zero - sunH - batH}%;height:${batH}%`
                : `top:${zero}%;height:${batH}%`;
            const on = this.dayPick === idx;
            return html`<button
              type="button"
              class=${`dcol${on ? " on" : ""}${this.dayPick != null && !on ? " dim" : ""}`}
              aria-label=${label}
              @mouseenter=${() => (this.dayPick = idx)}
              @focus=${() => (this.dayPick = idx)}
              @click=${() => (this.dayPick = idx)}
            >
              ${
                withSolar
                  ? html`${sunH > 0 ? html`<i class="sun" style="top:${zero - sunH}%;height:${sunH}%"></i>` : nothing}
                      <i
                        class=${bat >= 0 ? "win" : "loss"}
                        style=${batStyle}
                      ></i>`
                  : html`<i
                      class=${v >= 0 ? "win" : "loss"}
                      style=${style}
                    ></i>`
              }
              ${cut ? html`<span class=${v >= 0 ? "cap up" : "cap down"} aria-hidden="true">${v >= 0 ? "▲" : "▼"}</span>` : nothing}
              ${unsure(d) ? html`<span class="dot" aria-hidden="true"></span>` : nothing}
            </button>`;
          })}
        </div>
        <div class="dticks" aria-hidden="true">
          ${days.map((d, i) =>
            i % 7 === 0 && days.length - i > 3
              ? html`<span style="left:${((i + 0.5) / days.length) * 100}%"
                  >${dateFormat(this.locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(`${d.day}T12:00:00Z`))}</span
                >`
              : nothing,
          )}
        </div>
        ${
          hourlyIdx.length
            ? html`<div
                class="hrange"
                style="left:${pct(hourlyIdx[0])}%;width:${pct(hourlyIdx[hourlyIdx.length - 1] + 1) - pct(hourlyIdx[0])}%"
              >
                <span>${this.tr("savings.leg_hourly")}</span>
              </div>`
            : nothing
        }
      </div>
      <div class="legend">
        ${withSolar ? html`<span><i class="sw sun"></i>${this.tr("savings.leg_sun")}</span>` : nothing}
        <span><i class="sw win"></i>${this.tr("savings.leg_win")}</span>
        ${days.some((d) => (d.savings_battery ?? 0) < 0) ? html`<span><i class="sw loss"></i>${this.tr("savings.leg_loss")}</span>` : nothing}
        ${days.some(unsure) ? html`<span><i class="dot"></i>${this.tr("savings.leg_unsure")}</span>` : nothing}
        <span class="hint">${this.tr("savings.days_hint")}</span>
      </div>`;
  }

  /** Quarters as time: "45 min" or "1,5 uur". */
  private quarterTime(q: number): string {
    if (q < 4) return `${q * 15} min`;
    const h = numberFormat(this.locale, {
      maximumFractionDigits: 2,
    }).format(q / 4);
    return this.tr("savings.hours", { h });
  }

  private renderSplit(s: SavingsSummary): TemplateResult {
    const solar = s.savings_solar_via_battery;
    const trade = s.savings_trade;
    const avg =
      s.discharge_kwh > 0 && s.savings_battery !== null
        ? s.savings_battery / s.discharge_kwh
        : null;
    const sun = s.includes_solar && s.savings_solar != null;
    return html`${
        sun
          ? html`<dl class="group">
                <div class="grouphead">
                  <dt><i class="sw sun"></i>${this.tr("savings.sun_group")}</dt>
                  <dd>${euro(s.savings_solar as number, this.locale)}</dd>
                </div>
                <div>
                  <dt>${this.tr("savings.sun_direct")}</dt>
                  <dd>${euro(s.solar_direct_value ?? 0, this.locale)}</dd>
                  <p>
                    ${kwh(s.solar_direct_kwh ?? 0, this.locale)} ·
                    ${this.tr("savings.sun_direct_help")}
                  </p>
                </div>
                <div>
                  <dt>${this.tr("savings.sun_export")}</dt>
                  <dd>${euro(s.solar_export_value ?? 0, this.locale)}</dd>
                  <p>
                    ${this.tr("savings.sun_export_help")}${
                      s.solar_bonus_value
                        ? ` ${this.tr("savings.sun_bonus", { euro: euro(s.solar_bonus_value, this.locale) })}`
                        : ""
                    }${
                      this.view?.saldering_until &&
                      new Date() >= new Date(this.view.saldering_until)
                        ? ` ${this.tr("savings.sun_after_saldering")}`
                        : ""
                    }
                  </p>
                </div>
              </dl>
              <dl class="group">
                <div class="grouphead">
                  <dt>
                    <i class="sw win"></i>${this.tr("savings.battery_group")}
                  </dt>
                  <dd>
                    ${s.savings_battery === null ? "–" : euro(s.savings_battery, this.locale)}
                  </dd>
                </div>
              </dl>`
          : nothing
      }
      <dl>
        <div>
          <dt><i class="sw solar"></i>${this.tr("savings.solar_part")}</dt>
          <dd>${solar === null ? "–" : euro(solar, this.locale)}</dd>
          <p>${this.tr("savings.solar_part_help")}</p>
        </div>
        <div>
          <dt><i class="sw trade"></i>${this.tr("savings.trade_part")}</dt>
          <dd>${trade === null ? "–" : euro(trade, this.locale)}</dd>
          <p>${this.tr("savings.trade_part_help")}</p>
        </div>
      </dl>
      <div class="facts">
        <span
          ><b>${kwh(s.charge_kwh, this.locale)}</b>
          ${this.tr("savings.charged")}</span
        >
        <span
          ><b>${kwh(s.discharge_kwh, this.locale)}</b>
          ${this.tr("savings.delivered")}</span
        >
        ${avg !== null ? html`<span><b>${euroKwh(avg, this.locale)}</b> ${this.tr("savings.per_kwh")}</span>` : nothing}
        ${sun && s.solar_kwh != null ? html`<span><b>${kwh(s.solar_kwh, this.locale)}</b> ${this.tr("savings.sun_total")}</span>` : nothing}
        ${sun && s.self_consumption != null ? html`<span><b>${Math.round(s.self_consumption * 100)} %</b> ${this.tr("savings.self_consumption")}</span>` : nothing}
      </div>
      ${
        sun && (s.solar_basis === "sets" || this.solarFromSets)
          ? html`<p class="sunnote">
              ${this.tr("savings.solar_from_sets")}
              <button
                type="button"
                class="link"
                @click=${() => this.openGroup("sources")}
              >
                ${this.tr("savings.solar_from_sets_link")}
              </button>
            </p>`
          : nothing
      }`;
  }

  static override styles = css`
    .use {
      grid-column: 1 / -1;
    }
    .foot {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: inherit;
      align-items: start;
    }
    .foot:has(details.tools[open]) {
      grid-template-columns: minmax(0, 1fr);
    }
    .use .head {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      justify-content: space-between;
    }
    .usetable {
      width: 100%;
      border-collapse: collapse;
      margin-top: 10px;
      font-size: 14px;
    }
    .usetable th {
      text-align: left;
      font-size: 12px;
      font-weight: 500;
      color: var(--z-muted);
      padding: 4px 8px;
    }
    .usetable td {
      padding: 7px 8px;
      border-top: 1px solid var(--z-border);
      vertical-align: middle;
    }
    .usetable td small {
      display: block;
      font-size: 12px;
    }
    .usetable .num {
      text-align: right;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }
    .usetable .ubar {
      width: 28%;
    }
    .usetable .ubar span {
      display: block;
      height: 8px;
      border-radius: 4px;
      background: var(--z-accent, #2bd4a4);
      opacity: 0.75;
    }
    .usetable tr.urest td {
      color: var(--z-muted);
    }
    .usetable tfoot td {
      font-weight: 600;
      border-top: 2px solid var(--z-border);
    }
    details.fold > summary {
      cursor: pointer;
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    details.fold > summary::before {
      content: "▸";
      position: absolute;
      margin-left: -18px;
      color: var(--z-muted);
    }
    details.fold[open] > summary::before {
      content: "▾";
    }
    details.fold > summary {
      padding-left: 18px;
    }
    details.fold > summary .t {
      font-size: 18px;
      font-weight: 600;
    }
    details.fold > .card {
      border: 0;
      padding-left: 0;
      padding-right: 0;
      background: none;
    }
    .sunnote {
      margin: 8px 0 0;
      font-size: 12.5px;
      color: var(--z-muted);
    }
    .sunnote .link {
      border: 0;
      background: none;
      padding: 0;
      font: inherit;
      color: var(--z-text);
      text-decoration: underline;
      cursor: pointer;
    }
    :host {
      display: block;
      color: var(--z-text);
      font-family: var(--z-font);
    }
    .layout {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 16px;
    }
    .payback {
      grid-column: 1 / -1;
    }
    .slabel {
      color: var(--z-muted);
      font-size: 12px;
      font-weight: 600;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }
    .pbgrid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 24px;
    }
    .pbleft,
    .pbright {
      display: flex;
      flex-direction: column;
      gap: 10px;
      min-width: 0;
    }
    .pbprog {
      display: grid;
      grid-template-columns: auto minmax(80px, 1fr) auto;
      align-items: center;
      gap: 12px;
    }
    .pbbar {
      display: block;
      min-width: 80px;
      height: 10px;
      border-radius: 6px;
      background: var(--z-track);
      overflow: hidden;
    }
    .pbbar i {
      display: block;
      height: 100%;
      border-radius: 6px;
      background: var(--z-export);
    }
    .pbstats {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 12px;
      border-top: 1px solid var(--z-border);
      padding-top: 10px;
    }
    .pbstats div {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .pbstats b {
      font-family: var(--z-font-head);
      font-size: 20px;
      font-variant-numeric: tabular-nums;
    }
    .pbstats b.win {
      color: var(--z-export);
    }
    .pbcols {
      display: flex;
      align-items: flex-end;
      gap: 6px;
      height: 120px;
    }
    .pbcols i {
      flex: 1;
      border-radius: 4px 4px 0 0;
      background: var(--z-export);
    }
    .pbcols i.exp {
      background: color-mix(in srgb, var(--z-export) 35%, transparent);
    }
    .pbcols i.now {
      outline: 2px solid var(--z-text);
      outline-offset: -2px;
    }
    .pbaxis {
      display: flex;
      gap: 6px;
      color: var(--z-muted);
      font-size: 11px;
    }
    .pbaxis span {
      flex: 1;
      text-align: center;
    }
    .pbcols.ahead {
      height: 140px;
    }
    .pbcol {
      flex: 1;
      height: 100%;
      display: flex;
      flex-direction: column;
      justify-content: flex-end;
      align-items: center;
      gap: 3px;
      min-width: 0;
    }
    .pbcol small {
      font-size: 11px;
      color: var(--z-muted);
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }
    .pbcol i {
      flex: none;
      width: 100%;
      border-radius: 4px 4px 0 0;
    }
    .pbcol i.meas {
      background: var(--z-export);
    }
    .pbcol i.exp {
      background: color-mix(in srgb, var(--z-export) 35%, transparent);
    }
    .pbcol i.now {
      outline: 2px solid var(--z-text);
      outline-offset: -2px;
    }
    .pbnav {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }
    .pbyear {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: var(--z-track);
      border-radius: 999px;
      padding: 2px;
    }
    .pbyear b {
      font-variant-numeric: tabular-nums;
      min-width: 44px;
      text-align: center;
    }
    .pbyear button {
      border: 0;
      background: transparent;
      color: var(--z-text);
      width: 28px;
      height: 28px;
      border-radius: 999px;
      font-size: 18px;
      cursor: pointer;
    }
    .pbyear button:disabled {
      opacity: 0.3;
      cursor: default;
    }
    .pbaxis span.now {
      color: var(--z-text);
      font-weight: 700;
    }
    .payback .legend {
      color: var(--z-muted);
      font-size: 12px;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .payback .sw {
      width: 10px;
      height: 10px;
      border-radius: 3px;
      background: var(--z-export);
      display: inline-block;
    }
    .payback .sw.exp {
      margin-left: 10px;
      background: color-mix(in srgb, var(--z-export) 35%, transparent);
    }
    @media (max-width: 760px) {
      .pbgrid {
        grid-template-columns: 1fr;
      }
    }
    .card {
      background: var(--z-card);
      border: 1px solid var(--z-border);
      border-radius: 16px;
      padding: 20px 24px;
      min-width: 0;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    h2 {
      margin: 0;
      font-family: var(--z-font-head);
      font-size: 20px;
    }
    .head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }
    .tabs {
      display: inline-flex;
      padding: 3px;
      border-radius: 999px;
      background: var(--z-track);
    }
    .tabs button {
      min-height: 32px;
      padding: 0 12px;
      border: 0;
      border-radius: 999px;
      background: transparent;
      color: var(--z-text);
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }
    .tabs button:disabled {
      opacity: 0.4;
      cursor: default;
    }
    .tabs button.on {
      background: var(--z-text);
      color: var(--z-on-text);
      font-weight: 600;
    }
    .muted {
      margin: 0;
      color: var(--z-muted);
      font-size: 13px;
    }
    .big {
      display: flex;
      align-items: baseline;
      gap: 10px;
    }
    .amount {
      font-family: var(--z-font-head);
      font-size: 44px;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }
    .big.win .amount {
      color: var(--z-export);
    }
    .big.loss .amount {
      color: var(--z-deliver);
    }
    .label {
      color: var(--z-muted);
      font-size: 15px;
    }
    .compare {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .row {
      display: grid;
      grid-template-columns: 110px 1fr auto;
      align-items: center;
      gap: 10px;
      font-size: 14px;
    }
    .bar {
      height: 12px;
      border-radius: 6px;
      background: var(--z-track);
      overflow: hidden;
    }
    .bar i {
      display: block;
      height: 100%;
      border-radius: 6px;
    }
    .bar .nb {
      background: var(--z-hold-a);
    }
    .bar .ns {
      background: var(--z-solar);
    }
    .info {
      margin: 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: var(--z-track);
      color: var(--z-muted);
      font-size: 13px;
    }
    i.sun,
    .sw.sun {
      background: var(--z-solar);
    }
    .only {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 13px;
      color: var(--z-muted);
    }
    .subhead {
      margin: 4px 0 0;
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 14px;
      justify-content: space-between;
    }
    .subhead span {
      font-variant-numeric: tabular-nums;
    }
    .grouphead dt,
    .grouphead dd {
      font-size: 15px;
    }
    .bar .paid {
      background: var(--z-text);
    }
    .val {
      font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
    .warn {
      margin: 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: var(--z-warn-bg);
      color: var(--z-warn-text);
      font-size: 13px;
    }
    .bill {
      grid-column: 1 / -1;
    }
    .bill .head {
      align-items: flex-start;
    }
    .bill h2 + .muted {
      margin-top: 4px;
    }
    .bgrid {
      display: grid;
      grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
      gap: 28px;
      margin-top: 14px;
      align-items: start;
    }
    .bleft {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .bleft p {
      margin: 0;
    }
    .bbig {
      font-family: var(--z-font-head);
      font-size: 40px;
      font-weight: 700;
      line-height: 1.1;
    }
    .bbig small {
      margin-left: 8px;
      color: var(--z-muted);
      font-family: inherit;
      font-size: 15px;
      font-weight: 400;
    }
    .bbar {
      display: flex;
      height: 12px;
      overflow: hidden;
      border-radius: 6px;
      background: var(--z-track);
    }
    .bbar i {
      display: block;
      height: 100%;
    }
    .sofar {
      background: var(--z-charge);
    }
    .rest {
      background: var(--z-charge);
      opacity: 0.35;
    }
    .fixed {
      background: var(--z-hold-a);
    }
    .blg {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 14px;
      color: var(--z-muted);
      font-size: 12px;
    }
    .blg b {
      display: inline-block;
      width: 9px;
      height: 9px;
      margin-right: 5px;
      border-radius: 2px;
      vertical-align: -1px;
    }
    .bcmp {
      color: var(--z-muted);
      font-size: 13px;
      line-height: 1.6;
    }
    .bcmp b {
      color: var(--z-text);
    }
    .bcmp .good {
      color: var(--z-export);
      font-weight: 600;
      white-space: nowrap;
    }
    .bterm {
      padding: 10px 12px;
      border: 1px dashed var(--z-border);
      border-radius: 10px;
      color: var(--z-muted);
      font-size: 13px;
    }
    .bask {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 8px;
      padding: 12px 14px;
      border: 1px solid var(--z-warn-text);
      border-radius: 10px;
      font-size: 13px;
    }
    .linkb {
      padding: 0;
      border: 0;
      background: none;
      color: inherit;
      font: inherit;
      text-decoration: underline;
      cursor: pointer;
    }
    .brows {
      font-size: 14px;
    }
    .br {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      padding: 6px 0;
      border-bottom: 1px solid var(--z-border);
    }
    .br:last-child {
      border-bottom: 0;
    }
    .br small {
      display: block;
      color: var(--z-muted);
      font-size: 12px;
    }
    .br b {
      font-variant-numeric: tabular-nums;
      white-space: nowrap;
    }
    .br b.plain {
      font-weight: 500;
    }
    .br b.missing {
      color: var(--z-warn-text);
    }
    .br.tot {
      margin-top: 4px;
      padding-top: 9px;
      border-top: 1px solid var(--z-border);
      font-weight: 700;
    }
    .days,
    .foot {
      grid-column: 1 / -1;
    }
    .dchart {
      position: relative;
      height: 200px;
      margin: 14px 0 66px 56px;
    }
    .daxis span {
      position: absolute;
      left: -56px;
      width: 50px;
      transform: translateY(-50%);
      text-align: right;
      font-size: 11px;
      color: var(--z-muted);
    }
    .dbars {
      position: absolute;
      inset: 0;
      display: flex;
      gap: 3px;
    }
    .zero {
      position: absolute;
      left: 0;
      right: 0;
      border-top: 1px solid var(--z-border);
    }
    .dcol {
      position: relative;
      flex: 1 1 0;
      padding: 0;
      border: 0;
      background: none;
      cursor: pointer;
      font: inherit;
    }
    .dcol:focus-visible {
      outline: 2px solid var(--z-focus, var(--z-text));
      outline-offset: 2px;
    }
    .dcol.on::before {
      content: "";
      position: absolute;
      inset: -4px -1px;
      border-radius: 4px;
      background: rgba(255, 255, 255, 0.06);
    }
    .dcol.dim i {
      opacity: 0.55;
    }
    .grid {
      position: absolute;
      left: 0;
      right: 0;
      border-top: 1px dashed rgba(255, 255, 255, 0.06);
    }
    .dhead {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 6px 16px;
      min-height: 24px;
      margin-bottom: 6px;
    }
    .readout {
      margin: 0;
      font-size: 13px;
      display: flex;
      flex-wrap: wrap;
      gap: 0 6px;
    }
    .hrange {
      position: absolute;
      top: calc(100% + 42px);
      border-top: 1px solid var(--z-muted);
      font-size: 11px;
      color: var(--z-muted);
      text-align: center;
    }
    .hrange::before,
    .hrange::after {
      content: "";
      position: absolute;
      top: -4px;
      height: 4px;
      border-left: 1px solid var(--z-muted);
    }
    .hrange::before {
      left: 0;
    }
    .hrange::after {
      right: 0;
    }
    .hrange span {
      position: relative;
      top: 1px;
      padding: 0 6px;
    }
    .legend .hint {
      margin-left: auto;
    }
    .dcol i {
      position: absolute;
      left: 0;
      right: 0;
      border-radius: 2px;
    }
    i.win,
    .sw.win {
      background: var(--z-export);
    }
    i.loss,
    .sw.loss {
      background: var(--z-deliver);
    }
    .cap {
      position: absolute;
      left: 50%;
      transform: translateX(-50%);
      font-size: 9px;
      line-height: 1;
      color: var(--z-muted);
    }
    .cap.up {
      top: -11px;
    }
    .cap.down {
      bottom: -11px;
    }
    .dcol .dot {
      position: absolute;
      left: 50%;
      bottom: -9px;
      transform: translateX(-50%);
    }
    .dot {
      display: inline-block;
      width: 5px;
      height: 5px;
      border-radius: 50%;
      background: var(--z-muted);
    }
    .short {
      display: none;
    }
    .backfill,
    .repair {
      grid-column: 1 / -1;
    }
    .repair .warn {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px 12px;
      margin-bottom: 8px;
    }
    .form {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px 16px;
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13px;
      font-weight: 600;
    }
    .field em {
      font-weight: 400;
      color: var(--z-muted);
    }
    fieldset.field {
      margin: 0;
      padding: 0;
      border: 0;
      min-width: 0;
    }
    fieldset.field legend {
      padding: 0;
      margin-bottom: 4px;
    }
    .radio {
      display: flex;
      align-items: center;
      gap: 8px;
      min-height: 32px;
      font-weight: 400;
    }
    .radio input {
      min-height: 0;
      width: 18px;
      height: 18px;
      margin: 0;
    }
    .field input,
    .field select {
      min-height: 40px;
      padding: 0 10px;
      border: 1px solid var(--z-border);
      border-radius: 10px;
      background: var(--z-bg);
      color: var(--z-text);
      font: inherit;
      font-weight: 400;
    }
    .field select {
      appearance: none;
      padding-right: 32px;
      background-image:
        linear-gradient(45deg, transparent 50%, var(--z-muted) 50%),
        linear-gradient(135deg, var(--z-muted) 50%, transparent 50%);
      background-position:
        calc(100% - 18px) 50%,
        calc(100% - 13px) 50%;
      background-size: 5px 5px;
      background-repeat: no-repeat;
      cursor: pointer;
    }
    .field input[type="date"] {
      margin-top: 6px;
      color-scheme: dark;
    }
    .small {
      font-size: 12px;
    }
    .buttons {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .buttons button {
      min-height: 44px;
      padding: 0 16px;
      border-radius: 10px;
      font: inherit;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
    }
    .primary {
      border: 0;
      background: var(--z-text);
      color: var(--z-on-text);
    }
    .ghost {
      border: 1px solid var(--z-border);
      background: transparent;
      color: var(--z-text);
    }
    button:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }
    .result {
      margin: 0;
      padding: 10px 14px;
      border-radius: 10px;
      background: var(--z-good-bg);
      color: var(--z-good-text);
      font-size: 13px;
    }
    .result.bad {
      background: var(--z-bad-bg);
      color: var(--z-bad-text);
    }
    .dticks {
      position: absolute;
      left: 0;
      right: 0;
      bottom: -20px;
      font-size: 11px;
      color: var(--z-muted);
    }
    .dticks span {
      position: absolute;
      transform: translateX(-50%);
      white-space: nowrap;
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 14px;
      font-size: 12px;
      color: var(--z-muted);
    }
    .legend span,
    dt {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .sw {
      width: 12px;
      height: 12px;
      border-radius: 3px;
      display: inline-block;
      flex: none;
    }
    .sw.solar {
      background: var(--z-solar);
    }
    .sw.trade {
      background: var(--z-charge);
    }
    dl {
      margin: 0;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    dl div {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 2px 12px;
    }
    dt {
      font-weight: 600;
      font-size: 14px;
    }
    dd {
      margin: 0;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }
    dl p {
      grid-column: 1 / -1;
      margin: 0;
      font-size: 13px;
      color: var(--z-muted);
      line-height: 1.45;
    }
    .facts {
      display: flex;
      flex-wrap: wrap;
      gap: 6px 16px;
      padding-top: 10px;
      border-top: 1px solid var(--z-border);
      font-size: 13px;
      color: var(--z-muted);
    }
    .facts b {
      color: var(--z-text);
    }
    .notes ul {
      margin: 0;
      padding-left: 18px;
      font-size: 13px;
      color: var(--z-muted);
      line-height: 1.5;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .skeleton {
      height: 320px;
      border-radius: 16px;
      background: var(--z-track);
    }
    @media (max-width: 900px) {
      .layout {
        grid-template-columns: 1fr;
      }
      .bgrid {
        grid-template-columns: 1fr;
        gap: 16px;
      }
      .bbig {
        font-size: 32px;
      }

      .card {
        padding: 16px;
      }
      .amount {
        font-size: 36px;
      }
      .long {
        display: none;
      }
      .short {
        display: inline;
      }
      .row {
        grid-template-columns: 90px 1fr auto;
      }
    }
  `;
}

declare global {
  interface HTMLElementTagNameMap {
    "zephyr-savings": ZephyrSavings;
  }
}
