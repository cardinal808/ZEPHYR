"""One store for all consumers (OPDRACHT-ui-verbruikers-een-lijst, step 3).

Appliances were config subentries (type ``appliance``); the large consumers a list in the
options. Since this step every consumer is a subentry: the large consumers move once into
subentries of type ``consumer`` **with their own id** (``airco``, ``airco_2``, …), so ids, the
learned data per id and the entity ids stay. A subentry's *role* says what it is now:
``appliance`` (learned per run) or ``consumer`` (learned per hour). The role can change in place,
so a change between *per run* and the other plans keeps the id. The role is ``data["role"]``;
without it the type decides.

The old list in the options was kept as a copy for a while (to go back one release); it is
dropped now, at the move and at each setup after it. Everything that read that list reads
``effective_options``.

Audit 5.6: airco 1's loose options (its counter, its climate entity, the shared list of modes) and
the mark of what was last taken over from them are no longer stored. The HA options window does not
show them since 0.8.65x; ``drop_loose`` takes a last change over and removes them once.
``effective_options`` still hands the first consumer's counter and climate entity to the readers
under those keys (``aircos_from_options``), in memory only.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant

from .const import CONF_EXCLUDED_AIRCOS, CONF_EXCLUDED_CLIMATE, CONF_EXCLUDED_ENERGY, CONF_EXCLUDED_MODES, LOGGER, SUBENTRY_APPLIANCE

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

SUBENTRY_CONSUMER: Final = "consumer"
ROLE_APPLIANCE: Final = "appliance"
ROLE_CONSUMER: Final = "consumer"
MIGRATED: Final = "consumers_in_subentries"
LOOSE_SEEN: Final = "consumers_loose_seen"
"""Airco 1's loose options as last taken over (audit 5.6: removed by ``drop_loose``)."""
LOOSE_KEYS: Final = (CONF_EXCLUDED_ENERGY, CONF_EXCLUDED_CLIMATE, CONF_EXCLUDED_MODES, LOOSE_SEEN)
"""The stored options of airco 1 and the shared modes that ``drop_loose`` removes (audit 5.6)."""
KIND_TITLES: Final = {
    "airco": "Airco",
    "heat_pump": "Heat pump",
    "ev": "Charge point",
    "quooker": "Quooker",
    "other": "Consumer",
    "boiler_electric": "Water heater",
    "boiler_heatpump": "Water heater",
}


def role(subentry: ConfigSubentry) -> str | None:
    """``appliance``, ``consumer``, or None for another subentry (a set)."""
    if subentry.subentry_type not in (SUBENTRY_APPLIANCE, SUBENTRY_CONSUMER):
        return None
    given = subentry.data.get("role")
    if given in (ROLE_APPLIANCE, ROLE_CONSUMER):
        return str(given)
    return ROLE_APPLIANCE if subentry.subentry_type == SUBENTRY_APPLIANCE else ROLE_CONSUMER


def migrated(entry: ConfigEntry[Any]) -> bool:
    return bool(entry.options.get(MIGRATED))


def appliance_subentries(entry: ConfigEntry[Any]) -> list[ConfigSubentry]:
    """The subentries that are an appliance now (either type)."""
    return [s for s in entry.subentries.values() if role(s) == ROLE_APPLIANCE]


def consumer_subentries(entry: ConfigEntry[Any]) -> list[ConfigSubentry]:
    """The subentries that are a large consumer now (either type), in their order."""
    return [s for s in entry.subentries.values() if role(s) == ROLE_CONSUMER]


def consumer_items(entry: ConfigEntry[Any]) -> list[dict[str, Any]]:
    """The large consumers as the entries of the old list (``id`` included)."""
    if not migrated(entry):
        stored = entry.options.get(CONF_EXCLUDED_AIRCOS)
        return [dict(i) for i in stored if isinstance(i, Mapping)] if isinstance(stored, list) else []
    return [{**{k: v for k, v in s.data.items() if k != "role"}, "id": s.subentry_id} for s in consumer_subentries(entry)]


def effective_options(entry: ConfigEntry[Any]) -> dict[str, Any]:
    """The options with the large consumers from where they live now. Airco 1's loose options
    (its counter and climate entity) follow the first one, as before."""
    options = dict(entry.options)
    if not migrated(entry):
        return options
    items = consumer_items(entry)
    options[CONF_EXCLUDED_AIRCOS] = items
    first = items[0] if items else {}
    for key, field in ((CONF_EXCLUDED_ENERGY, "energy_entity"), (CONF_EXCLUDED_CLIMATE, "climate_entity")):
        if first.get(field):
            options[key] = first[field]
        else:
            options.pop(key, None)
    return options


