### Smallest power per model and settable

- The smallest power now comes from the model: the 2400 AC+ delivers from 50 W and charges from 100 W (measured). Unknown models keep 100 W.
- New settings *Smallest delivering power* and *Smallest charging power* (empty = the model's standard), live, also as number entities (0 = automatic). Values below what the model reaches stably are refused.
- New *Restart margin* (default 50 W): after a stop a set starts again only when the demand is this much above the smallest power, against switching on and off.
- With several sets a set may now run at a share down to that smallest power (was a fixed 100 W).
- Diagnostics show the values in use and where they come from.
