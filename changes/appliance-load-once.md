### An appliance that is also a large consumer counts once

- The same device under *Appliances* and *Large consumers* (the same meter entity, or an entity of the same HA device) is now counted once. *Power* shows one row: the appliance, with the consumer's battery choice. *Other house use* stays right.
- Is the large consumer *not from the battery*? Then its plug's use is no longer also taken out of the house profile, so the house profile is no longer too low. Its runs are left out of the learned excluded load. A planned run counts as load the battery does not feed, and it is no longer counted twice in the plan.
- *Settings → Large consumers* shows a notice at such a consumer: choose one of the two.
- README: what each list is for.
