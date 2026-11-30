"""Bygger laddstationsfiler från NOBIL-dumpen (JSON, hela Sverige).

Användning: python build_nobil.py NOBIL_DUMP.json UT_KATALOG

Skriver:
  UT/ladd.json            Stockholms län (01), samma format som tidigare (bakåtkompatibelt)
  UT/ladd/<län>.json      en fil per län, t.ex. ladd/14.json för Västra Götaland
  UT/ladd/index.json      {län: {namn, n, bbox:[x0,y0,x1,y1] (1e5-grader)}}

Varje station: [lon*1e5, lat*1e5, namn, operatör, laddpunkter, max kW, p-avgift ja/nej/'',
                tillgång, läge, dygnet runt 1/0, adress, kommun, International_id]
"""
import json, sys, html, re, os

src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src, encoding='utf-8'))
LOC = {'Street': 'gata', 'Car park': 'parkering/garage', 'Shopping center': 'köpcentrum', 'Hotel & restaurants': 'hotell/restaurang', 'Gas station': 'bensinstation'}
ACC = {'Public': '', 'Visitors': 'besökare', 'By appointment': 'efter bokning', 'Employees': 'anställda', 'Residents': 'boende'}
LAN = {'01': 'Stockholms län', '03': 'Uppsala län', '04': 'Södermanlands län', '05': 'Östergötlands län', '06': 'Jönköpings län',
       '07': 'Kronobergs län', '08': 'Kalmar län', '09': 'Gotlands län', '10': 'Blekinge län', '12': 'Skåne län', '13': 'Hallands län',
       '14': 'Västra Götalands län', '17': 'Värmlands län', '18': 'Örebro län', '19': 'Västmanlands län', '20': 'Dalarnas län',
       '21': 'Gävleborgs län', '22': 'Västernorrlands län', '23': 'Jämtlands län', '24': 'Västerbottens län', '25': 'Norrbottens län'}

per = {}
for c in d['chargerstations']:
    m = c['csmd']
    if m.get('Station_status') != 1: continue
    cid = str(m.get('County_ID') or '').zfill(2)
    if cid not in LAN: continue
    mt = re.match(r'\(([-\d.]+),([-\d.]+)\)', m.get('Position') or '')
    if not mt: continue
    lat, lon = float(mt[1]), float(mt[2])
    if not (55 < lat < 69.5 and 10 < lon < 24.5): continue
    st = (c.get('attr') or {}).get('st') or {}
    t = lambda k: html.unescape((st.get(k) or {}).get('trans') or '')
    kw = 0
    for a in ((c.get('attr') or {}).get('conn') or {}).values():
        cap = (a.get('5') or {}).get('trans') or ''
        n = re.match(r'([\d.,]+)\s*kW', cap)
        if n:
            try: kw = max(kw, float(n[1].replace(',', '.')))
            except ValueError: pass
    addr = (html.unescape(m.get('Street') or '') + ' ' + (m.get('House_number') or '')).strip()
    per.setdefault(cid, []).append([round(lon * 1e5), round(lat * 1e5), html.unescape(m.get('name') or ''), html.unescape(m.get('Operator') or ''),
        m.get('Number_charging_points') or 0, kw if kw != int(kw) else int(kw),
        'ja' if t('7') == 'Yes' else 'nej' if t('7') == 'No' else '',
        ACC.get(t('2'), t('2').lower()), LOC.get(t('3'), ''), 0 if t('24') == 'No' else 1, addr, html.unescape(m.get('Municipality') or ''), m.get('International_id') or ''])

os.makedirs(os.path.join(dst, 'ladd'), exist_ok=True)
w = lambda p, o: json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
idx = {}
for cid, rows in sorted(per.items()):
    rows.sort(key=lambda r: (r[1], r[0]))
    w(os.path.join(dst, 'ladd', cid + '.json'), rows)
    xs, ys = [r[0] for r in rows], [r[1] for r in rows]
    idx[cid] = {'namn': LAN[cid], 'n': len(rows), 'bbox': [min(xs), min(ys), max(xs), max(ys)]}
w(os.path.join(dst, 'ladd', 'index.json'), idx)
if '01' in per: w(os.path.join(dst, 'ladd.json'), per['01'])
print(json.dumps({k: v['n'] for k, v in idx.items()}, ensure_ascii=False))
print('totalt', sum(v['n'] for v in idx.values()))
