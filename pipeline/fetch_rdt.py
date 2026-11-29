"""Hämtar alla gällande RDT-föreskrifter som berör en kommun. Användning: python fetch_rdt.py RDT_KOMMUNID UT.xml.gz"""
import sys, os, re, gzip, time, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap, transaction
KOM, OUT = int(sys.argv[1]), sys.argv[2]
def params(extra):
    return [('DatakatalogVersionNummer', 35)] + extra + [
        ('EndastSaknarStruVna', 0), ('BifogaDokument', 0), ('BerörLänId', -1), ('BerörKommunId', KOM), ('BerörOrtId', -1),
        ('PubliceradeAvBeslutsmyndighetTypId', -1), ('PubliceradeAvBeslutsmyndighetId', -1), ('PubliceradeAvSkaTasMed', 1),
        ('BeteckningBeslutsmyndighetKod', ''), ('BeteckningÅr', -1), ('BeteckningLöpNr', ''),
        ('OmfattningAllaNuGällande', 1), ('OmfattningFörändringarSen', '2000-01-01T00:00:00'), ('DatakatalogVersionNummerFilter', -1)]
t0 = time.time()
r = soap('HamtaForeteelser', {'ssXml': transaction('BeräknaAntalSökDelresultat', params([]))})
n = int(re.search(r'AntalS.kDelresultat</tag>\s*<value>(\d+)', r).group(1)); print('delar', n, flush=True)
def part(d):
    err = None
    for tr in range(5):
        try:
            x = soap('HamtaForeteelser', {'ssXml': transaction('HämtaSökDelresultat', params([('Delresultat', d), ('Koordinatsystem', 323), ('Längdsystem', 1)]))}, timeout=300)
            if '<value>Fel</value>' in x: raise RuntimeError(x[:500])
            return d, x
        except Exception as e:
            err = e; time.sleep(5 * (tr + 1))
    raise SystemExit(f'del {d} misslyckades: {err}')
with gzip.open(OUT, 'wt', encoding='utf-8') as f, cf.ThreadPoolExecutor(4) as ex:
    for d, x in ex.map(part, range(1, n + 1)):
        f.write(f'<!-- DEL {d} -->\n{x}\n')
        if d % 100 == 0: print('del', d, round(time.time() - t0), 's', flush=True)
print('klart', n, 'delar', round(time.time() - t0), 's')
