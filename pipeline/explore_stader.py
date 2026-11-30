"""Tillfälligt: hitta RDT-kommun-id, antal föreskriftsdelar och NVDB-paket för nya städer."""
import sys, os, re, json
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap, transaction
import lastkajen as lk
out = sys.argv[1]; res = {}
dk = soap('HamtaDataKatalog')
open(os.path.join(out, 'dk_size.txt'), 'w').write(str(len(dk)))
NAMES = ['Göteborg', 'Malmö', 'Uppsala', 'Linköping', 'Stockholm', 'Solna']
ctxs = {}
for w in ['Götebor', 'Nacka', 'Malmö', 'Linköping', 'Uppsala']:
    ctxs[w] = [dk[max(0, m.start() - 300):m.start() + 120] for m in re.finditer(w, dk)][:6]
json.dump(ctxs, open(os.path.join(out, 'ctx.json'), 'w'), ensure_ascii=False, indent=1)
for name in NAMES:
    hits = set()
    for m in re.finditer(r'<code>(\d+)</code>\s*<description>' + re.escape(name) + r'</description>', dk):
        hits.add(m.group(1))
    for m in re.finditer(r'<description>' + re.escape(name) + r'</description>\s*<code>(\d+)</code>', dk):
        hits.add(m.group(1))
    i = dk.find('>' + name + '<'); ctx = dk[max(0, i - 400):i + 200] if i >= 0 else ''
    res[name] = {'codes': sorted(hits), 'ctx': ctx}
def count(kom):
    p = [('DatakatalogVersionNummer', 35), ('EndastSaknarStruVna', 0), ('BifogaDokument', 0), ('BerörLänId', -1), ('BerörKommunId', kom), ('BerörOrtId', -1),
         ('PubliceradeAvBeslutsmyndighetTypId', -1), ('PubliceradeAvBeslutsmyndighetId', -1), ('PubliceradeAvSkaTasMed', 1),
         ('BeteckningBeslutsmyndighetKod', ''), ('BeteckningÅr', -1), ('BeteckningLöpNr', ''),
         ('OmfattningAllaNuGällande', 1), ('OmfattningFörändringarSen', '2000-01-01T00:00:00'), ('DatakatalogVersionNummerFilter', -1)]
    r = soap('HamtaForeteelser', {'ssXml': transaction('BeräknaAntalSökDelresultat', p)})
    m = re.search(r'AntalS.kDelresultat</tag>\s*<value>(\d+)', r); return int(m.group(1)) if m else r[:300]
for name in ['Göteborg', 'Malmö', 'Uppsala', 'Linköping']:
    for c in res[name]['codes'][:3]:
        try: res[name].setdefault('delar', {})[c] = count(int(c))
        except Exception as e: res[name].setdefault('delar', {})[c] = str(e)[:200]
tok = lk.login()
res['paket'] = [{'name': p.get('name'), 'id': p.get('id')} for p in lk.packages(tok) if 'län' in (p.get('name') or '')]
json.dump(res, open(os.path.join(out, 'stader.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: (v if k == 'paket' else {'codes': v['codes'], 'delar': v.get('delar')}) for k, v in res.items()}, ensure_ascii=False, indent=1))
