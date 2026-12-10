### register_load says how ZEPHYR has the consumer

- The answer of `zephyr.register_load` now has `not_from_battery` and `has_power` (whether the consumer has a power meter). This also holds for a consumer the user already had (`known`), so ZEPHYR Control can check it before it reports a charge plan.
