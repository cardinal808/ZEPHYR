"""The same set in another integration (scan #6, repair issue and diagnostics).

ZEPHYR is the only captain of a set only when nothing else writes to it. A device of another
integration (the fork, the official Zendure integration, a proxy) with the serial number of one
of ZEPHYR's sets is a second writer. Found through HA's device registry; a device that is
disabled, or whose integration is disabled, does not count.

Shadow mode is meant to run next to another system, so there it is only in the diagnostics; live
is refused while it lasts (``live_blockers``). Only when it turns up while ZEPHYR is live, the
user gets a repair (checked every 10 minutes). A second HA cannot be seen this way; while live,
the second-controller check catches it, and in shadow mode the blocker of #5.

Issue #457: the official Zendure integration (``zendure_ha``) with its *Operation* select on
**off** only reads (its energy sensors keep working); it writes only when the user changes one of
its controls. That is no blocker but a warning. When *Operation* leaves off while ZEPHYR is live,
ZEPHYR goes back to shadow mode at once (two captains are worse). No such select found: a blocker
as before. Other integrations stay blockers: no read-only state of theirs is known.

B18: the serial number never goes into the message or the diagnostics, only the set number and
the integration's domain.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import DOMAIN, LOGGER
from .language import text_language

if TYPE_CHECKING:
    from . import ZephyrRuntime
    from .coordinator import SetCoordinator

ISSUE_ID: Final = "set_elsewhere"
ISSUE_LIVE_WAITS: Final = "live_waits_elsewhere"
"""Live was on before a restart and waits for another integration to be confirmed as only reading."""
ISSUE_READ_ONLY: Final = "set_elsewhere_read_only"
"""Live next to the Zendure integration that only reads: a warning not to change set settings there."""
CHECK_EVERY: Final = timedelta(minutes=10)
ZENDURE_HA: Final = "zendure_ha"
OPERATION: Final = "operation"
READ_ONLY_STATE: Final = "off"


def operation_selects(hass: HomeAssistant) -> list[str]:
    """The *Operation* select(s) of the Zendure integration (by translation key, name or entity id)."""
    out = []
    for entry in list(er.async_get(hass).entities.values()):
        if entry.platform != ZENDURE_HA or entry.domain != "select" or entry.disabled_by is not None:
            continue
        names = (entry.translation_key, entry.original_name, entry.entity_id.split(".", 1)[1])
        if any((name or "").lower() == OPERATION or (name or "").lower().endswith(f"_{OPERATION}") for name in names):
            out.append(entry.entity_id)
    return sorted(out)


def zendure_ha_reads_only(hass: HomeAssistant) -> bool:
    """The Zendure integration has an *Operation* select and every one of them stands on off."""
    selects = operation_selects(hass)
    if not selects:
        return False
    for entity_id in selects:
        state = hass.states.get(entity_id)
        if state is None or state.state.lower() != READ_ONLY_STATE:
            return False
    return True


def _domains(device: dr.DeviceEntry) -> set[str]:
    """Domains of the device's identifiers. Newer HA versions allow identifiers with more than
    two parts (domain, id, config entry), so they are not unpacked as pairs (0.8.199)."""
    return {str(next(iter(ident))) for ident in device.identifiers if ident}


def _entry_ids(device: dr.DeviceEntry) -> list[str]:
    """The device's config entries: ``config_entry_id`` on newer HA (``config_entries`` is
    deprecated, a device belongs to one entry there), ``config_entries`` on older."""
    one = getattr(device, "config_entry_id", None)
    if one:
        return [one]
    return list(getattr(device, "config_entries", ()) or ())


def _matches(device: dr.DeviceEntry, serial: str) -> bool:
    """Does a device carry this serial number: as serial, in an identifier or in its name."""
    if (device.serial_number or "").lower() == serial:
        return True
    if any(serial in str(value).lower() for ident in device.identifiers for value in tuple(ident)[1:]):
        return True
    return any(serial in (name or "").lower() for name in (device.name, device.name_by_user))


def _active(hass: HomeAssistant, device: dr.DeviceEntry) -> bool:
    """A device that is enabled and has an enabled integration (other than ZEPHYR)."""
    if device.disabled_by is not None:
        return False
    for entry_id in _entry_ids(device):
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is not None and entry.domain != DOMAIN and entry.disabled_by is None:
            return True
    return False


def integration_title(hass: HomeAssistant, domain: str) -> str:
    """The integration's name as Home Assistant shows it; the domain when unknown."""
    try:
        from homeassistant.loader import async_get_loaded_integration

        return async_get_loaded_integration(hass, domain).name or domain
    except Exception:
        return domain


