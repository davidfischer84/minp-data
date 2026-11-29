import sys, os, re, gzip
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap
out = sys.argv[1]
dk = soap('HamtaDataKatalog')
gzip.open(os.path.join(out, 'datakatalog.xml.gz'), 'wt', encoding='utf-8').write(dk)
open(os.path.join(out, 'dk_head.txt'), 'w').write(dk[:6000])
snip = []
for w in ['Solna', 'Sundbyberg', 'Nacka', 'Lidingö', 'Huddinge', 'Haninge', 'Stockholms län', 'SWEREF', 'WGS', 'Koordinatsystem', 'Längdsystem', 'meter', 'version', 'Version']:
    for m in list(re.finditer(re.escape(w), dk))[:4]:
        snip.append(f'=== {w} @ {m.start()}\n' + dk[max(0, m.start() - 600): m.start() + 400])
open(os.path.join(out, 'dk_snips.txt'), 'w').write('\n\n'.join(snip))
print(len(dk))
