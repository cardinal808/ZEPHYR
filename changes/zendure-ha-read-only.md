### Live naast de Zendure-integratie die alleen meeleest
- Zit een set ook in de officiële Zendure-integratie (`zendure_ha`) en staat daar *Operation* op *Uit*, dan kan ZEPHYR live sturen: die integratie leest dan alleen mee en de sensoren blijven werken. Live geeft een melding dat je via die integratie geen instellingen van de set moet aanpassen.
- Gaat *Operation* van *Uit* af terwijl ZEPHYR live is, dan gaat ZEPHYR meteen terug naar de schaduwmodus, met een melding.
- De eenmalige 0/0 van die integratie bij de start van HA telt niet als tweede controller: ZEPHYR schrijft zijn opdracht één keer opnieuw.
- Zonder *Operation*-select, of met een andere integratie, blokkeert live zoals voorheen. Uitleg in de README.
