"""Bygger kom/<kod>.json för en kommun från RDT-rådata + NVDB-vägnätet.

Användning: python build_kom.py RAW_XML_GZ DATAKATALOG_XML NVDB_GPKG KOMMUNKOD UT_JSON RDT_KOMMUNID

Resultat (kompakt, för appen):
{"kom": "0184", "updated": "...", "rules": [...], "segs": [[ruleIdx, [x1e5,y1e5, ...]], ...]}
Varje regel: {k: 'p'|'a', cit, txt, fee, taxa, forbid, only, max, win:[...], purpose, pwin:[...], from}
"""
import gzip, json, re, sqlite3, sys, datetime, os
sys.path.insert(0, os.path.dirname(__file__))
import rdt_parse, rdt_catalog, rdt_text, rdt_tid

def flat(vals, out=None):
    """Plattar ut ett frasträd: namn -> lista av råa värden (koder/text)."""
    out = {} if out is None else out
    for t, x in vals:
        if t == 'S':
            for n, v in x:
                leaf = [y for tt, y in v if tt not in ('S', 'LINE', 'POINT')]
                if leaf: out.setdefault(n, []).extend(leaf)
                flat(v, out)
    return out

def first(d, *suffix):
    for k, v in d.items():
        if any(k.endswith(s) for s in suffix) and v: return v[0]
    return None

def minutes(code):
    try: return int(float(code)) - 1
    except Exception: return None

def window(d):
    """Gör om ett platt tidsträd till ett tidsfönster."""
    w = {}
    days = [int(float(v)) for k, vs in d.items() if k.endswith('veckodag_specifik_VECKODAG') for v in vs]
    v1 = first(d, 'VECKODAG1'); v2 = first(d, 'VECKODAG2')
    if v1 and v2:
        a, b = int(float(v1)), int(float(v2)); days += list(range(a, b + 1)) if a <= b else list(range(a, 8)) + list(range(1, b + 1))
    elif v1: days.append(int(float(v1)))
    if days: w['d'] = sorted(set(days))
    ds = first(d, 'DAGSLAG')
    if ds: w['ds'] = int(float(ds))
    k1 = first(d, 'KLOCKSLAG1'); k2 = first(d, 'KLOCKSLAG2')
    if k1 is not None: w['f'] = minutes(k1)
    if k2 is not None: w['t'] = minutes(k2)
    p = first(d, 'UDDA_JÄMNA')
    if p: w['par'] = int(float(p))
    m1 = first(d, 'MÅNAD1'); m2 = first(d, 'MÅNAD2')
    if m1 and m2: w['m'] = [int(float(m1)), int(float(m2))]
    od = first(d, 'ORDNINGSDAG1')
    if od: w['od'] = int(float(od))
    return w

def clean_taxa(s):
    if not s: return None
    t = re.sub(r'\d{4}\s*\d{4}:\d+|1\s*§', ' ', s)
    letters = sorted(set(re.findall(r'(?<![A-Za-zÅÄÖåäö])([A-F])(?![A-Za-zÅÄÖåäö])', t)))
    parts = ['Taxa ' + l for l in letters]
    parts += ['Taxa ' + n for n in sorted(set(re.findall(r'(?i)taxa\s+(\d{1,2})\b', t)))]
    if re.search(r'(?i)boende', t): parts.append('Boende')
    return ' + '.join(parts) or None

# Samma test som appens KTIME: texten nämner tider. Hela ord, så att gatunamn som Majgatan, Fredagsgatan och
# Nattvägen, och sidor som ”udda adressnummer”, inte räknas som tidsbestämda förbud.
_SIDE = re.compile(r"\b(?:udda|ojämna|jämna|jämn|ojämn)\s+(?:sida|sidan|nummer|adress\w*|husnummer)\b|\bsidan?\s+med\s+(?:udda|ojämna|jämna)\s+\w+|\b(?:med|på)\s+(?:udda|ojämna|jämna)\s+(?:nummer|sida)\b", re.I)
_KT = re.compile(r"\bkl\.?\s*\d|\d{1,2}[.:]\d{2}\s*[–-]|\b(?:måndag|tisdag|onsdag|torsdag|fredag|lördag|söndag)(?:ar|en|arna)?\b|\bvardag(?:ar|en)?\b|\b(?:udda|jämn\w*)\b|\bdatum\w*|\bnatt(?:en)?\b|\bskoldag\w*|\b(?:oktober|april|november|maj)\b", re.I)
class _K:
    @staticmethod
    def search(t): return _KT.search(_SIDE.sub(' ', t or ''))
KTIME = _K()

