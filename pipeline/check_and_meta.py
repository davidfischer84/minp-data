"""Kontrollerar att ny data ser rimlig ut och skriver meta.json.
Användning: python check_and_meta.py RAWDIR OUTDIR [GAMMAL_META]
Avbryter (exit 1) om något lager har krympt kraftigt, så att trasig data aldrig publiceras.
"""
import datetime, json, os, sys

raw, out = sys.argv[1], sys.argv[2]
old = {}
if len(sys.argv) > 3 and os.path.exists(sys.argv[3]):
    old = json.load(open(sys.argv[3])).get('counts', {})

counts = json.load(open(os.path.join(raw, 'counts.json')))
segs = json.load(open(os.path.join(out, 'segs.json')))
counts['segs'] = len(segs['segs'])
counts['amp'] = len(json.load(open(os.path.join(out, 'amp.json'))))

MIN = {'tillaten.json': 10000, 'servicedag.json': 6000, 'forbud.json': 15000, 'lastzon.json': 1500, 'segs': 20000}
bad = []
for k, v in counts.items():
    if k in MIN and v < MIN[k]:
        bad.append(f'{k}: {v} är under miniminivån {MIN[k]}')
    if old.get(k) and v < 0.85 * old[k]:
        bad.append(f'{k}: {v} mot {old[k]} senast (minskade mer än 15 %)')
if bad:
    print('Stoppar publicering:\n  ' + '\n  '.join(bad), file=sys.stderr)
    sys.exit(1)

now = datetime.datetime.now(datetime.timezone.utc)
json.dump({'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'counts': counts,
           'source': 'Stockholms stad, lokala trafikföreskrifter (öppna data)'},
          open(os.path.join(out, 'meta.json'), 'w'), ensure_ascii=False, indent=1)
print('OK', counts, file=sys.stderr)
