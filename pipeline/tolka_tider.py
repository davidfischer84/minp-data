"""Tolkar tider i redan byggda kom/<kod>.json (samma regler som build_kom.py).
Användning: python tolka_tider.py KATALOG_MED_KOM_JSON"""
import json, glob, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
import rdt_tid
from build_kom import KTIME

def fix(r):
    t = r.get('txt', '')
    for key in ('win', 'pwin', 'lim'):
        if r.get(key): r[key] = [rdt_tid.od_fix(w, t) for w in r[key]]
    if r.get('forbid') and not r.get('win') and KTIME.search(t):
        w, inv = rdt_tid.parse2(t, r.get('forbid'))
        r.pop('twin', None); r.pop('tiwin', None); r.pop('tinv', None)
        # Omvända regler (förbud UTANFÖR fönstren) i egen nyckel, så att appversionen från 9 dec inte läser dem som förbudstider.
        if w: r['tiwin' if inv else 'twin'] = w
    v = rdt_tid.vehicle(t) if r.get('forbid') else None
    if v: r['veh'] = v
    else: r.pop('veh', None)
    return r

if __name__ == '__main__':
    for f in sorted(glob.glob(os.path.join(sys.argv[1], '[0-9]*.json'))):
        d = json.load(open(f, encoding='utf-8'))
        d['rules'] = [fix(r) for r in d['rules']]
        json.dump(d, open(f, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print(os.path.basename(f), sum(1 for r in d['rules'] if r.get('twin')), 'nya tider')
