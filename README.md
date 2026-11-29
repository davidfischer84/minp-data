# minp-data

Nattlig uppdatering av parkeringsregler för [Min P](https://minp.se).

En GitHub Action (`.github/workflows/update.yml`) körs varje natt:

1. Hämtar Stockholms stads öppna trafikföreskrifter.
2. Bygger `segs.json` och `amp.json`.
3. Kontrollerar att datan ser rimlig ut. Om något lager har krympt mer än 15 % stoppas publiceringen, så att appen aldrig får trasig data.
4. Publicerar till grenen `dist`. Appen läser den via jsDelivr:
   `https://cdn.jsdelivr.net/gh/davidfischer84/minp-data@dist/segs.json`

Det här kostar inga Netlify-krediter, eftersom appen inte behöver publiceras om när reglerna ändras.

Kör för hand: fliken **Actions**, välj **Uppdatera parkeringsregler** och tryck **Run workflow**.
