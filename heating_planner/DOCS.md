# Gebruik

1. Open de app en kies **Zone toevoegen**. Kies eerst alleen de badkamer.
2. Stel de gewenste basistemperatuur in (geldt buiten de tijdvakken).
3. Voeg bijvoorbeeld twee tijdvakken toe op maandag. Kopieer deze dag naar de andere dagen en pas het weekend aan indien gewenst.
4. Houd het schema eerst uitgeschakeld en sla op. Controleer het weekoverzicht.
5. Controleer in Home Assistant of de geselecteerde thermostaat in verwarmingsmodus staat en een setpoint accepteert. Zet concurrerende Tado-schema's of automatiseringen voor uitsluitend die zone uit of configureer ze zo dat ze geen setpoints overschrijven. Laat beschermende raam- en vorstbeveiliging actief.
6. Activeer het schema en sla het op. Binnen ongeveer 15 seconden nadat de app Home Assistant kan bereiken, probeert de planner de huidige geplande temperatuur toe te passen.

## Inklappen

Tik op de kop van Tijdelijk verwarmen, Weekoverzicht, de gekozen dag of Basisinstellingen. Alleen het weekoverzicht begint uitgeklapt. De stand geldt voor alle ruimtes in dezelfde browser, zolang die lokale opslag toestaat. Tik op een dagnaam om de details te openen. Inklappen verandert het schema niet. Gebruik Opslaan om de wijzigingen te bewaren.

Als een andere gebruiker of een ander apparaat dezelfde zone heeft aangepast, weigert de nieuwe interface de oudere bewerking bij het opslaan. Noteer je aanpassingen en herlaad de pagina om de laatste versie te zien. Vernieuw oude tabbladen na een update.

## Tijdvakken bewerken

- Tik op een blauw tijdvak voor de begintijd, eindtijd en temperatuur. Met de plus- en minknoppen pas je tijden per 15 minuten en temperaturen per 0,5 °C aan; exacte tijden invoeren blijft mogelijk, inclusief 24:00 als eindtijd.
- Tik op een grijs deel van het weekoverzicht of de dagtijdlijn om daar een tijdvak toe te voegen. De planner stelt een passend vrij interval van maximaal een uur voor.
- Sleep de blauwe blokken binnen dezelfde dag. De handgrepen aan de randen veranderen de duur. Op smalle schermen kun je de grotere dagtijdlijn horizontaal doorlopen; heel korte blokken bewerk je via de tijdvakdialoog of compacte lijst. Een blok kan niet over een ander blok of over middernacht heen worden gesleept.
- Kies **Kopieer deze dag** en selecteer werkdagen, weekend, alle dagen of losse dagen. De gekozen doeldagen worden vervangen binnen het programma dat je bewerkt.
- Kies **Opslaan** om de wijzigingen aan Home Assistant door te geven. **Toepassen** in de tijdvakdialoog verandert alleen het lokale concept. De weekprogramma's en bestaande temperaturen worden niet automatisch gewijzigd bij het installeren van de update.

## Gedrag

