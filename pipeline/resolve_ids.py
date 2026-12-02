"""Slår upp RDT:s kommun-id (BerörKommunId) ur datakatalogen för poster i kommuner.json som har id 0.

Användning: python resolve_ids.py pipeline/kommuner.json
Katalogen har kodlistor som <code>N</code><description>Namn</description>. Samma namn kan finnas i flera listor
(ort, län), så för varje stad väljs den träff som ligger närmast kommunlistan, som hittas via de kända
posterna 172=Göteborg och 23=Huddinge. Skriver tillbaka id:n till filen.
"""
import json, re, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap

path = sys.argv[1]
kom = json.load(open(path))
todo = {k: v for k, v in kom.items() if not v[1]}
if not todo:
    print('inga id att slå upp'); sys.exit(0)
dk = soap('HamtaDataKatalog')
print('katalog', len(dk), 'tecken')

def pairs(name):
    n = re.escape(name); out = []
    for m in re.finditer(r'<code>\s*(\d+)(?:\.0+)?\s*</code>\s*<description>\s*(?:\d+;)?' + n + r'\s*</description>', dk): out.append((m.start(), m.group(1)))
    for m in re.finditer(r'<description>\s*(?:\d+;)?' + n + r'\s*</description>\s*<code>\s*(\d+)(?:\.0+)?\s*</code>', dk): out.append((m.start(), m.group(1)))
    return sorted(out)

anch = {'Göteborg': '172', 'Huddinge': '23'}
pos = []
for nm, code in anch.items():
    h = pairs(nm); print('ankare', nm, h[:6])
    pos += [p for p, c in h if c == code]
if len(pos) < 2:
    i = dk.find('Göteborg'); print('sammanhang:', dk[max(0, i - 300):i + 200] if i >= 0 else 'Göteborg finns inte i katalogen')
    sys.exit('hittade inte kommunlistan (23=Huddinge, 172=Göteborg)')
center = sum(pos) / len(pos)
bad = False
for kod, v in todo.items():
    h = pairs(v[0]); print(v[0], h)
    if not h:
        print('FEL: ingen träff för', v[0]); bad = True; continue
    p, c = min(h, key=lambda x: abs(x[0] - center))
    if abs(p - center) > 60000:
        print('FEL: närmaste träff för', v[0], 'ligger för långt från kommunlistan'); bad = True; continue
    kom[kod][1] = int(c); print('=>', v[0], kod, c)
if bad: sys.exit(1)
json.dump(kom, open(path, 'w'), ensure_ascii=False)
