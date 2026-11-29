import sys, os, gzip, re, traceback
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap, transaction
out = sys.argv[1]
KOM = 36  # Solna
def params(extra, alla=1):
    return [('DatakatalogVersionNummer', 35)] + extra + [
        ('EndastSaknarStruVna', 0), ('BifogaDokument', 0), ('BerörLänId', -1), ('BerörKommunId', KOM), ('BerörOrtId', -1),
        ('PubliceradeAvBeslutsmyndighetTypId', -1), ('PubliceradeAvBeslutsmyndighetId', -1), ('PubliceradeAvSkaTasMed', 1),
        ('BeteckningBeslutsmyndighetKod', ''), ('BeteckningÅr', -1), ('BeteckningLöpNr', ''),
        ('OmfattningAllaNuGällande', alla), ('OmfattningFörändringarSen', '2000-01-01T00:00:00'), ('DatakatalogVersionNummerFilter', -1)]
log = open(os.path.join(out, 'log.txt'), 'w')
variants = {
  'plain': lambda: transaction('BeräknaAntalSökDelresultat', params([])),
  'xmldecl': lambda: '<?xml version="1.0" encoding="utf-8"?>' + transaction('BeräknaAntalSökDelresultat', params([])),
  'ns_secure': lambda: transaction('BeräknaAntalSökDelresultat', params([])).replace('<CR_ChangeTransaction>', '<CR_ChangeTransaction xmlns="http://www.vv.se/rdt/secure/">'),
  'ns_rdt': lambda: transaction('BeräknaAntalSökDelresultat', params([])).replace('<CR_ChangeTransaction>', '<CR_ChangeTransaction xmlns="http://www.vv.se/rdt/">'),
  'utan_filter_ver': lambda: transaction('BeräknaAntalSökDelresultat', [p for p in params([]) if p[0] != 'DatakatalogVersionNummerFilter']),
}
ok = None
for k, f in variants.items():
    try:
        r = soap('HamtaForeteelser', {'ssXml': f()})
        log.write(f'== {k} OK\n{r[:3000]}\n'); ok = ok or (k, f, r)
    except Exception as e:
        log.write(f'== {k} FEL\n{e}\n')
log.flush()
if ok:
    k, f, r = ok
    n = re.search(r'AntalS.kDelresultat</tag>\s*<value>(\d+)', r)
    n = int(n.group(1)) if n else 1
    log.write(f'antal delresultat {n}\n')
    try:
        q = f().replace('BeräknaAntalSökDelresultat', 'HämtaSökDelresultat')
        q = q.replace('<transactionInformation><tag>EndastSaknarStruVna', '<transactionInformation><tag>Delresultat</tag><value>1</value></transactionInformation><transactionInformation><tag>Koordinatsystem</tag><value>323</value></transactionInformation><transactionInformation><tag>Längdsystem</tag><value>1</value></transactionInformation><transactionInformation><tag>EndastSaknarStruVna')
        r = soap('HamtaForeteelser', {'ssXml': q}, timeout=600)
        gzip.open(os.path.join(out, 'part1.xml.gz'), 'wt', encoding='utf-8').write(r)
        open(os.path.join(out, 'part1_head.txt'), 'w').write(r[:40000])
        log.write(f'del 1: {len(r)} tecken\n')
    except Exception as e:
        log.write(f'del 1 FEL {e}\n')