- Planning in de tijdzone van Home Assistant, in graden Celsius.
- Een tijdvak loopt binnen één kalenderdag. Gebruik 24:00 als eindtijd; splits een tijdvak dat over middernacht loopt.
- Onbeperkte dagelijkse planning in praktisch gebruik (maximaal 48 blokken per dag); overlap is niet toegestaan.
- Bij een echte start- of eindgrens van een tijdvak wordt het geplande setpoint toegepast. Middernacht zonder tijdvakgrens is geen reset. Handmatige setpointwijzigingen buiten de app blijven staan tot de volgende echte tijdgrens in het actieve weekprogramma. Bij een programma zonder tijdvakken geldt een instelbare standaardduur. Een expliciete override via de app verloopt na de zelfgekozen duur.
- De app wijzigt geen HVAC-modus en schakelt de thermostaat niet zelf aan. Bij off, unavailable of een andere modus dan heat/auto wacht de app. Als de thermostaat pas later beschikbaar wordt in hetzelfde nog niet toegepaste tijdvak, probeert de planner alsnog het setpoint toe te passen.
- App- en HA-herstarts: weekprogramma's en de laatst toegepaste tijdgrens worden opgeslagen in /data/schedules.json. Na een herstart binnen hetzelfde reeds toegepaste blok wordt een setpoint niet routinematig opnieuw gezet. Na een gemiste tijdgrens wordt het huidige programma toegepast. Verlopen tijdelijke instellingen worden opgeruimd.
- Zomertijd: gebruikt lokale kloktijd; niet-bestaande tijdvakken kunnen worden overgeslagen en bij teruggezette klok kunnen tijdgrenzen zich herhalen.
- Bij pauzeren of verwijderen blijft de laatst ingestelde temperatuur staan. Stel zo nodig handmatig een andere temperatuur in.
- De app heeft als HA-besturingsinterface toegang tot de interne Core API. Ingress gebruikt HA-authenticatie en dit menu is alleen voor beheerders. Er zijn geen externe poorten of toegangstokens nodig vanuit de gebruiker.
- Er is geen externe planningsdienst. De aansturing van Tado kan wel afhankelijk zijn van internet, afhankelijk van je HA-integratie. Controleer of de Tado-overlay/handmatige duur passend ingesteld is. De app forceert geen setpoint elke 15 seconden en corrigeert dus niet automatisch wanneer Tado of een andere automatisering een reeds toegepast setpoint overschrijft.
- V0.3 ondersteunt verwarmingsentiteiten met één setpoint, niet koel-/verwarmingsbereiken. De programma's Thuis, Afwezig en Vakantie kunnen via Home Assistant-helpers worden geselecteerd; bestaande regels blijven onaangetast.

## Problemen

Bekijk de app-log bij API-fouten. Stop de app om alle verdere planning te stoppen. De configuratie blijft bewaard. Maak een Home Assistant-back-up voordat je een volgende versie installeert.

## Tijdelijk verwarmen

Op de actieve zone zie je de geplande en werkelijk ingestelde temperatuur. Stel een temperatuur en duur in met de slider (15 minuten tot 12 uur, per 15 minuten) of de snelknoppen. Bevestig met **Tijdelijk instellen**. De planner vraagt de gekozen temperatuur meteen aan (ook als Home Assistant deze al meldt) en controleert de terugmelding bij de volgende controle. Er volgen maximaal drie pogingen, met een zichtbare melding zolang het setpoint nog niet is bevestigd. Na de timer hervat het actuele programma. Een startverzoek dat al voor het nieuw gekozen programma is gedaan, wordt niet gewist wanneer de planner de programmakeuze bij zijn volgende controle verwerkt.

Een verschil tussen het reeds toegepaste setpoint en het actuele setpoint wordt getoond als **Afwijking gedetecteerd**. De planner kan niet zien of een wijziging afkomstig is van HomeKit, Tado, een dashboard of een andere automatisering. Bij zo'n afwijking kun je de actuele temperatuur kiezen voor een nieuwe tijdelijke duur, of meteen **Schema hervatten** kiezen. Handmatige afwijkingen worden niet automatisch geforceerd gecorrigeerd vóór de volgende tijdgrens of het einde van een expliciete override.


## Thuis, Afwezig en Vakantie

Elke zone heeft drie onafhankelijke weekprogramma's (basistemperatuur en tijdvakken). De tabs kiezen welk programma je bewerkt; ze schakelen het actieve programma niet om. **Opslaan** bewaart alle drie de programma's. Bij een upgrade van 0.2.0 wordt het bestaande schema identiek naar alle drie gekopieerd, zonder reeds toegepaste setpoints opnieuw te sturen.

Open bovenaan **Actief verwarmingsprogramma** om handmatig een programma te kiezen of Home Assistant-helpers te koppelen. Selecteer een `input_select` (bijvoorbeeld een huisstatus), en kies de waarde voor Afwezig en optioneel Vakantie. Andere beschikbare waarden, waaronder Slapen, gebruiken Thuis. Je kunt daarnaast een `input_boolean` voor vakantie selecteren. Zodra die aan staat, heeft Vakantie voorrang. Zolang een gekoppelde helper onbeschikbaar is, behoudt de planner het vorige actieve programma. Deze koppeling leest alleen: helpers worden niet door de app aangepast.

