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

# Kommunlistans område bestäms av alla kända kommuner (namn + id) i kommuner.json: träffar med rätt kod.
known = []
for kod, v in kom.items():
    if v[1]:
        known += [p for p, c in pairs(v[0]) if c == str(v[1])]
print('kända kommuner hittade:', len(known), 'av', sum(1 for v in kom.values() if v[1]))
if len(known) < 20:
    i = dk.find('Göteborg'); print('sammanhang:', dk[max(0, i - 300):i + 200] if i >= 0 else 'Göteborg finns inte i katalogen')
    sys.exit('hittade inte kommunlistan')
lo, hi = min(known) - 1500, max(known) + 1500
print('kommunlistan ligger mellan tecken', lo, 'och', hi)
bad = False
for kod, v in todo.items():
    h = [(p, c) for p, c in pairs(v[0]) if lo <= p <= hi]
    print(v[0], 'träffar i kommunlistan:', h, '(alla:', pairs(v[0]), ')')
    if len(h) != 1:
        print('FEL: förväntade exakt en träff för', v[0]); bad = True; continue
    kom[kod][1] = int(h[0][1]); print('=>', v[0], kod, h[0][1])
if bad: sys.exit(1)
json.dump(kom, open(path, 'w'), ensure_ascii=False)
