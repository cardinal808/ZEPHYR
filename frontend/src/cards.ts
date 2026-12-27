// Dashboard cards (mock 04-12): prices and plan, and the sets. Loaded on demand by
// zephyr-cards.js (the small loader that HA loads on every page); this module is the real work.
import { dateFormat, localeFor, numberFormat } from "./format";
import { cardShows } from "./prices-plan";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";
import { element } from "./define";
import { language, t, type Lang } from "./i18n";
import "./prices-plan";
import type { Period, PlanView } from "./plan";
import { setNames, type SetInfo, type SetsView } from "./sets";
import { batteryEta, nowFlows } from "./now";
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
    `,
  ];
}

@element("zephyr-prices-card-body")
export class ZephyrPricesCardBody extends ZephyrCardBase {
  @property({ attribute: false }) config: PricesCardConfig = { type: "" };
  @state() private view?: PlanView;
  @state() private period?: Period;

  protected get every(): number {
    return REFRESH_MS;
  }

  protected async load(): Promise<void> {
    this.view = await this.hass!.callWS<PlanView>({ type: "zephyr/plan" });
  }

  protected override render(): TemplateResult {
    const c = this.config;
    const height = Math.min(480, Math.max(60, Number(c.height) || 96));
    return html`<ha-card>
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
          height,
        }}
        @zephyr-period=${(e: CustomEvent<Period>) => {
          e.stopPropagation();
          this.period = e.detail;
        }}
      ></zephyr-prices-plan>
    </ha-card>`;
  }
}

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

  protected get every(): number {
    return SETS_REFRESH_MS;
  }

  protected async load(): Promise<void> {
    this.view = await this.hass!.callWS<SetsView>({ type: "zephyr/sets" });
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

  private openPanel(): void {
    history.pushState(null, "", "/zephyr");
    window.dispatchEvent(new CustomEvent("location-changed"));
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
    return html`<ha-card class="compact">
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
        return html`<button
          type="button"
          class="cset"
          @click=${() => this.openPanel()}
        >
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
    </ha-card>`;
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
    `,
  ];
}

// --- editors: plain HA form (ha-form) so the card editor looks like any other card ---

type SchemaItem =
  | { name: string; selector: Record<string, unknown> }
  | { name: string; type: "expandable"; flatten: true; schema: SchemaItem[] };
type Schema = SchemaItem[];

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
  protected schema(): Schema {
    return [
      { name: "title", selector: { text: {} } },
      { name: "packs", selector: { boolean: {} } },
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