Een wissel van programma geldt als een nieuwe tijdgrens voor alle ingeschakelde zones. De planner hervat dan het nieuwe schema en beëindigt tijdelijke instellingen. Bewerken van een niet-actief programma heeft geen invloed op de actuele regeling. Stel voor een zone zonder verwarmingsmomenten de gewenste basistemperatuur in.

## Laden van de webinterface

De HTML, CSS en JavaScript worden in één antwoord geladen, met een veilige Ingress-prefix en automatische herstelpogingen voor de API-verbinding. Als de Home Assistant iOS-app desondanks een geheel leeg iframe toont, vergelijk het openen via **Open webinterface** op de app-informatiepagina met openen via het zijmenu en in Safari. Bekijk de app-log voor de melding 'Webinterface geopend via Ingress'. Een leeg iframe zonder die melding wijst op een probleem vóórdat onze pagina wordt geladen.

## Zonenamen

Standaard volgt de zonenaam de Home Assistant-naam, zonder dubbele voorvoegsels en het achtervoegsel "lokaal" of "local". Bij **Basisinstellingen** kun je **Naam uit Home Assistant** uitzetten en een eigen naam opslaan. Een naamswijziging verandert het entity-ID, de schema's en tijdelijke instellingen niet. Bij oudere zones wordt een opgeslagen naam die gelijk is aan de oorspronkelijke of opgeschoonde Home Assistant-naam als automatisch beschouwd; andere namen blijven eigen namen.

## Temperatuur invoeren

In het weekoverzicht geven de grijze tijdvakken de basistemperatuur weer. Met de plus- en minknoppen wijzig je de temperatuur met 0,5 °C. Je kunt ook rechtstreeks een temperatuur met komma of punt invoeren. De planner laat halve graden toe, ook als Home Assistant een grotere stap meldt. De thermostaat moet de gevraagde temperatuur wel kunnen verwerken; apparaten die alleen hele graden ondersteunen kunnen afronden of een fout teruggeven. De minimale en maximale temperatuur blijven van toepassing.

## Zonevolgorde

Kies bij **Mijn zones** voor **Volgorde aanpassen**. Sleep de zones met de handgreep of gebruik de pijltjes. Kies **Volgorde opslaan**. De volgorde wordt lokaal opgeslagen en geldt ook op andere apparaten. Deze instelling beïnvloedt uitsluitend de weergave. Nieuw toegevoegde zones worden achteraan geplaatst; bij verwijdering wordt de tegel automatisch uit de volgorde gehaald.

## Standaardduur voor handmatige afwijkingen

Open **Actief verwarmingsprogramma** en stel **Standaardduur zonder tijdvak** in (15 minuten tot 12 uur; standaard 1 uur). Sla de programma-instellingen op. Wanneer een wijziging vanuit een andere bediening bij de volgende controle wordt gedetecteerd, zoekt de planner eerst een echte start- of eindtijd van een tijdvak in het actieve weekprogramma. Als dat programma geen tijdvakken bevat, start de planner de standaardduur vanaf de eerste detectie (meestal binnen 15 seconden). Een nieuwe afwijkende temperatuur vóór het einde start de timer opnieuw. Bij een wissel van actief programma, handmatig hervatten of een expliciet gekozen tijdelijke temperatuur eindigt deze automatische terugvaltimer. De opgeslagen deadline blijft bij een herstart behouden. Een wijziging van de standaardduur geldt voor nieuwe afwijkingen, niet voor al lopende timers.

## Schema hervatten

**Schema hervatten** beëindigt de tijdelijke afwijking voor uitsluitend de geselecteerde zone en vraagt het actuele geplande setpoint meteen aan. De planner controleert de terugmelding van Home Assistant. Zolang de gevraagde instelling nog niet is bevestigd, toont de app de werkelijke setpointwaarde en de voortgang. Er worden maximaal drie pogingen gedaan; daarna is zichtbaar dat de instelling niet bevestigd is. Je kunt dan opnieuw hervatten of de thermostaat en eventuele concurrerende automatiseringen controleren. Een nieuwe echte tijdgrens of een programmakeuze vervangt een verouderd hervatverzoek. De HVAC-modus blijft onaangetast.

