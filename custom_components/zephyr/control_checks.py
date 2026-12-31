"""Checks while live: a second controller and the smartMode fall-back (PLAN-M4b §2.2, §2.7).

Part of ``ZephyrControl`` (control.py), split off without a change in behaviour (audit §4).
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    LOGGER,
    SCAN_INTERVAL_ACTIVE,
    SCAN_INTERVAL_IDLE,
)
from .control_base import ControlBase
from .control_const import (
    FAILED_START_W,
    LIMIT_TOLERANCE_W,
    _matches_earlier,
)
from .core.engine import Mode
from .core.small_power import ForeignChange
from .elsewhere import integration_title as elsewhere_title
from .writer import HOUR


class LiveChecksMixin(ControlBase):
    # --- checks while live: a second controller, smartMode (PLAN-M4b §2.2, §2.7) ---------

    SETTLE_FOR_CHECK = 6.0
    NOT_APPLIED_AFTER = 20.0
    EARLIER_COMMAND_FOR = 30.0
    UNCERTAIN_HOLD = 10.0
    """Issue #585: seconds after a command without an answer in which a mismatch does not count yet."""
    """A report equal to a command ZEPHYR sent this recently is a set catching up, not foreign."""
    """A set that still reports its old limits is starting, not controlled by someone else, until
    this long after the write (start from 0 W with the relay open: 9-17 s, seen 25-11)."""
    FOREIGN_WINDOW = 300.0
    READER_POWER_OFF_FOR = 120.0
    """s after the start: a 0/0 from the Zendure integration that only reads is its power-off (#457)."""
    RESTART_GRACE = 180.0
    PV_START_WINDOW = 60.0
    """OPDRACHT-mix-4000 §3: s around the MPPTs starting in which the set's own input limit is no second controller."""
    PV_OFF_W = 20.0
    """W of PV input below which the MPPTs count as not running."""
    """OPDRACHT-set-hangt-tekort-en-herstart §2.4: after the set comes back online or restarts it
    may repeat its last limit from before (6-12: 640 W after 7 min off). In this time a different
    limit is not a second controller; ZEPHYR writes its own once and checks normally after that."""

    RESTART_GAP = 60.0
    """A set back after this long without a new report (and an offline episode) restarted or reconnected."""
    RESTART_TS_BACK = 60
    """A report whose own ``timestamp`` is this much older than the previous one: the set restarted."""
    RESTART_MESSAGE_ID_BACK = 1000
    """``messageId`` this much lower. The sets seen so far count 0–255 and wrap every few minutes
    (40 diagnostics 25-11 – 7-12): a drop there is no restart. Before, every drop counted, and
    ``restart_rewrite`` came 136 times in 18 h (6/7-12)."""

    def _restart_at(self, key: str, report: Any, now: float) -> float | None:
        """When the set last restarted or came back (OPDRACHT-restart-rewrite-en-historie §2.1)."""
        seen = self._report_seen.get(key)
        if seen is None or report.timestamp != seen[1]:
            if seen is not None:
                reason, details = None, {}
                episodes = self.runtime.coordinators[key].health.episodes
                back = episodes[-1][1] if episodes else None
                if back is not None and back >= seen[0] and now - seen[0] >= self.RESTART_GAP:
                    reason, details = "offline", {"gap_s": round(now - seen[0])}
                elif report.timestamp is not None and seen[1] is not None and report.timestamp < seen[1] - self.RESTART_TS_BACK:
                    reason, details = "ts_back", {"ts_before": seen[1], "ts_after": report.timestamp}
                previous_id = self._message_ids.get(key)
                if (
                    reason is None
                    and report.message_id is not None
                    and previous_id is not None
                    and previous_id[0] - report.message_id > self.RESTART_MESSAGE_ID_BACK
                ):
                    reason, details = "message_id_back", {"id_before": previous_id[0], "id_after": report.message_id}
                if reason is not None:
                    self._set_restart[key] = (now, reason, details)
            self._report_seen[key] = (now, report.timestamp)
        if report.message_id is not None:
            self._message_ids[key] = (report.message_id, report.timestamp)
        restart = self._set_restart.get(key)
        return None if restart is None else restart[0]

    def _pv_start_limit(self, key: str, report: Any, sent: Mapping[str, int], mismatch: bool, writer: Any, now: float) -> bool:
        """The set changed only its input limit while its MPPTs start (PV from 0 to some, within
        ``PV_START_WINDOW``, or still 0 on a set with PV inputs): once per set per day, for the
        reports within ``PV_START_WINDOW`` of the first."""
        solar = float(report.solar_power or 0.0)
        before = self._pv_last.get(key)
        if before is not None and before <= self.PV_OFF_W < solar:
            self._pv_started[key] = now
        self._pv_last[key] = solar
        if not mismatch or "inputLimit" not in sent or "outputLimit" not in sent:
            return False
        only_input = (
            abs(report.output_limit - sent["outputLimit"]) <= LIMIT_TOLERANCE_W
            and abs(report.input_limit - sent["inputLimit"]) > LIMIT_TOLERANCE_W
        )
        same_mode = writer.last_ac_mode is None or report.ac_mode is None or report.ac_mode == writer.last_ac_mode
        started = self._pv_started.get(key)
        waking = solar <= self.PV_OFF_W and bool(report.solar_power_inputs)
        near_start = waking or (started is not None and now - started <= self.PV_START_WINDOW)
        today = dt_util.now().date()
        if not (only_input and same_mode and near_start):
            return False
        taken = self._pv_start_day.get(key)
        if taken is None or taken[0] != today:
            self._pv_start_day[key] = (today, now)
            return True
        # The same start: the set may show its own limit for a few reports (seen: two) before it
        # takes ZEPHYR's rewrite. After the window it counts again, for the rest of the day.
        return bool(now - taken[1] <= self.PV_START_WINDOW)

    def _reader_of(self, key: str) -> bool:
        """The Zendure integration only reads this set (issue #457)."""
        elsewhere = self.runtime.elsewhere
        coordinator = self.runtime.coordinators.get(key)
        return elsewhere is not None and coordinator is not None and bool(elsewhere.readers(coordinator.number))

    def restart_rewrites_24h(self, key: str, now: float | None = None) -> int:
        now = time.monotonic() if now is None else now
        return sum(1 for t in self._restart_rewrites.get(key, ()) if now - t <= 86400)

    def _check_reports(self, now: float) -> None:
        for key, writer in self.writers.items():
            data = self.runtime.coordinators[key].data
            report = data.report if data and data.online else None
            if report is not None and writer.last_props is None and self.engine.adopted.get(key) in ("standby", "idle"):
                # OPDRACHT-mix3000-nacht-zon §6.3 (diagnosis 16-12): taken over still, without a write
                # (limits 0/0). Without a "last command" the set was not checked at all: it restarted,
                # charged 380 W at its own limit for 10 min while ZEPHYR held.
                smart = 0 if self.engine.adopted[key] == "standby" else 1
                writer.assume_adopted({"inputLimit": 0, "outputLimit": 0, "smartMode": smart}, now)
            if report is None or writer.last_props is None or writer.last_at is None:
                continue
            if not self.runtime.coordinators[key].own.use:
                # OPDRACHT-soc-grenzen-per-set §5: a set not in use may be driven by the Zendure app.
                self._checked_report[key] = report.timestamp
                continue
            if self._checked_report.get(key) == report.timestamp:
                continue
            settling = now - writer.last_at < self.SETTLE_FOR_CHECK
            # The limits are checked against the last command that set them, not the last write:
            # after SOC limits or gridReverse another system could otherwise drive unseen (scan #3).
            sent = writer.last_limits or {}
            limits_at = writer.limits_at if writer.limits_at is not None else writer.last_at
            if report.calibrating or report.bypass or report.fault:
                # The set itself changes its limits (own calibration, bypass, a fault): not a second
                # controller. ZEPHYR leaves such a set alone and checks again afterwards.
                self._checked_report[key] = report.timestamp
                continue
            limits_sent = "inputLimit" in sent and "outputLimit" in sent
            mismatch = limits_sent and (
                abs(report.input_limit - sent["inputLimit"]) > LIMIT_TOLERANCE_W
                or abs(report.output_limit - sent["outputLimit"]) > LIMIT_TOLERANCE_W
            )
            restart = self._restart_at(key, report, now)
            if self._pv_start_limit(key, report, sent, mismatch, writer, now):
                # OPDRACHT-mix-4000 §3: when the MPPTs start, the firmware itself sets its input
                # limit (2400) for a moment. Not a second controller: rewrite once, like a restart.
                self._set_restart[key] = (now, "pv_start", {"solar_w": round(report.solar_power)})
                restart = now
            if (
                mismatch
                and report.input_limit == 0
                and report.output_limit == 0
                and now - self._loaded_at <= self.READER_POWER_OFF_FOR
                and self._reader_of(key)
                and key not in self._reader_power_off
            ):
                # Issue #457: the Zendure integration that only reads sets 0/0 once when HA starts.
                # Not a second controller: rewrite ZEPHYR's command once, like after a set restart.
                self._reader_power_off.add(key)
                self._set_restart[key] = (now, "reader_power_off", {})
                restart = now
            # §2.1.2: a report equal to one of ZEPHYR's own commands of the last 30 s is a set
            # catching up, never a restart to rewrite (that check runs again below).
            catching_up = mismatch and _matches_earlier(
                report.input_limit, report.output_limit, writer.own_limits(), now, self.EARLIER_COMMAND_FOR
            )
            newest = writer.newest_uncertain()
            shows_newest = (
                mismatch
                and newest is not None
                and abs(report.input_limit - newest[1]) <= LIMIT_TOLERANCE_W
                and abs(report.output_limit - newest[2]) <= LIMIT_TOLERANCE_W
            )
            if (
                (
                    catching_up
                    and not _matches_earlier(report.input_limit, report.output_limit, writer.recent, now, self.EARLIER_COMMAND_FOR)
                )
                or shows_newest
            ) and self._uncertain_seen.get(key) != report.timestamp:
                # Issue #585: the report shows a command that got no answer: the set carried it out.
                self._uncertain_seen[key] = report.timestamp
                writer.stats.add(writer.stats.uncertain_matches, now)
                self._log_event(
                    "uncertain_applied", set=self.runtime.coordinators[key].number, reported=[report.input_limit, report.output_limit]
                )
            if shows_newest and newest is not None and writer.adopt_uncertain(newest[1], newest[2]):
                # OPDRACHT-tweede-regelaar-na-wifi-herstel §6: the set carried out ZEPHYR's last
                # command, whatever its age: it is the command now, not a second controller.
                self._checked_report[key] = report.timestamp
                continue
            uncertain_at = writer.uncertain_at()
            if mismatch and not catching_up and uncertain_at is not None and now - uncertain_at < self.UNCERTAIN_HOLD:
                # Issue #585: right after a command without an answer ZEPHYR sends it once more; the
                # set may be between the two. A mismatch counts only after that.
                continue
            if (
                mismatch
                and not catching_up
                and restart is not None
                and now - restart < self.RESTART_GRACE
                and self._restart_rewritten.get(key) != restart
            ):
                # §2.4: a set just back from offline or a restart repeats its old limit. Write ZEPHYR's
                # own once; only a difference that comes back after that counts.
                self._restart_rewritten[key] = restart
                self._checked_report[key] = report.timestamp
                writer.send(dict(sent))
                self._restart_rewrites.setdefault(key, deque(maxlen=200)).append(now)
                _, why, details = self._set_restart[key]
                self._log_event(
                    "restart_rewrite",
                    set=self.runtime.coordinators[key].number,
                    reported=[report.input_limit, report.output_limit],
                    sent=[sent["inputLimit"], sent["outputLimit"]],
                    after_s=round(now - restart, 1),
                    why=why,
                    **details,
                )
                continue
            # Scan #4: acMode as a second signal. In the tester's diagnostics (1–3-12) the set changed
            # acMode only within a minute of ZEPHYR's own command, never by itself. Only while the
            # set runs, and not while ZEPHYR's own acMode may still be on its way.
            ac_mismatch = (
                not mismatch
                and writer.last_ac_mode is not None
                and report.ac_mode is not None
                and report.ac_mode != writer.last_ac_mode
                and abs(report.ac_exchange) >= FAILED_START_W
                and (writer.ac_mode_at is None or now - writer.ac_mode_at >= self.NOT_APPLIED_AFTER)
                and not settling
            )
            before = writer.limits_before
            still_old = (
                before is not None
                and abs(report.input_limit - before[0]) <= LIMIT_TOLERANCE_W
                and abs(report.output_limit - before[1]) <= LIMIT_TOLERANCE_W
            )
            earlier = catching_up
            if settling and not (mismatch and not still_old and not earlier):
                # Right after an own write the set may still be applying it. Only a value ZEPHYR
                # did not send (not the new one, not the one before, none of its recent ones) is
                # checked at once: in a fight ZEPHYR rewrites the set every few seconds and the
                # check would otherwise wait forever (3-12, set 2 test).
                continue
            if mismatch and still_old and now - limits_at < self.NOT_APPLIED_AFTER:
                continue  # the set has not applied the command yet (starting): check the next report
            if mismatch and still_old and abs(report.ac_exchange) < FAILED_START_W and self.engine.distributor.blocked(key, now):
                # M7c §8: a failed start (a cold battery in the garage that does not start): the
                # distributor blocked the set and moved on. Not a second controller.
                self._checked_report[key] = report.timestamp
                continue
            if mismatch and still_old and not earlier and abs(report.ac_exchange) < FAILED_START_W:
                # OPDRACHT-niet-uitgevoerd-commando §1: the set still shows exactly what it showed
                # before ZEPHYR's command and does nothing: it did not carry it out. Another controller
                # would show other values (or run the set), so this is no second controller: send it
                # once more, then leave the set out. A set that runs at the old values still counts.
                self._checked_report[key] = report.timestamp
                self._not_carried_out(key, report, sent, writer, now)
                continue
            if not mismatch:
                self._carried_out(key)
            if earlier:
                # 28-11: ZEPHYR sent A and soon B; the set still shows A. That is ZEPHYR's own
                # command, a set catching up, not a second controller: check the next report.
                continue
            self._checked_report[key] = report.timestamp
            reverted = writer.last_props.get("smartMode") == 1 and report.smart_mode == 0
            if reverted and not self._reverted.get(key):
                writer.stats.add(writer.stats.smartmode_reverted, now)
            self._reverted[key] = reverted
            self._smartmode_issue(key, now)
            if ac_mismatch:
                self._foreign.append(now)
                context = {**self._foreign_context(key, report, sent, now), "ac_mode_sent": writer.last_ac_mode}
                self._log_event("foreign_report", **context)
                LOGGER.warning(
                    "Set %s reports acMode %s; ZEPHYR's last was %s",
                    self.runtime.coordinators[key].number,
                    report.ac_mode,
                    writer.last_ac_mode,
                )
            if mismatch:
                self._foreign.append(now)
                self._foreign_seen.append(
                    {
                        "set": self.runtime.coordinators[key].number,
                        "reported": [report.input_limit, report.output_limit],
                        "sent": [sent["inputLimit"], sent["outputLimit"]],
                        "after_s": round(now - limits_at, 1),
                        # Issue #585: was there a command without an answer shortly before?
                        "uncertain_near": uncertain_at is not None and now - uncertain_at <= self.EARLIER_COMMAND_FOR,
                    }
                )
                del self._foreign_seen[:-4]
                self._log_event("foreign_report", **self._foreign_context(key, report, sent, now))
                LOGGER.warning(
                    "Set %s reports limits ZEPHYR did not write (in %s / out %s, sent %s / %s)",
                    self.runtime.coordinators[key].number,
                    report.input_limit,
                    report.output_limit,
                    sent["inputLimit"],
                    sent["outputLimit"],
                )
        recent = [t for t in self._foreign if now - t <= self.FOREIGN_WINDOW]
        if len(recent) >= 2:
            self._foreign.clear()
            self.hass.async_create_task(self._stop_for_second_controller())

    FOREIGN_BEFORE_LIVE = 300.0
    """Live waits until no other system changed a set's limits for this long (scan #5)."""
    OWN_WRITE_SETTLES = 60.0
    """A change of limits this soon after ZEPHYR wrote to the set (leaving live, a test) is ZEPHYR's own."""

    def _watch_limits_in_shadow(self, now: float) -> None:
        """In shadow mode ZEPHYR writes nothing: limits that change belong to another system.

        The case of a tester with several sets: Gielz or a proxy still drives the sets when live is switched on. Live
        would only stop after two clashes; now the panel says beforehand why it waits."""
        for key, coordinator in self.runtime.coordinators.items():
            data = coordinator.data
            report = data.report if data is not None and data.online else None
            if report is None:
                continue
            seen = (report.timestamp, report.input_limit, report.output_limit)
            before = self._shadow_limits.get(key)
            self._shadow_limits[key] = seen
            if before is None or before[0] == seen[0]:
                continue
            if abs(seen[1] - before[1]) <= LIMIT_TOLERANCE_W and abs(seen[2] - before[2]) <= LIMIT_TOLERANCE_W:
                continue
            if report.calibrating or report.bypass or report.fault:
                continue  # the set changes its own limits
            writer = self.writers.get(key)
            if writer is not None and writer.last_at is not None and now - writer.last_at < self.OWN_WRITE_SETTLES:
                continue
            if seen[1] == 0 and seen[2] == 0 and now - self._loaded_at <= self.READER_POWER_OFF_FOR and self._reader_of(key):
                continue  # issue #457: the power-off of the Zendure integration that only reads, at the start
            if now - self.foreign_in_shadow.get(key, -1e9) > self.FOREIGN_BEFORE_LIVE:
                self._log_event(
                    "foreign_in_shadow",
                    set=coordinator.number,
                    reported=[seen[1], seen[2]],
                    before=[before[1], before[2]],
                )
            self.foreign_in_shadow[key] = now
            d_in, d_out = seen[1] - before[1], seen[2] - before[2]
            output = abs(d_out) >= abs(d_in)
            self.foreign_changes.append(
                ForeignChange(
                    at=now,
                    set=coordinator.display_name,
                    limit="output" if output else "input",
                    from_w=int(before[2] if output else before[1]),
                    to_w=int(seen[2] if output else seen[1]),
                )
            )

    def _not_carried_out(self, key: str, report: Any, sent: Mapping[str, int], writer: Any, now: float) -> None:
        """First time: the command once more (the same props, the acMode with it). Still nothing
        after another ``NOT_APPLIED_AFTER``: the distributor leaves the set out like a failed start
        (with more sets) and a repair says so; ZEPHYR stays live."""
        number = self.runtime.coordinators[key].number
        command = (sent.get("inputLimit"), sent.get("outputLimit"), writer.last_ac_mode)
        state = self._not_applied.get(key)
        if state is None or state["command"] != command:
            state = self._not_applied[key] = {"command": command, "tries": 0, "since": now}
        state["tries"] += 1
        context = {
            "set": number,
            "reported": [report.input_limit, report.output_limit],
            "sent": [command[0], command[1]],
            "ac_mode_sent": command[2],
            "ac_mode_reported": report.ac_mode,
            "smart_mode_reported": report.smart_mode,
            "try": state["tries"],
        }
        if state["tries"] == 1:
            self._log_event("not_applied", stage="resend", **context)
            LOGGER.info("Set %s did not carry out ZEPHYR's command; sending it once more", number)
            writer.send(dict(writer.last_props or sent))
            return
        stage = "left_out" if len(self.runtime.coordinators) > 1 else "no_response"
        if len(self.runtime.coordinators) > 1:
            self.engine.distributor.not_responding(key, now)
        self._log_event("not_applied", stage=stage, **context)
        if state["tries"] == 2:
            LOGGER.warning("Set %s does not carry out ZEPHYR's command (also after sending it again)", number)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"set_not_applying_{key}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="set_not_applying",
                translation_placeholders={"number": str(number)},
            )

    def _carried_out(self, key: str) -> None:
        """The set shows ZEPHYR's command: the repair goes."""
        if self._not_applied.pop(key, None) is not None:
            ir.async_delete_issue(self.hass, DOMAIN, f"set_not_applying_{key}")

    SMARTMODE_ISSUE_AT = 4
    """Fall-backs to smartMode 0 within an hour from which the user gets a repair (scan #4)."""

    def _smartmode_issue(self, key: str, now: float) -> None:
        """Repair while a set falls back from ZEPHYR's RAM control more than 3 times an hour."""
        stats = self.writers[key].stats
        count = sum(1 for t in stats.smartmode_reverted if now - t <= HOUR)
        issue_id = f"smartmode_reverted_{key}"
        if count >= self.SMARTMODE_ISSUE_AT:
            number = self.runtime.coordinators[key].number
            if self._smartmode_issues.get(issue_id) == count:
                return
            if issue_id not in self._smartmode_issues:
                LOGGER.warning("Set %s fell back to smartMode 0 %s times in the last hour", number, count)
                self._log_event("smartmode_reverted", set=number, count=count)
            self._smartmode_issues[issue_id] = count
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="smartmode_reverted",
                translation_placeholders={"number": str(number), "count": str(count)},
            )
        elif count == 0 and issue_id in self._smartmode_issues:
            del self._smartmode_issues[issue_id]
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    def _foreign_context(self, key: str, report: Any, sent: Mapping[str, int], now: float) -> dict[str, Any]:
        """All a later look needs to tell a real second controller from a false alarm."""
        writer = self.writers[key]
        age = None
        if report.timestamp:
            age = round(dt_util.utcnow().timestamp() - report.timestamp, 1)
        return {
            "set": self.runtime.coordinators[key].number,
            "reported": [report.input_limit, report.output_limit],
            "sent": [sent.get("inputLimit"), sent.get("outputLimit")],
            "after_s": round(now - (writer.limits_at or writer.last_at or now), 1),
            "last_write": sorted(writer.last_props) if writer.last_props else None,
            "before": list(writer.limits_before) if writer.limits_before else None,
            "recent": [[round(now - at, 1), lim_in, lim_out] for at, lim_in, lim_out in writer.recent],
            "uncertain": [[round(now - at, 1), lim_in, lim_out] for at, lim_in, lim_out in writer.uncertain],
            "report_age_s": age,
            "smart_mode": [sent.get("smartMode"), report.smart_mode],
            "ac_mode": None if report.ac_mode is None else int(report.ac_mode),
            "ac_status": report.ac_status,
            "pack_state": None if report.pack_state is None else int(report.pack_state),
            "soc": report.soc,
            "power": round(report.ac_exchange),
            "foreign_in_window": len([t for t in self._foreign if now - t <= self.FOREIGN_WINDOW]),
        }

    async def async_stop_for_elsewhere(self, integration: str) -> None:
        """Issue #457: the Zendure integration left *Operation: off* while ZEPHYR is live: back to
        shadow mode at once (the repair of ``set_elsewhere`` says why), the user decides when again."""
        if self.shadow:
            return
        self.wanted_live = False
        await self.async_set_live(False, reason="elsewhere")
        self._log_event("elsewhere_controls", integration=integration)
        LOGGER.error("%s started to control a set: ZEPHYR is back in shadow mode", integration)

    async def _stop_for_second_controller(self) -> None:
        """Another system writes to the set: stop writing, back to shadow, tell the user (L4)."""
        if self.shadow:
            return
        self.shadow = True
        self.wanted_live = False  # the user decides when to take over again (L4)
        self.live_since = None
        self.engine.set_live(False, time.monotonic(), self._views())
        self.note_live("shadow", "second_controller", reports=list(self._foreign_seen))
        self._foreign_seen.clear()
        # Once 0 W, as when switching off by hand: the set must not stay at ZEPHYR's last power.
        await self._all_to_zero()
        self._log_event("second_controller")
        elsewhere = self.runtime.elsewhere
        lapsed = elsewhere.revoke_acks() if elsewhere is not None else []
        if lapsed:
            # OPDRACHT-andere-integratie-alleen-lezen §3.2: a confirmed reader may have written.
            self._log_event("elsewhere_ack_revoked", integrations=lapsed)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            "second_controller",
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="second_controller_ack" if lapsed else "second_controller",
            translation_placeholders={"integrations": ", ".join(elsewhere_title(self.hass, d) for d in lapsed)} if lapsed else None,
        )
        LOGGER.error("Another system controls the set: ZEPHYR stopped writing and is back in shadow mode")
        self.async_step()

    def _apply_poll_interval(self) -> None:
        active = self.engine.mode is not Mode.STANDBY
        interval = timedelta(seconds=SCAN_INTERVAL_ACTIVE if active else SCAN_INTERVAL_IDLE)
        for coordinator in self.runtime.coordinators.values():
            coordinator.update_interval = interval
