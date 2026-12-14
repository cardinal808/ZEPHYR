### *Stroom* no longer counts a set's own solar twice

- The battery on *Stroom* (house picture, flow, *Nu* card) was the AC exchange of the sets, which also carries the solar of a set's own DC panels; with that solar shown separately, the house got it twice (e.g. 610 W instead of 469 W). The battery is now the packs' power on the AC side. The exchange stays available as `exchange_w`; each set also gets `pack_w`.
- Control, the cost log and `sensor.zephyr_power` are unchanged.