## Raam en batterijen

Open de zone en klap **Raam en batterijen** uit. Koppelingen gelden voor de drie programma’s van die zone. Kies de sensoren en druk op **Opslaan**. Zonder gekoppeld raamcontact blijft het bestaande verwarmingsgedrag gelijk.

- Kies alleen een contact waarbij Home Assistant ‘on’ voor open en ‘off’ voor dicht meldt. De planner kijkt ongeveer elke 15 seconden. Na 30 seconden vanaf de eerste waarneming van een open raam vervallen tijdelijke instellingen en vraagt de planner de laagste toegestane temperatuur (minimaal 5 °C) aan. De HVAC-modus blijft gelijk. De planner probeert maximaal drie keer en meldt een afwijking als de lage stand niet wordt bevestigd. De thermostaat kan dus nog verwarmen bij lage temperaturen.
- Na twee minuten onafgebroken dicht hervat het dan geldende programma. Een nieuwe opening onderbreekt die wachttijd. Als de raamsensor ontbreekt of onbekend is, stopt een actieve raampauze en wordt het schema weer gevolgd. Tijdelijk instellen en hervatten zijn tijdens de pauze geblokkeerd.
- Gebruik één raamregeling per zone. Controleer bestaande automatiseringen en laat beveiligingen intact. Bij pauzeren of verwijderen van de zone blijft de laatst ingestelde temperatuur staan. Controleer die zelf. Een uitgeschakelde thermostaat wordt niet ingeschakeld.
- Kies per thermostaatknop een batterijpercentage of binaire batterijwaarschuwing. Bij meerdere knoppen toont de tegel de laagste waarde, met voorrang voor een actieve binaire waarschuwing. Tot en met 20% is de indicatie rood. Een vraagteken betekent dat minstens één waarde ontbreekt. Zonder koppeling wordt het attribuut battery_level gebruikt als de thermostaat dit aanbiedt. Zonder informatie blijft de indicatie weg. Er worden geen percentages geschat.

## Activiteitenlogboek

De laatste 200 meldingen blijven lokaal bewaard bij de planning. Filter op ruimte om ook algemene programmawissels te zien. Een aanvraag is geen bevestiging van het fysieke apparaat. Een waargenomen afwijking kan van een gebruiker, integratie of automatisering komen. Het logboek kent die bron niet. Het is geen volledige meetgeschiedenis.

### Sensoren zoeken
Tik onder **Raam en batterijen** op een veld. De planner sorteert op basis van de zonenaam en sensornamen. Zoek bijvoorbeeld op **Julia** of **raam Julia**. Een zoekopdracht doorzoekt ook de overige geschikte sensoren. Bij raamcontacten kun je de hele lijst bekijken via **Alle sensoren tonen**. Controleer bij gelijknamige sensoren het ID onder de naam. Kies een contact dat bij een open raam de status ‘on’ geeft. Tik daarna op **Opslaan**.

### Slim voorverwarmen

Kies een zone en open **Basisinstellingen → Slim voorverwarmen · Thuis**. Kies hoeveel minuten eerder de verwarming maximaal mag starten en druk op **Opslaan**. Standaard staat de functie uit. Gebruik als begintijd het moment waarop je de ruimte warm wilt hebben. Laat je oude opwarmmarge dan weg.

Voorbeeld bij 20 °C gemeten en 22 °C gewenst om 07.00 uur. Met de eerste schatting van 30 minuten per graad en een grens van 45 minuten start de planner om 06.15 uur. Hij vraagt direct 22 °C en houdt dit doel vast tot het tijdvak begint. De eindtijd blijft gelijk. De werkelijke temperatuur op de begintijd hangt af van de beschikbare warmte.

De planner kijkt alleen naar het eerstvolgende tijdvak met een hogere instelling in Thuis. Afwezig en Vakantie blijven ongewijzigd. Een tijdelijke instelling, afwijkend handmatig setpoint, ontbrekende kamertemperatuur of open of onbekend gekoppeld raam blokkeert een nieuwe vervroegde start. Bij een open raam blijft de bestaande raampauze gelden. Een handmatige aanpassing tijdens het voorverwarmen blijft gelden tot de normale tijdvakgrens.

