### Consumers: meter picker by name, and the screen stays after saving

- The meter fields in *Consumers* (*Verbruikers*) use a search list with the friendly names: search by name or entity id. Only fitting sensors are listed (energy: counting energy sensors; power; climate; switch), also a sensor without a device class but with the right unit. *Show all sensors* lists every sensor; *No meter* clears the field.
- After *Save* ZEPHYR reloads. The screen now stays with *ZEPHYR is reloading…* and loads the list again when ZEPHYR is back, instead of falling back to the old lists. Only a backend without the consumers list shows the old screen.
