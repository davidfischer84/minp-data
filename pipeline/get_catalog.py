import sys, os, time
sys.path.insert(0, os.path.dirname(__file__))
from rdt_client import soap
for i in range(5):
    try:
        x = soap('HamtaDataKatalog'); break
    except Exception as e:
        print('försök', i + 1, 'misslyckades:', str(e)[:120], flush=True); time.sleep(15 * (i + 1))
else:
    raise SystemExit('Kunde inte hämta datakatalogen')
open(sys.argv[1], 'w', encoding='utf-8').write(x)
