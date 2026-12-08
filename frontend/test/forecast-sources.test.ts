import { describe, expect, it } from "vitest";

import {
  type ForecastCandidate,
  forecastChosen,
  forecastPick,
} from "../src/settings";

const c = (p: Partial<ForecastCandidate>): ForecastCandidate => ({
  source: "sensor",
  name: "x",
  available: true,
  hours_ahead: null,
  made: null,
  ...p,
});

describe("forecast source list (OPDRACHT-ui-prijsverwachting-bronkeuze)", () => {
  it("writes only the source for EpexPredictor and DynTarNL", () => {
    expect(forecastPick(c({ source: "epex" }))).toEqual({
      price_forecast_source: "epex",
    });
    expect(forecastPick(c({ source: "dyntarnl" }))).toEqual({
      price_forecast_source: "dyntarnl",
    });
  });

  it("writes source and entity for a sensor, and off for Uit", () => {
    expect(forecastPick(c({ entity: "sensor.jeroen" }))).toEqual({
      price_forecast_source: "sensor",
      price_forecast_entity: "sensor.jeroen",
    });
    expect(forecastPick(null)).toEqual({ price_forecast_source: "off" });
  });

  it("marks a sensor chosen only with the same entity", () => {
    const s = c({ entity: "sensor.a" });
    expect(forecastChosen(s, "sensor", "sensor.a")).toBe(true);
    expect(forecastChosen(s, "sensor", "sensor.b")).toBe(false);
    expect(forecastChosen(c({ source: "epex" }), "epex", "sensor.a")).toBe(
      true,
    );
  });
});
