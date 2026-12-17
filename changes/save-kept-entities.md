### Saving is no longer blocked by a sensor that has since disappeared

- Inverters (Curtailing): when the entity of one inverter no longer exists in Home Assistant, the list could not be saved any more, not even to remove or mend that inverter. Now only an entity chosen just now has to exist.
- Settings with a list of sensors (solar inverters, solar energy, meters for the cost log): one sensor that has disappeared no longer blocks adding another one; it is kept as it was.