def _integration(hass: HomeAssistant, device: dr.DeviceEntry) -> str:
    for entry_id in _entry_ids(device):
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is not None and entry.domain != DOMAIN:
            return entry.domain
    return next((domain for domain in _domains(device) if domain != DOMAIN), "?")


def _all_devices(hass: HomeAssistant) -> list[dr.DeviceEntry]:
    """All devices, without using ``registry.devices`` as a mapping (deprecated from HA 2026.12).

    Iterating it gives the entries in newer versions and the ids in older ones (HA 2026.1+)."""
    registry = dr.async_get(hass)
    out = []
    items: list[Any] = list(registry.devices)  # entries (new) or ids (old)
    for item in items:
        device = item if isinstance(item, dr.DeviceEntry) else registry.async_get(str(item))
        if device is not None:
            out.append(device)
    return out


def sets_elsewhere(hass: HomeAssistant, coordinators: Mapping[str, SetCoordinator]) -> list[dict[str, Any]]:
    """Every set of ZEPHYR that also shows up as a device of another integration."""
    devices = [d for d in _all_devices(hass) if DOMAIN not in _domains(d) and _active(hass, d)]
    found: list[dict[str, Any]] = []
    reads_only: bool | None = None
    for coordinator in coordinators.values():
        serial = coordinator.serial.strip().lower()
        if len(serial) < 6:
            continue  # too short to match safely
        for device in devices:
            if _matches(device, serial):
                item: dict[str, Any] = {"set": coordinator.number, "integration": _integration(hass, device)}
                if item["integration"] == ZENDURE_HA:
                    if reads_only is None:
                        reads_only = zendure_ha_reads_only(hass)
                    item["read_only"] = reads_only
                found.append(item)
    return sorted(found, key=lambda f: (f["set"], f["integration"]))


