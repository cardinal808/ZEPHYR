### A command the set carried out without an answer is no longer seen as a second controller

- When a set gave no answer to ZEPHYR's last limit command but did carry it out, ZEPHYR now takes that command as confirmed (limits, time and acMode). Before, it kept comparing with the command before, and after half a minute it saw "a second controller" and went back to shadow mode.
- Only the newest own command counts this way; an unanswered command that a confirmed one replaced still counts as before.
