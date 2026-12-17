### Set 1 gets its efficiency and standby again after adding a second set

- With one set ZEPHYR turns that set's own power sensors off (they duplicate the total). After adding a second set they stayed off for the first set, so *RTE (set)* and standby stayed empty for it. With two or more sets ZEPHYR now turns them on again, but only the ones it turned off itself; a sensor you turned off stays off.
- *Efficiency per set* now says per set whether its power sensor is off or has no statistics yet (`power_sensor`, `power_hours`), also in the diagnostics, so the panel can show the reason instead of "–".
