"""Bygger addr/<kod>.json för kommunerna ur OSM-utdrag (Geofabrik + osmium export).

Användning: python build_osm_addr.py KOMMUNGRÄNSER.geojson ADRESSER.geojsonseq KOMMUNER.json UTKATALOG [KODER,...]

Samma format som Stockholms addr.json: {"Gatan": [["12", lon*1e5, lat*1e5], ...]}
Data © OpenStreetMap-bidragsgivare, ODbL.
"""
import json, re, sys, os
from shapely.geometry import shape, Point
from shapely.prepared import prep

bpath, apath, kpath, out = sys.argv[1:5]
kom = json.load(open(kpath))
only = set(sys.argv[5].split(',')) if len(sys.argv) > 5 and sys.argv[5] else set(kom)
os.makedirs(out, exist_ok=True)

polys = {}
for f in json.load(open(bpath))['features']:
    p = f.get('properties') or {}
    ref = str(p.get('ref:scb') or '')
    if ref in only and str(p.get('admin_level')) == '7':
        g = shape(f['geometry'])
        if ref not in polys or g.area > polys[ref][0].area:
            polys[ref] = (g, prep(g), g.bounds)
# reserv: namn "Göteborgs kommun"
for f in json.load(open(bpath))['features']:
    p = f.get('properties') or {}
    for kod in only - set(polys):
        n = kom[kod][0]
        if str(p.get('admin_level')) == '7' and p.get('name') in (n + ' kommun', n + 's kommun'):
            g = shape(f['geometry']); polys[kod] = (g, prep(g), g.bounds)
print('kommungränser:', len(polys), 'saknas:', sorted(only - set(polys)), flush=True)

res = {k: {} for k in polys}
seen = {k: set() for k in polys}
n = 0
with open(apath, encoding='utf-8') as fh:
    for line in fh:
        line = line.strip().lstrip('\x1e')
        if not line: continue
        f = json.loads(line); p = f.get('properties') or {}
        st = re.sub(r'\s+', ' ', p.get('addr:street') or '').strip()
        nr = re.sub(r'\s+', '', p.get('addr:housenumber') or '').upper()
        if not st or not nr or len(nr) > 12: continue
        g = f.get('geometry')
        if not g: continue
        if g['type'] == 'Point': x, y = g['coordinates']
        else:
            c = shape(g).representative_point(); x, y = c.x, c.y
        pt = None
        for k, (geo, pg, b) in polys.items():
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                pt = pt or Point(x, y)
                if pg.contains(pt):
                    for nn in re.split(r'[;,]', nr):
                        if nn and (st, nn) not in seen[k]:
                            seen[k].add((st, nn)); res[k].setdefault(st, []).append([nn, round(x * 1e5), round(y * 1e5)])
                    n += 1
                    break

num = lambda s: (int(m.group()) if (m := re.match(r'\d+', s)) else 10**6, s)
for k, d in res.items():
    for st in d: d[st].sort(key=lambda a: num(a[0]))
    json.dump(dict(sorted(d.items())), open(os.path.join(out, k + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(kom[k][0], len(d), 'gator', len(seen[k]), 'adresser', flush=True)
print('totalt', n)
