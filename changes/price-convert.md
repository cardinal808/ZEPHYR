### A market price sensor with VAT or in cents is a valid price source

- ZEPHYR needs the bare market price. A Nord Pool sensor with VAT, or one in cents, used to give a repair and could not be chosen in the panel.
- ZEPHYR now recognises such a sensor and turns it bare itself: it takes the VAT off (the VAT of the tariff table, 21 % in the Netherlands) or turns cents into euros. This is kept over a restart and stops when the sensor turns out bare or marked all-in.
- A sensor with a markup still gives the repair: its amount is not known reliably.
- The source list marks such a sensor with `converts` (`vat` or `cents`) and recommends it when there is no bare source.
