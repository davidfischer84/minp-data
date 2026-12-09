"""Jämför skylt-skanningen mellan två modeller på riktiga skyltfoton.

Bilder: tests/skylt/*.jpg (egna) + fritt licensierade foton från Wikimedia Commons (sökord nedan).
Prompten är samma som appens (index.html, $('scgo')), med fast tid: onsdag 9 december 2026 kl 10:00, vardag,
och utan stadens taxor (platsen okänd). Resultat: ut/resultat.json, ut/rapport.md och bilderna i ut/.
"""
import base64, glob, io, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from PIL import Image

KEY = os.environ['ANTHROPIC_API_KEY']
MODELS = (os.environ.get('MODELS') or 'claude-sonnet-5-5,claude-haiku-5-5').split(',')
MAXN = int(os.environ.get('MAXN') or 14)
OUT = 'ut'; os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'MinP-skylttest/1.0 (https://minp.se; david.fischer.84@protonmail.com)'}
QUERIES = ['Stockholm parking sign', 'Göteborg parkering skylt', 'Malmö parking sign', 'P-skiva skylt', 'Parkering avgift tilläggstavla', 'parkeringsskylt', 'parkering avgift skylt Stockholm', 'servicetid parkering', 'boendeparkering skylt',
           'parkering förbjuden skylt Sverige', 'P-skylt tilläggstavla', 'parking sign Sweden', 'Sweden parking sign street']
PRICE = {'claude-sonnet-5-5': (2.0, 10.0), 'claude-haiku-5-5': (0.10, 0.50)}  # USD per miljon tokens (in, ut), listpris dec 2026 (Haiku under 100k tokens)

PROMPT = """Du tolkar svenska parkeringsskyltar på bilden åt en bilist. Nu är det onsdag 9 december 2026 kl 10:00. Dagtyp: vardag (tider utan parentes gäller).
Var skylten står vet vi inte. Om skylten anger en taxa eller zon: skriv priset per timme och vad det kostar för en och två timmar i details.
Svenska regler: tider utan parentes gäller vardagar, tider inom parentes gäller lördagar och dagar före sön- och helgdag, röda tider gäller sön- och helgdagar. En veckodag med tid under rubriken servicetid eller med en röd ring/kryss-symbol betyder att parkering är förbjuden då (städning). "Avgift" betyder att parkering kostar under angivna tider. "2 tim" och liknande betyder längsta tillåtna tid. Tilläggstavlor under huvudmärket gäller huvudmärket.
En tilläggstavla med ordet "Boende" följt av en kort kod (t.ex. "Ta") betyder boendeparkering: koden är områdeskoden, och fordon med boendetillstånd för det området har särskilda villkor. Läs koden som den står och kalla den inte svårläst. Om skylten står i Stockholm är koderna: {BO}. Skriv i details vilket område koden betyder, men bara om koden finns i listan och skylten verkar vara i Stockholm. Annars: gissa inte. Du kan inte se om bilisten har tillstånd, så bedöm verdict efter övriga skyltar och skriv i details att boendetavlan ger särskilda villkor för den som har tillstånd.
Läs bara det som faktiskt syns. Gissa aldrig. Är något suddigt, skymt eller avskuret: säg det och sätt confidence "lag".
Svara ENDAST med JSON, utan annan text: {"no_sign":false,"read":["en rad per skylt eller tilläggstavla, exakt som du läser den"],"confidence":"hog|medel|lag","unclear":"vad som var svårt att läsa, annars tom sträng","verdict":"ja|nej|osaker","until":"hur länge man får stå från nu, t.ex. 'till idag 19:00', annars tom sträng","summary":"en kort mening på enkel svenska om vad som gäller just nu","details":["korta rader om avgift, maxtid, förbud och servicetid"]}. Om ingen parkeringsskylt syns: {"no_sign":true}."""

try: _bo = json.load(open('static/boende.json'))
except Exception: _bo = []
PROMPT = PROMPT.replace('{BO}', ', '.join(f"{b['k']} = {b['n']}" for b in _bo if b.get('k')) or 'okända')