def interpret(m, E):
    """Tolkar en Mall38 (stanna/parkera) eller Mall44 (ändamålsplats)."""
    r = {'k': 'p' if m['type'] == 'Mall38' else 'a', 'txt': rdt_text.mall_text(m, E)[:600]}
    for n, vals in m['attrs']:
        if 'NW_' in n or n.endswith('Geometri') or n.endswith('GM_Object'): continue
        d = flat(vals); fr = n.split('_', 1)[1]
        txt = rdt_text.render(vals, E)
        if fr in ('Fras272', 'Fras198', 'Fras123'):
            fo = first(d, 'förbud_att_stanna_parkera_O')
            if fo is not None:
                r['forbid'] = E.get('förbud_att_stanna_parkera_O', {}).get(str(fo).split('.')[0], 'parkera')
            elif first(d, 'tillåtelse_att_stanna_parkera_AHC'): r['fee'] = 1
            q = first(d, 'tillåtelse_att_stanna_parkera_Q')
            if q is not None:
                qt = str(E.get('tillåtelse_att_stanna_parkera_Q', {}).get(str(q).split('.')[0], ''))
                mt = re.search(r'(\d+)\s*(tim|min|dygn)', qt)
                if mt: r['max'] = int(mt.group(1)) * {'tim': 60, 'min': 1, 'dygn': 1440}[mt.group(2)]
        elif fr == 'Fras118':
            af = first(d, 'Fras118_AF'); af = int(float(af)) if af else None
            if af == 1: r['forbid'] = E.get('Fras118_O', {}).get(str(first(d, 'Fras118_O')).split('.')[0], 'parkera')
            mt = re.search(r'(\d+)\s*(tim|min)', txt)
            if mt and af == 2: r['max'] = int(mt.group(1)) * (60 if mt.group(2) == 'tim' else 1)
            if af == 3:
                bv = E.get('Fras118_B', {}).get(str(first(d, 'Fras118_B')).split('.')[0])
                if bv and bv != 'fordon': r['only'] = bv
        elif fr == 'Fras121':
            oa = first(d, 'Fras121_OA')
            w = window(d)
            if oa and int(float(oa)) == 2 and w: r.setdefault('win', []).append(w)
        elif fr == 'Fras119':
            mt = re.search(r'(\d+)\s*(tim|min)', txt)
            w = window(d)
            if mt: w['max'] = int(mt.group(1)) * (60 if mt.group(2) == 'tim' else 1)
            if w: r.setdefault('lim', []).append(w)
        elif fr in ('Fras127', 'Fras128', 'Fras173'):
            r['taxa'] = clean_taxa(txt); r['fee'] = 1
        elif fr == 'Fras222':
            r['note'] = txt[:200]
            if 'avgift' in txt.lower(): r['fee'] = 1
        elif fr == 'Fras132':
            ab = first(d, 'Fras132_AB')
            if ab and int(float(ab)) == 3: r['only'] = re.sub(r'\s*endast$', '', txt)[:80]
        elif fr == 'Fras273':
            r['purpose'] = E.get('ändamålsplats_ÄM', {}).get(str(first(d, 'ändamålsplats_ÄM')).split('.')[0])
            w = window(d)
            if w: r.setdefault('pwin', []).append(w)
        elif fr in ('Fras172', 'Fras173', 'Fras295'):
            if first(d, '_AHC'): r['fee'] = 1
            w = window(d)
            if w and fr == 'Fras295': r.setdefault('win', []).append(w)
    t = r['txt']
    if r.get('only') in ('fordon', 'fordon endast'): r.pop('only')
    if not r.get('only'):
        mo = re.search(r'(?i)får endast (?:sådant )?(.{3,120}?) (?:parkeras|stannas)', t)
        if mo and mo.group(1).strip() not in ('fordon',): r['only'] = 'rörelsehindrade med parkeringstillstånd' if 'rörelsehindrad' in mo.group(1) else mo.group(1)
        elif 'rörelsehindrad' in t and 'endast' in t: r['only'] = 'rörelsehindrade med parkeringstillstånd'
    if not r.get('max') and not r.get('forbid') and not r.get('lim'):
        mt = re.search(r'(\d+)\s*(tim|min)\b', t)
        if mt and re.search(r'(?i)parker', t): r['max'] = int(mt.group(1)) * (60 if mt.group(2) == 'tim' else 1)
    # Ordningsdagar (”3:e måndagen i månaden”) som veckodag + ordning, så appen kan räkna med dem.
    for key in ('win', 'pwin', 'lim'):
        if r.get(key): r[key] = [rdt_tid.od_fix(w, t) for w in r[key]]
    # Tidsbestämda förbud där tiden bara finns i texten: tolka texten, annars visar appen ”läs skylten”.
    if r.get('forbid') and not r.get('win') and KTIME.search(t):
        w, inv = rdt_tid.parse2(t, r.get('forbid'))
        # Sparas som twin (inte win) så att äldre appversioner fortsätter visa ”förbud vissa tider, läs skylten”.
        # tiwin = förbudet gäller utanför fönstren (omvänd regel). veh = förbudet gäller bara tunga fordon/lastbil/släp.
        if w: r['tiwin' if inv else 'twin'] = w
    if r.get('forbid') and rdt_tid.vehicle(t): r['veh'] = rdt_tid.vehicle(t)
    if m.get('valid'): r['from'] = m['valid'][0]
    return r

