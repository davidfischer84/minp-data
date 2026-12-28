"""Bygger kartdata för alla kommuner vars föreskrifter finns i MAPP (rdt_<kod>.xml.gz). Användning: python bygg_alla_kom.py MAPP DATAKATALOG UTMAPP
Vägnätet hämtas från Lastkajen ett län i taget. Går ett läns vägnät inte att hämta hoppas länet över och resten byggs ändå.
Det som fattas skrivs till brister.txt, en rad per kommun, så att körningen kan säga till i slutet."""
import sys, os, json, shutil, subprocess, time
MAPP, DK, UT = sys.argv[1:4]; os.makedirs(UT, exist_ok=True); HER = os.path.dirname(os.path.abspath(__file__)); TMP = os.environ.get('NVDB_TMP', '/tmp/nvdb')
PAUS = [float(x) for x in os.environ.get('NVDB_PAUS', '60,240').split(',')]
k = json.load(open(os.path.join(HER, 'kommuner.json'))); only = [x.strip() for x in os.environ.get('ONLY', '').split(',') if x.strip()]
brister = []; lan = {}
for kod, v in k.items():
    if not v[1] or (only and kod not in only): continue
    if os.path.exists(f'{MAPP}/rdt_{kod}.xml.gz'): lan.setdefault(v[2] if len(v) > 2 else 'Stockholms län', []).append(kod)
    else: brister.append((v[0], 'föreskrifterna gick inte att hämta')); print('saknas', v[0], flush=True)
def vagnat(l):
    for n in range(len(PAUS) + 1):
        shutil.rmtree(TMP, ignore_errors=True)
        r = subprocess.run([sys.executable, os.path.join(HER, 'get_nvdb.py'), TMP, l], capture_output=True, text=True)
        rad = r.stdout.strip().splitlines(); fel = r.stderr.strip().splitlines()
        for x in fel:
            if x.startswith(l + ':'): print('  ' + x[:500], flush=True)   # get_nvdb berättar när zip-filen är trasig
        if r.returncode == 0 and rad: return rad[-1]
        print(f'vägnätet för {l}, försök {n + 1}: {(fel or ["inget svar"])[-1][:300]}', flush=True)
        if r.returncode == 3: return None   # filen är trasig på Lastkajen, samma fel kommer tillbaka
        if n < len(PAUS): time.sleep(PAUS[n])
    return None
for l, kods in lan.items():
    print('== vägnät för', l, kods, flush=True)
    gpkg = vagnat(l)
    if gpkg is None:
        brister += [(k[c][0], f'vägnätet för {l} gick inte att hämta') for c in kods]; continue
    for kod in kods:
        r = subprocess.run([sys.executable, '-W', 'ignore', os.path.join(HER, 'build_kom.py'), f'{MAPP}/rdt_{kod}.xml.gz', DK, gpkg, kod, f'{UT}/{kod}.json', str(k[kod][1])])
        if r.returncode:
            brister.append((k[kod][0], 'kartdatan gick inte att bygga')); print('FEL', k[kod][0], flush=True)
            if os.path.exists(f'{UT}/{kod}.json'): os.remove(f'{UT}/{kod}.json')
shutil.rmtree(TMP, ignore_errors=True)
open('brister.txt', 'w', encoding='utf-8').write(''.join(f'{a}: {b}\n' for a, b in brister))
print('byggda', len(os.listdir(UT)), 'saknas', len(brister))
