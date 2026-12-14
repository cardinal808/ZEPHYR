### The planner's efficiency is corrected by what the battery's SOC really does

- The planner counted with the efficiency between the AC side and the packs as the set reports it; losses in the cells fall outside that. Seen on three sets: the round trip was about 84 % while the planner counted with about 90 %, so it planned a charge-and-deliver round a little too readily at small price differences.
- ZEPHYR now compares, on days that go (nearly) one way, the SOC change with what the learned efficiency says, with the battery's own use at rest taken off (the planner has that apart), and corrects the efficiency for charging and delivering separately: the median of at least three such days, at most 15 %. Until there are three days nothing changes.
- Energy the efficiency does not see (at rest, with solar, both ways at once) is now kept apart per set and shown in the diagnostics; the set's own use at rest no longer hides there.
