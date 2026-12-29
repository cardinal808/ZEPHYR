<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/cardinal808/zephyr/main/docs/logo-dark.png">
    <img src="https://raw.githubusercontent.com/cardinal808/zephyr/main/docs/logo.png" alt="ZEPHYR" width="280">
  </picture>&emsp;
  <a href="https://ko-fi.com/cardinal808"><img src="https://raw.githubusercontent.com/cardinal808/zephyr/main/docs/kofi-qr.png" alt="ZEPHYR steunen via Ko-fi" width="120"></a>
</p>

# ZEPHYR

*Zendure Energy Planning, Home Yield & Regulation*  
**Forecasting Tomorrow. Planning Today.**

[English](README.md) &nbsp; [![ZEPHYR steunen via Ko-fi](https://img.shields.io/badge/Ko--fi-ZEPHYR%20steunen-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/cardinal808)

**ZEPHYR** is een Home Assistant-integratie (HACS) voor thuisaccu's van Zendure. ZEPHYR praat rechtstreeks met je Zendure-set in je eigen netwerk (de lokale zenSDK-API, geen cloud), houdt je netmeter op nul (een P1-meter, CT-klemmen of een andere kWh-meter met vermogen) en plant per kwartier wanneer de accu laadt, vasthoudt of levert, op basis van dynamische stroomprijzen, de zonverwachting en wat je huis gewoonlijk verbruikt.

![Het scherm Plan: prijzen en het accuplan voor vandaag en morgen](docs/plan-nl.webp)

*Het scherm Plan (voorbeelddata): wat de accu nu doet, de prijzen van vandaag en morgen, het verwachte laadpercentage en in gewone taal waarom dit het plan is. Hier levert ZEPHYR aan het huis tijdens de dure avond, laadt het uit het net in de goedkoopste kwartieren van de nacht en dekt het de ochtend- en avondpiek van de volgende dag.*

> **Status: in ontwikkeling.** ZEPHYR werkt en wordt getest op echte installaties, maar is nog niet af. Er verandert nog van alles. Zie de [CHANGELOG](CHANGELOG.md) voor de wijzigingen.

## Wat het doet

**Stuurt de accu**
- **Nul op de meter:** volgt je netmeter, laadt de accu met zonne-overschot en levert wat het huis verbruikt, zodat er zo min mogelijk naar of van het net gaat.
- **Dynamische Forecasting:** dezelfde regeling, gestuurd door een plan. ZEPHYR bepaalt per kwartier of de accu laadt (met zon of uit het net), de lading vasthoudt voor later, of levert.
- Daarnaast **Standby**, **Snel opladen** en **Snel ontladen**.
- **Schaduwmodus:** ZEPHYR kan eerst naast je huidige systeem meedraaien en alleen uitrekenen wat het zou doen, zonder de accu aan te sturen. Live sturen is één schakelaar.
- **Veiligheid voorop:** bij twijfel (geen meterdata, set offline, een ander systeem stuurt de set) gaat ZEPHYR naar 0 W. Stopt Home Assistant, dan gaat de accu eerst naar 0 W.

**Plant vooruit**
- Gebruikt de day-ahead-prijzen (Nord Pool) van vandaag en, zodra bekend, morgen; optioneel een prijsverwachting voor de dagen daarna.
- Gebruikt je zonverwachting (Solcast of de verwachting uit het Energie-dashboard).
- Leert je huishoudelijk verbruik per kwartier, voor werkdagen, weekenden en feestdagen.
- Laadt alleen uit het net als dat goedkoper is dan wachten, inclusief rondgangsverlies en slijtage van de accu.
- Houdt rekening met verbruik dat je niet uit de accu wilt halen (zoals verwarmen met de airco), apparaten die je inplant (wasmachine, droger, vaatwasser), een vakantiemodus en negatieve terugleverprijzen (dan kan het je omvormer begrenzen).
- Kan een ingepland apparaat op de geadviseerde tijd starten: ZEPHYR zet *Nu starten* aan (`binary_sensor.zephyr_<apparaat>_start_now`) en de [blueprint start apparaat](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fcardinal808%2FZEPHYR%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fzephyr%2Fstart_appliance.yaml) start het via Home Connect, Miele of een slimme stekker.
- *Apparaten* of *Grote verbruikers*: zet een apparaat in één van de twee. *Apparaten* is om het te plannen (uitgesteld starten, kosten per programma). *Grote verbruikers* is voor een apparaat dat niet uit de accu mag draaien, of waarvan het verbruik uit de buitentemperatuur wordt voorspeld. Staat hetzelfde apparaat in beide, dan telt ZEPHYR het één keer en toont het een melding. Een grote verbruiker kan meer tellers en vermogenssensoren hebben (een warmtepomp met een bijverwarmer): ZEPHYR telt ze op, ook voor wat niet uit de accu mag.

**Laat zien en legt uit**
- Een eigen paneel in de zijbalk van Home Assistant: **Plan**, **Stroom** (live stroomflows door je huis), **Accu** (laadpercentage, cellen, wat de accu per dag deed), **Besparing**, **Instellingen** en **Diagnose**. Nederlands en Engels, licht en donker.
- Houdt per kwartier een kostenlogboek bij: wat je betaalde, en wat je zonder accu of zonder zon had betaald.
- Houdt eigen energietellers bij voor de accu, met gaten gevonden en opgevuld.

## Installatie
1. In HACS: *Aangepaste repositories* → `https://github.com/cardinal808/ZEPHYR` toevoegen als type *Integratie*, daarna **ZEPHYR** installeren.
2. Herstart Home Assistant.
3. Meestal wordt je set automatisch gevonden (*Instellingen → Apparaten en diensten*). Anders voeg je **ZEPHYR** toe en vul je het IP-adres van de set in.
4. Open het paneel **ZEPHYR** in de zijbalk → *Instellingen* en kies je netmeter (P1, DSMR 5 of 4, of CT-klemmen), prijsbron en zonverwachting (er worden voorstellen getoond). ZEPHYR start in de schaduwmodus.

Vereisten: HEMS uit in de Zendure-app; Home Assistant 2026.1 of nieuwer.

**Versies en bèta's:** een release heeft het nummer *jaar.maand.nummer* (`2026.12.1`, `2026.12.2`, …, in een nieuwe maand weer vanaf 1). Nieuwe wijzigingen komen eerst elke nacht uit als **bèta** van de volgende release: `2026.12.2b1`, `2026.12.2b2`, …; een release neemt daarna de geteste bèta's samen, met al hun notities. Wil je de bèta's, open ZEPHYR in HACS → ⋮ → *Opnieuw downloaden* en zet *Bètaversies tonen* aan. Zonder dat krijg je alleen de releases.

Overstappen van de pakketten van Gielz of de Forecasting-fork: [oude entiteiten en hun vervanger](docs/migratie-nl.md).

Gebruik je ook de officiële Zendure-integratie (`zendure_ha`), bijvoorbeeld voor de energie-sensoren? Zet daar *Operation* op **Uit**: dan leest die alleen mee, blijven de sensoren werken en kan ZEPHYR live sturen. Pas dan geen instellingen van de set aan via die integratie; dat schrijft naar de set. Elke andere integratie met dezelfde set blokkeert live.

## Verwijderen
1. Zet *Live sturen* uit in het paneel en controleer dat de sets naar 0 W gaan.
2. *Instellingen → Apparaten en diensten → ZEPHYR* → ⋮ → *Verwijderen*. Stuurde ZEPHYR nog live, dan stuurt hij de sets één keer naar 0 W; een set die niet bereikbaar is krijgt dat niet, dus stap 1 blijft de veilige weg.
3. Verwijder ZEPHYR daarna in HACS en herstart Home Assistant.
4. Wil je de set weer door de Zendure-app laten sturen? Zet HEMS daar dan weer aan (de installatie vroeg om het uit te zetten).

De opgeslagen gegevens van ZEPHYR (kostenhistorie, geleerd verbruik, plan) blijven staan in `.storage/zephyr.<entry-id>.*`. Een nieuwe installatie gebruikt ze niet, want de naam bevat het id van de oude; verwijder die bestanden zelf als je wilt dat er niets achterblijft. Apparaten die andere integraties met `zephyr.add_appliance` toevoegden, gaan mee met de installatie.

## Ondersteunde sets en accu's
ZEPHYR herkent een set aan het veld `product` in de lokale zenSDK-melding en een accu aan het begin van het serienummer.

| Set | Status |
|---|---|
| SolarFlow 2400 Pro | **Getest**, live |
| SolarFlow 2400 AC+ | **Getest**, live (ook op firmware 2.1.0) |
| SolarFlow 2400 AC | **Getest**, live (één gebruiker, vier AB3000X) |
| SolarFlow 800 Plus | **Getest** |
| SolarFlow 1600 AC+ | **Getest** |
| SolarFlow 3000 Mix AC+, 4000 Mix AC+ | **Ondersteund**: in de tabellen en in gebruik gezien in de schaduwmodus (3 kW en 4 kW beide kanten op, 8 kWh ingebouwd), nog niet live getest |
| SolarFlow 800, 800 Pro, 4000 AC+, 4000 Mix Pro | In de tabellen, nog niet getest |
| SolarFlow 800 AC+, 800 Pro 2 | Lokale API verwacht, nog niet in de tabellen: uitlezen werkt, de capaciteit vul je zelf in |
| Hyper 2000 | **Ondersteund via de [Hyper2000-zenSDK-bridge](https://github.com/twoenter/Hyper2000-zenSDK-bridge)** (community, Node-RED): de bridge laat hem een zenSDK-melding geven zoals een SolarFlow 2400 AC. In gebruik gezien, niet door ZEPHYR zelf getest. Stel het maximale laad- en leververmogen van de set zelf in, want ZEPHYR rekent anders met de 2400 W van een 2400 AC. |
| SolarFlow Hub 1200/2000, Ace 1500, AIO 2400, SuperBase | **Niet ondersteund** (geen lokale zenSDK-API) |

| Accu | Status |
|---|---|
| AB2000L, AB3000L, AB3000X, ingebouwde accu's van de 2400 Pro, 2400 AC+ en 800 Plus | **Getest** |
| AB1000, AB1000S, AB2000, AB2000S, AB2000X; ingebouwde accu's van de 800 Pro, 1600 AC+, 4000 AC+ en de Mix-serie (8 kWh); de accu van de AIO 2400 als pack aan een SolarFlow | In de tabellen, nog niet getest |
| AB3000S, Satellite Battery B6400 | Nog niet in de tabellen |

- **Meer dan één set:** tot zes sets in één installatie, in schaduwmodus en live. ZEPHYR verdeelt het vermogen over de sets (eerst een voorkeursset, als je die kiest), binnen de groepszekering per fase.
- **Jouw model of accu staat er niet bij, of is nog niet getest?** Een diagnose-download (Home Assistant → ZEPHYR → ⋮ → *Diagnostische gegevens downloaden*) is genoeg om hem toe te voegen; serienummers staan er niet in.
- Accu niet herkend? Home Assistant toont een reparatiemelding. Vul de capaciteit in via ZEPHYR → de set → *Opnieuw configureren*, en open graag een issue met de regel uit de melding.

## Steunen
ZEPHYR is gratis en open source, en wordt in de vrije tijd gemaakt. Heb je er wat aan, dan kun je de ontwikkeling steunen met een kleine donatie via Ko-fi. Het is niet verplicht: ZEPHYR blijft gratis.

[![ZEPHYR steunen via Ko-fi](https://img.shields.io/badge/Ko--fi-ZEPHYR%20steunen-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/cardinal808)

## Herkomst
ZEPHYR is een nieuwe implementatie. Het bevat geen code of tekst uit andere Zendure-integraties of -pakketten. Waar andere projecten zijn geraadpleegd, is alleen hun gedrag vergeleken, nadat onze eigen specificatie was geschreven.

## Licentie
MIT, zie [LICENSE](LICENSE).
