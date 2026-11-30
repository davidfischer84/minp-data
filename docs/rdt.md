# Transportstyrelsens RDT/STFS – anteckningar (nov 2026)

**Tjänst:** `https://rdt.transportstyrelsen.se/rdtws/ExternalWebService.asmx` (SOAP 1.1, namespace `http://www.vv.se/rdt/`, ingen inloggning).
Metoder: `HamtaDataKatalog`, `HamtaForeteelser(ssXml)`, `HamtaTransformeradeKoordinaterSweRef99TM` m.fl. Se `pipeline/rdt_client.py`.

**ssXml** måste vara ett helt `GI`-dokument med `<?xml …?>`-rad, `exchangeMetadata` och `<dataset><CR_ChangeTransaction>…</CR_ChangeTransaction></dataset>`.
Utan `<?xml`-raden tolkas strängen som Base64 och ger fel 500.

**Flöde:** `BeräknaAntalSökDelresultat` → antal delar (max 5 föreskrifter per del), sedan `HämtaSökDelresultat` med `Delresultat` = 1..N, `Koordinatsystem` = 323 (SWEREF 99 TM), `Längdsystem` = 1.

**Datakatalog:** version 35 (2026-11-16). Kommun-id (BerörKommunId, samma som beslutsmyndighet typ 3):
Stockholm 1, Huddinge 23, Haninge 26, Sollentuna 32, Nacka 34, Sundbyberg 35, Solna 36, Lidingö 37.

**Solna:** 468 delar ≈ 2 300 gällande föreskrifter (alla beslutsmyndigheter, inklusive Trafikverkets).

**Geometri:** föreskrifterna är vägnätsanknutna, `NW_LineExtent` med `locationInstance uuidref="1000:<NVDB-elementid>"` och relativ start- och slutposition (0–1) längs länken.
Inga koordinater skickas med. För att rita på karta behövs NVDB:s länkgeometri, till exempel från Trafikverkets Lastkajen eller API.

## Produktion (nov 2026)
- `.github/workflows/kommuner.yml`: varje söndag. Hämtar alla 25 kommuner (6 parallellt, ca 15 min per kommun), sedan NVDB från Lastkajen (hemligheter LASTKAJEN_USER/PASS), och bygger `kom/<kod>.json` med `pipeline/build_kom.py`.
- NVDB: `Net_VAG_Link.LINKSEQUENCE_OID` = RDT:s `locationInstance` (t.ex. `1000:78919`), START/END_MEASURE 0–1, SWEREF 99 TM (3006).
- Tolkning: Mall38 (stanna/parkera) och Mall44 (ändamålsplats). Fras272/198 = tillåtelse (AHC=avgift) eller förbud (`förbud_att_stanna_parkera_O`), Fras121 = tidsbestämt förbud, Fras118 = får/får inte/får endast + maxtid, Fras119 = tidsbegränsning, Fras127/128/173 = taxa, Fras132 = fordonsslag, Fras273 = ändamål.
- Kodlistor: KLOCKSLAG kod-1 = minuter efter midnatt, VECKODAG 1–7 = mån–sön, UDDA_JÄMNA 1 udda datum, 2 jämna datum, 3 udda veckor, 4 jämna veckor.
- Kör om bygget utan ny hämtning: Actions → Uppdatera kranskommuner → Run workflow med `from_run` = run id från en körning med rådata (sparas 3 dagar).
