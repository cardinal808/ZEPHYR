### Large consumers on the sets' breaker get priority

- A large consumer with a power or current meter (a charge point, say) can be marked as being on the same breaker as the sets: on one phase, or on all three. This only works with *Group of the sets* filled in.
- Live, the sets then charge per phase only with what the breaker leaves: the group fuse × 230 V × margin, less what the consumer measures on that phase. A three-phase consumer counts a third of its power on each phase. Delivering is not limited. Example: 3 × 20 A at 90 % with the car at 11 kW leaves the sets 460 W per phase; at 6 kW, about 2.1 kW.
- The planner does the same in the quarters where a fixed or flexible load of that consumer (`zephyr.plan_flexible`) runs.
- New in the panel's data: `shared_breaker` in *Now*, `shared_w` and `charge_cap_w` per circuit, and `breaker_charge_cap_w` per quarter of the plan. The diagnostics show the consumers by id.
