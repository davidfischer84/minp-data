"""Andra försöket i veckokörningen: hämtar föreskrifter för de kommuner som saknas i MAPP. Användning: python hamta_saknade.py MAPP UTMAPP
Miljövariabeln ONLY (kommunkoder med komma emellan) begränsar vilka kommuner som ska finnas."""
import sys, os, json, subprocess, concurrent.futures as cf
MAPP, UT = sys.argv[1], sys.argv[2]; os.makedirs(UT, exist_ok=True); HER = os.path.dirname(os.path.abspath(__file__))
k = json.load(open(os.path.join(HER, 'kommuner.json'))); only = [x.strip() for x in os.environ.get('ONLY', '').split(',') if x.strip()]
saknas = [c for c, v in k.items() if v[1] and (not only or c in only) and not os.path.exists(f'{MAPP}/rdt_{c}.xml.gz')]
print('saknas efter första försöket:', ', '.join(k[c][0] for c in saknas) or 'ingen', flush=True)
def en(c):
    r = subprocess.run([sys.executable, os.path.join(HER, 'fetch_rdt.py'), str(k[c][1]), f'{UT}/rdt_{c}.xml.gz'], capture_output=True, text=True)
    print(f'== {k[c][0]}:', 'hämtad' if r.returncode == 0 else 'gick inte att hämta', '|', (r.stdout.strip().splitlines() or [''])[-1][:200], flush=True)
with cf.ThreadPoolExecutor(3) as ex: list(ex.map(en, saknas))