def beteckning(f, E):
    for n, vals in f['attrs']:
        if n == 'Trafikföreskrift_Rubrik':
            d = flat(vals)
            ma = first(d, 'Beteckning_MA'); mb = first(d, 'Beteckning_MB'); mc = first(d, 'Beteckning_MC')
            if mb and mc: return [int(float(ma)) if ma else None, int(float(mb)), str(mc)]
    return None

def links(gpkg, ids):
    import shapely
    from shapely import wkb
    from shapely.ops import linemerge
    from pyproj import Transformer
    tr = Transformer.from_crs(3006, 4326, always_xy=True)
    c = sqlite3.connect(gpkg)
    def geom(b):
        env = (b[3] >> 1) & 7; off = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env]
        g = shapely.force_2d(wkb.loads(bytes(b[off:])))
        if g.geom_type == 'MultiLineString':
            g = linemerge(g)
            if g.geom_type != 'LineString': g = max(g.geoms, key=lambda q: q.length)
        return g
    try:
        gcol = c.execute("select column_name from gpkg_geometry_columns where table_name = 'Net_VAG_Link'").fetchone()[0]
    except Exception:
        gcol = 'geom'
    print('geometrikolumn:', gcol, flush=True)
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 900):
        chunk = ids[i:i + 900]; q = ','.join('?' * len(chunk))
        for oid, sm, em, g in c.execute(f'select LINKSEQUENCE_OID, START_MEASURE, END_MEASURE, "{gcol}" from Net_VAG_Link where LINKSEQUENCE_OID in ({q}) and VALID_TO >= 20260101', chunk):
            out.setdefault(oid, []).append((sm, em, geom(g)))
    for k in out: out[k].sort(key=lambda x: x[0])
    return out, tr

def cut(parts, a, b):
    """Plocka ut delen [a,b] (0–1) av en länksekvens, som lista av (x,y) i SWEREF."""
    from shapely.ops import substring
    pts = []
    for sm, em, g in parts:
        if em <= a or sm >= b: continue
        L = g.length
        if not L or em <= sm: continue
        s0 = (max(a, sm) - sm) / (em - sm) * L; s1 = (min(b, em) - sm) / (em - sm) * L
        seg = substring(g, s0, s1)
        cs = list(seg.coords) if seg.geom_type == 'LineString' else [seg.coords[0]]
        if pts and cs and abs(pts[-1][0] - cs[0][0]) < 0.5 and abs(pts[-1][1] - cs[0][1]) < 0.5: cs = cs[1:]
        pts += [(x, y) for x, y, *_ in cs]
    return pts

KOMID = None
def main(raw_gz, dk_xml, gpkg, komkod, out, komid):
    global KOMID; KOMID = int(komid)
    E, D, O = rdt_catalog.load(open(dk_xml, encoding='utf-8').read()); rdt_text.ORDER.update(O)
    raw = gzip.open(raw_gz, 'rt', encoding='utf-8').read()
    F = {}
    for x in rdt_parse.iter_parts(raw): F.update(rdt_parse.features(x))
    rules, exts = [], []
    for m in F.values():
        if m['type'] not in ('Mall38', 'Mall44'): continue
        if m.get('valid') and m['valid'][1] and m['valid'][1] < datetime.date.today().isoformat(): continue
        rt = next((F.get(u) for t, u in m['assoc']), None)
        tf = next((F.get(u) for t, u in rt['assoc']), None) if rt else None
        r = interpret(m, E)
        if tf:
            b = beteckning(tf, E)
            if b: r['cit'] = f'{b[1]}-{b[2]}'; r['own'] = 1 if b[0] == KOMID else 0
        ex = [x for n, vals in m['attrs'] if n.endswith('_NW_LineExtent') for t, x in vals if t == 'LINE']
        if not ex: continue
        rules.append(r); exts.append(ex)
    ids = {li for ex in exts for li, a, b in ex}
    L, tr = links(gpkg, ids)
    segs = []
    for i, ex in enumerate(exts):
        for li, a, b in ex:
            if li not in L: continue
            try: pts = cut(L[li], min(a, b), max(a, b))
            except Exception as e:
                print('hoppar över', li, e); continue
            if len(pts) < 2: continue
            ll = [tr.transform(x, y) for x, y in pts]
            flat_ = []
            for lon, lat in ll: flat_ += [round(lon * 1e5), round(lat * 1e5)]
            segs.append([i, flat_])
    xs = [c for _, f in segs for c in f[0::2]]; ys = [c for _, f in segs for c in f[1::2]]
    bbox = [min(xs), min(ys), max(xs), max(ys)] if xs else None
    res = {'kom': komkod, 'bbox': bbox, 'updated': datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'), 'rules': rules, 'segs': segs,
           'stats': {'rules': len(rules), 'segs': len(segs), 'links': len(ids), 'missing': len(ids - set(L)), 'bbox': bbox}}
    json.dump(res, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(komkod, res['stats'])

if __name__ == '__main__':
    main(*sys.argv[1:7])
