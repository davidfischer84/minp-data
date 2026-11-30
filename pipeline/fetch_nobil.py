"""Hämtar NOBIL:s datadump för Sverige och bygger laddstationsfilerna.

Användning: NOBIL_API_KEY=... python fetch_nobil.py UT_KATALOG [FÖRRA_LADD_INDEX]

Om nyckeln saknas eller hämtningen ser trasig ut lämnas UT_KATALOG orörd (exit 0 med varning),
så att förra veckans/nattens filer ligger kvar.
"""
import json, os, subprocess, sys, urllib.request, urllib.parse

out = sys.argv[1]
prev = sys.argv[2] if len(sys.argv) > 2 else ''
key = os.environ.get('NOBIL_API_KEY', '').strip()
if not key:
    print('::warning::NOBIL_API_KEY saknas, behåller förra laddstationsfilerna'); sys.exit(0)

q = urllib.parse.urlencode({'apikey': key, 'countrycode': 'SWE', 'format': 'json', 'file': 'false'})
raw = None
for base in ('https://nobil.no/api/server/datadump.php', 'https://www.nobil.no/api/server/datadump.php'):
    try:
        req = urllib.request.Request(base + '?' + q, headers={'User-Agent': 'minp-data (support@minp.se)'})
        raw = urllib.request.urlopen(req, timeout=300).read().decode('utf-8-sig')
        d = json.loads(raw)
        if len(d.get('chargerstations', [])) > 3000: break
        print('::warning::för få stationer från', base, len(d.get('chargerstations', [])))
        raw = None
    except Exception as e:
        print('::warning::NOBIL-hämtning misslyckades från', base, str(e)[:200]); raw = None
if not raw:
    sys.exit(0)

tmp = '/tmp/nobil_out'
os.makedirs(tmp, exist_ok=True)
open('/tmp/nobil.json', 'w', encoding='utf-8').write(raw)
subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), 'build_nobil.py'), '/tmp/nobil.json', tmp], check=True)

idx = json.load(open(os.path.join(tmp, 'ladd', 'index.json')))
old = json.load(open(prev)) if prev and os.path.exists(prev) else {}
bad = [f"{k}: {v['n']} mot {old[k]['n']}" for k, v in old.items() if k in idx and idx[k]['n'] < 0.8 * v['n']]
bad += [f'{k} saknas' for k in old if k not in idx]
if bad or idx.get('01', {}).get('n', 0) < 1500:
    print('::warning::Laddstationerna ser trasiga ut, behåller förra:', bad); sys.exit(0)

os.makedirs(os.path.join(out, 'ladd'), exist_ok=True)
for f in os.listdir(os.path.join(tmp, 'ladd')):
    os.replace(os.path.join(tmp, 'ladd', f), os.path.join(out, 'ladd', f))
os.replace(os.path.join(tmp, 'ladd.json'), os.path.join(out, 'ladd.json'))
print('Laddstationer uppdaterade')
