### Confirm that another integration only reads a set

- A set that is also in another integration can be confirmed as "only reads" per integration (websocket `zephyr/elsewhere/ack`). A confirmed integration counts as a reader: live is no longer blocked by it.
- The safety net stays: when a second controller writes after all, ZEPHYR goes back to shadow mode and all confirmations lapse.
- The one-time notification at going live names the confirmed integration.
- The sets view gives per set the other integrations, whether each only reads and whether that was confirmed.
