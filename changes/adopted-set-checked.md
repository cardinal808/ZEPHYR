### A set taken over without a command is checked too

- When ZEPHYR went live with a set that stood still, it wrote nothing and then did not check that set at all. A set that restarted afterwards and charged at its own old limit was left alone until the next restart of Home Assistant. The state taken over now counts as ZEPHYR's last command, so such a set gets ZEPHYR's own command back within a minute.
