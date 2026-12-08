"""Bygger near/<kod>.json för kommunerna ur OSM (Geofabrik-utdrag, filtrerat med osmium).

Användning: python build_osm_near.py KOMMUNGRÄNSER.geojson VÄGAR.osm.pbf KOMMUNER.json UTKATALOG [KODER,...]

Samma format som Stockholms near.json: [[typ, lon*1e5, lat*1e5], ...]
  typ 0 = övergångsställe (highway=crossing, utom omarkerade)
  typ 1 = busshållplats (highway=bus_stop)
  typ 2 = plankorsning (railway=level_crossing)
  typ 3 = korsning: nod där bilvägar möts (minst tre vägändar/genomgångar, dvs. grad >= 3)
Utfarter och servicevägar räknas inte som korsningar.
Data © OpenStreetMap-bidragsgivare, ODbL.
"""
import json, sys, os
import osmium
from shapely.geometry import shape, Point
from shapely.prepared import prep

bpath, ppath, kpath, out = sys.argv[1:5]
kom = json.load(open(kpath))
only = set(sys.argv[5].split(',')) if len(sys.argv) > 5 and sys.argv[5] else set(kom)
only.discard('0180')  # Stockholm har egen near.json
os.makedirs(out, exist_ok=True)

polys = {}
feats = json.load(open(bpath))['features']
for f in feats:
    p = f.get('properties') or {}
    ref = str(p.get('ref:scb') or '')
    if ref in only and str(p.get('admin_level')) == '7':
        g = shape(f['geometry'])
        if ref not in polys or g.area > polys[ref][0].area:
            polys[ref] = (g, prep(g), g.bounds)
for f in feats:
    p = f.get('properties') or {}
    for kod in only - set(polys):
        n = kom[kod][0]
        if str(p.get('admin_level')) == '7' and p.get('name') in (n + ' kommun', n + 's kommun'):
            g = shape(f['geometry']); polys[kod] = (g, prep(g), g.bounds)
print('kommungränser:', len(polys), 'saknas:', sorted(only - set(polys)), flush=True)
if not polys: sys.exit(0)

M = 0.002  # marginal i grader
X0 = min(b[0] for _, _, b in polys.values()) - M; Y0 = min(b[1] for _, _, b in polys.values()) - M
X1 = max(b[2] for _, _, b in polys.values()) + M; Y1 = max(b[3] for _, _, b in polys.values()) + M
BOXES = [(b[0] - M, b[1] - M, b[2] + M, b[3] + M) for _, _, b in polys.values()]
def inbox(x, y):
    if not (X0 <= x <= X1 and Y0 <= y <= Y1): return False
    return any(a <= x <= c and b <= y <= d for a, b, c, d in BOXES)

ROADS = {'motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential',
         'living_street', 'road', 'motorway_link', 'trunk_link', 'primary_link', 'secondary_link',
         'tertiary_link', 'pedestrian'}
NO_XING = {'unmarked', 'no', 'informal'}

class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.deg = {}; self.loc = {}; self.pts = []
    def node(self, n):
        t = n.tags
        if not n.location.valid(): return
        x, y = n.location.lon, n.location.lat
        if not inbox(x, y): return
        typ = None
        if t.get('highway') == 'crossing' and t.get('crossing') not in NO_XING: typ = 0
        elif t.get('highway') == 'bus_stop': typ = 1
        elif t.get('railway') == 'level_crossing': typ = 2
        if typ is not None: self.pts.append((typ, x, y))
    def way(self, w):
        if w.tags.get('highway') not in ROADS or w.tags.get('area') == 'yes': return
        nd = w.nodes
        if len(nd) < 2: return
        try:
            l0 = nd[0].location; l1 = nd[len(nd) // 2].location
            if not (inbox(l0.lon, l0.lat) or inbox(l1.lon, l1.lat)): return
        except Exception:
            return
        last = len(nd) - 1
        for i, r in enumerate(nd):
            ref = r.ref
            v = self.deg.get(ref, 0) + (1 if i in (0, last) else 2)
            self.deg[ref] = v
            if v >= 3 and ref not in self.loc and r.location.valid():
                self.loc[ref] = (r.location.lon, r.location.lat)

h = H()
h.apply_file(ppath, locations=True, idx='flex_mem')
for ref, (x, y) in h.loc.items():
    if h.deg.get(ref, 0) >= 3: h.pts.append((3, x, y))
print('punkter i rutorna:', len(h.pts), 'korsningsnoder:', len(h.loc), flush=True)

res = {k: [] for k in polys}
for typ, x, y in h.pts:
    pt = None
    for k, (g, pg, b) in polys.items():
        if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
            pt = pt or Point(x, y)
            if pg.contains(pt):
                res[k].append([typ, round(x * 1e5), round(y * 1e5)]); break

idx = {}
for k, a in res.items():
    a = sorted({tuple(p) for p in a})
    json.dump([list(p) for p in a], open(os.path.join(out, k + '.json'), 'w'), separators=(',', ':'))
    c = [sum(1 for p in a if p[0] == t) for t in range(4)]
    idx[k] = {'namn': kom[k][0], 'overgang': c[0], 'buss': c[1], 'plan': c[2], 'korsning': c[3]}
    print(kom[k][0], idx[k], flush=True)
json.dump(idx, open(os.path.join(out, '_index.json'), 'w'), ensure_ascii=False, indent=1)
