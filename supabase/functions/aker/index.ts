// ”Glöm inte avsluta parkeringen”: anropas från Genvägar på iPhone när telefonen ansluter till bilen (CarPlay).
//
// GET ?kod=…&lat=…&lon=…          -> kort text att visa som notis, eller en text som börjar med ”tyst” när ingen notis behövs
// GET ?kod=…&lat=…&lon=…&tyst=1   -> ingen påminnelse här framöver (tyst=0 slår på den igen)
// GET ?kod=…&lat=…&lon=…&koll=1   -> JSON till kartnålen i appen: {"tyst":true|false,"platser":[[lat,lon],…]}
//                                    tyst = platsen är bortvald, platser = bortvalda rutor inom drygt en kilometer
// GET …&t=2026-12-28T10:00        -> räkna som om klockan vore så mycket (svensk tid), för test
//
// Genvägen visar svaret om det inte innehåller ordet tyst. Båda stavningarna skickas med, för iPhones tangentbord
// gör gärna första bokstaven stor.
//
// Regel: tyst på bortvalda platser och där Min P vet att det är gratis just nu. Annars påminnelse,
// alltså både där det är avgift och där Min P saknar uppgifter (t.ex. privata parkeringar).
//
// Positionen sparas inte. För bortvalda platser sparas en hash av den personliga koden och en kartruta (ca 65 m),
// så platsen går inte att läsa ut ur databasen utan koden. Koden är valfri, men krävs för att välja bort platser.
import postgres from 'npm:postgres@3.4.5';

const BASE = Deno.env.get('AKER_BASE') || 'https://cdn.jsdelivr.net/gh/davidfischer84/minp-data@dist/';
const MAX_PLATSER = 200;      // bortvalda platser per kod
const NARA = 25;              // så nära (m) en gata med känd regel räknas man som parkerad där
const ANDRA_SIDAN = 15;       // så mycket längre bort (m) räknas också med: andra gatusidan och GPS-fel

let db: ReturnType<typeof postgres> | null = null;
const sql = () => (db ??= postgres(Deno.env.get('SUPABASE_DB_URL')!, { prepare: false, max: 1, connect_timeout: 5 }));

// Appen på minp.se läser svaret i webbläsaren, därav Allow-Origin. Inga kakor eller inloggning används.
const svar = (s: string, status = 200, typ = 'text/plain') =>
  new Response(s, { status, headers: { 'Content-Type': typ + '; charset=utf-8', 'Cache-Control': 'no-store', 'Access-Control-Allow-Origin': '*' } });
const json = (o: unknown, status = 200) => svar(JSON.stringify(o), status, 'application/json');

