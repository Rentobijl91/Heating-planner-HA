# 0.6.0
- Gebruik een datum- en tijdhelper op je dashboard voor de verwachte terugkomst zolang de vakantie-schakelaar aan staat.
- Plan vertrek en terugkomst in de tijdzone van Home Assistant. Elke actieve zone kan vooraf opwarmen.
- Optionele Home Assistant-timer voor Tijdelijk thuis.
- Optionele dashboardsensoren en een kopieerbare kaart voor je eigen zones.

# 0.5.0
- Slim voorverwarmen per zone voor Thuis. Standaard uit, met een instelbare grens van 15 tot 120 minuten.
- De planner leert lokaal uit de opwarming per kamer. De actuele schatting staat bij Basisinstellingen.

# 0.4.1
- Zoek raamcontacten en batterijsensoren op naam of ID. Sensoren met de kamernaam krijgen voorrang.
- Bij raamdetectie zie je eerst vermoedelijke contacten. Zoek of toon alle beschikbare kandidaten voor afwijkende namen.

# 0.4.0
- Inklapbaar activiteitenlogboek met zonefilter en de laatste 200 lokale gebeurtenissen.
- Optioneel raamcontact per zone. Na 30 seconden open volgt de minimumtemperatuur, twee minuten na sluiten hervat het actuele programma.
- Koppel meerdere batterijsensoren per zone. De tegel toont het laagste percentage of de waarschuwing van de knop.

# 0.3.9
- Tijdelijk verwarmen, weekoverzicht, dagdetails en basisinstellingen zijn afzonderlijk inklapbaar. De browser onthoudt de stand als lokale opslag beschikbaar is.
- Een tik op een dagnaam in het weekoverzicht opent de dagdetails. De basistemperatuur wordt meteen op beide tijdlijnen bijgewerkt.
- De planner weigert een verouderde zonebewerking vanuit de nieuwe interface. Bij mislukte opslag van een configuratiewijziging blijft de vorige configuratie actief.

# 0.3.8
- Tik op een blauw tijdvak in het weekoverzicht om tijden en temperatuur direct te bewerken; tik op grijs om op die plek een nieuw tijdvak te maken.
- Sleep een tijdvak binnen dezelfde dag of pas begin en eind aan met de handgrepen (stappen van 15 minuten, zonder overlap).
- Een grotere dagtijdlijn en compacte tijdvaklijst maken ook korte tijdvakken eenvoudig te bewerken, met een exacte tijdinvoer als alternatief.
- Kopieer een dag met één selectie naar werkdagen, weekend of alle dagen.
- De grijze en blauwe blokken met temperatuurweergave en de bestaande lokale opslag blijven behouden; wijzigingen worden pas na Opslaan toegepast.

# 0.3.7
- Tijdelijk instellen stuurt de gekozen temperatuur direct, ook als Home Assistant die al meldt.
- De planner controleert de terugmelding bij de volgende controle en probeert maximaal drie keer; een mislukte tijdelijke instelling is zichtbaar.
- Een tijdelijke instelling die net na een wisseling van huisstatus is aangevraagd, blijft geldig voor het nieuwe programma.
- Tijdens de bevestiging blijft de gekozen temperatuur in het invoerveld staan; het werkelijke setpoint blijft apart zichtbaar.

# 0.3.6
- Schema hervatten stuurt de geplande temperatuur direct naar de gekozen thermostaat.
- Hervatten wordt pas bevestigd als Home Assistant het juiste setpoint terugmeldt; bij uitblijvende bevestiging volgen maximaal drie pogingen.
- Duidelijke wacht- en foutstatus, met opnieuw hervatten mogelijk zolang de geplande temperatuur nog niet is ingesteld.

# 0.3.5
- Handmatige afwijkingen worden gerespecteerd tot het volgende echte tijdvak, ook na middernacht of later in de week.
- Bij een programma zonder tijdvakken wordt na een instelbare standaardduur (standaard 1 uur) het schema hervat.
- Hervatmomenten tonen vandaag, morgen of de datum; het einde van een nog niet bevestigde tijdelijke instelling is duidelijk een voorbeeld.
- Lopende automatische terugvaltimers blijven na herstart bewaard.

# 0.3.4
- Zones herschikken via Volgorde aanpassen: slepen of de pijltjes gebruiken.
- De tegelvolgorde wordt lokaal opgeslagen en gedeeld tussen apparaten; schema's en tijdelijke instellingen blijven onaangetast.

# 0.3.3
- Nieuw eigen Heating Planner-icoon voor de App Store en de webinterface, in Home Assistant-blauw.
- Herkenbaar thermostaaticoontje in het zijmenu.

# 0.3.2
- Basistemperatuur zichtbaar in de grijze tijdvakken van het weekoverzicht en in de legenda.
- Temperatuurvelden met plus- en minknoppen per 0,5 °C en invoer met decimale komma of punt.
- Halve graden toegestaan in alle programma's en tijdelijke instellingen; minimum en maximum van de thermostaat blijven gelden.

# 0.3.1
- Korte automatische zonenamen: dubbele namen en het achtervoegsel "lokaal" worden bij import en weergave opgeschoond.
- Eigen zonenamen behouden; bij Basisinstellingen is de automatische naam in- en uit te schakelen.
- Technische entity-ID's alleen zichtbaar bij thermostaatselectie of als tooltip, niet meer in de zonekop.
- Naamwijzigingen laten weekprogramma's en tijdelijke instellingen intact.

# 0.3.0
- Drie afzonderlijke weekprogramma's per zone: Thuis, Afwezig, Vakantie.
- Handmatige programmakeuze of optionele koppeling aan huisstatus- en vakantiehelpers; vakanties hebben voorrang.
- Automatische migratie van bestaande weekprogramma's met behoud van setpoints.
- Ingress-interface laadt nu als één gebundelde pagina, met laadstatus en automatische verbindingsherstelpogingen.

# 0.2.0
- Tijdelijke temperatuur met duur-slider (15 minuten tot 12 uur), snelknoppen en verwachte hervattijd.
- Geplande vs actuele setpointweergave en detectie van afwijkende setpoints.
- Direct hervatten van een handmatige afwijking.

# 0.1.0
- Eerste testversie: weekplanner, basistemperatuur, meerdere tijdvakken en dagen kopiëren.
- Lokale persistente opslag, pauzeren, tijdelijke temperatuur en herstel na gemiste tijdgrenzen.
- Home Assistant Ingress, automatische lichte/donkere kleuren.
