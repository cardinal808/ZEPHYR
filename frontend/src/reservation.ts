// OPDRACHT-ui-reservering (Z8c): a charge point that charges at a fixed time, planned in the car or the
// charge point. Saved with ``zephyr.plan_flexible`` as fixed blocks; ZEPHYR plans the batteries around it.
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";

import { element } from "./define";

import {
  clock,
  euro,
  kwh as kwhText,
  watts,
  numberFormat,
  dateFormat,
} from "./format";
import { type Lang, t } from "./i18n";

export type ReserveBattery = "free" | "no_charge" | "hold" | "limit";

/** ``get_plan`` → ``flexible.loads[load]``: the request and, once planned, the result. */
export interface FlexLoad {
  request?: {
    fixed_blocks?: { start: string; end: string; power_w: number }[];
    battery?: ReserveBattery;
    battery_max_charge_w?: number | null;
    /** A per set, on the set's phase (Z8b); the panel enters W per set. */
    battery_max_charge_a?: number | null;
    /** W per set, when the backend keeps the limit per set (S3). */
    battery_max_charge_w_per_set?: number | null;
  };
  fixed?: boolean;
  kwh?: number;
  cost?: number;
  conflicts?: { start: string; end: string; kind?: string; over_w?: number }[];
  battery?: ReserveBattery;
  /** Z9 (OPDRACHT-ui-plan-feedback): the zonoverschot part, the saving and ZEPHYR's cheaper choice. */
  solar_kwh?: number;
  saving?: number;
  best?: {
    blocks: { start: string; end: string; power_w: number }[];
    cost: number;
    solar_kwh: number;
  } | null;
  blocks?: { start: string; end: string; power_w: number }[];
}

/** First start and last end of a list of blocks. */
export function span(
  blocks: { start: string; end: string }[] | undefined,
): { start: string; end: string } | null {
  if (!blocks?.length) return null;
  return { start: blocks[0].start, end: blocks[blocks.length - 1].end };
}

/** The reservation with ZEPHYR's cheaper blocks (*Neem over*), keeping the battery choice. */
export function takeBest(
  consumerId: string,
  saved: FlexLoad,
  d: ReserveDraft,
): Record<string, unknown> | null {
  const best = saved.best?.blocks;
  if (!best?.length) return null;
  return {
    load: loadKey(consumerId),
    consumer: consumerId,
    origin: "manual",
    fixed_blocks: best.map((b) => ({
      start: b.start,
      end: b.end,
      power_w: b.power_w,
    })),
    battery: d.battery,
    ...limitPayload(d),
  };
}

/** The battery rule of the last reservation by hand for this charge point (kept by ZEPHYR,
 * ``battery_choice`` in ``get_plan``): the default of a new one. */
export interface BatteryChoice {
  battery: ReserveBattery;
  battery_max_charge_w?: number | null;
  battery_max_charge_w_per_set?: number | null;
}

export interface ReserveDraft {
  start: string;
  end: string;
  power_w: number;
  battery: ReserveBattery;
  battery_max_charge_w: number;
  /** S3: the limit for each set instead of all sets together. */
  limit_per_set?: boolean;
}

/** The limit in the request: W for all sets together, or W per set (``battery_max_charge_w_per_set``,
 * since #694; before, A per set rounded to 0.1 A made 800 W into 805 W). */
export function limitPayload(
  d: Pick<ReserveDraft, "battery" | "battery_max_charge_w" | "limit_per_set">,
): Record<string, number> {
  if (d.battery !== "limit") return {};
  return d.limit_per_set
    ? { battery_max_charge_w_per_set: Math.round(d.battery_max_charge_w) }
    : { battery_max_charge_w: Math.round(d.battery_max_charge_w) };
}

/** The limit of a saved reservation for the summary: per set when the backend kept it, else the
 * total for all sets together (an older backend turns A per set into one total). */
