### Large consumers on one device are recognised and counted once

- `register_load` (ZEPHYR Control) also recognises the user's own consumer by the same power meter or the same Home Assistant device, not only by the same counter. Then Control gets the user's consumer and nothing is added; the log says so once.
- Two large consumers that measure the same device (the same climate entity, a shared meter, or one HA device) are a pair. Indoor units of one multi-split are not. The user's own one is counted; the other is left out of the battery control, the plan and the learned house use.
- `zephyr/consumers` marks such a pair with `duplicate` on both, `counted: false` on the one left out, and `control_gone` on a consumer of ZEPHYR Control while Control is not loaded. `zephyr/consumers/remove` with `force` removes such a consumer.
