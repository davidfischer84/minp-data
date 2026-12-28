"""Hämtar alla gällande RDT-föreskrifter som berör en kommun. Användning: python fetch_rdt.py RDT_KOMMUNID UT.xml.gz"""
import sys, os, re, gzip, time, random, concurrent.futures as cf
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap, transaction
VANTA = float(os.environ.get('RDT_VANTA', 1500))  # så här länge (sekunder) väntar vi ut ett avbrott hos Transportstyrelsen innan vi ger upp
def forsok(fn, vad):
    """Kör fn tills den lyckas. 503, timeout och nätfel väntas ut (upp till VANTA sekunder), andra fel får fem försök."""
    t1 = time.time(); n = 0; annat = 0
    while True:
        try:
            return fn()
        except Exception as e:
            n += 1; tillf = not isinstance(e, RuntimeError) or str(e).startswith('SOAP-fel 5')
            if not tillf: annat += 1
            if annat >= 5 or time.time() - t1 > VANTA:
                raise SystemExit(f'{vad} misslyckades efter {n} försök och {round(time.time() - t1)} s: {str(e)[:300]}')
            if n in (1, 5) or n % 10 == 0: print(f'{vad}: försök {n} gav {str(e)[:120]!r}, väntar', flush=True)
            time.sleep(min(60, 5 * 2 ** (n - 1)) * random.uniform(.8, 1.2))
KOM, OUT = int(sys.argv[1]), sys.argv[2]
def params(extra):
    return [('DatakatalogVersionNummer', 35)] + extra + [
        ('EndastSaknarStruVna', 0), ('BifogaDokument', 0), ('BerörLänId', -1), ('BerörKommunId', KOM), ('BerörOrtId', -1),
        ('PubliceradeAvBeslutsmyndighetTypId', -1), ('PubliceradeAvBeslutsmyndighetId', -1), ('PubliceradeAvSkaTasMed', 1),
        ('BeteckningBeslutsmyndighetKod', ''), ('BeteckningÅr', -1), ('BeteckningLöpNr', ''),
        ('OmfattningAllaNuGällande', 1), ('OmfattningFörändringarSen', '2000-01-01T00:00:00'), ('DatakatalogVersionNummerFilter', -1)]
t0 = time.time()
def antal():
    r = soap('HamtaForeteelser', {'ssXml': transaction('BeräknaAntalSökDelresultat', params([]))})
    m = re.search(r'AntalS.kDelresultat</tag>\s*<value>(\d+)', r)
    if not m: raise RuntimeError('oväntat svar: ' + r[:300])
    return int(m.group(1))
n = forsok(antal, 'antal delar'); print('delar', n, flush=True)
def part(d):
    def hamta():
        x = soap('HamtaForeteelser', {'ssXml': transaction('HämtaSökDelresultat', params([('Delresultat', d), ('Koordinatsystem', 323), ('Längdsystem', 1)]))}, timeout=300)
        if '<value>Fel</value>' in x: raise RuntimeError(x[:500])
        return x
    return d, forsok(hamta, f'del {d}')
ex = cf.ThreadPoolExecutor(4)
try:
    with gzip.open(OUT, 'wt', encoding='utf-8') as f:
        for d, x in ex.map(part, range(1, n + 1)):
            f.write(f'<!-- DEL {d} -->\n{x}\n')
            if d % 100 == 0: print('del', d, round(time.time() - t0), 's', flush=True)
except BaseException as e:  # ge upp direkt, utan att vänta på resten av kön, och lämna ingen halv fil
    print(e, flush=True); ex.shutdown(wait=False, cancel_futures=True)
    if os.path.exists(OUT): os.remove(OUT)
    os._exit(1)
print('klart', n, 'delar', round(time.time() - t0), 's')
