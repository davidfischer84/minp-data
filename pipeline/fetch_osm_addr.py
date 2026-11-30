"""Hämtar adresser (gata + husnummer) för en kommun från OpenStreetMap via Overpass.

Användning: python fetch_osm_addr.py KOMMUNKOD KOMMUNNAMN UT_JSON

Samma format som Stockholms addr.json: {"Gatan": [["12", lon*1e5, lat*1e5], ...], ...}
Data © OpenStreetMap-bidragsgivare, ODbL.
"""
import json, re, sys, time, urllib.request, urllib.parse

kod, namn, dst = sys.argv[1], sys.argv[2], sys.argv[3]
MIRRORS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter',
           'https://overpass.private.coffee/api/interpreter']
gen = namn + ('' if namn.endswith('s') else 's')  # Göteborg -> Göteborgs kommun, Linköping -> Linköpings kommun
AREAS = [f'area["ref:scb"="{kod}"]["admin_level"="7"]', f'area["name"="{gen} kommun"]["admin_level"="7"]',
         f'area["name"="{namn} kommun"]["admin_level"="7"]']


def query(area):
    q = f'''[out:json][timeout:900];{area}->.a;
(node["addr:street"]["addr:housenumber"](area.a);way["addr:street"]["addr:housenumber"](area.a);relation["addr:street"]["addr:housenumber"](area.a););
out center tags qt;'''
    last = None
    for attempt in range(3):
        for url in MIRRORS:
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': q}).encode(),
                                             headers={'User-Agent': 'minp-data (support@minp.se)'})
                return json.loads(urllib.request.urlopen(req, timeout=1000).read())
            except Exception as e:
                last = e
                print('  försök misslyckades', url, str(e)[:150], flush=True)
                time.sleep(20)
    raise last


res = None
for a in AREAS:
    r = query(a)
    if len(r.get('elements', [])) > 200:
        res = r; print(namn, 'område:', a, flush=True); break
    print('  för få träffar med', a, len(r.get('elements', [])), flush=True)
if not res:
    print('::warning::Inga adresser för', namn); sys.exit(1)

out = {}
seen = set()
for e in res['elements']:
    t = e.get('tags', {})
    st = re.sub(r'\s+', ' ', t.get('addr:street', '')).strip()
    nr = re.sub(r'\s+', '', t.get('addr:housenumber', '')).upper()
    if not st or not nr or len(nr) > 12: continue
    if 'lat' in e: lat, lon = e['lat'], e['lon']
    elif 'center' in e: lat, lon = e['center']['lat'], e['center']['lon']
    else: continue
    # flera husnummer i samma tagg: "12;14" eller "12,14"
    for n in re.split(r'[;,]', nr):
        if not n or (st, n) in seen: continue
        seen.add((st, n))
        out.setdefault(st, []).append([n, round(lon * 1e5), round(lat * 1e5)])

num = lambda s: (int(m.group()) if (m := re.match(r'\d+', s)) else 10**6, s)
for st in out: out[st].sort(key=lambda a: num(a[0]))
json.dump(dict(sorted(out.items())), open(dst, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(namn, len(out), 'gator', len(seen), 'adresser', flush=True)