// ---------- Tid (servern går på UTC, reglerna på svensk tid) ----------
type Dag = 'v' | 'l' | 's'; // vardag, lördag eller dag före sön- och helgdag, sön- och helgdag
const DYGN = 864e5;
const HD: Record<number, Set<number>> = {};
// Samma helgdagar som i appen (hols i index.html).
function helgdagar(y: number) {
  if (HD[y]) return HD[y];
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25),
    g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4,
    l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  const pask = Date.UTC(y, Math.floor((h + l - 7 * m + 114) / 31) - 1, ((h + l - 7 * m + 114) % 31) + 1);
  const lordag = (mo: number, fr: number) => { let t = Date.UTC(y, mo, fr); while (new Date(t).getUTCDay() !== 6) t += DYGN; return t; };
  return HD[y] = new Set([Date.UTC(y, 0, 1), Date.UTC(y, 0, 6), pask - 2 * DYGN, pask, pask + DYGN, Date.UTC(y, 4, 1),
    pask + 39 * DYGN, pask + 49 * DYGN, Date.UTC(y, 5, 6), lordag(5, 20), lordag(9, 31), Date.UTC(y, 11, 25), Date.UTC(y, 11, 26)]);
}
const rod = (t: number) => { const d = new Date(t); return d.getUTCDay() === 0 || helgdagar(d.getUTCFullYear()).has(t); };
function klockan(t: string | null): { h: number; dag: Dag } {
  let s = t && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(t) ? t : '';
  if (!s) {
    const p = Object.fromEntries(new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Stockholm', year: 'numeric', month: '2-digit',
      day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date()).map((x) => [x.type, x.value]));
    s = `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
  }
  const [y, mo, d, h, mi] = s.split(/[-T:]/).map(Number), dag0 = Date.UTC(y, mo - 1, d);
  const dag: Dag = rod(dag0) ? 's' : new Date(dag0).getUTCDay() === 6 || rod(dag0 + DYGN) ? 'l' : 'v';
  return { h: h + mi / 60, dag };
}

// ---------- Avgiftstider ----------
type Tid = Record<Dag, number[][]>; // [från, till, kr/tim]
// Stockholms taxor, samma som TX i index.html. Taxa 11–15 gäller motorcyklar och räknas inte.
const TAXA: Record<number, Tid> = {
  0: { v: [], l: [], s: [] },
  1: { v: [[0, 24, 55]], l: [[0, 24, 55]], s: [[0, 24, 55]] },
  2: { v: [[7, 21, 31], [0, 7, 20], [21, 24, 20]], l: [[9, 19, 31], [0, 9, 20], [19, 24, 20]], s: [[9, 19, 31], [0, 9, 20], [19, 24, 20]] },
  3: { v: [[7, 19, 20]], l: [[11, 17, 15]], s: [] },
  4: { v: [[7, 19, 10]], l: [[11, 17, 10]], s: [] },
  5: { v: [[7, 19, 5]], l: [], s: [] },
};
// Kommuner där kommunens egen sida anger tiderna: den vidaste avgiftstiden över alla zoner (se KOMX i index.html).
// Utanför den är gatorna gratis. Kommuner som saknas här: tiderna är inte kända, så där blir det alltid en påminnelse.
const ALLTID: Tid = { v: [[0, 24]], l: [[0, 24]], s: [[0, 24]] };
const KOMTID: Record<string, Tid> = {
  '0184': ALLTID, '0580': ALLTID, '1280': ALLTID, '1480': ALLTID,
  '0182': { v: [[7, 19]], l: [[11, 17]], s: [] },   // Nacka
  '0880': { v: [[9, 18]], l: [[9, 18]], s: [] },    // Kalmar
  '1380': { v: [[9, 18]], l: [[9, 16]], s: [] },    // Halmstad
  '1488': { v: [[9, 19]], l: [[9, 16]], s: [] },    // Trollhättan
  '1780': { v: [[9, 18]], l: [[9, 15]], s: [] },    // Karlstad
  '1980': { v: [[9, 19]], l: [[9, 16]], s: [] },    // Västerås
  '2380': { v: [[9, 18]], l: [[9, 15]], s: [] },    // Östersund
  '2580': { v: [[9, 18]], l: [[9, 15]], s: [] },    // Luleå
};
const pris = (T: Tid, n: { h: number; dag: Dag }) => T[n.dag].find((r) => n.h >= r[0] && n.h < r[1]);

// ---------- Data (samma filer som appen) ----------
const minne = new Map<string, { t: number; p: Promise<any> }>();
function hamta(namn: string): Promise<any> {
  const m = minne.get(namn);
  if (m && Date.now() - m.t < 6 * 36e5) return m.p;
  const p = fetch(BASE + namn, { signal: AbortSignal.timeout(9000) }).then((r) => {
    if (!r.ok) throw new Error(namn + ' ' + r.status);
    return r.json();
  });
  minne.set(namn, { t: Date.now(), p });
  p.catch(() => minne.delete(namn));
  return p;
}

type Lage = 'avgift' | 'ibland' | 'gratis' | 'okant';
type Traff = { d: number; lage: Lage };

// Avstånd i meter från punkten (0,0) till en linje. xy = [lon, lat, lon, lat, …] i 1e-5 grader.
function avstand(xy: number[], lon: number, lat: number) {
  const kx = 1.1132 * Math.cos(lat * Math.PI / 180), ky = 1.1054, X = lon * 1e5, Y = lat * 1e5;
  let b = Infinity;
  for (let i = 0; i + 1 < xy.length; i += 2) {
    const ax = (xy[i] - X) * kx, ay = (xy[i + 1] - Y) * ky;
    if (i + 3 >= xy.length) { b = Math.min(b, Math.hypot(ax, ay)); break; }
    const dx = (xy[i + 2] - X) * kx - ax, dy = (xy[i + 3] - Y) * ky - ay, L = dx * dx + dy * dy;
    const u = L ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / L)) : 0;
    b = Math.min(b, Math.hypot(ax + u * dx, ay + u * dy));
  }
  return b;
}

async function stockholm(lon: number, lat: number, n: { h: number; dag: Dag }): Promise<Traff[]> {
  if (lon < 17.76 || lon > 18.21 || lat < 59.22 || lat > 59.44) return [];
  const ut: Traff[] = [];
  for (const s of (await hamta('segs.json')).segs) {
    // s: gata, stadsdel, taxa, reserverad för, …, [linje], typ (0 = parkering tillåten)
    if (s[9] !== 0 || s[3] || !TAXA[s[2]]) continue;
    const xy = s[8].slice(0, 2);
    for (let i = 2; i < s[8].length; i += 2) xy.push(xy[i - 2] + s[8][i], xy[i - 1] + s[8][i + 1]);
    const d = avstand(xy, lon, lat);
    if (d <= NARA + ANDRA_SIDAN) ut.push({ d, lage: pris(TAXA[s[2]], n) ? 'avgift' : 'gratis' });
  }
  return ut;
}

const MC = /\b(?:motorcykel|moped)\w*\s+(?:stannas eller\s+)?parkeras/i;
async function kommuner(lon: number, lat: number, n: { h: number; dag: Dag }): Promise<Traff[]> {
  const ix = await hamta('kom/index.json'), x = lon * 1e5, y = lat * 1e5, ut: Traff[] = [];
  const koder = Object.keys(ix).filter((k) => { const b = ix[k].bbox; return b && x > b[0] - 99 && x < b[2] + 99 && y > b[1] - 99 && y < b[3] + 99; });
  await Promise.all(koder.map(async (kod) => {
    const D = await hamta(`kom/${kod}.json`);
    // Säger föreskriften inget om avgift är det bara säkert gratis där avgifterna brukar finnas med (samma gräns, 10 %,
    // som appens varning). Malmö har fler avgiftsgator i sin egen öppna data. På Lidingö är alla gator gratis.
    const vet = kod === '0186' || (kod !== '1280' && ix[kod].rules > 0 && ix[kod].fee / ix[kod].rules >= 0.1);
    for (const [ri, xy] of D.segs) {
      const r = D.rules[ri];
      if (!r || r.k !== 'p' || r.only || r.veh || MC.test(r.txt || '')) continue;
      if (!r.fee && (r.forbid || r.twin || r.tiwin)) continue; // förbud säger inget om avgift
      const d = avstand(xy, lon, lat);
      if (d > NARA + ANDRA_SIDAN) continue;
      const T = KOMTID[kod];
      ut.push({ d, lage: r.fee ? (!T ? 'ibland' : pris(T, n) ? 'avgift' : 'gratis') : vet ? 'gratis' : 'okant' });
    }
  }));
  return ut;
}

async function laget(lon: number, lat: number, n: { h: number; dag: Dag }): Promise<Lage> {
  const T = (await Promise.all([stockholm(lon, lat, n), kommuner(lon, lat, n)])).flat();
  const d0 = Math.min(...T.map((t) => t.d));
  if (!(d0 <= NARA)) return 'okant';
  const nara = new Set(T.filter((t) => t.d <= d0 + ANDRA_SIDAN).map((t) => t.lage));
  return (['avgift', 'ibland', 'okant', 'gratis'] as Lage[]).find((l) => nara.has(l))!;
}

// ---------- Bortvalda platser ----------
async function hash(s: string) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(b)].slice(0, 16).map((x) => x.toString(16).padStart(2, '0')).join('');
}
const RUTA = [0.0006, 0.0012]; // ca 66 x 70 m
const ruta = (lon: number, lat: number) => [Math.floor(lat / RUTA[0]), Math.floor(lon / RUTA[1])];
function rutor(kod: string, lon: number, lat: number) {
  const [a, b] = ruta(lon, lat), ut: Promise<string>[] = [];
  for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) ut.push(hash(`${kod}|${a + i}:${b + j}`));
  return Promise.all(ut);
}
async function bortvald(kod: string, lon: number, lat: number) {
  const r = await sql()`select 1 from private.aker_tyst where who = ${await hash('aker|' + kod)} and ruta in ${sql()(await rutor(kod, lon, lat))} limit 1`;
  return r.length > 0;
}
async function valjBort(kod: string, lon: number, lat: number, pa: boolean) {
  const who = await hash('aker|' + kod);
  if (!pa) {
    await sql()`delete from private.aker_tyst where who = ${who} and ruta in ${sql()(await rutor(kod, lon, lat))}`;
    return 'Klart. Du får påminnelser här igen.';
  }
  const [{ n }] = await sql()`select count(*)::int as n from private.aker_tyst where who = ${who}`;
  if (n >= MAX_PLATSER) return `Du har redan valt bort ${MAX_PLATSER} platser, så den här sparades inte.`;
  await sql()`insert into private.aker_tyst (who, ruta) values (${who}, ${await hash(`${kod}|${ruta(lon, lat).join(':')}`)}) on conflict do nothing`;
  return 'Klart. Du får ingen påminnelse här framöver (inom ungefär 100 meter).';
}

// Till kartan i appen. Databasen har bara hashar, så rutorna runt nålen hashas och jämförs med de bortvalda.
const OMKRETS = 20; // rutor åt varje håll
async function koll(kod: string, lon: number, lat: number) {
  const mina = new Set((await sql()`select ruta from private.aker_tyst where who = ${await hash('aker|' + kod)}`).map((r) => r.ruta));
  const platser: number[][] = [];
  let tyst = false;
  if (mina.size) {
    const [a, b] = ruta(lon, lat), n = 2 * OMKRETS + 1;
    const h = await Promise.all(Array.from({ length: n * n }, (_, k) =>
      hash(`${kod}|${a - OMKRETS + Math.floor(k / n)}:${b - OMKRETS + (k % n)}`)));
    h.forEach((x, k) => {
      if (!mina.has(x)) return;
      const i = Math.floor(k / n) - OMKRETS, j = (k % n) - OMKRETS;
      platser.push([+((a + i + 0.5) * RUTA[0]).toFixed(5), +((b + j + 0.5) * RUTA[1]).toFixed(5)]);
      if (Math.abs(i) <= 1 && Math.abs(j) <= 1) tyst = true; // samma rutor som bortvald()
    });
  }
  return { tyst, platser };
}

// Genvägar skriver tal med telefonens decimaltecken, i Sverige komma.
const tal = (s: string | null) => { const v = (s || '').replace(/[^\d,.\-]/g, '').replace(',', '.'); return v ? Number(v) : NaN; };

Deno.serve(async (req) => {
  if (req.method !== 'GET') return svar('Bara GET.', 405);
  const q = new URL(req.url).searchParams, lat = tal(q.get('lat')), lon = tal(q.get('lon')), kod = (q.get('kod') || '').trim();
  // Fel i genvägen ska synas som notis, så de här texterna börjar aldrig med ”tyst”.
  if (!(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) return svar('Min P fick ingen position. Kontrollera Latitud och Longitud i genvägen.');
  if (lat < 40 && lon > 50) return svar('Latitud och Longitud är omkastade i genvägen.');
  if (kod && !/^[A-Za-z0-9-]{10,64}$/.test(kod)) return svar('Koden i genvägen stämmer inte.');

  if (q.has('koll')) {
    if (!kod) return json({ fel: 'kod' }, 400);
    try { return json(await koll(kod, lon, lat)); }
    catch (e) { console.error('koll', String(e)); return json({ fel: 'databas' }, 503); }
  }
  if (q.has('tyst')) {
    if (!kod) return svar('Koden saknas i genvägen.');
    try { return svar(await valjBort(kod, lon, lat, q.get('tyst') !== '0')); }
    catch (e) { console.error('tyst', String(e)); return svar('Det gick inte att spara just nu. Försök igen.'); }
  }

  if (kod) {
    try { if (await bortvald(kod, lon, lat)) return svar('tyst: bortvald plats (Tyst)'); }
    catch (e) { console.error('bortvald', String(e)); }
  }
  let l: Lage = 'okant';
  try { l = await laget(lon, lat, klockan(q.get('t'))); } catch (e) { console.error('data', String(e)); }
  if (l === 'gratis') return svar('tyst: gratis just nu (Tyst)');
  if (l === 'avgift') return svar('Glöm inte avsluta parkeringen. Här är det avgift just nu.');
  if (l === 'ibland') return svar('Glöm inte avsluta parkeringen. Här är det avgift vissa tider.');
  return svar('Glöm inte avsluta parkeringen, om du har betalat här.');
});
