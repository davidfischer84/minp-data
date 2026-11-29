import sys, os, json, zipfile, sqlite3, glob
sys.path.insert(0, os.path.dirname(__file__))
import lastkajen as lk
out = sys.argv[1]
rep = open(os.path.join(out, 'nvdb_report.txt'), 'w')
def p(*a): print(*a, file=rep, flush=True); print(*a)
tok = lk.login(); p('login ok')
pk = lk.packages(tok)
json.dump([{k: x.get(k) for k in ('id', 'name', 'targetFolder')} for x in pk], open(os.path.join(out, 'packages.json'), 'w'), ensure_ascii=False, indent=1)
cand = [x for x in pk if 'Stockholm' in json.dumps(x, ensure_ascii=False)]
p('kandidater', [(x['id'], x['name'], (x.get('targetFolder') or {}).get('path')) for x in cand])
pid = None
for x in cand:
    fs = lk.files(tok, x['id'])
    names = [f['name'] for f in fs]
    p(x['id'], x['name'], names)
    if any('geopackage' in n.lower() for n in names) and 'län' in json.dumps(x, ensure_ascii=False).lower():
        pid = x['id']; fname = [n for n in names if 'geopackage' in n.lower()][0]; break
if not pid: sys.exit('hittade inget paket')
os.makedirs('/tmp/nvdb', exist_ok=True)
lk.download(tok, pid, fname, '/tmp/nvdb/f.zip'); p('nedladdat', os.path.getsize('/tmp/nvdb/f.zip'))
zipfile.ZipFile('/tmp/nvdb/f.zip').extractall('/tmp/nvdb'); os.remove('/tmp/nvdb/f.zip')
for g in glob.glob('/tmp/nvdb/**/*.gpkg', recursive=True):
    p('== GPKG', g, os.path.getsize(g))
    c = sqlite3.connect(g)
    tabs = [r[0] for r in c.execute("select table_name from gpkg_contents")]
    for t in tabs:
        cols = [r[1] for r in c.execute(f'pragma table_info("{t}")')]
        n = c.execute(f'select count(*) from "{t}"').fetchone()[0]
        p(' TABELL', t, n, cols[:60])
        row = c.execute(f'select * from "{t}" limit 1').fetchone()
        p('   exempel', [(k, (v if not isinstance(v, bytes) else f'<{len(v)} bytes>')) for k, v in zip(cols, row or [])][:60])
        for col in cols:
            if any(w in col.upper() for w in ('ELEMENT', 'LINK', 'ROUTE', 'OID', 'ID')):
                try:
                    h = c.execute(f'select count(*) from "{t}" where "{col}" in (78919, 78506, 78917, \'78919\', \'1000:78919\')').fetchone()[0]
                    if h: p('   TRÄFF 78919/78506/78917 i', t, col, h)
                except Exception as e: pass
