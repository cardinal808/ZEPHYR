import { describe, expect, it } from "vitest";

import {
  type InverterDraft,
  inverterErrors,
  inverterPayload,
  inverterRoles,
  switchSupported,
  toInverterDrafts,
} from "../src/curtail-inverters";

const d = (
  kind: InverterDraft["kind"],
  entity: string,
  rated = "",
  id = "",
): InverterDraft => ({ id, name: "", kind, entity, rated, sw: "", min: "" });

describe("curtail inverters (OPDRACHT-afknijpen-meerdere-omvormers)", () => {
  it("lets the largest limit regulate, the rest go off, an export limiter blocks", () => {
    const list = [
      d("limit", "number.small", "2000"),
      d("switch", "switch.growatt", "1600"),
      d("limit", "number.big", "5000"),
      d("export_limit", "switch.export"),
    ];
    expect(inverterRoles(list)).toEqual([
      "unit",
      "unit",
      "regulator",
      "export_limit",
    ]);
  });

  it("has no regulator without a limit with a rated power", () => {
    expect(
      inverterRoles([d("limit", "number.a"), d("switch", "switch.b", "1000")]),
    ).toEqual(["unit", "unit"]);
  });

  it("checks the entity domain and the rated power before saving", () => {
    expect(
      inverterErrors([
        d("limit", "switch.wrong"),
        d("switch", "number.wrong", "abc"),
        d("export_limit", ""),
      ]),
    ).toEqual({
      "0.entity": "not_number",
      "0.rated_w": "required",
      "1.entity": "not_switch",
      "1.rated_w": "bad_number",
      "2.entity": "required",
    });
    expect(inverterErrors([d("limit", "number.ok", "5000")])).toEqual({});
  });

  it("sends the id only when known and no rated power for an export limiter", () => {
    expect(
      inverterPayload([
        { ...d("limit", "number.a", "5000", "inverter_1"), name: " Dak " },
        d("export_limit", "switch.x", "300"),
      ]),
    ).toEqual([
      {
        id: "inverter_1",
        name: "Dak",
        kind: "limit",
        entity: "number.a",
        rated_w: 5000,
      },
      { name: "", kind: "export_limit", entity: "switch.x", rated_w: null },
    ]);
  });

  it("turns the saved list into drafts", () => {
    expect(
      toInverterDrafts([
        {
          id: "inverter_1",
          name: "Dak",
          kind: "limit",
          entity: "number.a",
          rated_w: 5000,
        },
      ]),
    ).toEqual([
      {
        id: "inverter_1",
        name: "Dak",
        kind: "limit",
        entity: "number.a",
        rated: "5000",
        sw: "",
        min: "",
      },
    ]);
  });
});

describe("a switch and the power at 0 % next to a limit (OPDRACHT-ui-omvormer-schakelaar-en-minimum)", () => {
  it("knows whether the backend has the fields", () => {
    const old = {
      id: "a",
      name: "",
      kind: "limit" as const,
      entity: "number.x",
      rated_w: 5000,
    };
    expect(switchSupported([old])).toBe(false);
    expect(
      switchSupported([{ ...old, switch_entity: null, min_w: null }]),
    ).toBe(true);
  });

  it("reads them back into the draft", () => {
    const [x] = toInverterDrafts([
      {
        id: "a",
        name: "Dak",
        kind: "limit",
        entity: "number.x",
        rated_w: 5000,
        switch_entity: "switch.x",
        min_w: 190,
      },
    ]);
    expect(x.sw).toBe("switch.x");
    expect(x.min).toBe("190");
  });

  it("saves with and without a switch, only when the backend knows the fields", () => {
    const w = { ...d("limit", "number.x", "5000"), sw: "switch.x", min: "190" };
    const n = d("limit", "number.y", "3000");
    expect(inverterPayload([w, n], true)).toEqual([
      {
        name: "",
        kind: "limit",
        entity: "number.x",
        rated_w: 5000,
        switch_entity: "switch.x",
        min_w: 190,
      },
      {
        name: "",
        kind: "limit",
        entity: "number.y",
        rated_w: 3000,
        switch_entity: null,
        min_w: null,
      },
    ]);
    expect(inverterPayload([w])[0]).not.toHaveProperty("switch_entity");
  });

  it("drops the switch for another kind", () => {
    const s = {
      ...d("switch", "switch.g", "1600"),
      sw: "switch.x",
      min: "190",
    };
    expect(inverterPayload([s], true)[0]).toMatchObject({
      switch_entity: null,
      min_w: null,
    });
  });

  it("checks the switch and the minimum", () => {
    const bad = {
      ...d("limit", "number.x", "5000"),
      sw: "number.y",
      min: "2500",
    };
    expect(inverterErrors([bad])).toEqual({
      "0.switch_entity": "not_switch",
      "0.min_w": "bad_min",
    });
  });
});
