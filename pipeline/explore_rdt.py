import sys, os, gzip, re
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap, transaction
out = sys.argv[1]
KOM = 36  # Solna
def params(extra):
    return [('DatakatalogVersionNummer', 35)] + extra + [
        ('EndastSaknarStruVna', 0), ('BifogaDokument', 0), ('BerörLänId', -1), ('BerörKommunId', KOM), ('BerörOrtId', -1),
        ('PubliceradeAvBeslutsmyndighetTypId', -1), ('PubliceradeAvBeslutsmyndighetId', -1), ('PubliceradeAvSkaTasMed', 1),
        ('BeteckningBeslutsmyndighetKod', ''), ('BeteckningÅr', -1), ('BeteckningLöpNr', ''),
        ('OmfattningAllaNuGällande', 1), ('OmfattningFörändringarSen', '2000-01-01T00:00:00'), ('DatakatalogVersionNummerFilter', -1)]
r = soap('HamtaForeteelser', {'ssXml': transaction('BeräknaAntalSökDelresultat', params([]))})
open(os.path.join(out, 'count.xml'), 'w').write(r)
print(r[:2000])
n = re.search(r'AntalS.kDelresultat</tag>\s*<value>(\d+)', r)
n = int(n.group(1)) if n else 1
open(os.path.join(out, 'n.txt'), 'w').write(str(n))
for d in range(1, min(n, 3) + 1):
    r = soap('HamtaForeteelser', {'ssXml': transaction('HämtaSökDelresultat', params([('Delresultat', d), ('Koordinatsystem', 323), ('Längdsystem', 1)]))}, timeout=600)
    gzip.open(os.path.join(out, f'part{d}.xml.gz'), 'wt', encoding='utf-8').write(r)
    if d == 1: open(os.path.join(out, 'part1_head.txt'), 'w').write(r[:30000])
    print(d, len(r))