export function savedLimit(
  r: FlexLoad["request"] | undefined,
): { w: number; perSet: boolean } | null {
  if (!r || r.battery !== "limit") return null;
  if (r.battery_max_charge_w_per_set != null)
    return { w: r.battery_max_charge_w_per_set, perSet: true };
  if (r.battery_max_charge_a != null)
    return { w: Math.round(r.battery_max_charge_a * 230), perSet: true };
  return r.battery_max_charge_w != null
    ? { w: r.battery_max_charge_w, perSet: false }
    : null;
}

export const DEFAULT_POWER_W = 11000;

export function loadKey(consumerId: string): string {
  return `reservering_${consumerId}`;
}

/** Local "YYYY-MM-DDTHH:MM" of a moment, for an <input type="datetime-local">. */
export function localInput(ms: number, timeZone: string): string {
  const parts = dateFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(ms));
  const get = (k: string) => parts.find((p) => p.type === k)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

/** The moment of a local "YYYY-MM-DDTHH:MM" in ``timeZone`` (rounded to the quarter). */
export function fromLocalInput(value: string, timeZone: string): number {
  const guess = Date.parse(`${value}:00Z`);
  // The offset of the zone at that moment: format the guess back and correct by the difference.
  const back = Date.parse(`${localInput(guess, timeZone)}:00Z`);
  const ms = guess - (back - guess);
  return Math.round(ms / 900_000) * 900_000;
}

