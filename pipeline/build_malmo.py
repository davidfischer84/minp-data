"""Malmö stads öppna data ”Parkeringsavgifter” (GeoJSON per gatusträcka) -> malmo/avgifter.json.

Användning: python build_malmo.py IN.geojson UT.json
Ut: {"updated": ..., "taxa": [texter], "bo": [koder], "segs": [[taxaIdx, boIdx|-1, platser, [lon*1e5, lat*1e5, ...]], ...]}
"""
import json, sys, collections, datetime, re

def coords(g):
    if g['type'] == 'LineString': return [g['coordinates']]
    if g['type'] == 'MultiLineString': return g['coordinates']
    return []

def bo_code(b):
    """'Boende GK- Z' / 'taxa E Boende GK-Å' / 'Boende-01' / 'boende 12' -> 'GK-Z', 'GK-Å', '01', '12'. Flera koder sammanfogas med ' / '."""
    b = (b or '').strip()
    if not b or b.lower() == 'ingen': return ''
    out = []
    for m in re.finditer(r'(GK)\s*-\s*([A-ZÅÄÖ]|\d{2})\b|(?:boende)[\s-]*(\d{1,2})\b|\b(\d{2})\b', b, re.I):
        c = (m.group(1).upper() + '-' + m.group(2).upper()) if m.group(1) else (m.group(3) or m.group(4)).zfill(2)
        if c not in out: out.append(c)
    return ' / '.join(out)

def taxa_text(t):
    t = re.sub(r'\s*\((\d+–\d+)\)', '', (t or '').strip())   # ”8–20 (8–20)” -> ”8–20” (parentesen = dag före helgdag, samma tider)
    return t

def main(src, out):
    d = json.load(open(src, encoding='utf-8'))
    fs = d['features']
    print('objekt', len(fs))
    print('fält', sorted({k for f in fs for k in (f.get('properties') or {})}))
    T = collections.Counter((f['properties'].get('taxa') or '').strip() for f in fs)
    B = collections.Counter((f['properties'].get('boendeomradekod') or '').strip() for f in fs)
    print('taxor', len(T)); [print('  %5d %s' % (n, t)) for t, n in T.most_common(60)]
    print('boendekoder', len(B)); [print('  %5d %s' % (n, t)) for t, n in B.most_common(60)]
    print('typ', collections.Counter((f['properties'].get('typ_av_parkering') or '').split(' ')[0] for f in fs).most_common(10))
    T = collections.Counter(taxa_text(f['properties'].get('taxa')) for f in fs)
    B = collections.Counter(bo_code(f['properties'].get('boendeomradekod')) for f in fs)
    print('normaliserade boendekoder', sorted(B))
    taxa = sorted(t for t in T if t); bo = sorted(b for b in B if b)
    ti = {t: i for i, t in enumerate(taxa)}; bi = {b: i for i, b in enumerate(bo)}
    segs = []
    for f in fs:
        p = f['properties']; t = taxa_text(p.get('taxa')); b = bo_code(p.get('boendeomradekod'))
        for line in coords(f.get('geometry') or {}):
            flat = [round(v * 1e5) for pt in line for v in pt[:2]]
            if len(flat) >= 4: segs.append([ti.get(t, -1), bi.get(b, -1), int(p.get('antal_platser') or 0), flat])
    json.dump({'updated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'taxa': taxa, 'bo': bo, 'segs': segs},
              open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('sträckor', len(segs))

if __name__ == '__main__': main(sys.argv[1], sys.argv[2])
