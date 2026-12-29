### Consumers: extra power meters in the editor and in Stroom
- A large consumer gets extra power meters under its power meter: a picker per meter with a button to remove it, and a button for one more. Appliances do not get them.
- An extra meter that already belongs to another consumer, is not in W or kW, or does not exist gets its own message at the list.
- In Stroom a consumer with extra power meters shows each meter under its row: its own meter (the total minus the extras) and each extra by name, or "away" when one is gone.
- A missing extra power meter counts as a missing power meter in the consumer list.
- The Stroom row of a large consumer carries its power meter (`power_entity`), for the name at its own line.
