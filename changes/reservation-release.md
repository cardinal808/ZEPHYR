### A reservation frees the battery when the charger is done
- A reservation for a charge point (fixed blocks with a battery rule) now ends early when the charger has a power or current meter: once it drew and then stays below 50 W for 10 minutes, the rest of the block no longer limits the battery and ZEPHYR plans again. If it starts drawing again in the block, the reservation counts again (once per block).
- The release is kept over a restart and when the same blocks are sent again; other blocks clear it. API feature `fixed_block_release`.
