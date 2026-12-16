### Confirm that another integration only reads

- When ZEPHYR's sets are also in another integration, you can confirm per integration that it only reads (panel, or the repair in Home Assistant). The confirmation holds for all sets in that integration, also later ones. A confirmed integration no longer blocks live.
- Withdrawing the confirmation while live sends ZEPHYR back to shadow mode at once.
- The safety net stays: when a second controller writes after all, ZEPHYR goes back to shadow mode, all confirmations lapse and the repair says so.
- The one-time notification at going live names the confirmed integration.
- New websocket `zephyr/elsewhere` (per integration: name, sets, reads only, confirmed); `zephyr/elsewhere/ack` takes the integration.
