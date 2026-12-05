# Min P – öppen parkeringsdata

Bearbetad data som används av appen [Min P](https://minp.se). Uppdateras automatiskt varje natt.

- `segs.json`: gatusidor med parkeringsregler, taxor, servicetider, förbud och lastzoner.
- `amp.json`: taxiplatser och platser för på- och avstigning.
- `meta.json`: när datan senast uppdaterades och antal objekt.
- `addr.json`, `near.json`: adresser, övergångsställen, korsningar, busshållplatser och plankorsningar från OpenStreetMap.
- `ladd.json`: publika laddstationer i Stockholms län från NOBIL.
- `boende.json`: boendeparkeringsområden från Stockholms stad.
- `kom/<kommunkod>.json`: tolkade parkeringsregler för övriga kommuner i Stockholms län (beta), uppdateras varje söndag.

**Källor och licenser:**
- Stockholms stad, lokala trafikföreskrifter och boendeområden (öppna data, apigw.stockholm.se).
- © OpenStreetMap-bidragsgivare, Open Database License (ODbL) – https://www.openstreetmap.org/copyright
- Transportstyrelsen, Svensk trafikföreskriftssamling (STFS/RDT), lokala trafikföreskrifter.
- Trafikverket, Nationell vägdatabas (NVDB) via Lastkajen, vägnätets geometri.
- © NOBIL.no, CC BY 4.0 – https://creativecommons.org/licenses/by/4.0/ . Ändrad av Min P (filtrerad och förkortad). NOBIL står inte bakom Min P.
 Datan är bearbetad och förenklad av Min P och kan innehålla fel. Skyltarna på plats gäller alltid.
