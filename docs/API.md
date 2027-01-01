# ZEPHYR API — the contract with other integrations

ZEPHYR plans: it knows the prices, the solar forecast, the batteries and the grid limits, and
plans the batteries and the appliances in one calculation. Other integrations — first of all
**ZEPHYR Control**, which starts appliances and drives an EV charger — use this contract to ask
for a plan and to follow it. The contract consists only of Home Assistant actions (services with
a response), events and entities. There is no Python API: both sides can be released on their
own, and a user's own automation can use the same contract.

## Versions

```yaml
action: zephyr.get_api
response_variable: api
```

```json
{"api_version": 1, "zephyr_version": "0.8.x", "features": ["get_plan", "plan_appliance", "clear_appliance", "appliance_start_event", "plan_flexible", "plan_changed_event", "grid_headroom", "register_load", "list_appliances", "appliance_plan", "appliance_preview", "fixed_blocks", "plan_feedback", "plan_view", "fixed_block_battery"]}
```

- `api_version` changes only when something is **removed** or its **meaning changes**. ZEPHYR
  then still serves the old version for a while, announced in the CHANGELOG.
- A **new field** in a response or event is not a new version: read what you know, ignore the rest.
- A new part of the contract adds a **feature**. Check `features` before using it; an older
  ZEPHYR simply does not list it.
- Without `zephyr.get_api` the ZEPHYR is older than this contract (see the CHANGELOG for the version that added it).

## Version 1

### `zephyr.get_plan` (feature `get_plan`)
The current plan. Response:

| Field | Meaning |
|---|---|
| `state` | the plan's state (`ok`, or why there is none), `null` before the first plan |
| `calculated_at` | when it was calculated (ISO 8601, UTC) |
| `summary` | the plan's figures (costs, savings, energy per direction) |
| `blocks` | the plan in blocks of the same action: `start`, `end`, `action`, power and reason |
| `timeline` | per quarter: action, prices (import/export, all-in), solar, consumption, expected state of charge, `cost` (the plan's grid cost in the quarter, €); `excluded` holds loads the batteries do not feed (also the flexible loads) |
| `flexible` | the flexible loads (feature `plan_flexible`): `{planned_at, loads: {<load>: {blocks, kwh, need_kwh, cost, reachable, request}}}` |
| `control` | the last `zephyr_control_state` per load (feature `register_load`): `{<load>: {state, power_w, by, at}}` |
| `appliances` | the planned runs with their chosen start and costs (feature `appliance_plan`): `{planned: [<run>]}`, a run as in the response of `plan_appliance`, plus `index` |

### `zephyr.get_plan_view` (feature `plan_view`)
The panel's card *Prijzen en plan* (today 00:00 to the end of tomorrow, local), as ZEPHYR's own panel shows it. No fields. It is the same view as `get_plan`, shaped for a chart: past quarters from the cost log, the rest from the plan. It raises a `ServiceValidationError` (`no_planner`) without a price source. Fields may be added later; none are removed or change meaning.

| Field | Meaning |
|---|---|
| `now` | the time of the view (ISO 8601, UTC) |
| `state`, `calculated_at` | as in `get_plan` |
| `reason` | why the plan does what it does now: `{nl, en}` text, or `null` |
| `soc_now` | the batteries' state of charge (%), or `null` |
| `tomorrow_known_at` | when tomorrow's prices came (UTC), or `null` |
| `curtail_mode` | how solar export is limited at negative prices |
| `quarters` | per quarter, see below |
| `blocks` | the plan in blocks: `action`, `start`, `end`, `kwh`, `price` (€/kWh, mean all-in), `indicative`, `solar_kwh`, optional `why` |
| `why_notes` | short notes on the plan (keys with values) |
| `price_forecast` | the price forecast for the quarters without a known price, or `null`: `{slots: [{start, market, low, high, buy, buy_low, buy_high}], mode, compare, …}` |
| `estimate_day` | the day the plan estimates (its quarters are `indicative`, not in the totals), or `null`: `{date, from, source}`; `from` is the first estimated quarter (local time), `source` is `pattern` (the prices of the day before) or `forecast` with `forecast_source` |
| `force_charge`, `force_charge_at` | *Laden forceren* on since / when the battery is expected full (UTC), or `null` |
| `consumers` | large consumers the battery may feed, shown as ordinary use |

A quarter: `start` (UTC), `past` (before now), `market` (€/kWh, bare), `buy` and `sell` (all-in), `action` (`charge`, `deliver`, `export`, `hold`, …, `null` without a plan), `soc` (% at the end), `solar`, `load`, `excluded` and `appliances` (kWh), `indicative` (an estimated price: from the forecast or the day before). Optional: `empty` (the plan delivers but the battery is at its floor), `curtail_kwh` and `export_cost` (solar not exported or exported at a cost), `bonus_pct` (the supplier's solar bonus on export runs in this quarter, %), `breaker_charge_cap_w` (the sets charge at most this from the grid: a consumer on their breaker runs). Any field can be `null` when it is not known.

### `zephyr.plan_appliance` (feature `plan_appliance`)
Announce runs of a planned appliance (a washer, dryer or dishwasher set up in ZEPHYR). ZEPHYR picks
the best start(s) together with the batteries.

| Field | |
|---|---|
| `appliance` | the appliance's name in ZEPHYR (required) |
| `runs` | 1–5, default 1 |
| `start_after` | not before (datetime, optional) |
| `done_before` | finished by (datetime, optional; otherwise its standard window) |
| `fixed_start` | start exactly then (datetime, optional): ZEPHYR does not choose, but counts it |
| `replace` | `true`: these runs **replace** the appliance's runs that have not started yet (and the dryer runs planned along with a washer), instead of being added (feature `appliance_replace`, default `false`). Use it when the user changes a plan. Without it at most 5 runs of one appliance wait; beyond that the oldest is dropped |
| `minutes` | this run's own duration in minutes, e.g. of the chosen program (feature `appliance_minutes`). ZEPHYR stretches or shortens the appliance's profile to it with the same energy. Without it: the appliance's duration entity when set and readable, else the learned or filled-in profile |

| `preview` | `true`: only calculate (feature `appliance_preview`), see below |

`appliance` may also be the appliance's id (`appliance_id` from `zephyr.get_appliances`); that
id stays the same when the user renames it.

Response: `{"planned": [<run>]}`. A run has the fields of version 1 — `appliance` (**the id**),
`window_start`, `window_end`, `fixed_start`, `after`, `parts`, `signalled_at` — and since feature
`appliance_plan` also:

| Field | |
|---|---|
| `appliance_id`, `name` | the id and the name as the user sees it |
| `best_start` | the chosen start (the fixed start when one was given) |
| `finish` | `best_start` + `minutes` |
| `cost` | € the run adds to the plan at that start |
| `cost_now` | € at the first possible start (now, or the start of its window) |
| `saving` | `cost_now` − `cost` |
| `kwh`, `minutes` | the profile the planner used |
| `solar_share` | 0–1: the part the expected solar covers (an estimate) |
| `index` | its place in the list of planned runs |

The answer comes after the planner placed the run. Without prices (no plan) the new fields are
`null`. An unknown appliance gives the error `no_appliance`.

**Preview** (`preview: true`, feature `appliance_preview`): the same answer with `"preview": true`,
placed on the current plan with the runs already planned — but nothing is stored, no event, no
change to the batteries' plan. For a dialog where the user moves *not before* / *done by* and sees
the start and costs at once. Without a plan yet: the error `no_planner`.

### `zephyr.get_appliances` (feature `list_appliances`)
The planned appliances set up in ZEPHYR:

```json
{"appliances": [{"appliance_id": "01J…", "name": "Vaatwasser", "kind": "dishwasher", "plug": true,
  "profile": {"kwh": 1.1, "minutes": 125, "source": "learned"},
  "switch_entity": "switch.x", "power_entity": "sensor.x_power", "energy_entity": "sensor.x_energy",
  "device_id": "abc123"}]}
```

`profile.source`: `learned` (from the plug's runs), `filled` (kWh and duration filled in, for an
appliance without a plug) or `default` (the standard profile of its kind).

Each appliance also has (each `null` when ZEPHYR does not know it; fields only added, no new
feature name — look for them in the answer):

| Field | |
|---|---|
| `switch_entity` | the plug's switch, when ZEPHYR knows one |
| `power_entity` | the power sensor ZEPHYR learns the profile from |
| `energy_entity` | the kWh counter, when set |
| `device_id` | the HA device of the power sensor (else of the switch), from the entity registry |

For an appliance a large consumer was merged into, the consumer's entities fill what the appliance
does not have itself.

### `zephyr.add_appliance` (feature `add_appliance`)
Adds an appliance ZEPHYR plans per run without a power sensor, e.g. a dishwasher behind Home
Connect that the calling integration starts itself:

```yaml
action: zephyr.add_appliance
data: {name: Bosch, kind: dishwasher, run_kwh: 1.0, run_minutes: 150}
```

- `kind`: `dishwasher`, `washer`, `dryer_heat_pump`, `dryer_condenser` or `other` (default). It gives
  the shape of a run; `run_kwh` and `run_minutes` (both optional) stretch and scale it.
- Response: `{"appliance_id": "01J…", "created": true}`. An appliance with that name already in
  ZEPHYR (with or without a plug) is returned with `created: false` and is not changed: the user's
  settings stay. The user can change a new one in the panel.
- The appliance starts with *cheapest* as its time; plan it with `zephyr.plan_appliance`. Without a
  plug a run counts half on top of the house profile (its use is already in the house's), and it
  counts as started at its planned start (the `zephyr_appliance_start` event).

### Event `zephyr_appliance_plan_changed` (feature `appliance_plan`)
When the chosen start or the cost (to the cent) of a planned run of an appliance changes (new
prices, a new solar forecast), or a run goes away (ran, cleared, expired):

```json
{"appliance": "Vaatwasser", "appliance_id": "01J…", "planned": [<run>]}
```

`planned` holds all runs of that appliance still planned (empty when the last one went away). Not
fired for a calculation that leaves them as they were.

### `zephyr.clear_appliance` (feature `clear_appliance`)
`appliance`: removes its announced runs.

### Event `zephyr_appliance_start` (feature `appliance_start_event`)
Fired at the planned start of a run — the moment to start the appliance:

```json
{"appliance": "Vaatwasser", "appliance_id": "…", "kind": "dishwasher", "start": "2026-12-08T13:15:00+00:00", "finish": "2026-12-08T15:10:00+00:00", "done_before": "2026-12-08T17:00:00+00:00"}
```

The same moment turns `binary_sensor.<appliance>_start_now` on (for the blueprint
*ZEPHYR – start an appliance at the planned time*, which stays for users without ZEPHYR Control).

### `zephyr.plan_flexible` (feature `plan_flexible`)
An amount of energy before a deadline — an EV charger, a heat-pump buffer, a boiler. ZEPHYR places
it in the cheapest quarters (solar left over counts at the export price it would not earn), within
the grid room the house leaves (main fuse, maximum import, peak target), and plans the batteries
with it: they do not feed it and do not charge above the grid limit at the same time. One request
per load; a new one replaces it. It is placed again with every plan (new prices, a new forecast)
until its deadline, and kept over a restart. A run that has started goes on to its end: a new plan
moves it only when that costs at least € 0.05 less and reaches as much, and never when
`interruptible` is false. Ask again with the kWh still needed as the load charges.

| Field | |
|---|---|
| `load` | an id of the load, chosen by the caller (required) |
| `energy_kwh` | kWh needed (required) |
| `deadline` | when it has to be there (datetime, required) |
| `max_w` | the most it may draw (W, required) |
| `min_w` | below this it does not run (W, default 0), e.g. 6 A × 230 V |
| `earliest` | not before (datetime) |
| `step_w` | power in steps of this many W above `min_w` (default 0: any power) |
| `interruptible` | default true; false: one run without a pause |
| `min_block_min` | the shortest run in minutes (default 15; fewer starts and stops) |
| `source` | `any` (default) or `solar_only` (only solar left over) |

Response:

```json
{"load": "ev", "blocks": [{"start": "2026-12-09T01:00:00+00:00", "end": "2026-12-09T02:30:00+00:00", "power_w": 7360}], "kwh": 11.0, "need_kwh": 11.0, "cost": 1.42, "reachable": true}
```

`reachable` false: not all of it fits before the deadline; the blocks hold what does. Errors:
`deadline_past`, `min_above_max`, `no_planner` (no price sensor, so no plan), `flexible_fields`
(no `fixed_blocks` and not all of `energy_kwh`, `deadline`, `max_w`), `block_order`.

#### Fixed blocks (feature `fixed_blocks`)
For a load another planner steers (EVCC plans and drives the charge point): send its plan, and
ZEPHYR plans the batteries around it. It does not place or move these blocks.

| Field | |
|---|---|
| `fixed_blocks` | `[{start, end, power_w}]`, the planned runs |
| `origin` | who planned them, e.g. `evcc` (for the display) |
| `consumer` | the id of the large consumer this load is; default with fixed blocks: the only charge point |

- `energy_kwh`, `deadline` and `max_w` are optional: the kWh of the blocks, the end of the last
  block and the highest power.
- The blocks are a load the batteries do not feed. The batteries do not charge above the grid limit
  next to them, and the solar the load takes is not left for the batteries. Flexible loads are placed
  after them, in the room they leave.
- Not moved by a new plan; a new request replaces them, `clear_flexible` removes them. Kept over a
  restart; gone after the last block. Send again whenever the other plan changes, and clear it when
  the other planner is done (the car is full or unplugged): a block that does not come would keep the
  batteries waiting.
- No `target_power` / `run_now` entities: the other planner steers.
- The large consumer named by `consumer` (it must be *not from the battery*, with a power meter)
  is no longer learned in the excluded load's profile while requests name it (14 days after the
  last), so its charging is in the plan once: by the blocks.
- The answer and `get_plan` → `flexible.loads.<load>` carry `fixed: true`, `origin`, `conflicts` (see below), `battery` and `battery_max_charge_w`.

#### The batteries in the blocks (feature `fixed_block_battery`)
With `fixed_blocks` only, the field `battery` says what the batteries do in the blocks:

| `battery` | In the blocks |
|---|---|
| `free` (default) | the planner chooses, within the grid limit |
| `no_charge` | no charging from the grid (from solar may); delivering to the house may |
| `hold` | no charging from the grid and no delivering, also live without a meter on the load: for a charge point the batteries must never feed. The planner may charge the batteries before the block. |
| `limit` | charging from the grid at most `battery_max_charge_w` (total, W), or `battery_max_charge_a` (A per phase per set: × 230 V × the sets) |

The plan and the live control both follow it: a plan that lags behind a new request does not
charge or deliver in a `hold` block. `battery` without `fixed_blocks`, or `limit` without a value,
raises a `ServiceValidationError`.

#### Released when the load is done (feature `fixed_block_release`)
With a power (or current) meter on the load's consumer (`consumer`, or the only charge point), the
blocks end early when the load is done: inside a block the meter was above 500 W for 2 minutes
and is then below 50 W for 10 minutes. From then on the rest of that block and the blocks after it
no longer count, neither their battery rule nor their energy, and ZEPHYR plans again. The request
gets `released_at` (in `zephyr.get_plan` → `flexible.loads.<load>.request`) and the event
`zephyr_plan_changed` comes with `released: true`, `reason: "load_finished"` and `released_at`.
If the load draws again (above 500 W for 2 minutes) in one of its blocks, the blocks count again
(`released: false`, `reason: "load_draws_again"`), once per block. Sending the same blocks again
keeps the release; other blocks or another `battery` clear it. Without a meter the blocks run to
their end.

### Event `zephyr_plan_feedback` (feature `plan_feedback`)
For a load with fixed blocks: where its plan and the house together go over the grid limit (main
fuse, maximum import, peak target), and whether ZEPHYR would charge the same kWh cheaper. Fired
after a plan in which the conflicts changed, or a cheaper plan appeared, moved or went; with an
empty list and `best: null` when the load was cleared. Not fired when nothing changed.

```json
{"load": "control_evcc_1",
 "conflicts": [{"start": "2026-12-11T00:15:00+00:00", "end": "2026-12-11T01:00:00+00:00", "kind": "grid_limit", "over_w": 1400}],
 "cost": 3.33, "solar_kwh": 0.0, "saving": 1.11,
 "best": {"blocks": [{"start": "2026-12-10T22:00:00+00:00", "end": "2026-12-11T01:00:00+00:00", "power_w": 3700}], "cost": 2.22, "solar_kwh": 0.0}}
```

- `conflicts[].kind`: `grid_limit` for now; ignore kinds you do not know.
- `conflicts[].over_w`: the most W over the limit in that stretch, with the house.
- `cost`: what the fixed blocks still ahead cost (€, all-in; the solar left over after the house
  at the export price). `solar_kwh`: how much of them the solar left over covers.
- `best`: ZEPHYR's own choice for the same kWh, at most the highest block power, between
  `earliest` of the request (else now) and its deadline, within the grid room. Only when it saves at
  least € 0.10, else `null`. Give `earliest` when the car is not there before a certain time.
- `saving`: `cost − best.cost` (€, 0 when not cheaper).
- The same object is in `get_plan` → `flexible.loads.<load>` (fields `conflicts`, `cost`,
  `solar_kwh`, `saving`, `best`), and in `sensor.zephyr_<load>_plan_feedback` (state: the saving
  in €, 0 below € 0.10; attributes `cost`, `solar_kwh`, `best`, `conflicts`).
- ZEPHYR changes nothing about the blocks: the other planner (or the user) decides.

### `zephyr.clear_flexible` (feature `plan_flexible`)
`load`: removes its request.

### Event `zephyr_plan_changed` (feature `plan_changed_event`)
Fired when the blocks of a flexible load move (new prices, a new forecast, a new request), and
when it is cleared or its deadline passed. Not fired for a new plan that leaves them as they were.

```json
{"load": "ev", "blocks": [{"start": "…", "end": "…", "power_w": 7360}], "kwh": 11.0, "need_kwh": 11.0, "cost": 1.42, "reachable": true}
```

Cleared or expired: `{"load": "ev", "blocks": [], "reachable": false, "cleared": true, …}`.

### `zephyr.plan_avoid` (feature `plan_avoid`)
The expensive moments a load may be off or lower. With a home battery the highest market price is
not where that pays (the battery usually delivers then): ZEPHYR judges each block with the whole
battery plan, so a block lies where *less use really saves money* (an empty battery, a charge from
the grid that is not needed, more export).

| Field | |
|---|---|
| `load` | the load's id (as with `register_load`; one wish per load, a new one replaces it) |
| `power_w` | what the device roughly draws when on (W) |
| `max_block_min` | at most this long at a stretch (default 60) |
| `max_day_min` | at most this long per local day (default 120) |
| `min_gap_min` | at least this long normal between two blocks (default 30) |
| `min_saving_eur` | only a block that saves at least this (default 0.05) |
| `action` | `off` (the device goes off, default) or `lower` (it stays on, lower setpoint) |
| `lower_c` | with `lower`: °C down (cooling: up), default 2 |
| `earliest`, `deadline` | optional: only within this window; after `deadline` the wish ends |

Response (also with `supports_response` optional):

```json
{"load": "control_climate_ab12cd",
 "blocks": [{"start": "2026-12-11T17:30:00+00:00", "end": "2026-12-11T18:30:00+00:00", "saving_eur": 0.12}],
 "saving_eur": 0.18}
```

- `saving_eur`: € all blocks save together with the plan; may be `null`. Per block: what it added
  when it was chosen.
- **How it counts:** in a block the use is `power_w` less (`off`), or 15 % of `power_w` per °C, at
  most 60 % (`lower`); never more than the use the plan expects there. The same energy comes back
  in as many quarters right after the block: shifting, not saving. The plan counts with both.
- Only on known prices (not on a price forecast). The blocks are judged again for a new hour, new
  prices or a new wish; a block that runs now does not move.
- No boost before a block (`plan_flexible`) is planned for it.
- Kept over a restart. In `zephyr.get_plan` → `flexible.loads.<load>`: `avoid_blocks`,
  `avoid_saving_eur` and `avoid_request`.

### `zephyr.clear_avoid` (feature `plan_avoid`)
`load`: removes its wish and blocks (event below with `blocks: []`).

### Event `zephyr_avoid_changed` (feature `plan_avoid`)
When the blocks of a load move, appear or go (cleared): the response of `plan_avoid`. Not fired for
a calculation that leaves them as they were.

### Entities per flexible load (feature `plan_changed_event`)
Created with the first request of a load; `<load>` as a slug in the entity id:

| Entity | |
|---|---|
| `sensor.zephyr_<load>_target_power` | W the plan has for it in this quarter (0: not now); attributes `blocks`, `kwh`, `need_kwh`, `reachable`, `deadline` |
| `binary_sensor.zephyr_<load>_run_now` | on while the plan has it run in this quarter |

They follow the plan at each quarter: an automation or ZEPHYR Control can switch on these alone.

### Live room on the grid (feature `grid_headroom`)
Updated with the control loop (every few seconds; a power sensor writes a new state when it changes
noticeably). **The grid comes first:** when `grid_headroom` drops to 0, a load driven by another
integration must go down within a few seconds; ZEPHYR itself lowers grid charging first.

| Entity | |
|---|---|
| `sensor.zephyr_grid_headroom` | W more that may come from the grid now, after the house and the batteries as they are: within the main fuse × margin (per phase; the busiest phase times the number of phases), the maximum import and what the peak target (capacity tariff) leaves for this quarter. Attributes: `phases_w` (per phase), `grid_w`, `battery_w`, `battery_soc` (% now, the batteries averaged by capacity; `null` when unknown), `limits` |
| `sensor.zephyr_solar_surplus` | W of solar the house does not use now: what goes to the grid plus what the batteries charge from it (battery − grid, not below 0) |
| `binary_sensor.zephyr_negative_price` | on while the export price of this quarter is below zero; attribute `sell_price` |

### Energy the batteries can still deliver or take
Updated with the control loop. Counted over the online sets, in the batteries (kWh, like
`sensor.zephyr_energy_stored`), between the SOC limits that apply to each set: the stricter of
ZEPHYR's minimum and maximum, the set's own minimum and what the set reports. Unknown when no set reports.

| Entity | |
|---|---|
| `sensor.zephyr_energy_available` | kWh above the minimum. Attributes: `available_ac_kwh` (at the socket, with the learned efficiency), `above_buffer_kwh` (above minimum + buffer: what the plan may use; only with a buffer) |
| `sensor.zephyr_energy_to_full` | kWh until the maximum. Attribute: `to_full_ac_kwh` (from the socket) |
| `sensor.zephyr_set_<n>_energy_available` / `_energy_to_full` | the same per set, with `floor_soc` and `ceil_soc` (the limits used) and the AC value |

### The plan as an entity
`sensor.zephyr_plan_action` is the action of the plan for this quarter (`charge`, `hold`, `deliver`, …),
updated with each plan and when control changes between live and shadow or to another mode.

| Attribute | |
|---|---|
| `code` | the action code (`L`, `H`, `N`, `X`, …) |
| `blocks`, `timeline` | the plan in blocks and per quarter (not recorded) |
| `indicative_from` | first quarter with an estimated price, or `null` |
| `shadow` | `true` while ZEPHYR does not write to the sets (shadow mode): the plan is calculated and shown only |
| `executed` | `true` when the sets follow this plan: live and in the mode *Dynamic forecasting* |

### `zephyr.register_load` (feature `register_load`)
A device another integration drives becomes a **large consumer** of ZEPHYR: the house profile, the
controller (*not from the battery*) and the cost log count it, like a consumer the user adds in the
panel (Instellingen → Correcties). The user sets the device up in one place: in that integration.

| Field | |
|---|---|
| `load` | id (1–64 characters; the same id for `plan_flexible`); not `airco` |
| `kind` | `airco`, `heat_pump`, `ev`, `quooker` or `other` |
| `energy_entity` | kWh counter of the device (needed) |
| `power_entity` | optional: its power (W, kW or A) |
| `not_from_battery` | optional: the battery does not feed it; default on for `airco` and `ev`, off for the others |
| `name` | optional: name in the panel (default the id) |
| `sets_breaker` | optional: `L1`, `L2`, `L3` or `all` (three phases): the device is on the same breaker as the sets, which give it priority (needs `power_entity` and the user's *circuit of the sets*); `none` clears it; left out: unchanged |

Response: `{"load": "ev", "known": false, "changed": true, "reload": true, "not_from_battery": true, "has_power": true, "sets_breaker": "all"}`.
`not_from_battery` and `has_power` (it has a power meter) say how ZEPHYR has the consumer, also when it
is the user's own one (`known`): check them before you report a plan for it.

- **Already known:** when the user already has a consumer with the same `energy_entity`, nothing is
  added and `known` is true: `load` in the response is **that** consumer's id; use it from then on.
- **The same again** (each start of the other integration): `changed` false, nothing happens.
- **A change** (`changed` true) reloads ZEPHYR once (a few seconds without control, the entities
  come back). Register at start-up, not on every state change.
- Fields the user sets on this consumer in the panel (floor, outdoor temperature) stay over a new
  registration. When the user removes it in the panel, the next registration adds it again.
- Errors (`ServiceValidationError`): `entity_not_found`, `bad_kind`, `load_taken` (the id is a
  consumer of the user with another counter), `meter_taken` (another registered load has the counter).

### `zephyr.unregister_load` (feature `register_load`)
`load`: removes a consumer that was registered; one the user added in the panel stays. Response
`{"load", "changed", "reload"}`.

### `zephyr.get_consumers` (feature `list_consumers`)
The large consumers ZEPHYR knows (no fields): look here before `register_load`, to offer the user's
own consumer instead of adding one, and to find loads you registered but no longer know.

```json
{"consumers": [{"id": "airco_2", "name": "Woonkamer", "kind": "airco",
  "energy_entity": "sensor.x_total", "power_entity": "sensor.x_power", "climate_entity": "climate.x",
  "device_id": "abc123", "registered": false, "not_from_battery": true, "has_power": true}]}
```

| Field | |
|---|---|
| `id` | its id (as `load` / `consumer` elsewhere in this contract) |
| `name`, `kind` | as in the panel; `kind` as for `register_load` (and `boiler_electric`, `boiler_heatpump`) |
| `energy_entity`, `power_entity` | its meters, or `null` |
| `extra_energy`, `extra_power` | more counters and power meters (W/kW) of the same consumer, e.g. a heat pump's backup heater; ZEPHYR adds them to the two above (empty lists when none) |
| `climate_entity` | the climate entity, when ZEPHYR has one for it; else `null` |
| `device_id` | the Home Assistant device of its counter (entity registry), or `null` |
| `registered` | `true` when `register_load` made it (another integration), `false` when the user added it |
| `not_from_battery`, `has_power` | as in the response of `register_load` |

All large consumers are listed, also one that is not counted because another one measures the same
device. Planned appliances are not here: see `zephyr.get_appliances`. Later versions only add fields.

### Event `zephyr_control_state` (feature `register_load`)
**Fired by the other integration**, when a load it drives changes state:

```json
{"load": "ev", "state": "running", "power_w": 7200, "by": "control"}
```

| Field | |
|---|---|
| `state` | `running`, `paused`, `off` or `blocked` (it may not start: door open, remote start off, car not connected) |
| `power_w` | optional, W now |
| `by` | `control` (by plan), `user` (by hand: in the integration, the app or on the device) or `other` (another integration); default `control` |

ZEPHYR keeps the last state per load: in `zephyr.get_plan` → `control`, in the diagnostics, and as
the attributes `control_state` and `control_by` on the entities of a flexible load. A start by the
user is not a fault: ZEPHYR does not fight it (the battery follows the meters as always). An event
with an unknown `state` is ignored.
