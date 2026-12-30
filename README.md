# Heating Planner — 0.4.1 (bèta)

Prototype van een Home Assistant-app voor lokale verwarmingstijdschema's, met drie weekprogramma's per zone (Thuis, Afwezig, Vakantie), tijdelijke temperatuur en optionele koppeling aan huisstatushelpers.

## Installeren via de Home Assistant App Store

> **Experimentele bètaversie:** de planningslogica en de HTTP-API zijn getest met een demo-thermostaat. De app is nog niet gevalideerd op een echte Home Assistant OS-installatie. Begin met één zone.

[![Repository toevoegen aan Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FRentobijl91%2FHeating-planner-HA)

1. Open **Instellingen → Apps → App Store** op Home Assistant OS.
2. Open het menu met drie puntjes en kies **Repositories**.
3. Voeg `https://github.com/Rentobijl91/Heating-planner-HA` toe.
4. Zoek **Heating Planner**, installeer en start de app.
5. Kies **Weergeven in zijbalk** en begin met de badkamer of een andere enkele testzone. Schema's staan standaard uit.

## Lokaal installeren op Home Assistant OS

1. Maak bij voorkeur een Home Assistant-back-up.
2. Pak het ZIP-bestand uit. Kopieer de map `heating_planner` (met daarin `config.yaml`, `Dockerfile`, `planner.py` en `web/`) naar `/addons/heating_planner` op Home Assistant OS via een geschikte bestandsdeling zoals Samba.
3. Open **Instellingen → Apps → App Store**. Vernieuw de lijst (menu met drie puntjes; controleer op updates). De app staat onder de lokale apps. Als nodig schakel Geavanceerde modus in voor je HA-profiel.
4. Installeer en start Heating Planner. Open de webinterface; kies **Weergeven in zijbalk** voor snelle toegang.
5. Begin met één zone en volg de instructies in DOCS.md van de app. De planner begint zonder actieve zones.

De eerste build downloadt een Python-containerimage en tzdata. Er is geen internetdienst voor de planning nodig.

## Lokaal demo/testen op een computer

Python 3.10+ met tijdzonegegevens:
```sh
cd heating_planner
python planner.py --demo
```
Open http://127.0.0.1:8099. Demo-entiteiten zijn fictief; er wordt geen Home Assistant benaderd. Demo-opslag blijft lokaal in demo-schedules.json.
```sh
python -m unittest -v test_planner.py
node test_names.js
node test_week.js
node test_order.js
node test_deadlines.js
```

Deze versie is nog niet gevalideerd in een echte HA OS-container of met jouw Tado-installatie. Activeer niet tegelijk een ander programma dat dezelfde thermostaatsetpoints bestuurt.