def device_map(hass: HomeAssistant, entities: Any) -> dict[str, str]:
    """Entity → HA device id, for the entities that have one."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    out: dict[str, str] = {}
    for entity in {e for e in entities if isinstance(e, str) and e}:
        found = registry.async_get(entity)
        if found is not None and found.device_id:
            out[entity] = found.device_id
    return out


def item_entities(items: Any) -> list[str]:
    return [
        str(e)
        for i in items
        for e in (
            i.get("energy_entity"),
            *(i.get("energy_entities") or []),
            i.get("power_entity"),
            *(i.get("extra_power") or []),
            i.get("climate_entity"),
        )
        if e
    ]


def consumer_doubles_of(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, str]:
    """{dropped id: kept id} of the large consumers that measure the same device (§2)."""
    from .core.aircos import consumer_doubles

    items = effective_options(entry).get(CONF_EXCLUDED_AIRCOS) or []
    items = [i for i in items if isinstance(i, Mapping)]
    return consumer_doubles(items, device_map(hass, item_entities(items)))


def counted_options(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, Any]:
    """The options where use is counted (controller, planner, temperature): ``effective_options``
    without the second one of a pair of large consumers on the same device
    (OPDRACHT-verbruikers-dubbel-herkennen §2: counted once, the user's own one goes first)."""
    options = effective_options(entry)
    dropped = consumer_doubles_of(hass, entry)
    if not dropped:
        return options
    items = [i for i in options.get(CONF_EXCLUDED_AIRCOS) or [] if isinstance(i, Mapping) and str(i.get("id")) not in dropped]
    first_before = (options.get(CONF_EXCLUDED_AIRCOS) or [{}])[0]
    options[CONF_EXCLUDED_AIRCOS] = items
    if items and items[0] is not first_before:
        # Airco 1's loose options follow the first one that is counted.
        for key, field in ((CONF_EXCLUDED_ENERGY, "energy_entity"), (CONF_EXCLUDED_CLIMATE, "climate_entity")):
            if items[0].get(field):
                options[key] = items[0][field]
            else:
                options.pop(key, None)
    return options


def _title(item: Mapping[str, Any]) -> str:
    return str(item.get("name") or KIND_TITLES.get(str(item.get("kind") or "airco"), "Consumer"))


def write_items(hass: HomeAssistant, entry: ConfigEntry[Any], items: list[dict[str, Any]]) -> bool:
    """Store the large consumers (after ``migrated``): each item in the subentry with its id (a new
    one of type ``consumer``, an existing one of either type gets the role ``consumer``); a
    subentry that was a large consumer and is not in ``items`` goes. Returns whether anything changed."""
    changed = False
    keep: set[str] = set()
    for item in items:
        ident = str(item["id"])
        keep.add(ident)
        data = {**{k: v for k, v in item.items() if k != "id"}, "role": ROLE_CONSUMER}
        title = _title(item)
        subentry = entry.subentries.get(ident)
        if subentry is None:
            hass.config_entries.async_add_subentry(
                entry,
                ConfigSubentry(
                    data=MappingProxyType(data), subentry_id=ident, subentry_type=SUBENTRY_CONSUMER, title=title, unique_id=None
                ),
            )
            changed = True
        elif dict(subentry.data) != data or subentry.title != title:
            hass.config_entries.async_update_subentry(entry, subentry, data=data, title=title)
            changed = True
    for subentry in consumer_subentries(entry):
        if subentry.subentry_id not in keep:
            hass.config_entries.async_remove_subentry(entry, subentry.subentry_id)
            changed = True
    return changed


def sync_first(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Airco 1's loose options (its counter and climate entity, once in the HA options window) set
    the first large consumer: changed there, the first one follows; set there while there is none,
    it is added (``airco``). Audit 5.6: only still run by ``drop_loose``, for a last change."""
    energy = entry.options.get(CONF_EXCLUDED_ENERGY) or None
    climate = entry.options.get(CONF_EXCLUDED_CLIMATE) or None
    if entry.options.get(LOOSE_SEEN) == [energy, climate]:
        return  # not changed there since the last time
    hass.config_entries.async_update_entry(entry, options={**entry.options, LOOSE_SEEN: [energy, climate]})
    if not energy:
        return
    consumers = consumer_subentries(entry)
    if not consumers:
        from .core.aircos import aircos_from_options

        made = aircos_from_options(
            {
                CONF_EXCLUDED_ENERGY: energy,
                CONF_EXCLUDED_CLIMATE: climate,
                **{k: v for k, v in entry.options.items() if k == "excluded_hvac_modes"},
            },
            energy_key=CONF_EXCLUDED_ENERGY,
            climate_key=CONF_EXCLUDED_CLIMATE,
            list_key=CONF_EXCLUDED_AIRCOS,
        )
        if made and made[0].id not in entry.subentries:
            write_items(hass, entry, [{**made[0].as_dict(), "id": made[0].id}])
        return
    first = consumers[0]
    if first.data.get("energy_entity") != energy or (first.data.get("climate_entity") or None) != climate:
        data = {**first.data, "energy_entity": energy, "climate_entity": climate if first.data.get("kind", "airco") == "airco" else None}
        extra = [e for e in data.get("energy_entities") or [] if e != first.data.get("energy_entity")]
        data["energy_entities"] = [energy, *extra]
        hass.config_entries.async_update_subentry(entry, first, data=data)


def drop_loose(hass: HomeAssistant, entry: ConfigEntry[Any]) -> bool:
    """Audit 5.6, once (after the move): take a last change of airco 1's loose options over, give an
    air conditioner without its own modes the shared list it used, and remove the loose options.
    Returns whether anything was removed."""
    if not any(k in entry.options for k in LOOSE_KEYS):
        return False
    sync_first(hass, entry)
    shared = entry.options.get(CONF_EXCLUDED_MODES)
    if isinstance(shared, list):
        modes = [m for m in shared if isinstance(m, str)]
        for subentry in consumer_subentries(entry):
            data = dict(subentry.data)
            if data.get("kind", "airco") == "airco" and not isinstance(data.get("excluded_modes"), list):
                nfb = data.get("not_from_battery")
                data["excluded_modes"] = list(modes) if (nfb if isinstance(nfb, bool) else True) else []
                hass.config_entries.async_update_subentry(entry, subentry, data=data)
    hass.config_entries.async_update_entry(entry, options={k: v for k, v in entry.options.items() if k not in LOOSE_KEYS})
    LOGGER.info("Consumers: the loose options of airco 1 are removed; the first consumer keeps them")
    return True


def migrate(hass: HomeAssistant, entry: ConfigEntry[Any]) -> int:
    """Once, at setup: the large consumers of the options become subentries with the same id.
    The options get the mark and lose the old list. Returns the count.
    After that, each setup: the old list goes if it is still there, and so do airco 1's loose
    options (``drop_loose``, audit 5.6)."""
    if migrated(entry):
        if CONF_EXCLUDED_AIRCOS in entry.options:
            # The copy of before the move (kept for one release): no longer read, so it goes.
            hass.config_entries.async_update_entry(entry, options={k: v for k, v in entry.options.items() if k != CONF_EXCLUDED_AIRCOS})
            LOGGER.info("Consumers: old list of large consumers removed from the options")
        drop_loose(hass, entry)
        return 0
    from .core.aircos import aircos_from_options

    stored = entry.options.get(CONF_EXCLUDED_AIRCOS)
    raw = {str(i.get("id")): dict(i) for i in stored if isinstance(i, Mapping)} if isinstance(stored, list) else {}
    consumers = aircos_from_options(
        entry.options, energy_key=CONF_EXCLUDED_ENERGY, climate_key=CONF_EXCLUDED_CLIMATE, list_key=CONF_EXCLUDED_AIRCOS
    )
    items = []
    for consumer in consumers:
        # The configuration as read (airco 1 with its loose counter), plus stored fields the
        # dataclass does not carry.
        item = {**raw.get(consumer.id, {}), **consumer.as_dict(), "id": consumer.id}
        item.pop("energy_entities", None)
        item["energy_entities"] = consumer.energy_entities
        items.append(item)
    taken = [i for i in items if i["id"] in entry.subentries]
    if taken:
        LOGGER.warning("Consumers: ids already in use as a subentry, not moved: %s", [i["id"] for i in taken])
        items = [i for i in items if i not in taken]
    write_items(hass, entry, items)
    # Audit 5.6: the loose options are in the first consumer now; they go with the old list.
    rest = {k: v for k, v in entry.options.items() if k != CONF_EXCLUDED_AIRCOS and k not in LOOSE_KEYS}
    hass.config_entries.async_update_entry(entry, options={**rest, MIGRATED: True})
    if items:
        LOGGER.info("Consumers: %d large consumers moved into one list with the appliances (same ids)", len(items))
    return len(items)
