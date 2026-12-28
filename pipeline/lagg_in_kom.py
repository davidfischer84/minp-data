"""Lägger in nybyggd kommundata i den publicerade mappen. Användning: python lagg_in_kom.py KOM PUB
En kommun byts bara ut om den nya datan ser rimlig ut (minst 60 % så många regler som förra gången). Resten behåller sin gamla data och skrivs till brister.txt."""
import sys, os, json, glob, shutil
KOM, PUB = sys.argv[1:3]; os.makedirs(f'{PUB}/kom', exist_ok=True); HER = os.path.dirname(os.path.abspath(__file__))
k = json.load(open(os.path.join(HER, 'kommuner.json'))); nya = []; brister = []
for f in sorted(glob.glob(f'{KOM}/*.json')):
    kod = os.path.basename(f)[:4]; d = json.load(open(f)); mal = f'{PUB}/kom/{kod}.json'; namn = k.get(kod, ['?'])[0]
    forr = len(json.load(open(mal))['rules']) if os.path.exists(mal) else 0
    if d['stats']['segs'] <= 20: brister.append((namn, f"för lite data ({d['stats']['segs']} sträckor)")); continue
    if len(d['rules']) < .6 * forr: brister.append((namn, f"bara {len(d['rules'])} regler mot {forr} förra gången, behåller den gamla datan")); continue
    shutil.copy(f, mal); nya.append(f'{namn} {forr}→{len(d["rules"])}')
idx = {}
for f in glob.glob(f'{PUB}/kom/*.json'):
    if f.endswith('index.json'): continue
    d = json.load(open(f)); kod = os.path.basename(f)[:4]
    idx[kod] = {'namn': k.get(kod, ['?'])[0], 'updated': d['updated'], **d['stats'], 'fee': sum(1 for r in d['rules'] if r.get('fee'))}
json.dump(idx, open(f'{PUB}/kom/index.json', 'w'), ensure_ascii=False, indent=1)
open('brister.txt', 'a', encoding='utf-8').write(''.join(f'{a}: {b}\n' for a, b in brister))
print('nya', len(nya), '|', ', '.join(nya)); open('nya.txt', 'w').write(str(len(nya)))
