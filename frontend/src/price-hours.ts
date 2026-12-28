// The expanded prices card (mock 28-12): the cheapest and dearest hours ahead, how long the
// price now lasts, and the export price as a line.
import type { Quarter, Scale } from "./plan";

const QUARTER_MS = 15 * 60_000;
const HOUR_MS = 60 * 60_000;

export interface PriceHour {
  start: string;
  end: string;
  price: number;
  /** A forecast or estimated price, not known yet. */
  indicative: boolean;
}

/** Whole clock hours from now (the running one included), their mean all-in price; the `n`
 * cheapest (`low`) or dearest (`high`), in time order. */
export function priceHours(
  quarters: Quarter[],
  nowMs: number,
  dir: "low" | "high",
  n = 3,
): PriceHour[] {
  const hours = new Map<
    number,
    { sum: number; count: number; indicative: boolean }
  >();
  for (const q of quarters) {
    const t = Date.parse(q.start);
    if (q.buy === null || t + QUARTER_MS <= nowMs) continue;
    const h = Math.floor(t / HOUR_MS) * HOUR_MS;
    const cur = hours.get(h) ?? { sum: 0, count: 0, indicative: false };
    cur.sum += q.buy;
    cur.count += 1;
    cur.indicative ||= q.indicative;
    hours.set(h, cur);
  }
  const list = [...hours.entries()].map(([h, v]) => ({
    start: new Date(h).toISOString(),
    end: new Date(h + HOUR_MS).toISOString(),
    price: v.sum / v.count,
    indicative: v.indicative,
  }));
  list.sort((a, b) => (dir === "low" ? a.price - b.price : b.price - a.price));
  return list
    .slice(0, n)
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
}

/** Until when the price of the running quarter lasts (the end of the run of equal prices). */
export function priceUntil(quarters: Quarter[], now: number): string | null {
  if (now < 0 || now >= quarters.length) return null;
  const price = quarters[now].buy;
  if (price === null) return null;
  let i = now;
  while (i + 1 < quarters.length && quarters[i + 1].buy === price) i++;
  return new Date(Date.parse(quarters[i].start) + QUARTER_MS).toISOString();
}

/** The export price as polylines in the chart's viewBox (0..n × 0..100), split where it is missing. */
export function sellLines(quarters: Quarter[], s: Scale): string[] {
  const span = s.hi - s.lo || 1;
  const out: string[] = [];
  let cur: string[] = [];
  quarters.forEach((q, i) => {
    if (q.sell === null) {
      if (cur.length > 1) out.push(cur.join(" "));
      cur = [];
      return;
    }
    const y =
      100 - ((Math.min(s.hi, Math.max(s.lo, q.sell)) - s.lo) / span) * 100;
    cur.push(`${i},${y.toFixed(2)}`, `${i + 1},${y.toFixed(2)}`);
  });
  if (cur.length > 1) out.push(cur.join(" "));
  return out;
}
