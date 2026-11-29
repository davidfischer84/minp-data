"""Natthämtning: alla RDT-föreskrifter för Solna + NVDB-geometri för de vägsträckor de pekar på."""
import sys, os, re, gzip, json, time, zipfile, glob, sqlite3, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap, transaction
import lastkajen as lk
out = sys.argv[1]; KOM = 36; KOMKOD = '0184'
log = open(os.path.join(out, 'log.txt'), 'w')
def p(*a): print(*a, file=log, flush=True); print(*a, flush=True)
def params(extra):
    return [('DatakatalogVersionNummer', 35)] + extra + [
        ('EndastSaknarStruVna', 0), ('BifogaDokument', 0), ('BerörLänId', -1), ('BerörKommunId', KOM), ('BerörOrtId', -1),
        ('PubliceradeAvBeslutsmyndighetTypId', -1), ('PubliceradeAvBeslutsmyndighetId', -1), ('PubliceradeAvSkaTasMed', 1),
        ('BeteckningBeslutsmyndighetKod', ''), ('BeteckningÅr', -1), ('BeteckningLöpNr', ''),
        ('OmfattningAllaNuGällande', 1), ('OmfattningFörändringarSen', '2000-01-01T00:00:00'), ('DatakatalogVersionNummerFilter', -1)]
t0 = time.time()
r = soap('HamtaForeteelser', {'ssXml': transaction('BeräknaAntalSökDelresultat', params([]))})
n = int(re.search(r'AntalS.kDelresultat</tag>\s*<value>(\d+)', r).group(1)); p('delar', n)
def part(d):
    for tr in range(4):
        try:
            return d, soap('HamtaForeteelser', {'ssXml': transaction('HämtaSökDelresultat', params([('Delresultat', d), ('Koordinatsystem', 323), ('Längdsystem', 1)]))}, timeout=300)
        except Exception as e:
            time.sleep(5 * (tr + 1)); err = e
    return d, 'FEL ' + str(err)[:300]
parts = {}
with cf.ThreadPoolExecutor(4) as ex:
    for d, x in ex.map(part, range(1, n + 1)):
        parts[d] = x
        if d % 50 == 0: p('del', d, round(time.time() - t0), 's')
fel = [d for d, x in parts.items() if x.startswith('FEL')]; p('fel', len(fel), fel[:10])
with gzip.open(os.path.join(out, 'solna_rdt_raw.xml.gz'), 'wt', encoding='utf-8') as f:
    for d in sorted(parts): f.write(f'<!-- DEL {d} -->\n' + parts[d] + '\n')
ids = set()
for x in parts.values(): ids.update(re.findall(r'locationInstance uuidref="([^"]+)"', x))
types = {}
for x in parts.values():
    for t in re.findall(r'typeOf uuidref="RDT_DK;\d+;(Trafikregeltyp\d+);', x): types[t] = types.get(t, 0) + 1
p('vägsträckor', len(ids), 'typer', sorted(types.items(), key=lambda kv: -kv[1])[:30], 'tid', round(time.time() - t0))
# NVDB-geometri
from shapely import wkb
from pyproj import Transformer
tok = lk.login(); pk = [x for x in lk.packages(tok) if x.get('name') == 'Stockholms län'][0]
fn = [f['name'] for f in lk.files(tok, pk['id']) if f['name'].lower().endswith('geopackage.zip')][0]
os.makedirs('/tmp/nvdb', exist_ok=True); lk.download(tok, pk['id'], fn, '/tmp/nvdb/f.zip')
zipfile.ZipFile('/tmp/nvdb/f.zip').extractall('/tmp/nvdb'); os.remove('/tmp/nvdb/f.zip')
g = glob.glob('/tmp/nvdb/**/*.gpkg', recursive=True)[0]; c = sqlite3.connect(g)
cols = [r[1] for r in c.execute('pragma table_info("Net_VAG_Link")')]; p('Net_VAG_Link kolumner', cols)
p('exempel', [(k, v if not isinstance(v, bytes) else len(v)) for k, v in zip(cols, c.execute('select * from Net_VAG_Link limit 1').fetchone())])
p('srs', c.execute("select srs_id from gpkg_geometry_columns where table_name='Net_VAG_Link'").fetchall())
idcol = next((k for k in cols if k.upper() in ('ELEMENT_ID', 'LINK_ID', 'OID', 'ROUTE_ID')), None); p('id-kolumn', idcol)
tr = Transformer.from_crs(3006, 4326, always_xy=True)
def gp(b):
    flags = b[3]; env = (flags >> 1) & 7; off = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env]
    return wkb.loads(bytes(b[off:]))
feats = []; found = set()
q = ','.join('?' * len(ids))
for row in c.execute(f'select "{idcol}", geom from Net_VAG_Link where "{idcol}" in ({q})', list(ids)):
    gm = gp(row[1]); coords = [tr.transform(x, y) for x, y, *_ in gm.coords] if gm.geom_type == 'LineString' else []
    found.add(row[0]); feats.append({'type': 'Feature', 'properties': {'id': row[0]}, 'geometry': {'type': 'LineString', 'coordinates': [[round(a, 6), round(b, 6)] for a, b in coords]}})
p('geometri hittad för', len(found), 'av', len(ids))
# gatunamn per element (för visning)
gn = {}
try:
    for eid, name in c.execute(f'select ELEMENT_ID, Gatunamn from NVDB_DK_O_20_Gatunamn where ELEMENT_ID in ({q})', list(ids)): gn[eid] = name
except Exception as e: p('gatunamn fel', e)
for f in feats: f['properties']['gata'] = gn.get(f['properties']['id'])
with gzip.open(os.path.join(out, 'solna_links.geojson.gz'), 'wt', encoding='utf-8') as f:
    json.dump({'type': 'FeatureCollection', 'features': feats}, f, ensure_ascii=False)
p('klart', round(time.time() - t0), 's')
