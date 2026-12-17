### Saving a consumer is no longer blocked by another one whose sensor is gone

- When the sensor of one large consumer no longer exists in Home Assistant (renamed or removed), saving any other consumer failed with "Not found: 7.entities.energy". Now only the consumer you save is checked; the others are kept as they were.
- A sensor that was already stored and has since disappeared no longer blocks saving the whole list in the settings either; a sensor that does not exist and is chosen just now still gives an error on its own field.
- The list of consumers says per large consumer which of its sensors are missing (`missing_entities`), for a warning on its card.