def get(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()

def jpeg(b):
    im = Image.open(io.BytesIO(b)).convert('RGB'); im.thumbnail((1600, 1600))
    o = io.BytesIO(); im.save(o, 'JPEG', quality=85); return o.getvalue()

imgs = []
for p in sorted(glob.glob('tests/skylt/*.jp*g')):
    imgs.append({'id': os.path.basename(p).rsplit('.', 1)[0], 'src': 'eget foto', 'lic': '', 'data': jpeg(open(p, 'rb').read())})
seen = set()
for q in QUERIES:
    if len(imgs) >= MAXN: break
    u = 'https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode({
        'action': 'query', 'format': 'json', 'generator': 'search', 'gsrsearch': q + ' filetype:bitmap', 'gsrnamespace': 6,
        'gsrlimit': 12, 'prop': 'imageinfo', 'iiprop': 'url|mime|extmetadata', 'iiurlwidth': 1400})
    try: pages = json.loads(get(u)).get('query', {}).get('pages', {})
    except Exception as e: print('sök', q, e); continue
    for pg in sorted(pages.values(), key=lambda p: p.get('index', 0)):
        ii = (pg.get('imageinfo') or [{}])[0]; t = pg.get('title', '')
        if t in seen or ii.get('mime') not in ('image/jpeg', 'image/png'): continue
        seen.add(t); md = ii.get('extmetadata') or {}
        try: data = jpeg(get(ii.get('thumburl') or ii['url']))
        except Exception as e: print('hämta', t, e); continue
        imgs.append({'id': f'c{len(imgs):02d}', 'src': ii.get('descriptionurl', ''), 'title': t,
                     'lic': (md.get('LicenseShortName') or {}).get('value', ''), 'artist': (md.get('Artist') or {}).get('value', '')[:120], 'data': data})
        print('bild', t, flush=True)
        if len(imgs) >= MAXN: break
        time.sleep(0.5)

def ask(model, b):
    body = {'model': model, 'max_tokens': 2048, 'messages': [{'role': 'user', 'content': [
        {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': base64.b64encode(b).decode()}},
        {'type': 'text', 'text': PROMPT}]}]}
    req = urllib.request.Request('https://api.anthropic.com/v1/messages', data=json.dumps(body).encode(), method='POST',
        headers={'x-api-key': KEY, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=120) as r: j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {'error': f'{e.code} {e.read()[:200]!r}', 's': round(time.time() - t0, 1)}
    text = ''.join(c.get('text', '') for c in j.get('content', []) if c.get('type') == 'text')
    try: a, z = text.index('{'), text.rindex('}'); parsed = json.loads(text[a:z + 1])
    except Exception: parsed = None
    u = j.get('usage', {}); pin, pout = PRICE.get(model, (0, 0))
    return {'s': round(time.time() - t0, 1), 'stop': j.get('stop_reason'), 'in': u.get('input_tokens'), 'out': u.get('output_tokens'),
            'usd': round((u.get('input_tokens', 0) * pin + u.get('output_tokens', 0) * pout) / 1e6, 5), 'json': parsed, 'raw': text[:1500]}

res = []
for im in imgs:
    open(f"{OUT}/{im['id']}.jpg", 'wb').write(im['data'])
    row = {k: v for k, v in im.items() if k != 'data'}
    for m in MODELS:
        row[m] = ask(m, im['data']); print(im['id'], m, json.dumps(row[m], ensure_ascii=False)[:400], flush=True)
    res.append(row)
json.dump(res, open(f'{OUT}/resultat.json', 'w'), ensure_ascii=False, indent=1)

def short(r):
    if 'error' in r: return 'FEL ' + r['error'][:60]
    j = r.get('json')
    if not j: return 'kunde inte tolka svaret'
    if j.get('no_sign'): return 'ingen skylt'
    return f"{j.get('verdict')} ({j.get('confidence')}) · {' | '.join(j.get('read') or [])[:140]} · {j.get('summary','')[:120]}"
L = ['| Bild | ' + ' | '.join(MODELS) + ' |', '|' + '---|' * (len(MODELS) + 1)]
for r in res: L.append(f"| {r['id']} | " + ' | '.join(short(r[m]).replace('|', '/') for m in MODELS) + ' |')
L.append('')
for m in MODELS:
    ok = [r[m] for r in res if 'error' not in r[m]]
    if ok: L.append(f"{m}: snitt {sum(x['s'] for x in ok)/len(ok):.1f} s, {sum(x['usd'] for x in ok)/len(ok)*100:.2f} US-cent per skanning ({len(ok)} st)")
open(f'{OUT}/rapport.md', 'w').write('\n'.join(L)); print('\n'.join(L))