De planner bewaart lokaal per zone een gewogen gemiddelde van de minuten per graad. Elke bruikbare meting telt voor 30% mee. Hij meet bij een bevestigd hoger setpoint tot de kamer bijna op temperatuur is of een uur is verstreken. Korte metingen onder vijf minuten en stijgingen onder 0,4 °C tellen niet mee. De schatting blijft tussen 5 en 120 minuten per graad. Dit is een benadering zonder weersvoorspelling of directe aansturing van de warmtebron.

## Vakantie plannen

Open **Actief verwarmingsprogramma → Vakantie plannen**. Kies vertrek en terugkomst in de tijdzone van Home Assistant en sla de programma-instellingen op. Tijden in het dubbele of ontbrekende uur bij de klokwisseling worden geweigerd. Annuleren kan door de optie uit te vinken en opnieuw op te slaan.

Vanaf vertrek geldt Vakantie. Stel de maximale opwarmtijd in tussen 1 en 24 uur of kies Uit. Per actieve zone gebruikt de planner de Thuis-temperatuur op het aankomstmoment en de geleerde minuten per graad (aanvankelijk 30). Deze optie geldt ook zonder dagelijks voorverwarmen. De planner begint nooit vóór vertrek. Een open of onbekend gekoppeld raam, handmatige afwijking in het lopende tijdvak of actieve tijdelijke temperatuur blokkeert een nieuwe vervroegde start. Bij de programmawissel zelf vervallen tijdelijke instellingen zoals bij andere programmawissels.

Bij aankomst geldt twee uur Thuis. Daarna volgt de planner weer je normale instellingen. Staat de vakantiehelper dan nog aan, dan geldt opnieuw Vakantie. Schakel die helper zelf uit bij thuiskomst. De planner verandert geen andere automatiseringen of helpers.

## Dashboard en tijdelijk thuis

Onder **Actief verwarmingsprogramma → Home Assistant** kun je een bestaande timer-helper selecteren. Start deze timer vanaf je dashboard voor Thuis en stop hem om de normale regeling te hervatten. Alleen een actieve timer heeft voorrang op gewone helpers, ook op de losse vakantie-schakelaar. Een ingeplande vakantie inclusief de twee uur na aankomst gaat voor de timer.

Schakel **Dashboardsensoren publiceren** in en sla op. Kopieer de kaart naar een handmatige Home Assistant-dashboardkaart. Na wijzigingen in de zonelijst of timer kopieer je de kaart opnieuw. De planner publiceert het programma en per zone de geplande temperatuur en volgende schemagrens of bekende eindtijd. Een toekomstige vervroegde start kan veranderen en wordt niet voorspeld. Bij ontbrekende waarden staat er onbekend.

Dit zijn lokale REST-statussen zonder apparaatregistratie. Ze worden ongeveer elke 30 seconden bijgewerkt en na een herstart van Home Assistant opnieuw aangemaakt. Bij stilstand van de app kunnen oude waarden zichtbaar blijven. Schakel publiceren uit terwijl de app draait om ze op te ruimen. De planner slaat bestaande gelijknamige sensoren zonder eigen markering over.

## Terugkomst via je beveiligingsdashboard

Maak in Home Assistant een helper **Datum en/of tijd** met zowel datum als tijd. Voeg de helper toe aan een entiteitenkaart. Kies in de planner onder **Actief verwarmingsprogramma** je vakantie-schakelaar. Vink **Vakantieplanning gebruiken** aan, kies bij **Terugkomst via** de helper en sla op. Dashboardsensoren publiceren is hiervoor niet nodig.

Met deze optie vervangt de vakantie-schakelaar het ingeplande vertrek. Stel eerst de aankomst in op het dashboard en zet dan de schakelaar aan. De planner leest de lokale tijd tot op de minuut. Je kunt de aankomst onderweg verschuiven. Bij een ongeldige datum blijft Vakantie gelden. Vanaf aankomst heeft Thuis maximaal twee uur voorrang. Schakel je de vakantiemodus uit, dan volgt de planner meteen de normale instellingen. Laat je de schakelaar aan, dan geldt na twee uur weer Vakantie.