def blocking(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The finds that block live (all but the Zendure integration that only reads)."""
    return [f for f in found if not f.get("read_only")]


NOTIFY_ID: Final = "zephyr_read_only_elsewhere"


def _serial_hash(serial: str) -> str:
    """The stored mark of a set: a hash, not its serial number (B18)."""
    return hashlib.sha256(serial.lower().encode()).hexdigest()[:12]


class Elsewhere:
    """Looks every 10 minutes.

    - Another integration that controls a set of ZEPHYR (``set_elsewhere``): a repair while live;
      it stays until that cause is gone (not removed at an unload or while ZEPHYR starts, so HA keeps
      *Ignore*; OPDRACHT-melding-alleen-lezen-elke-herstart).
    - The Zendure integration that only reads (*Operation* off): no repair, it is information. The
      first time ZEPHYR is live next to it, one HA notification per set (kept in the store); the
      panel shows it per set (``read_only_elsewhere``)."""

    def __init__(self, hass: HomeAssistant, runtime: ZephyrRuntime, entry_id: str = "") -> None:
        self.hass = hass
        self.runtime = runtime
        self.found: list[dict[str, Any]] = []
        self._watched: list[str] = []
        self._stop_watch: Callable[[], None] | None = None
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry_id}.elsewhere")
        self.read_only_notified: set[str] = set()
        """Hashes of the sets whose first live start next to a reading Zendure integration was notified."""
        self.acked: set[str] = set()
        """OPDRACHT-andere-integratie-alleen-lezen §3.1: the integrations (domains) the user confirmed
        only read, for all ZEPHYR's sets in them (also later ones); readers then, not blockers."""
        self._loaded = False

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        notified = data.get("read_only_notified")
        if isinstance(notified, list):
            self.read_only_notified |= {str(x) for x in notified}
        acked = data.get("acked")
        if isinstance(acked, list):
            self.acked = {str(d) for d in acked}
        elif isinstance(acked, dict):  # a test build stored it per set: per integration now
            self.acked = {str(d) for d, v in acked.items() if v}
        self._loaded = True

    def _save(self) -> None:
        self.hass.async_create_task(
            self._store.async_save({"read_only_notified": sorted(self.read_only_notified), "acked": sorted(self.acked)}),
            "zephyr: elsewhere",
        )

    @callback
    def ack(self, integration: str, read_only: bool) -> bool:
        """§3.1: the user confirms (or withdraws) that ``integration`` only reads, for all sets.
        False when ZEPHYR has no set in it. Withdrawn while live and it blocks again: back to
        shadow at once (decision 16-12, as when the Zendure integration's *Operation* changes)."""
        if not any(f["integration"] == integration for f in self.found):
            return False
        if read_only:
            self.acked.add(integration)
        else:
            self.acked.discard(integration)
        self._save()
        self.check()
        control = self.runtime.control
        if not read_only and control is not None and not control.shadow and any(b["integration"] == integration for b in self.blockers):
            self.hass.async_create_task(control.async_stop_for_elsewhere(integration), "zephyr: back to shadow")
        return True

    @callback
    def revoke_acks(self) -> list[str]:
        """§3.2: a second controller wrote while confirmed readers were there: the confirmations
        lapse (to be given again). The integrations that were confirmed."""
        lapsed = sorted(self.acked)
        if lapsed:
            self.acked = set()
            self._save()
            self.check()
        return lapsed

    def view(self) -> dict[str, Any]:
        """For the panel: per integration its name, ZEPHYR's sets in it and whether it only reads."""
        by: dict[str, dict[str, Any]] = {}
        for f in self.found:
            item = by.setdefault(
                f["integration"],
                {
                    "integration": f["integration"],
                    "title": integration_title(self.hass, f["integration"]),
                    "sets": [],
                    "read_only": True,
                    "acked": False,
                },
            )
            item["sets"].append(f["set"])
            item["read_only"] = item["read_only"] and bool(f.get("read_only"))
            item["acked"] = item["acked"] or bool(f.get("acked"))
        for item in by.values():
            item["sets"] = sorted(set(item["sets"]))
        return {"integrations": sorted(by.values(), key=lambda i: i["integration"])}

    @property
    def blockers(self) -> list[dict[str, Any]]:
        """Sets also in an integration that steers; not a set the user switched off (not used)."""
        off = {c.number for c in self.runtime.coordinators.values() if not c.own.use}
        return [b for b in blocking(self.found) if b.get("set") not in off]

    def readers(self, number: int | None = None) -> list[dict[str, Any]]:
        """The Zendure integration that only reads (for one set number, or any)."""
        return [f for f in self.found if f.get("read_only") and (number is None or f["set"] == number)]

    @callback
    def check(self, *_: Any) -> None:
        before = {(f["set"], f["integration"]) for f in self.readers()}
        try:
            self.found = sets_elsewhere(self.hass, self.runtime.coordinators)
        except Exception:
            LOGGER.exception("Looking for ZEPHYR's sets in other integrations failed")
            self.found = []
        for item in self.found:
            # §3.1: confirmed by the user as only reading: a reader, not a blocker.
            if not item.get("read_only") and item["integration"] in self.acked:
                item["read_only"] = item["acked"] = True
        self._watch_operation()
        control = self.runtime.control
        live = control is not None and not control.shadow
        blockers = self.blockers
        if (
            live
            and control is not None
            and any(f["integration"] == ZENDURE_HA and (f["set"], f["integration"]) in before for f in blockers)
        ):
            # Issue #457: the Zendure integration started to control while ZEPHYR is live.
            self.hass.async_create_task(control.async_stop_for_elsewhere(ZENDURE_HA), "zephyr: back to shadow")
        # The repair of before 0.8.47x: information, no problem (it came back after every restart).
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_READ_ONLY)
        readers = self.readers()
        if readers and live:
            self._notify_readers(readers)
        if not blockers:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_ID)  # the cause is gone
            return
        if not live:
            return  # shadow (also while starting): a repair already there stays; no new one
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_ID,
            is_fixable=True,  # §3.1: confirm there that the integration only reads
            data={
                "integrations": ",".join(sorted({f["integration"] for f in blockers})),
                "sets": ", ".join(str(n) for n in sorted({f["set"] for f in blockers})),
            },
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_ID,
            translation_placeholders={
                "sets": ", ".join(str(n) for n in sorted({f["set"] for f in blockers})),
                "integrations": ", ".join(integration_title(self.hass, d) for d in sorted({f["integration"] for f in blockers})),
            },
        )

    @callback
    def _notify_readers(self, readers: list[dict[str, Any]]) -> None:
        """Once per set: ZEPHYR is live next to the Zendure integration that only reads."""
        if not self._loaded:
            return  # not before the store is read: it would notify again after a restart
        numbers = {f["set"] for f in readers}
        serials = {c.number: c.serial for c in self.runtime.coordinators.values()}
        new = sorted(n for n in numbers if n in serials and _serial_hash(serials[n]) not in self.read_only_notified)
        if not new:
            return
        self.read_only_notified |= {_serial_hash(serials[n]) for n in new}
        # Saved now (not delayed): a reload right after must not notify again.
        self._save()
        control = self.runtime.control
        if control is not None and not control.ha_notifications:
            return
        sets = ", ".join(str(n) for n in new)
        confirmed = sorted({f["integration"] for f in readers if f.get("acked") and f["set"] in new})
        if confirmed:
            # §3.4: a reader the user confirmed (another integration than the Zendure one).
            names = ", ".join(integration_title(self.hass, d) for d in confirmed)
            if control is not None and text_language(self.hass, control.entry.options).startswith("nl"):
                title, text = (
                    "ZEPHYR: live naast een integratie die alleen leest",
                    f"Set {sets} staat ook in {names}. Je hebt bevestigd dat die alleen leest; ZEPHYR stuurt. "
                    "Schrijft die integratie toch naar de set, dan gaat ZEPHYR terug naar de schaduwmodus en vervalt "
                    "de bevestiging. Deze melding komt één keer.",
                )
            else:
                title, text = (
                    "ZEPHYR: live next to an integration that only reads",
                    f"Set {sets} is also in {names}. You confirmed it only reads; ZEPHYR controls. If that integration "
                    "writes to the set after all, ZEPHYR goes back to shadow mode and the confirmation lapses. "
                    "This notification comes once.",
                )
            persistent_notification.async_create(self.hass, text, title=title, notification_id=NOTIFY_ID)
            return
        if control is not None and text_language(self.hass, control.entry.options).startswith("nl"):
            title = "ZEPHYR: live naast de Zendure-integratie (alleen lezen)"
            text = (
                f"Set {sets} staat ook in de Zendure-integratie (zendure_ha), met *Operation* op *Off*: die leest alleen, "
                "ZEPHYR stuurt. Verander daar geen instellingen van de set (grenzen, min/max SOC, standen): dat schrijft "
                "naar de set. Gaat *Operation* van *Off* af, dan gaat ZEPHYR meteen terug naar de schaduwmodus. "
                "Je ziet dit ook in het paneel bij de set. Deze melding komt één keer."
            )
        else:
            title = "ZEPHYR: live next to the Zendure integration (read only)"
            text = (
                f"Set {sets} is also in the Zendure integration (zendure_ha), with *Operation* set to *Off*: it only reads, "
                "ZEPHYR controls. Do not change settings of the set there (limits, min/max SOC, modes): that writes to "
                "the set. If *Operation* leaves *Off*, ZEPHYR goes back to shadow mode at once. "
                "The panel shows this with the set too. This notification comes once."
            )
        persistent_notification.async_create(self.hass, text, title=title, notification_id=NOTIFY_ID)

    @callback
    def _watch_operation(self) -> None:
        """Follow the *Operation* select(s) while the Zendure integration has a set of ZEPHYR."""
        wanted = operation_selects(self.hass) if any(f["integration"] == ZENDURE_HA for f in self.found) else []
        if wanted == self._watched:
            return
        if self._stop_watch is not None:
            self._stop_watch()
            self._stop_watch = None
        self._watched = wanted
        if wanted:
            self._stop_watch = async_track_state_change_event(self.hass, wanted, self.check)

    @callback
    def async_start(self) -> Callable[[], None]:
        self.check()
        stop = async_track_time_interval(self.hass, self.check, CHECK_EVERY)
        # A device added or removed: look again right away, so the panel is up to date.
        stop_registry = self.hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, self.check)

        def unload() -> None:
            stop()
            stop_registry()
            if self._stop_watch is not None:
                self._stop_watch()
                self._stop_watch = None
            # The repair is not removed here: removed and made again at the next start, HA forgets
            # that the user ignored it (OPDRACHT-melding-alleen-lezen-elke-herstart).

        return unload
