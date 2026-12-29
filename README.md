<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/cardinal808/zephyr/main/docs/logo-dark.png">
    <img src="https://raw.githubusercontent.com/cardinal808/zephyr/main/docs/logo.png" alt="ZEPHYR" width="280">
  </picture>&emsp;
  <a href="https://ko-fi.com/cardinal808"><img src="https://raw.githubusercontent.com/cardinal808/zephyr/main/docs/kofi-qr.png" alt="Support ZEPHYR on Ko-fi" width="120"></a>
</p>

# ZEPHYR

*Zendure Energy Planning, Home Yield & Regulation*  
**Forecasting Tomorrow. Planning Today.**

[Nederlands](README.nl.md) &nbsp; [![Support ZEPHYR on Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20ZEPHYR-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/cardinal808)

**ZEPHYR** is a Home Assistant integration (HACS) for Zendure home batteries. It talks to your Zendure set directly on your own network (the local zenSDK API, no cloud), keeps your grid meter at zero, and plans per quarter hour when the battery should charge, hold or deliver, based on dynamic energy prices, the solar forecast and what your house usually uses.

![The Plan screen: prices and the battery plan for today and tomorrow](docs/plan-en.webp)

*The Plan screen (example data): what the battery does now, the prices for today and tomorrow, the planned charge level, and in plain language why this is the plan. Here ZEPHYR delivers to the house through the expensive evening, charges from the grid in the cheapest quarters of the night, and covers the morning and evening peaks of the next day.*

> **Status: in development.** ZEPHYR works and is being tested on real installations, but is not finished. Expect changes. See the [CHANGELOG](CHANGELOG.md) for what changed.

## What it does

**Controls the battery**
- **Zero on the meter:** follows your grid meter and lets the battery charge with surplus solar and deliver what the house uses, so as little as possible goes to or comes from the grid.
- **Dynamic Forecasting:** the same control, steered by a plan. ZEPHYR decides per quarter hour whether to charge (from solar or from the grid), hold the charge for later, or deliver.
- Also **Standby**, **Fast charge** and **Fast discharge**.
- **Shadow mode:** ZEPHYR can first run alongside your current system and only calculate what it would do, without controlling the battery. Live control is one switch.
- **Safety first:** when in doubt (no meter data, set offline, another system controlling the set) ZEPHYR goes to 0 W. When Home Assistant stops, the battery goes to 0 W first.

**Plans ahead**
- Uses the day-ahead prices (Nord Pool) for today and, once known, tomorrow; optionally a price forecast for the days after.
- Uses your solar forecast (Solcast or the forecast of the Energy dashboard).
- Learns your household consumption per quarter hour, for workdays, weekends and holidays.
- Charges from the grid only when that is cheaper than waiting, including round-trip losses and battery wear.
- Takes into account loads you don't want to run on the battery (such as heating with an air conditioner), appliances you plan (washing machine, dryer, dishwasher), a vacation mode, and negative export prices (it can limit your solar inverter then).
- Can start a planned appliance at the advised time: ZEPHYR turns on *Start now* (`binary_sensor.zephyr_<appliance>_start_now`) and the [start-appliance blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fcardinal808%2FZEPHYR%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fzephyr%2Fstart_appliance.yaml) starts it via Home Connect, Miele or a smart plug.
- *Appliances* or *Large consumers*: put a device in one of the two. *Appliances* is for planning it (delayed start, cost per run). *Large consumers* is for a device that may not run on the battery, or one whose use is forecast from the outdoor temperature. If the same device is in both, ZEPHYR counts it once and shows a notice. A large consumer can have more counters and power sensors (a heat pump with a backup heater): ZEPHYR adds them up, also for what the battery may not feed.

**Shows and explains**
- Its own panel in the Home Assistant sidebar: **Plan**, **Power** (live power flows through your house), **Battery** (state of charge, cells, what the battery did per day), **Savings**, **Settings** and **Diagnostics**. Dutch and English, light and dark.
- Keeps a cost log per quarter hour: what you paid, and what you would have paid without battery or without solar.
- Keeps its own energy counters for the battery, with gaps detected and filled.

## Installation
1. In HACS: *Custom repositories* → add `https://github.com/cardinal808/ZEPHYR` as type *Integration*, then install **ZEPHYR**.
2. Restart Home Assistant.
3. Your set is usually found automatically (*Settings → Devices & services*). Otherwise add **ZEPHYR** and enter the IP address of the set.
4. Open the **ZEPHYR** panel in the sidebar → *Settings* and choose your grid meter (P1, DSMR 5 or 4, or CT clamps), price source and solar forecast (suggestions are shown). ZEPHYR starts in shadow mode.

Requirements: HEMS turned off in the Zendure app; Home Assistant 2026.1 or newer.

**Versions and betas:** a release is numbered *year.month.number* (`2026.12.1`, `2026.12.2`, …, from 1 again in a new month). New changes first come out every night as a **beta** of the next release: `2026.12.2b1`, `2026.12.2b2`, …; a release then takes its tested betas together, with all their notes. To get the betas, open ZEPHYR in HACS → ⋮ → *Redownload* and turn on *Show beta versions*. Without that you get only the releases.

Moving from the Gielz packages or the Forecasting fork: [old entities and what replaces them](docs/migration-en.md).

Also using the official Zendure integration (`zendure_ha`), for example for its energy sensors? Set its *Operation* to **Off**: it then only reads, its sensors keep working and ZEPHYR can control live. Do not change set settings through that integration then; that writes to the set. Any other integration with the same set blocks live.

## Removing ZEPHYR
1. Turn off *Live control* in the panel and check that the sets go to 0 W.
2. *Settings → Devices & services → ZEPHYR* → ⋮ → *Delete*. If ZEPHYR was still live, it sends 0 W to the sets once; a set that cannot be reached does not get it, so step 1 stays the safe way.
3. Remove ZEPHYR in HACS and restart Home Assistant.
4. Want the Zendure app to control the set again? Turn HEMS back on there (the installation asked to turn it off).

ZEPHYR's stored data (cost history, learned use, plan) stays in `.storage/zephyr.<entry id>.*`. A new installation does not use it, since the name holds the id of the old one; delete those files yourself if you want nothing left. Appliances that other integrations added with `zephyr.add_appliance` go with the installation.

## Supported sets and batteries
ZEPHYR recognises a set by the `product` field of its local zenSDK report and a battery by the start of its serial number.

| Set | Status |
|---|---|
| SolarFlow 2400 Pro | **Tested**, live |
| SolarFlow 2400 AC+ | **Tested**, live (also on firmware 2.1.0) |
| SolarFlow 2400 AC | **Tested**, live (one user, four AB3000X) |
| SolarFlow 800 Plus | **Tested** |
| SolarFlow 1600 AC+ | **Tested** |
| SolarFlow 3000 Mix AC+, 4000 Mix AC+ | **Supported**: in the tables and seen in use in shadow mode (3 kW and 4 kW both ways, 8 kWh built in), not tested live yet |
| SolarFlow 800, 800 Pro, 4000 AC+, 4000 Mix Pro | In the tables, not tested yet |
| SolarFlow 800 AC+, 800 Pro 2 | Local API expected, not in the tables yet: reading works, enter the capacity yourself |
| Hyper 2000 | **Supported via the [Hyper2000-zenSDK-bridge](https://github.com/twoenter/Hyper2000-zenSDK-bridge)** (community, Node-RED): the bridge makes it report like a SolarFlow 2400 AC. Seen in use, not tested by ZEPHYR itself. Set the set's maximum charge and delivery power yourself; otherwise ZEPHYR uses the 2400 W of a 2400 AC. |
| SolarFlow Hub 1200/2000, Ace 1500, AIO 2400, SuperBase | **Not supported** (no local zenSDK API) |

| Battery | Status |
|---|---|
| AB2000L, AB3000L, AB3000X, built-in batteries of the 2400 Pro, 2400 AC+ and 800 Plus | **Tested** |
| AB1000, AB1000S, AB2000, AB2000S, AB2000X; built-in batteries of the 800 Pro, 1600 AC+, 4000 AC+ and the Mix series (8 kWh); the AIO 2400 battery as a pack on a SolarFlow | In the tables, not tested yet |
| AB3000S, Satellite Battery B6400 | Not in the tables yet |

- **More than one set:** up to six sets in one installation, in shadow mode and live. ZEPHYR spreads the power over the sets (a preferred set first, if you choose one), within the group fuse per phase.
- **Your model or battery not in the list, or not tested?** A diagnostics download (Home Assistant → ZEPHYR → ⋮ → *Download diagnostics*) is all we need to add it; serial numbers are left out of it.
- Battery not recognised? Home Assistant shows a repair notice. Enter the capacity via ZEPHYR → the set → *Reconfigure*, and please open an issue with the line from the notice.

## Dashboard cards

ZEPHYR adds cards for your own dashboards; all options are also in the card's visual editor. The prices card with the defaults:

```yaml
type: custom:zephyr-prices-card
period: today
```

A bare chart, only the bars, *now* and the action lane:

```yaml
type: custom:zephyr-prices-card
compact: true
height: 80
```

All options of the prices card (shown with their defaults):

```yaml
type: custom:zephyr-prices-card
title: Prices
period: today          # today, tomorrow or both
buttons: false         # buttons today / tomorrow / 48 hours
lane: true             # the lane with the planned actions
soc: true              # the SOC lines (expected and measured)
labels: true           # highest, lowest and the day in the chart (off below 80 px)
now_marker: true       # the line at now
axis: false            # the prices on the left
summary: true          # the price ranges above the chart
legend: false          # the legend under the chart
colors: price          # price, action or mono
compact: false         # turns labels, axis, summary, legend and the SOC lines off
height: 96             # 60–480 px
```

## Off-grid socket in automations

A set with an off-grid socket gets a switch `switch.zephyr_set_<n>_off_grid_socket`. It shows what the set reports (*eco* counts as on; the attribute `mode` is `on`, `eco` or `off`) and switches the socket the same way as the panel. For example a fan that cools the sets when the inverter gets warm, with some hysteresis:

```yaml
alias: Fan for the sets on inverter temperature
mode: single
triggers:
  - trigger: numeric_state
    entity_id: sensor.zephyr_set_1_inverter_temperature
    above: 34.9
    for: { minutes: 10 }
    id: "on"
  - trigger: numeric_state
    entity_id: sensor.zephyr_set_1_inverter_temperature
    below: 30.1
    for: { minutes: 15 }
    id: "off"
actions:
  - action: "switch.turn_{{ trigger.id }}"
    target:
      entity_id: switch.zephyr_set_1_off_grid_socket
```

- ZEPHYR switches the socket only when it controls the batteries (live); in shadow mode the action gives an error and nothing is written.
- Each switch is stored in the set's memory (flash) and counts towards the set's flash limit (10 an hour, 50 a day, shared with ZEPHYR's own standby writes). Above it the socket is not switched and the action gives an error. So do not switch more often than needed: keep the hysteresis and the `for:` times.
- Switching to the state the socket already has writes nothing.

## Recorder

ZEPHYR keeps its own history (consumption profile, cost log, counters) in its own storage; it does not read its entities back from the recorder. What the recorder stores is only for your graphs.

- **Worth keeping:** the energy counters (`sensor.zephyr_energy_*`, `sensor.zephyr_set_*_energy_*`), costs and savings, state of charge, `sensor.zephyr_power` and the plan sensors.
- **Off by default:** `sensor.zephyr_grid_power` (a copy of your own grid meter), charge and discharge power (`power` has both: + charging, − delivering), Wi-Fi signal, and with one set the power and setpoint per set (the same as the totals).
- **Written sparingly:** power sensors write a new value on a change of at least 10 W and 2 %, a change of sign or 0, or after 10 s; the reason only when the decision changes (its text is an attribute that is not recorded); the 24-hour counters at most every 5 minutes.

Leave out what you do not need, for example:

```yaml
recorder:
  exclude:
    entities:
      - sensor.zephyr_reason
      - sensor.zephyr_setpoint
    entity_globs:
      - sensor.zephyr_set_*_write_count
      - sensor.zephyr_set_*_switch_count
      - sensor.zephyr_set_*_rssi
```

Do not exclude the energy counters: without the recorder their long-term statistics, and the Energy dashboard, stop.

## Support
ZEPHYR is free and open source, and built in spare time. If it is useful to you, you can support its development with a small donation on Ko-fi. It is optional: ZEPHYR stays free.

[![Support ZEPHYR on Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20ZEPHYR-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/cardinal808)

## Origin
ZEPHYR is a new implementation. It contains no code or text from other Zendure integrations or packages. Where other projects were consulted, only their behaviour was compared, after our own specification was written.

## License
MIT, see [LICENSE](LICENSE).
