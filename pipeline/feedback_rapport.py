"""Veckorapport: Tyck till / Rapportera fel per stad, mejlas till David via Resend.

Läser public.feedback via Supabase Management API (SUPABASE_ACCESS_TOKEN). Staden tas ur fältet plats:
"… (kommun 1380) …" → Halmstad. Plats utan kommunkod men med gatuuppgift → Stockholm. Tom plats → okänd.
I den publika loggen skrivs bara antalen, inte texterna.
Visar också vilka städer som haft minst 14 dagar utan felrapporter (villkor 3 för att ta bort beta).
"""
import json, os, re, sys, datetime as dt, urllib.request

REF = os.environ.get('REF') or 'jubapugnyuapceyqmhik'
TOKEN = os.environ['SUPABASE_ACCESS_TOKEN']
RESEND = os.environ.get('RESEND_API_KEY', '')
TO = os.environ.get('FEEDBACK_TO') or 'david.fischer.84@protonmail.com'
kom = json.load(open('pipeline/kommuner.json'))
NAMN = {k: v[0] for k, v in kom.items()}
NAMN['0180'] = 'Stockholm'

def q(sql):
    req = urllib.request.Request(f'https://api.supabase.com/v1/projects/{REF}/database/query',
        data=json.dumps({'query': sql}).encode(), method='POST',
        headers={'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json', 'User-Agent': 'minp-data'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

rows = q("select created_at, typ, plats, left(text, 300) as text from public.feedback "
         "where created_at > now() - interval '60 days' and typ <> 'Test' order by created_at desc")
first = q("select min(created_at) as t from public.feedback")[0]['t']
now = dt.datetime.now(dt.timezone.utc)

def stad(p):
    m = re.search(r'\(kommun (\d{4})\)', p or '')
    if m: return NAMN.get(m.group(1), m.group(1))
    if (p or '').strip(): return 'Stockholm'
    return 'Okänd plats'

def ts(s): return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
per = {}
for r in rows:
    s = stad(r['plats']); t = ts(r['created_at'])
    e = per.setdefault(s, {'v7': 0, 'v28': 0, 'fel28': 0, 'senast': t, 'ex': []})
    age = (now - t).days
    if age < 7: e['v7'] += 1
    if age < 28:
        e['v28'] += 1
        if 'fel' in (r['typ'] or '').lower() or 'rapport' in (r['typ'] or '').lower(): e['fel28'] += 1
    e['senast'] = max(e['senast'], t)
    if len(e['ex']) < 3 and age < 7: e['ex'].append(f"{r['typ'] or 'Tyck till'}: {r['text']}")

# Städer i appen (kartdata finns)
idx = {}
try:
    with urllib.request.urlopen('https://cdn.jsdelivr.net/gh/davidfischer84/minp-data@dist/kom/index.json', timeout=30) as r:
        idx = json.loads(r.read())
except Exception as e:
    print('kom/index.json gick inte att hämta:', e)
stader = sorted({'Stockholm'} | {NAMN.get(k, v.get('namn', k)) for k, v in idx.items() if isinstance(v, dict)})
sedan = ts(first) if first else now
lugna = sorted(s for s in stader if ((now - per[s]['senast']).days >= 14 if s in per else (now - sedan).days >= 14))

lines = [f"Min P – felrapporter per stad, vecka {now.isocalendar()[1]} ({now:%Y-%m-%d})", '',
         f"Totalt senaste 7 dagarna: {sum(e['v7'] for e in per.values())}, senaste 28 dagarna: {sum(e['v28'] for e in per.values())}.", '']
if per:
    lines.append('Stad | 7 dagar | 28 dagar | varav felrapporter (28 d) | senaste')
    for s, e in sorted(per.items(), key=lambda a: (-a[1]['v28'], a[0])):
        lines.append(f"{s} | {e['v7']} | {e['v28']} | {e['fel28']} | {e['senast']:%Y-%m-%d}")
    lines.append('')
lines.append('Inga rapporter på minst 14 dagar (villkor 3 för att ta bort beta): ' + (', '.join(lugna) if lugna else 'inga ännu'))
print('\n'.join(lines))  # loggen är publik: bara antal per stad, aldrig vad någon har skrivit
ex = [(s, x) for s, e in per.items() for x in e['ex']]
if ex:
    lines += ['', 'Exempel från veckan:'] + [f"- {s}: {x}" for s, x in ex[:10]]
lines += ['', 'Läs allt i Supabase: Table Editor → feedback. Rapporter skickade före 8 dec 2026 från kommunvyn saknar stad (räknas som okänd plats).']
text = '\n'.join(lines)

if RESEND and '--skicka' in sys.argv:
    body = {'from': 'Min P <hej@minp.se>', 'to': [TO], 'subject': f"Min P: felrapporter per stad v{now.isocalendar()[1]}", 'text': text}
    req = urllib.request.Request('https://api.resend.com/emails', data=json.dumps(body).encode(), method='POST',
        headers={'Authorization': f'Bearer {RESEND}', 'Content-Type': 'application/json', 'User-Agent': 'minp-data'})
    with urllib.request.urlopen(req, timeout=30) as r:
        print('mejl skickat', r.status)
