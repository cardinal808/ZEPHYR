// @vitest-environment happy-dom
/** The reservation dialog itself, in a browser-like page: typing and clicking must stick (31-12:
 * every change was undone at once, which no test of the plain functions could see). */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import "../src/reservation";
import type { ZephyrReservation } from "../src/reservation";

type Dialog = ZephyrReservation & {
  shadowRoot: ShadowRoot;
  updateComplete: Promise<boolean>;
};

async function open(
  save: (payload: Record<string, unknown>) => Promise<void>,
): Promise<Dialog> {
  const el = document.createElement("zephyr-reservation") as Dialog;
  Object.assign(el, {
    timeZone: "Europe/Amsterdam",
    consumerId: "ev",
    name: "Charger",
    hasMeter: false,
    save,
  });
  document.body.appendChild(el);
  await el.updateComplete;
  return el;
}

const input = (el: Dialog, id: string) =>
  el.shadowRoot.querySelector<HTMLInputElement>(`#${id}`)!;

async function change(el: Dialog, id: string, value: string): Promise<void> {
  const box = input(el, id);
  box.value = value;
  box.dispatchEvent(new Event("change"));
  await el.updateComplete;
}

async function click(el: Dialog, button: HTMLButtonElement): Promise<void> {
  button.click();
  await el.updateComplete;
}

describe("reservation dialog", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-31T06:00:00Z")); // 07:00 in Amsterdam
  });
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
  });

  it("moves To along with the date of From, keeps the battery choice and saves both", async () => {
    const save = vi.fn(async (_payload: Record<string, unknown>) => {});
    const el = await open(save);
    expect(input(el, "rs-from").value).toBe("2027-01-01T01:00");
    expect(input(el, "rs-to").value).toBe("2027-01-01T05:00");

    await change(el, "rs-from", "2027-01-02T01:00");
    expect(input(el, "rs-from").value).toBe("2027-01-02T01:00");
    expect(input(el, "rs-to").value).toBe("2027-01-02T05:00");
    expect(el.shadowRoot.querySelector(".shifted")).not.toBeNull();

    const battery = [
      ...el.shadowRoot.querySelectorAll<HTMLButtonElement>(".seg button"),
    ];
    await click(el, battery[3]); // limit
    expect(battery[3].getAttribute("aria-pressed")).toBe("true");
    await change(el, "rs-w", "3700");

    await click(
      el,
      el.shadowRoot.querySelector<HTMLButtonElement>("button.primary")!,
    );
    await vi.waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const payload = save.mock.calls[0][0];
    const block = (payload.fixed_blocks as Record<string, unknown>[])[0];
    expect(block.start).toBe("2027-01-02T00:00:00.000Z");
    expect(block.end).toBe("2027-01-02T04:00:00.000Z");
    expect(block.power_w).toBe(3700);
    expect(payload.battery).toBe("limit");
  });

  it("keeps a To typed by hand when From only changes its time", async () => {
    const el = await open(async () => {});
    await change(el, "rs-to", "2027-01-01T06:30");
    await change(el, "rs-from", "2027-01-01T02:00");
    expect(input(el, "rs-to").value).toBe("2027-01-01T06:30");
  });
});