/** "YYYY-MM-DD" plus `days` (calendar days, no clock involved). */
function addDays(date: string, days: number): string {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

/** Calendar days from `a` to `b` ("YYYY-MM-DD"). */
function dayDiff(a: string, b: string): number {
  const ms = (x: string) => {
    const [y, m, d] = x.split("-").map(Number);
    return Date.UTC(y, m - 1, d);
  };
  return Math.round((ms(b) - ms(a)) / 86_400_000);
}

/** OPDRACHT-ui-reservering-en-vakantiedata §1: a new *Van*. Its date moved: *Tot* moves the same
 * number of days (same clock). Only its time moved: *Tot* stays, unless it would come before *Van*;
 * then it keeps the duration it had. Local "YYYY-MM-DDTHH:MM" in and out; `days` = how far *Tot*
 * moved (0 when only the duration rule applied). */
export function shiftEnd(
  oldStart: string,
  newStart: string,
  end: string,
  timeZone: string,
): { end: string; days: number } {
  if (!oldStart || !newStart || !end) return { end, days: 0 };
  const days = dayDiff(oldStart.slice(0, 10), newStart.slice(0, 10));
  let next = days ? `${addDays(end.slice(0, 10), days)}${end.slice(10)}` : end;
  const from = fromLocalInput(newStart, timeZone);
  if (fromLocalInput(next, timeZone) <= from) {
    const span =
      fromLocalInput(end, timeZone) - fromLocalInput(oldStart, timeZone);
    next = localInput(from + (span > 0 ? span : 4 * 3600_000), timeZone);
    return { end: next, days: 0 };
  }
  return { end: next, days };
}

/** Tonight 01:00–05:00 local (tomorrow's 01:00 once it is past 01:00 today). */
export function defaultWindow(
  nowMs: number,
  timeZone: string,
): { start: string; end: string } {
  const today = localInput(nowMs, timeZone).slice(0, 10);
  let start = fromLocalInput(`${today}T01:00`, timeZone);
  if (start <= nowMs)
    start = fromLocalInput(
      `${localInput(start + 26 * 3600_000, timeZone).slice(0, 10)}T01:00`,
      timeZone,
    );
  return {
    start: localInput(start, timeZone),
    end: localInput(start + 4 * 3600_000, timeZone),
  };
}

/** The draft the dialog shows: the one being edited, else a new one ({@link reserveDraft}). */
export function openDraft(
  current: ReserveDraft | undefined,
  saved: FlexLoad | null,
  hasMeter: boolean,
  measuredMaxW: number | null,
  nowMs: number,
  timeZone: string,
  last: BatteryChoice | null = null,
): ReserveDraft {
  return (
    current ??
    reserveDraft(saved, hasMeter, measuredMaxW, nowMs, timeZone, last)
  );
}

/** The draft: from a saved reservation, else the defaults (hold without a meter on the charge point). */
export function reserveDraft(
  saved: FlexLoad | null | undefined,
  hasMeter: boolean,
  measuredMaxW: number | null,
  nowMs: number,
  timeZone: string,
  last: BatteryChoice | null = null,
): ReserveDraft {
  const block = saved?.request?.fixed_blocks?.[0];
  if (block)
    return {
      start: localInput(Date.parse(block.start), timeZone),
      end: localInput(Date.parse(block.end), timeZone),
      power_w: block.power_w,
      battery: saved?.request?.battery ?? "free",
      ...(saved?.request?.battery_max_charge_w_per_set != null
        ? {
            battery_max_charge_w: saved.request.battery_max_charge_w_per_set,
            limit_per_set: true,
          }
        : saved?.request?.battery_max_charge_a != null
          ? {
              battery_max_charge_w:
                Math.round((saved.request.battery_max_charge_a * 230) / 10) *
                10,
              limit_per_set: true,
            }
          : {
              battery_max_charge_w: saved?.request?.battery_max_charge_w ?? 800,
            }),
    };
  const window = {
    ...defaultWindow(nowMs, timeZone),
    power_w: measuredMaxW ?? DEFAULT_POWER_W,
  };
  // The choice of the last reservation by hand (OPDRACHT-ui-reservering-en-vakantiedata §2).
  if (last && BATTERY.includes(last.battery))
    return {
      ...window,
      battery: last.battery,
      ...(last.battery_max_charge_w_per_set != null
        ? {
            battery_max_charge_w: last.battery_max_charge_w_per_set,
            limit_per_set: true,
          }
        : { battery_max_charge_w: last.battery_max_charge_w ?? 800 }),
    };
  return {
    ...window,
    battery: hasMeter ? "free" : "hold",
    battery_max_charge_w: 800,
  };
}

/** The data for ``zephyr.plan_flexible``. */
export function reservePayload(
  consumerId: string,
  d: ReserveDraft,
  timeZone: string,
): Record<string, unknown> {
  return {
    load: loadKey(consumerId),
    consumer: consumerId,
    origin: "manual",
    fixed_blocks: [
      {
        start: new Date(fromLocalInput(d.start, timeZone)).toISOString(),
        end: new Date(fromLocalInput(d.end, timeZone)).toISOString(),
        power_w: Math.round(d.power_w),
      },
    ],
    battery: d.battery,
    ...limitPayload(d),
  };
}

const BATTERY: ReserveBattery[] = ["free", "no_charge", "hold", "limit"];

@element("zephyr-reservation")
export class ZephyrReservation extends LitElement {
  @property({ attribute: false }) uiLang: Lang = "en";
  @property() locale = "en";
  @property() timeZone = "UTC";
  @property({ attribute: false }) consumerId = "";
  @property({ attribute: false }) name = "";
  @property({ attribute: false }) hasMeter = false;
  @property({ attribute: false }) measuredMaxW: number | null = null;
  @property({ attribute: false }) saved: FlexLoad | null = null;
  /** The battery rule of the last reservation by hand: the default of a new one. */
  @property({ attribute: false }) lastChoice: BatteryChoice | null = null;
  @property({ attribute: false }) save?: (
    data: Record<string, unknown>,
  ) => Promise<void>;
  @property({ attribute: false }) clear?: (load: string) => Promise<void>;
  @state() private draft?: ReserveDraft;
  @state() private busy = false;
  @state() private error: string | null = null;

  private tr(
    key: string,
    params: Record<string, string | number> = {},
  ): string {
    return t(this.uiLang, key, params);
  }

  protected override willUpdate(): void {
    // Only when the dialog opens: every change (From, To, the battery) is an update too, and
    // making the draft again then threw the change away.
    if (this.draft) return;
    this.shifted = 0;
    this.draft = openDraft(
      this.draft,
      this.saved,
      this.hasMeter,
      this.measuredMaxW,
      Date.now(),
      this.timeZone,
      this.lastChoice,
    );
  }

  private set(patch: Partial<ReserveDraft>): void {
    if (this.draft) this.draft = { ...this.draft, ...patch };
  }

  /** How many days *Tot* just moved along with *Van* (a short note under *Tot*). */
  @state() private shifted = 0;

  private setStart(start: string): void {
    if (!this.draft) return;
    const r = shiftEnd(this.draft.start, start, this.draft.end, this.timeZone);
    this.shifted = r.days;
    this.set({ start, end: r.end });
  }

  private async run(what: "save" | "clear"): Promise<void> {
    if (!this.draft || this.busy) return;
    this.busy = true;
    this.error = null;
    try {
      if (what === "save")
        await this.save?.(
          reservePayload(this.consumerId, this.draft, this.timeZone),
        );
      else {
        await this.clear?.(loadKey(this.consumerId));
        this.draft = reserveDraft(
          null,
          this.hasMeter,
          this.measuredMaxW,
          Date.now(),
          this.timeZone,
          this.lastChoice,
        );
      }
    } catch (err) {
      const e = err as { translation_key?: string; message?: string };
      this.error = e.translation_key
        ? this.tr(`reserve.err_${e.translation_key}`)
        : (e.message ?? String(err));
    } finally {
      this.busy = false;
    }
  }

  /** Z9: what the reservation costs, a cheaper choice and the grid conflicts. */
  /** The battery during the reservation, with the limit: per set, or all sets together. */
  private batteryText(s: FlexLoad): string {
    const lim = savedLimit(s.request);
    if (lim)
      return this.tr(
        lim.perSet ? "reserve.limit_now_set" : "reserve.limit_now_total",
        { w: `${numberFormat(this.locale).format(lim.w)} W` },
      );
    return this.tr(`reserve.battery_${s.battery ?? "free"}`);
  }

  private renderFeedback(
    s: FlexLoad,
    conflicts: NonNullable<FlexLoad["conflicts"]>,
  ): TemplateResult {
    const t = (iso: string) => clock(iso, this.locale, this.timeZone);
    const own = span(s.request?.fixed_blocks ?? s.blocks);
    const best = s.best && span(s.best.blocks);
    return html`<div class="res">
      ${
        own
          ? this.tr("reserve.planned", {
              from: t(own.start),
              to: t(own.end),
              kwh: kwhText(s.kwh ?? 0, this.locale, 1),
              cost: euro(s.cost ?? 0, this.locale),
            })
          : nothing
      }
      <span class="sub"
        >${this.tr("reserve.battery_now", { battery: this.batteryText(s) })}</span
      >
      ${
        s.best && best
          ? html`<p class="better">
              ${this.tr("reserve.cheaper", {
                from: t(best.start),
                to: t(best.end),
                cost: euro(s.best.cost, this.locale),
                saving: euro(s.saving ?? 0, this.locale),
              })}${
                s.best.solar_kwh > 0.05
                  ? this.tr("reserve.cheaper_solar", {
                      kwh: kwhText(s.best.solar_kwh, this.locale, 1),
                    })
                  : ""
              }
              <button
                type="button"
                class="take"
                ?disabled=${this.busy}
                @click=${() => void this.take()}
              >
                ${this.tr("reserve.take")}
              </button>
            </p>`
          : nothing
      }
      ${conflicts.map(
        (c) =>
          html`<p class="warn">
            ${this.tr(c.over_w ? "reserve.conflict_w" : "reserve.conflict", {
              start: t(c.start),
              end: t(c.end),
              w: watts(c.over_w ?? 0, this.locale),
            })}
          </p>`,
      )}
    </div>`;
  }

  /** *Neem over*: replace the reservation with ZEPHYR's cheaper blocks. */
  private async take(): Promise<void> {
    if (!this.saved || !this.draft || this.busy) return;
    const data = takeBest(this.consumerId, this.saved, this.draft);
    if (!data) return;
    this.busy = true;
    this.error = null;
    try {
      await this.save?.(data);
      const b = this.saved?.best?.blocks;
      const sp = span(b);
      if (sp)
        this.draft = {
          ...this.draft,
          start: localInput(Date.parse(sp.start), this.timeZone),
          end: localInput(Date.parse(sp.end), this.timeZone),
        };
    } catch (err) {
      this.error = (err as { message?: string }).message ?? String(err);
    } finally {
      this.busy = false;
    }
  }

  private close(): void {
    this.dispatchEvent(new CustomEvent("close"));
  }

  protected override render(): TemplateResult | typeof nothing {
    const d = this.draft;
    if (!d) return nothing;
    const s = this.saved;
    const conflicts = s?.conflicts ?? [];
    return html`<div
      class="backdrop"
      @click=${(e: Event) => e.target === e.currentTarget && this.close()}
    >
      <div
        class="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="rs-t"
      >
        <header>
          <h2 id="rs-t">${this.tr("reserve.title")} · ${this.name}</h2>
          <button
            type="button"
            class="x"
            aria-label=${this.tr("reserve.close")}
            @click=${() => this.close()}
          >
            ×
          </button>
        </header>
        <p class="muted">${this.tr("reserve.help")}</p>
        <div class="form">
          <label for="rs-from">${this.tr("reserve.from")}</label>
          <input
            id="rs-from"
            type="datetime-local"
            step="900"
            .value=${d.start}
            @change=${(e: Event) => this.setStart((e.target as HTMLInputElement).value)}
          />
          <label for="rs-to">${this.tr("reserve.to")}</label>
          <input
            id="rs-to"
            type="datetime-local"
            step="900"
            .value=${d.end}
            @change=${(e: Event) => {
              this.shifted = 0;
              this.set({ end: (e.target as HTMLInputElement).value });
            }}
          />
          ${
            this.shifted
              ? html`<span></span
                  ><small class="muted shifted" role="status"
                    >↳
                    ${this.tr(
                      Math.abs(this.shifted) === 1
                        ? "reserve.shifted_one"
                        : "reserve.shifted",
                      { n: Math.abs(this.shifted) },
                    )}</small
                  >`
              : nothing
          }
          <label for="rs-w">${this.tr("reserve.power")}</label>
          <div>
            <input
              id="rs-w"
              type="number"
              min="0"
              max="50000"
              step="100"
              .value=${String(d.power_w)}
              @change=${(e: Event) => this.set({ power_w: Number((e.target as HTMLInputElement).value) || 0 })}
            />
            W
            ${
              this.measuredMaxW
                ? html`<span class="sub"
                    >${this.tr("reserve.measured", { w: watts(this.measuredMaxW, this.locale) })}</span
                  >`
                : nothing
            }
          </div>
          <span class="lab">${this.tr("reserve.battery")}</span>
          <div>
            <div
              class="seg"
              role="group"
              aria-label=${this.tr("reserve.battery")}
            >
              ${BATTERY.map(
                (b) =>
                  html`<button
                    type="button"
                    class=${d.battery === b ? "on" : ""}
                    aria-pressed=${d.battery === b ? "true" : "false"}
                    @click=${() => this.set({ battery: b })}
                  >
                    ${this.tr(`reserve.battery_${b}`)}
                  </button>`,
              )}
            </div>
            ${
              d.battery === "limit"
                ? html`<div class="limit">
                    <input
                      type="number"
                      min="0"
                      max="50000"
                      step="100"
                      .value=${String(d.battery_max_charge_w)}
                      aria-label=${this.tr("reserve.battery_limit")}
                      @change=${(e: Event) => this.set({ battery_max_charge_w: Number((e.target as HTMLInputElement).value) || 0 })}
                    />
                    W
                    <span class="seg" role="radiogroup">
                      ${([false, true] as const).map(
                        (per) =>
                          html`<button
                            type="button"
                            role="radio"
                            aria-checked=${!!d.limit_per_set === per}
                            class=${!!d.limit_per_set === per ? "on" : ""}
                            @click=${() => this.set({ limit_per_set: per })}
                          >
                            ${this.tr(per ? "reserve.limit_per_set" : "reserve.limit_total")}
                          </button>`,
                      )}
                    </span>
                    ${
                      d.limit_per_set
                        ? html`<span class="sub"
                            >${this.tr("reserve.limit_per_set_hint", {
                              a: String(
                                Math.round(
                                  (d.battery_max_charge_w / 230) * 10,
                                ) / 10,
                              ).replace(
                                ".",
                                this.locale.startsWith("nl") ? "," : ".",
                              ),
                            })}</span
                          >`
                        : nothing
                    }
                  </div>`
                : nothing
            }
            ${!this.hasMeter ? html`<p class="sub">${this.tr("reserve.hold_hint")}</p>` : nothing}
          </div>
        </div>
        ${s?.fixed ? this.renderFeedback(s, conflicts) : nothing}
        ${this.error ? html`<p class="warn">${this.error}</p>` : nothing}
        <footer>
          <button
            type="button"
            class="primary"
            ?disabled=${this.busy}
            @click=${() => void this.run("save")}
          >
            ${this.tr("reserve.save")}
          </button>
          ${
            s?.fixed
              ? html`<button
                  type="button"
                  ?disabled=${this.busy}
                  @click=${() => void this.run("clear")}
                >
                  ${this.tr("reserve.clear")}
                </button>`
              : nothing
          }
        </footer>
      </div>
    </div>`;
  }

  static override styles = css`
    .backdrop {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.55);
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 10;
    }
    .dialog {
      background: var(--card-background-color, #191d1b);
      color: var(--primary-text-color, #e8ece9);
      border: 1px solid var(--divider-color, #2b312e);
      border-radius: 16px;
      padding: 18px 22px;
      width: min(640px, 94vw);
      max-height: 92vh;
      overflow: auto;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    h2 {
      margin: 0;
      font-size: 1.15rem;
    }
    .x {
      background: none;
      border: 0;
      color: inherit;
      font-size: 1.4rem;
      cursor: pointer;
    }
    .muted,
    .sub {
      opacity: 0.7;
    }
    .sub {
      display: block;
      font-size: 0.8rem;
      margin-top: 4px;
    }
    .form {
      display: grid;
      grid-template-columns: 170px 1fr;
      gap: 10px 12px;
      align-items: center;
      margin-top: 10px;
    }
    input {
      background: rgba(127, 127, 127, 0.1);
      border: 1px solid var(--divider-color, #333a37);
      border-radius: 8px;
      padding: 6px 8px;
      color: inherit;
      font: inherit;
    }
    input[type="number"] {
      width: 110px;
    }
    .seg {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 2px;
      padding: 3px;
      border-radius: 16px;
      border: 1px solid var(--divider-color, #333a37);
    }
    .seg button,
    footer button {
      border: 0;
      background: transparent;
      color: inherit;
      padding: 6px 12px;
      border-radius: 999px;
      font: inherit;
      cursor: pointer;
    }
    .seg button.on {
      background: var(--primary-text-color, #e8ece9);
      color: var(--card-background-color, #111);
    }
    .limit {
      margin-top: 6px;
      display: flex;
      flex-wrap: wrap;
      gap: 6px 10px;
      align-items: center;
    }
    .res {
      margin-top: 14px;
      padding: 10px 12px;
      border-radius: 10px;
      background: rgba(127, 127, 127, 0.07);
    }
    .better {
      margin: 8px 0 0;
      color: #5fc08b;
      font-size: 0.9rem;
    }
    .take {
      margin-left: 8px;
      padding: 3px 12px;
      border-radius: 999px;
      border: 1px solid currentColor;
      background: transparent;
      color: inherit;
      font: inherit;
      cursor: pointer;
    }
    .warn {
      margin: 8px 0 0;
      padding: 8px 12px;
      border-radius: 10px;
      background: rgba(224, 166, 74, 0.1);
      color: #ecc27e;
      font-size: 0.85rem;
    }
    footer {
      display: flex;
      gap: 8px;
      margin-top: 16px;
    }
    footer button {
      border: 1px solid var(--divider-color, #3a423e);
    }
    footer button.primary {
      background: var(--primary-color, #3ba7c4);
      border-color: var(--primary-color, #3ba7c4);
      color: #06222b;
      font-weight: 600;
    }
    @media (max-width: 560px) {
      .form {
        grid-template-columns: 1fr;
      }
    }
  `;
}
