import { css } from "lit";

/** How long the room for a wider text stays after it was last shown. */
export const STEADY_HOLD_MS = 120_000;

/**
 * Keeps room for the widest recent text, so a value that swings (a hob that cycles: 980 W,
 * 1.012 W, 975 W) does not make its card jump. Wider texts get room at once; the room goes back
 * only when nothing that wide was shown for `STEADY_HOLD_MS`.
 */
export class Steady {
  /** Per slot the recent texts, ever shorter and ever newer; the first is the widest. */
  private readonly seen = new Map<string, { text: string; at: number }[]>();

  /** The text to reserve room for in `slot`, now that it shows `text` (digits become 0). */
  widest(slot: string, text: string, at = Date.now()): string {
    const shape = text.replace(/\d/g, "0");
    const recent = (this.seen.get(slot) ?? []).filter(
      (s) => at - s.at < STEADY_HOLD_MS && s.text.length > shape.length,
    );
    recent.push({ text: shape, at });
    this.seen.set(slot, recent);
    return recent[0].text;
  }
}

/**
 * `data-room` is laid out invisibly. `.steady`: it only takes width. `.steady-title`: it lies
 * over the title (one child element) and takes height too, when it breaks over two lines.
 */
export const steadyStyles = css`
  .steady {
    display: inline-grid;
    font-variant-numeric: tabular-nums;
  }
  .steady::after {
    content: attr(data-room);
    height: 0;
    overflow: hidden;
    visibility: hidden;
  }
  .steady-title {
    display: grid;
    font-variant-numeric: tabular-nums;
  }
  .steady-title > *,
  .steady-title::after {
    grid-area: 1 / 1;
    min-width: 0;
  }
  .steady-title::after {
    content: attr(data-room);
    visibility: hidden;
  }
`;
