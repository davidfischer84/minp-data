"""Slår upp RDT:s kommun-id (BerörKommunId) ur datakatalogen för poster i kommuner.json som har id 0.

Användning: python resolve_ids.py pipeline/kommuner.json
Kommun-listan i katalogen hittas genom att leta efter kodlistan där 23=Huddinge och 172=Göteborg
(kända id), så att inte län- eller ortlistor råkar användas. Skriver tillbaka id:n till filen.
"""
import json, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap

path = sys.argv[1]
kom = json.load(open(path))
todo = {k: v for k, v in kom.items() if not v[1]}
if not todo:
    print('inga id att slå upp'); sys.exit(0)
xml = soap('HamtaDataKatalog')
import xml.etree.ElementTree as ET
root = ET.fromstring(xml.encode('utf-8'))
domains = {}
for e in root.iter():
    vals = {}
    for vv in e.iter('FT_ValidEnumeration'):
        c = vv.findtext('code'); d = vv.findtext('description')
        if c is not None: vals[c.strip()] = (d or '').strip()
    if vals and e.get('id'): domains[e.get('id')] = vals
cand = [d for d, v in domains.items() if v.get('23') == 'Huddinge' and v.get('172') == 'Göteborg']
if not cand:
    sys.exit('hittade ingen kommunlista i katalogen (23=Huddinge, 172=Göteborg)')
lst = domains[cand[0]]
# kontrollera mot kända poster
for kod, v in kom.items():
    if v[1] and lst.get(str(v[1])) not in (None, v[0]):
        print('VARNING: id', v[1], 'är', lst.get(str(v[1])), 'i katalogen men', v[0], 'i kommuner.json')
byname = {}
for c, n in lst.items(): byname.setdefault(n, []).append(c)
bad = False
for kod, v in todo.items():
    hits = byname.get(v[0], [])
    if len(hits) != 1:
        print('FEL:', v[0], 'gav', hits, '— liknande:', [(c, n) for c, n in lst.items() if v[0][:4].lower() in n.lower()][:5]); bad = True; continue
    kom[kod][1] = int(hits[0]); print(v[0], kod, '->', hits[0])
if bad: sys.exit(1)
json.dump(kom, open(path, 'w'), ensure_ascii=False)
