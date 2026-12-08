### Schakelingen geteld op vermogen
- *Schakelingen vandaag* (`sensor.zephyr_set_<n>_switch_count`) telt nu hoe vaak de set vandaag is gaan laden of leveren, op het gemeten AC-vermogen: boven +20 W laden, onder −20 W leveren, daartussen rust. Een nieuwe stand telt pas na 10 s, terug naar rust telt niet, en middernacht of een herstart telt niet mee. Zo is het getal te vergelijken met andere oplossingen.
- Nieuwe entiteit *Statuswissels vandaag* (`…_status_switch_count`): de wissels die de set zelf meldt (acStatus, of packState zonder acStatus), om te blijven volgen. Wissels bij een volle accu in rust staan apart (`full_idle`).
- De drempel is instelbaar (*Drempel voor schakelingen*, 5–200 W). Handig met zonnepanelen op de set, waar een beetje zon naar huis anders als leveren telt.
- In de diagnose gaan de relaistelling per dag, de verdeling naar oorzaak en de waarschuwing bij een verschil nu uit van de telling op vermogen. Dagen van voor de update hebben die telling niet.
