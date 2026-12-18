/**
 * Test switch (SPOED Chrome 159.0.8154.108): parts of the Plan tab can be left out with
 * `?zephyr_off=chart,appliances` in the address bar, to find which part makes that Chrome build
 * hang in a garbage collection. Parts: cards, chart, appliances, tiles, blocks, why, all; and runs (no appliance runs in the chart), estimate (no cost estimate on the appliance buttons).
 */
export function planOffParts(search: string): Set<string> {
  const raw = new URLSearchParams(search).get("zephyr_off") ?? "";
  return new Set(
    raw
      .split(",")
      .map((p) => p.trim().toLowerCase())
      .filter(Boolean),
  );
}

let parts: Set<string> | null = null;

export function planOff(part: string): boolean {
  if (parts === null) {
    let search = "";
    try {
      search = window.location.search;
    } catch {
      search = "";
    }
    parts = planOffParts(search);
    if (parts.size)
      console.info("Zephyr: Plan parts left out:", [...parts].join(", "));
  }
  return parts.has(part) || parts.has("all");
}
